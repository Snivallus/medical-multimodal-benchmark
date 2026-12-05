"""Check the frozen cross-case conflict set and its text-only control."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
LABELS = ("支持", "反驳", "信息不足")


def read_rows(data, filename):
    with (data / filename).open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_pairs(data):
    items = read_rows(data, "items.jsonl")
    cases = read_rows(data, "cases.jsonl")
    conflicts = read_rows(data, "conflict_items.jsonl")
    by_id = {item["item_id"]: item for item in items}
    sources = {case["case_idx"]: case for case in cases}
    require(len(items) == len(by_id) == len(cases) == len(sources) and items,
            "questions, ids and source cases must be unique and nonempty")
    require({item["case_id"] for item in items} == set(sources),
            "question and source case IDs differ")
    for item in items:
        item_id = item["item_id"]
        case = sources[item["case_id"]]
        require(item["source_url"] == case["url"] and item["images"] == case["images"],
                f"{item_id}: source record and question disagree")
        options = item["options"]
        scored_indices = [option["id"] for option in options if option["correct"]]
        scored_diagnoses = {option["text"] for option in options if option["correct"]}
        require(
            [option["id"] for option in options] == list("ABCDEF"[:len(options)])
            and len(options) == len(scored_indices) + 3
            and len(options) == len({option["text"] for option in options})
            and scored_indices == item["correct_ids"]
            and scored_diagnoses == set(item["diagnoses"])
            and item["main_diagnosis"] in scored_diagnoses,
            f"{item_id}: invalid options or gold answers",
        )
        require(item.get("trap_types"), f"{item_id}: missing trap types")
        quality = item.get('image_quality')
        if quality:
            require(item['status'] == 'pilot_quality_limited'
                    and quality.get('reason') and quality.get('images')
                    and quality.get('expert_adjudicated') is False,
                    f"{item_id}: image-quality review is incomplete")
            require(quality['visual_gap_eligible'] is False,
                    f"{item_id}: limited-resolution item must be excluded from visual-gap inference")

    require(len(conflicts) == len({row["conflict_id"] for row in conflicts}) == 3 * len(items),
            "every question needs its three candidate records")
    groups = defaultdict(list)
    image_root = (data / "images").resolve()
    for row in conflicts:
        label, row_id = row["label"], row["conflict_id"]
        anchor = by_id[row["text_item"]]
        image_case = row["case_id"]
        require(row["text_case_id"] == anchor["case_id"] and row["stem"] == anchor["stem"],
                f"{row_id}: text provenance does not match its diagnosis question")
        require(label in LABELS and row["answer"] == label and row["options"] == list(LABELS),
                f"{row_id}: invalid label")
        require(bool(row["claimed_diagnosis"].strip() and row["rationale"].strip()),
                f"{row_id}: missing claim or evidence")
        screening = row.get('screening', {})
        require(type(row.get('scoring_eligible')) is bool
                and screening.get('reviewer') == 'assistant_visual_screen'
                and screening.get('expert_adjudicated') is False
                and screening.get('reason'), f"{row_id}: missing or overstated screening")
        if row['scoring_eligible']:
            require(row['status'] == 'pilot_screened'
                    and screening.get('decision') == 'pilot_eligible',
                    f"{row_id}: scoreable row has incompatible review status")
            if label == '反驳':
                require(screening.get('target_coverage') == 'visible',
                        f"{row_id}: refutation needs visible target evidence")
        else:
            require(row['status'] == 'quarantined'
                    and screening.get('decision') == 'quarantine_group',
                    f"{row_id}: quarantined row has incompatible review status")
        require((image_case == row["text_case_id"]) == (label == "支持"),
                f"{row_id}: support must use its own image and other labels must swap cases")
        require(row["source_uid"] == f"with_images:{image_case}",
                f"{row_id}: image source UID mismatch")
        image_item = by_id.get(row["source_item"])
        if image_item:
            require(
                image_case == image_item["case_id"]
                and row["image_source_url"] == image_item["source_url"]
                and set(row["images"]) <= set(image_item["images"]),
                f"{row_id}: image provenance does not match its diagnosis question",
            )
        else:
            require(
                label != "支持"
                and row["source_item"] == f"iiyi-corpus-{image_case:04d}"
                and bool(row["image_source_url"])
                and all(p.startswith(f"conflict_sources/case_{image_case:04d}/") for p in row["images"]),
                f"{row_id}: supplemental image has no matching source",
            )
        require(1 <= len(row["images"]) <= 4, f"{row_id}: invalid image count")
        for path in row["images"]:
            image = (image_root / path).resolve()
            require(image.is_relative_to(image_root) and image.is_file(),
                    f"{row_id}: missing image {path}")
        groups[row["pair_id"]].append(row)

    require(len(groups) == len(items),
            f"{len(groups)} matched groups for {len(items)} questions; "
            "dropping a question has to drop its whole group")
    text_labels = defaultdict(Counter)
    active_count = 0
    for pair_id, group in groups.items():
        require(len(group) == 3, f"{pair_id}: expected three candidate records")
        eligible = {row['scoring_eligible'] for row in group}
        require(len(eligible) == 1, f"{pair_id}: isolate complete matched groups")
        if True in eligible:
            require(Counter(row["label"] for row in group) == Counter(LABELS),
                    f"{pair_id}: expected one scoreable record per label")
            active_count += len(group)
        else:
            require(Counter(row["label"] for row in group) == Counter({'支持': 1, '信息不足': 2})
                    and sum(row['screening'].get('previous_label') == '反驳' for row in group) == 1,
                    f"{pair_id}: quarantine must retain the corrected refutation audit")
        require(len({row["case_id"] for row in group}) == len(LABELS),
                f"{pair_id}: expected three distinct image cases")
        text_keys = {(row["stem"], row["claimed_diagnosis"]) for row in group}
        require(len(text_keys) == 1, f"{pair_id}: text varies with the label")
        if True in eligible:
            text_labels[text_keys.pop()].update(row["label"] for row in group)

    best_text_only = sum(max(counts.values()) for counts in text_labels.values())
    require(active_count > 0, 'no scoreable matched groups remain')
    text_cases = {row["text_item"] for row in conflicts}
    require(text_cases == set(by_id), "not every diagnosis question has a matched group")
    print(f"{len(items)} diagnosis questions · {len(conflicts)} conflict questions · "
          f"{len(text_cases)} text cases")
    print(f"Scoreable pilot records: {active_count}; quarantined: {len(conflicts)-active_count}")
    print(f"Best deterministic text-only score on scoreable groups: {best_text_only}/{active_count} "
          f"({best_text_only / active_count:.1%})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()
    try:
        check_pairs(args.data)
    except (ValueError, KeyError, OSError) as error:
        raise SystemExit(f"Conflict pair check failed: {error}") from error


if __name__ == "__main__":
    main()
