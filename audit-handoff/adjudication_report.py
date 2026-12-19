"""Create post-seal reading reports; never make medical dispositions.

This command intentionally refuses to read original golds before every initial
blind review has been completed, validated and sealed.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".tmp/v6_reaudit"
SPEC = importlib.util.spec_from_file_location("review_workflow", ROOT / "audit-handoff/review_workflow.py")
workflow = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(workflow)


def create_report():
    seal_path = WORK / "initial_seal.json"
    if not seal_path.exists():
        raise ValueError("No gold comparison before the full initial review seal")
    seal = json.loads(seal_path.read_bytes())
    status = workflow.status()
    if (status["completed_records"] != 469 or status["invalid"] or status["partial"] or status["missing"] or
            status["complete"] != seal["batches"] or
            workflow.digest((WORK / "campaign.json").read_bytes()) != seal["campaign_sha256"]):
        raise ValueError("Incomplete or modified sealed initial review")
    campaign = json.loads((WORK / "campaign.json").read_bytes())
    original = workflow.readl(WORK / "baseline/benchmark/second_set/items.jsonl")
    pending = set(campaign["inputs"])
    reviews = {}
    for batch in campaign["batches"]:
        for row in workflow.readl(WORK / "outputs" / (batch["batch_id"] + ".jsonl")):
            reviews[row["claim_id"]] = row
    groups = defaultdict(list)
    confusion = Counter()
    for record in original:
        key = record["claim_id"]
        if key not in pending:
            continue
        review = reviews[key]
        reasons = []
        if review["label"] != record["label"]:
            reasons.append("label_disagreement")
        if review["quality"] != "clear":
            reasons.append("quality_" + review["quality"])
        if not review["image_necessary"]:
            reasons.append("image_necessity_flag")
        if review["ambiguity"].strip() not in {"无", "无明显歧义", "未见明显歧义", "none", "None"}:
            reasons.append("ambiguity_text_for_adjudicator")
        confusion[(record["label"], review["label"])] += 1
        unit = record["group_id"] if record.get("group_id") is not None else "singleton/" + key
        groups[unit].append({"original": record, "independent_review": review, "triage_reasons": reasons})
    # Exact duplicates are evidence for human/AI adjudication, never an
    # automatic medical exclusion or a performance-based filter.
    tasks = defaultdict(list)
    baseline_manifest = json.loads((WORK / "baseline/benchmark/MANIFEST.json").read_bytes())
    for record in original:
        task = (record["clinical_text"], record["claim"],
                tuple(baseline_manifest[name] for name in record["images"]))
        tasks[task].append(record["claim_id"])
    duplicates = [ids for ids in tasks.values() if len(ids) > 1]
    units = [{"unit": unit, "priority": any(r["triage_reasons"] for r in members), "records": members}
             for unit, members in groups.items()]
    units.sort(key=lambda row: (not row["priority"], row["unit"]))
    output = WORK / "adjudication_reports"
    output.mkdir(exist_ok=True)
    (output / "groups.jsonl").write_bytes(b"".join(workflow.encoded(row) for row in units))
    summary = {"records": 469, "units": len(units), "priority_units": sum(row["priority"] for row in units),
               "initial_label_comparison_counts": [{"original": a, "blind": b, "records": n}
                                                   for (a, b), n in sorted(confusion.items())],
               "exact_duplicate_task_candidates": duplicates,
               "formal_model_evaluation": False, "automatic_medical_dispositions": False,
               "initial_seal_sha256": workflow.digest(seal_path.read_bytes())}
    workflow.write(output / "summary.json", summary)
    return summary


if __name__ == "__main__":
    print(json.dumps(create_report(), ensure_ascii=False))
