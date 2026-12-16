"""Screen the diagnosis items with real model runs and list the bad ones.

This is not a metric: it answers "which questions should not be in the set".
It reads the per-answer JSONL that ``evaluate.py`` already wrote, pairs the
``photo`` and ``text_b`` variants per item, and flags two kinds of failure:

``leak``
    every model answers the item from the masked text alone. The stem still
    carries the diagnosis, so the image is not doing any work.

``drop``
    every model fails the item with the image, and the answer parsed cleanly.
    Either the target cannot be read from the image or the gold answer is wrong.

An item needs at least ``--min-models`` complete runs before it can be flagged;
one weak model is not evidence. Truncated answers are not counted as failures,
because a small generation budget looks exactly like a blind model.

The same runs also give the text-answerability stratum of every item: whether
any model could answer it with the image masked. Report ``delta_acc`` per
stratum rather than averaging a set where half the items are already solved by
their own stem.

    python src/cfff_eval/audit_items.py --results-dir data/eval_results/cfff/r1
"""

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA = REPO_ROOT / "data" / "benchmark"
RESULTS = REPO_ROOT / "data" / "eval_results" / "cfff" / "r1"
VARIANTS = ("photo", "text_b")


def load_items(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def load_results(directory):
    """Return ``{(item_id, variant): row}``, later rows winning on a resume."""

    table = {}

    path = directory / "items.jsonl"

    if not path.exists():
        return table

    for row in load_items(path):
        if row.get("excluded"):
            continue
        table[(row["item_id"], row["variant"])] = row

    return table


def model_dirs(results_dir):
    return sorted(
        path for path in results_dir.iterdir()
        if path.is_dir() and not path.name.startswith("_") and (path / "items.jsonl").exists()
    ) if results_dir.exists() else []


def screen(items, tables, min_models, leak_score, fail_score):
    """Classify every item that has enough complete runs."""

    verdicts = []

    for item in items:
        item_id = item["item_id"]
        pairs = []

        for name, table in tables.items():
            photo, text = table.get((item_id, "photo")), table.get((item_id, "text_b"))

            if photo is not None and text is not None:
                pairs.append((name, photo, text))

        if len(pairs) < min_models:
            continue

        leak = all(text["score"] >= leak_score for _, _, text in pairs)
        drop = all(
            photo["score"] <= fail_score and photo.get("parse_ok") and not photo.get("truncated")
            for _, photo, _ in pairs
        )

        verdicts.append({
            "item_id": item_id,
            "main_diagnosis": item["main_diagnosis"],
            "models": [name for name, _, _ in pairs],
            "photo": [photo["score"] for _, photo, _ in pairs],
            "text_b": [text["score"] for _, _, text in pairs],
            "photo_truncated": sum(1 for _, photo, _ in pairs if photo.get("truncated")),
            "leak": leak,
            "drop": drop,
        })

    return verdicts


def stratum(row, leak_score, fail_score):
    """Name the item by the best text-only score any model reached.

    Using the best solver keeps the label independent of the model whose delta
    is being reported: an item counts as text-sufficient when *some* model can
    answer it without the image.
    """

    best = max(row["text_b"])

    if best >= leak_score:
        return "text-sufficient"
    if best <= fail_score:
        return "text-insufficient"
    return "text-partial"


def stratum_table(verdicts, model_names, leak_score, fail_score):
    """Delta per text-answerability stratum, for every model."""

    lines = [
        "| 模型 | 子集 | n | photo | text_b | Δacc | photo 截断 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]

    for name in model_names:
        for label in ("text-sufficient", "text-partial", "text-insufficient"):
            rows = [
                row for row in verdicts
                if stratum(row, leak_score, fail_score) == label and name in row["models"]
            ]

            if not rows:
                continue

            index = [row["models"].index(name) for row in rows]
            photo = sum(row["photo"][i] for row, i in zip(rows, index)) / len(rows)
            text = sum(row["text_b"][i] for row, i in zip(rows, index)) / len(rows)
            truncated = sum(1 for row in rows if row["photo_truncated"])

            lines.append(
                f"| `{name}` | {label} | {len(rows)} | {photo:.3f} | {text:.3f} | "
                f"{photo - text:+.3f} | {truncated} |"
            )

    return lines


def render(verdicts, model_names, leak_score, fail_score):
    lines = [
        "# 逐题筛查",
        "",
        f"模型: {', '.join(f'`{name}`' for name in model_names)}",
        "",
        "文本可答性由「任一模型遮图能否答对」决定，与被报告的模型无关。",
        "",
        *stratum_table(verdicts, model_names, leak_score, fail_score),
        "",
        "| item | 主诊断 | photo | text_b | 判定 |",
        "| --- | --- | --- | --- | --- |",
    ]

    for row in verdicts:
        flag = "**drop?**" if row["drop"] else ("**leak**" if row["leak"] else "")
        lines.append(
            f"| `{row['item_id']}` | {row['main_diagnosis'][:24]} | "
            f"{'/'.join(f'{score:.1f}' for score in row['photo'])} | "
            f"{'/'.join(f'{score:.1f}' for score in row['text_b'])} | {flag} |"
        )

    leaks = [row["item_id"] for row in verdicts if row["leak"]]
    drops = [row["item_id"] for row in verdicts if row["drop"]]

    lines += [
        "",
        f"- 文本泄漏（各模型 text_b 满分）{len(leaks)}: "
        + ", ".join(f"`{item}`" for item in leaks),
        f"- 看图全错（各模型 photo 零分且解析成功）{len(drops)}: "
        + ", ".join(f"`{item}`" for item in drops),
    ]

    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results-dir", type=Path, default=RESULTS)
    parser.add_argument("--items", type=Path, default=DATA / "items.jsonl")
    parser.add_argument("--models", default="", help="comma separated model directories (default: all)")
    parser.add_argument("--min-models", type=int, default=2, help="complete runs before an item is flagged")
    parser.add_argument("--leak-score", type=float, default=1.0, help="text_b score that counts as solved")
    parser.add_argument("--fail-score", type=float, default=0.0, help="photo score that counts as failed")
    parser.add_argument("--out", type=Path, help="Markdown output (default: print only)")
    args = parser.parse_args()

    if args.min_models < 1:
        parser.error("--min-models must be at least 1")

    directories = model_dirs(args.results_dir)

    if args.models:
        wanted = {name.strip() for name in args.models.split(",") if name.strip()}
        directories = [path for path in directories if path.name in wanted]
        missing = wanted - {path.name for path in directories}
        if missing:
            parser.error(f"no results for {sorted(missing)} under {args.results_dir}")

    if not directories:
        parser.error(f"no model directories with items.jsonl under {args.results_dir}")

    tables = {path.name: load_results(path) for path in directories}
    verdicts = screen(load_items(args.items), tables, args.min_models, args.leak_score, args.fail_score)

    if not verdicts:
        parser.error(f"no item has {args.min_models} complete photo/text_b runs yet")

    text = render(verdicts, list(tables), args.leak_score, args.fail_score)
    print(text)

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
