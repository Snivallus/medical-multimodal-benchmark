"""Stage an adjudicated successor without changing the baseline evidence.

Medical dispositions and group decisions must already have been written by the
adjudicator. This script never decides whether a clinical claim is correct.
"""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path
import shutil
import sys


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".tmp/v6_reaudit"
sys.path.insert(0, str(ROOT / "src"))
from benchmark._core import canonical, require, sha256, utc_now
from benchmark.data.review import field_changes, release_counts

spec = importlib.util.spec_from_file_location("review_workflow", ROOT / "audit-handoff/review_workflow.py")
workflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workflow)


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]


def write_rows(path, values):
    path.write_text("".join(canonical(value) + "\n" for value in values), encoding="utf-8", newline="\n")


def stage(output):
    require(output.resolve().is_relative_to(WORK.resolve()), "Stage must be inside the campaign workspace")
    require(not output.exists(), "Stage already exists; preserve it and choose a new stage path")
    seal_path = WORK / "initial_seal.json"
    require(seal_path.exists(), "Complete and seal all initial reviews before adjudication")
    seal = json.loads(seal_path.read_bytes())
    campaign = json.loads((WORK / "campaign.json").read_bytes())
    require(seal["campaign_sha256"] == sha256((WORK / "campaign.json").read_bytes()),
            "Campaign changed after sealing")
    status = workflow.status()
    require(status["completed_records"] == 469 and not status["invalid"] and not status["partial"] and
            not status["missing"] and seal["batches"] == status["complete"], "Sealed review outputs changed")
    baseline = WORK / "baseline/benchmark"
    from benchmark.data import verify_manifest

    require(verify_manifest(baseline)["sha256"] == campaign["baseline_manifest_sha256"],
            "Baseline bytes changed")
    require(sha256((baseline / "MANIFEST.json").read_bytes()) == campaign["baseline_manifest_sha256"],
            "Baseline manifest changed")
    original = rows(baseline / "second_set/items.jsonl")
    before = {row["claim_id"]: row for row in original}
    pending = set(campaign["inputs"])
    decisions = rows(WORK / "adjudication.jsonl")
    require(len(decisions) == 469 and {d["original_claim_id"] for d in decisions} == pending,
            "Adjudication needs every initial claim exactly once")
    by_id = {d["original_claim_id"]: d for d in decisions}
    final = []
    for row in original:
        decision = by_id.get(row["claim_id"])
        if decision is None:
            final.append(row)
            continue
        require(decision["before"] == row and decision["field_changes"] == field_changes(row, decision["after"]),
                "Adjudication lost baseline or field differences")
        if decision["status"] != "deleted":
            require(decision["after"] is not None, "Missing final adjudicated version")
            final.append(decision["after"])
    require(len({r["claim_id"] for r in final}) == len(final), "Duplicate final claim identity")
    group_decisions = rows(WORK / "group_decisions.jsonl")
    shutil.copytree(baseline, output)
    audits = output / "audits"
    shutil.copy2(baseline / "second_set/items.jsonl", audits / "second_set_pre_review_items.jsonl")
    # Preserve the original bytes of every unchanged claim, including the 74
    # previously accepted rows. Revised records have fresh version identities.
    original_lines = {json.loads(line)["claim_id"]: line for line in
                      (baseline / "second_set/items.jsonl").read_bytes().splitlines(keepends=True)}
    payload = b"".join(original_lines[r["claim_id"]] if before.get(r["claim_id"]) == r else
                       (canonical(r) + "\n").encode("utf-8") for r in final)
    (output / "second_set/items.jsonl").write_bytes(payload)
    write_rows(audits / "second_set_review_dispositions.jsonl", decisions)
    write_rows(audits / "second_set_review_groups.jsonl", group_decisions)
    shutil.copy2(seal_path, audits / "second_set_review_seal.json")
    requests, review_bytes, access = {}, [], []

    def gather(workspace, manifest, descriptions):
        for input_key, item in manifest["inputs"].items():
            path = workspace / "blinded" / item["input_file"]
            require(sha256(path.read_bytes()) == item["input_sha256"], "Review input changed")
            requests[item["input_sha256"]] = {"input_sha256": item["input_sha256"],
                                              "input": json.loads(path.read_bytes())}
        previous_work = workflow.WORK
        try:
            workflow.WORK = workspace
            for batch in descriptions:
                workflow.validate_batch(batch["batch_id"])
                raw = (workspace / "outputs" / (batch["batch_id"] + ".jsonl")).read_bytes()
                require(raw.endswith(b"\n") and all(line.strip() for line in raw.splitlines()),
                        "Review JSONL must contain one nonempty row per line and end with LF")
                review_bytes.append(raw)
                access.append(workflow.access_declaration(batch["batch_id"], manifest))
        finally:
            workflow.WORK = previous_work

    gather(WORK, campaign, campaign["batches"])
    revision_path = WORK / "revisions/campaign.json"
    if revision_path.exists():
        revision_campaign = json.loads(revision_path.read_bytes())
        gather(WORK / "revisions", revision_campaign, revision_campaign["batches"])
    write_rows(audits / "second_set_review_inputs.jsonl", list(requests.values()))
    (audits / "second_set_independent_reviews.jsonl").write_bytes(b"".join(review_bytes))
    write_rows(audits / "second_set_review_access.jsonl", access)
    calls = sum(len(raw.splitlines()) for raw in review_bytes)
    summary = {"schema": "second-set-independent-review-1", "created_at": utc_now(),
               "baseline_commit": campaign["baseline_commit"],
               "baseline_manifest_sha256": campaign["baseline_manifest_sha256"],
               "initial_review_seal_sha256": sha256(seal_path.read_bytes()),
               "initial_review_records": 469, "legacy_unchanged_records": 74,
               "all_final_have_independent_review": True, "human_expert": False,
               "expert_adjudicated": False, "review_calls": calls,
               "review_call_unit": "one claim-level output; not a count of unique people or independent replicates",
               "initial_review_contexts": len(campaign["batches"]),
               "all_review_contexts": len(access),
               "dispositions": dict(Counter(d["status"] for d in decisions)), "counts": release_counts(final),
               "isolation": "fresh contexts, blinded inputs, opaque image names and reading allowlists; shared filesystem",
               "access_evidence": "reviewer declarations and recorded delegations, not OS-enforced access-control logs",
               "formal_model_evaluation": False}
    # Delegation and technical recovery evidence complements, and does not
    # replace, each reviewer's declared actual reads/displays. Never export a
    # raw conversation, environment file or authentication material.
    evidence_path = WORK / "public_execution_evidence.json"
    require(evidence_path.exists(), "Prepare and inspect public execution provenance before staging")
    summary["execution_evidence"] = json.loads(evidence_path.read_bytes())
    (audits / "second_set_review_summary.json").write_text(canonical(summary) + "\n", encoding="utf-8", newline="\n")
    return {"stage": output.relative_to(ROOT).as_posix(), **summary}


