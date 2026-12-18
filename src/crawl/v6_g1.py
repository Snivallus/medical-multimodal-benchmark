"""Validate and freeze the current first set using existing independent reviews."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import shutil

from PIL import Image

from . import v6_batch as batch
from .v6_inventory import ROOT, key, require, rows_bytes

WORK = batch.WORK
SNAPSHOT = WORK / "gates/g1_snapshot"
SOURCE_IMAGES = ROOT / ".tmp/iiyi_dataset-main/iiyi_dataset/results/images"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked_candidates():
    done, stats = batch.audit()
    require(stats.get("candidate") == stats["target_cases"] == 256 and stats["pending"] == 0,
            "First set not ready")
    intake = {x["case_idx"]: x for x in map(json.loads, (WORK/"intake/cases.jsonl").read_bytes().splitlines())}
    candidates = sorted((json.loads(p.read_bytes()) for p in (WORK/"reviews").glob("*.json")),
                        key=lambda x: x["case_idx"])
    candidates = [r for r in candidates if r["state"] == "candidate"]
    ids, source_ids, paths = set(), set(), {}
    pixels = defaultdict(set)
    for r in candidates:
        idx, item = r["case_idx"], r["item"]
        require(item["item_id"] not in ids, "Repeated item ID")
        ids.add(item["item_id"])
        uid = key(r["source_url"])
        require(uid not in source_ids, "Repeated source URL")
        source_ids.add(uid)
        require(r["expert_adjudicated"] is False, f"Unexpected expert claim {idx}")
        require(item["type"] in ("diagnosis", "finding"), f"Unsupported type {idx}")
        require(bool(item.get("clinical_findings")) == (item["type"] == "diagnosis"),
                f"Findings mode {idx}")
        require(r["masked"] and r["evidence"] and r["distractors"], f"Missing evidence {idx}")
        require(("多选" in item["stem"] or "所有" in item["stem"]) and
                not re.search(r"选[一二两三四五12345]项|正确.{0,2}[123]个", item["stem"]),
                f"Answer-count clue {idx}")
        for field in ("stem", "clinical_findings"):
            text = item.get(field, "")
            require(not any(option.strip() in text for option in item["options"].values()),
                    f"Verbatim option in {field} {idx}")
        require(r["text_source"] == "original", f"Inspect source fallback {idx}")
        directory = WORK/"raw"/f"case_{idx:04d}"
        raw = json.loads((directory/"case.json").read_bytes())
        require(raw["case_idx"] == idx and raw["url"] == r["source_url"] and
                key(raw["retrieved_url"]) == uid and
                sha(directory/(raw["site"]+".html")) == r["html_sha256"] == raw["html_sha256"],
                f"Original cache mismatch {idx}")
        original = dict(zip(intake[idx]["sha256"], intake[idx]["images"], strict=True))
        for img in r["images"]:
            if img["role"] not in ("patient", "supplement"):
                continue
            out = (WORK/"candidate"/img["file"]).resolve()
            require(out.is_relative_to((WORK/"candidate").resolve()), f"Unsafe path {idx}")
            src = SOURCE_IMAGES / original[img["sha256"]]
            require(sha(src) == img["sha256"] and sha(out) == img["output_sha256"],
                    f"Image hash {idx}")
            with Image.open(src) as a, Image.open(out) as b:
                a.load()
                b.load()
                require(not b.getexif(), f"Output EXIF {idx}")
                require(not any(k.lower() in ("comment", "description", "author", "xml:com.adobe.xmp")
                                for k in b.info), f"Output identity metadata {idx}")
                box = img.get("crop") or [0, 0, a.width, a.height]
                require(len(box) == 4 and all(type(v) == int for v in box) and
                        0 <= box[0] < box[2] <= a.width and
                        0 <= box[1] < box[3] <= a.height, f"Crop bounds {idx}")
                crop = a.convert("RGB").crop(tuple(box))
                rgb = b.convert("RGB")
                require(crop.size == rgb.size and crop.tobytes() == rgb.tobytes(),
                        f"Pixels changed beyond crop {idx}")
                pixels[(rgb.size, hashlib.sha256(rgb.tobytes()).hexdigest())].add(idx)
            require(img["file"] not in paths or paths[img["file"]] == img["output_sha256"],
                    "Image filename collision")
            paths[img["file"]] = img["output_sha256"]
    require(not any(len(owners) > 1 for owners in pixels.values()),
            "Identical decoded patient images in different selected cases")
    return candidates, paths, stats


def check_duplicate_links(reviews, decisions):
    """A confirmed cross-post must stay excluded even if its URL and file hash are unique."""
    expected = {}
    for decision in decisions:
        alias, retained = decision["duplicate"], decision["retained"]
        require(alias != retained and alias not in expected and decision["evidence"].strip(),
                "Invalid duplicate decision")
        require(reviews.get(retained, {}).get("state") == "candidate",
                f"Missing retained source {retained}")
        row = reviews.get(alias, {})
        require(row.get("state") == "excluded" and row.get("reason") == "duplicate_source"
                and row.get("duplicate_of") == retained and row.get("supplementary_qualified") is False,
                f"Duplicate disposition mismatch {alias}")
        expected[alias] = retained
    require({i: r.get("duplicate_of") for i, r in reviews.items()
             if r.get("reason") == "duplicate_source" or "duplicate_of" in r} == expected,
            "Missing duplicate decision")


def private_ledger():
    # This local ledger includes private mappings. Public export must apply Q13.2.
    ledger = []
    reviews = {r["case_idx"]: r for r in map(json.loads,
               (p.read_bytes() for p in (WORK/"reviews").glob("*.json")))}
    evidence = WORK/"gates/g1_fast/duplicate_resolution.json"
    check_duplicate_links(reviews, json.loads(evidence.read_bytes())["decisions"] if evidence.exists() else [])
    admin = {r["case_idx"]: r for r in map(json.loads, (WORK/"scope_ledger.jsonl").read_bytes().splitlines())}
    for r in map(json.loads, (WORK/"intake/cases.jsonl").read_bytes().splitlines()):
        idx = r["case_idx"]
        if idx in reviews:
            review = reviews[idx]
            entry = dict(case_idx=idx, source_url=r["url"], state=review["state"],
                         reason=review.get("reason"), medically_reviewed=True)
            if review.get("reason") == "duplicate_source":
                entry.update(duplicate_of=review["duplicate_of"], supplementary_qualified=False)
        elif idx in admin:
            entry = admin[idx]
        else:
            require(r["state"] == "excluded", "Missing source disposition")
            entry = dict(case_idx=idx, source_url=r["url"], state="legacy_quality_limited_removed",
                         reason=r["reason"], medically_reviewed=False)
        ledger.append(entry)
    require(len(ledger) == len({r["case_idx"] for r in ledger}) == 2395, "Ledger does not close")
    return ledger


def freeze():
    candidates, paths, stats = checked_candidates()
    require(not (SNAPSHOT/"MANIFEST.json").exists(), "Snapshot already frozen, verify or reopen explicitly")
    ledger = private_ledger()
    SNAPSHOT.mkdir(parents=True, exist_ok=True)
    items, sources = [], []
    for r in candidates:
        item = dict(r["item"])
        item["images"] = [im["file"] for im in r["images"] if im["role"] in ("patient", "supplement")]
        item["source_url"] = r["source_url"]
        item["source_case_idx"] = r["case_idx"]
        items.append(item)
        sources.append({k: r[k] for k in ("case_idx", "source_url", "retrieved_url",
                                          "text_source", "html_sha256", "fetched_at")})
    for name, rows in [("items.jsonl", items), ("sources.jsonl", sources),
                       ("private_reviews.jsonl", candidates)]:
        (SNAPSHOT/name).write_bytes(rows_bytes(rows))
    (SNAPSHOT/"private_ledger.jsonl").write_bytes(rows_bytes(ledger))
    for relative, expected in paths.items():
        target = SNAPSHOT/relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(WORK/"candidate"/relative, target)
        require(sha(target) == expected, "Copy changed image")
    manifest = {p.relative_to(SNAPSHOT).as_posix(): sha(p)
                for p in SNAPSHOT.rglob("*") if p.is_file()}
    (SNAPSHOT/"MANIFEST.json").write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf8")
    report = dict(status="structure_passed", items=len(items), images=len(paths),
                  types=dict(Counter(r["item"]["type"] for r in candidates)),
                  answers=dict(Counter(len(r["item"]["correct_ids"]) for r in candidates)),
                  answer_positions=dict(Counter(k for r in candidates for k in r["item"]["correct_ids"])),
                  source_coverage=1.0, source_records=2395, stats=stats,
                  expert_adjudicated=False, model_evaluation_run=False)
    (WORK/"gates/g1_fast/structure.json").parent.mkdir(parents=True, exist_ok=True)
    (WORK/"gates/g1_fast/structure.json").write_text(json.dumps(report, ensure_ascii=False, indent=2),
                                                  encoding="utf8")
    return report


def verify():
    candidates, paths, stats = checked_candidates()
    manifest = json.loads((SNAPSHOT/"MANIFEST.json").read_bytes())
    require(set(manifest) == {p.relative_to(SNAPSHOT).as_posix()
                             for p in SNAPSHOT.rglob("*") if p.is_file() and p.name != "MANIFEST.json"},
            "Snapshot file set differs")
    for relative, expected in manifest.items():
        path = (SNAPSHOT/relative).resolve()
        require(path.is_relative_to(SNAPSHOT.resolve()) and sha(path) == expected,
                "Frozen snapshot changed")
    frozen = list(map(json.loads, (SNAPSHOT/"items.jsonl").read_bytes().splitlines()))
    require((SNAPSHOT/"private_ledger.jsonl").read_bytes() == rows_bytes(private_ledger()),
            "Frozen source dispositions differ from live reviews")
    require((SNAPSHOT/"private_reviews.jsonl").read_bytes() == rows_bytes(candidates),
            "Frozen reviews differ from live reviews")
    require(len(frozen) == len(candidates) == 256, "Snapshot item count")
    for item, review in zip(frozen, candidates, strict=True):
        expected = dict(review["item"], images=[im["file"] for im in review["images"]
                         if im["role"] in ("patient", "supplement")],
                        source_url=review["source_url"], source_case_idx=review["case_idx"])
        require(item == expected, "Live item differs from frozen snapshot")
    return dict(status="snapshot_verified", items=len(candidates), images=len(paths), stats=stats)


def close():
    """Close G1 under the owner's revised scope after existing-record issues are resolved."""
    from datetime import datetime, timezone
    from . import v6_autorun as runner
    result = verify()
    fast = WORK/"gates/g1_fast"
    audit = json.loads((fast/"record_audit.json").read_bytes())
    require(audit["blocking_issues"] == [] and len(audit["rows"]) == 256,
            "Unresolved record audit")
    for row in audit["rows"]:
        require(sha(ROOT/row["review"]) == row["review_sha256"] and
                row["latest_selection_matches_gold"] and row["final_stem_options_match_preserved_evidence"]
                and row["latest_blind_images_match_final"], "Review changed since record audit")
    validation = json.loads((fast/"validation.json").read_bytes())
    require(validation and all(v["exit_code"] == 0 for v in validation), "Validation did not pass")
    progress = WORK/"gates/g1_review_progress.json"
    if progress.exists() and not (fast/"prior_review_progress.json").exists():
        shutil.copyfile(progress, fast/"prior_review_progress.json")
        audit["progress_evidence"] = (fast/"prior_review_progress.json").relative_to(ROOT).as_posix()
        require(sha(fast/"prior_review_progress.json") == audit["progress_sha256"],
                "Historical progress changed")
        (fast/"record_audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2),
                                             encoding="utf8")
    selected = {row["case_idx"] for row in audit["rows"]}
    historical = json.loads((fast/"prior_review_progress.json").read_bytes())
    completed = selected.intersection(historical["completed_selected"])
    completion = dict(stage="g1_review", status="passed", actor="autonomous_agent",
                      completed_at=datetime.now(timezone.utc).isoformat(),
                      policy="Owner requested focused closeout on 2026-12-18",
                      candidate_records=256, full_repeated_review_completed=False,
                      preexisting_second_pass_completed=len(completed), known_revisions_synced=[1169,1179,1180],
                      unresolved=[], expert_adjudicated=False, next_stage="g2",
                      snapshot_manifest_sha256=sha(SNAPSHOT/"MANIFEST.json"))
    (fast/"completion.json").write_text(json.dumps(completion, ensure_ascii=False, indent=2), encoding="utf8")
    progress.write_text(json.dumps(completion, ensure_ascii=False, indent=2), encoding="utf8")
    relatives = [p for p in fast.iterdir() if p.is_file() and p.suffix == ".json"]
    relatives.extend(p for p in SNAPSHOT.rglob("*") if p.is_file())
    files = {p.relative_to(ROOT).as_posix(): sha(p) for p in relatives}
    rel = lambda p: p.relative_to(ROOT).as_posix()
    evidence = {
        "g1_review": {
            "item_review": [rel(fast/"record_audit.json")],
            "exclusions": [rel(SNAPSHOT/"private_ledger.jsonl")],
            "duplicates": [rel(fast/"structure.json")],
            "privacy": [rel(fast/"structure.json"), rel(fast/"record_audit.json")],
            "source": [rel(SNAPSHOT/"sources.jsonl")],
            "text_controls": [rel(SNAPSHOT/"items.jsonl"), rel(fast/"record_audit.json")]},
        "g1": {
            "first_set": [rel(SNAPSHOT/"items.jsonl")],
            "ledger": [rel(SNAPSHOT/"private_ledger.jsonl")],
            "manifest": [rel(SNAPSHOT/"MANIFEST.json")],
            "audit": [rel(fast/"completion.json"), rel(fast/"record_audit.json")],
            "structure": [rel(fast/"structure.json"), rel(fast/"validation.json")]}}
    if (fast/"duplicate_resolution.json").exists():
        resolution = rel(fast/"duplicate_resolution.json")
        evidence["g1_review"]["duplicates"].append(resolution)
        evidence["g1"]["audit"].append(resolution)
    for stage in ("g1_review", "g1"):
        receipt = dict(stage=stage, status="passed", actor="autonomous_agent",
                       unresolved=[], basis=runner.g1_basis(), files=files,
                       evidence=evidence[stage], validation=[["-m","src.crawl.v6_g1","--verify"]],
                       completed_at=completion["completed_at"])
        (WORK/"gates"/(stage+".json")).write_text(json.dumps(receipt, ensure_ascii=False, indent=2),
                                                 encoding="utf8")
        require(runner.receipt_valid(stage), "Gate receipt failed validation")
        batch.log("gate_passed", stage=stage, mode="focused_closeout")
    return dict(status="g1_passed", items=256, next_stage="g2", **{
        "manifest_sha256": completion["snapshot_manifest_sha256"]})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze", action="store_true")
    parser.add_argument("--verify", action="store_true")
    parser.add_argument("--close", action="store_true")
    args = parser.parse_args()
    result = close() if args.close else freeze() if args.freeze else verify() if args.verify else {
        "status": "candidate_structure_passed",
        "items": len(checked_candidates()[0])}
    print(json.dumps(result, ensure_ascii=False))