def publish(output):
    from benchmark.data import validate_dataset, verify_manifest

    require(output.resolve().is_relative_to(WORK.resolve()), "Stage escaped campaign workspace")
    digest = verify_manifest(output)["sha256"]
    checked = validate_dataset(output, digest)
    original_manifest = json.loads((WORK / "baseline/benchmark/MANIFEST.json").read_bytes())
    staged_manifest = json.loads((output / "MANIFEST.json").read_bytes())
    fixed = {"first_set/items.jsonl", "sources/index.jsonl", "sources/reviewed_excerpts.jsonl"} | {
        name for name in original_manifest if name.startswith("images/")}
    require(all(staged_manifest[name] == original_manifest[name] for name in fixed),
            "First-set, source or image bytes changed")
    target = ROOT / "benchmark"
    require(target.resolve().is_relative_to(ROOT.resolve()), "Publish target escaped workspace")
    campaign = json.loads((WORK / "campaign.json").read_bytes())
    require(verify_manifest(target)["sha256"] == campaign["baseline_manifest_sha256"],
            "Working benchmark changed since baseline; preserve the unexpected edits")
    # The successor adds audit files and preserves the existing library. No
    # recursive removal or movement of directories is necessary.
    for path in sorted(output.rglob("*"), key=lambda p: (p.name == "MANIFEST.json", p.as_posix())):
        if path.is_file():
            relative = path.relative_to(output)
            destination = target / relative
            if destination.exists() and sha256(destination.read_bytes()) == sha256(path.read_bytes()):
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
    require(verify_manifest(target)["sha256"] == digest, "Published bytes differ from accepted stage")
    return checked


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("stage", "publish"))
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(stage(args.output) if args.command == "stage" else publish(args.output), ensure_ascii=False))
