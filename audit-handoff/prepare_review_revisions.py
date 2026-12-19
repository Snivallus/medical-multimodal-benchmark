"""Append explicit adjudicator proposals to a fresh, gold-free review campaign.

This tool does not select cases, choose labels, or resolve medical disputes.
Input JSONL has original_claim_id, candidate (the entire new version), trigger,
operator, and reason. Every proposal is archived before independent review.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".tmp/v6_reaudit"
spec = importlib.util.spec_from_file_location("review_workflow", Path(__file__).with_name("review_workflow.py"))
workflow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(workflow)


def prepare(proposals, size=12):
    if not 1 <= size <= 12:
        raise ValueError("Review batch size must be between 1 and 12")
    seal_path = WORK / "initial_seal.json"
    if not seal_path.exists():
        raise ValueError("Seal all initial reviews before preparing revisions")
    initial = json.loads((WORK / "campaign.json").read_bytes())
    seal = json.loads(seal_path.read_bytes())
    if seal["campaign_sha256"] != workflow.digest((WORK / "campaign.json").read_bytes()):
        raise ValueError("Initial campaign changed after sealing")
    incoming = workflow.readl(proposals)
    keys = [r["candidate"]["claim_id"] for r in incoming]
    if not incoming or len(keys) != len(set(keys)):
        raise ValueError("Empty proposals or duplicate revision identities")
    work = WORK / "revisions"
    path = work / "campaign.json"
    campaign = json.loads(path.read_bytes()) if path.exists() else {
        "schema": "independent-review-campaign-1", "created_at": workflow.now(),
        "baseline_commit": initial["baseline_commit"],
        "baseline_manifest_sha256": initial["baseline_manifest_sha256"],
        "maximum_concurrent_reviewers": 2, "batch_size_limit": size,
        "inputs": {}, "batches": [], "proposal_archives": [],
    }
    all_original = {r["claim_id"] for r in workflow.readl(WORK / "baseline/benchmark/second_set/items.jsonl")}
    for row in incoming:
        candidate = row["candidate"]
        if row["original_claim_id"] not in initial["inputs"] or not all(row.get(k) for k in ("trigger", "operator", "reason")):
            raise ValueError("Proposal lacks authorized origin or adjudication explanation")
        if candidate["claim_id"] in all_original or candidate["claim_id"] in campaign["inputs"]:
            raise ValueError("Revision identity already exists; never replace a reviewed version")
        for image in candidate["images"]:
            relative = Path(image)
            if relative.is_absolute() or relative.parts[0] != "images" or ".." in relative.parts:
                raise ValueError("Revision image escaped the baseline library")
            if not (WORK / "baseline/benchmark" / relative).is_file():
                raise ValueError("Revision image is not in the preserved source library")
    protocol = work / "blinded/reviewer_protocol.md"
    source_protocol = ROOT / "audit-handoff/reviewer_protocol.md"
    if protocol.exists() and protocol.read_bytes() != source_protocol.read_bytes():
        raise ValueError("Revision protocol changed; retain and explicitly version the protocol first")
    protocol.parent.mkdir(parents=True, exist_ok=True)
    if not protocol.exists():
        shutil.copy2(source_protocol, protocol)
    slots = []
    for row in incoming:
        candidate = row["candidate"]
        key = candidate["claim_id"]
        images = []
        for name in candidate["images"]:
            raw = (WORK / "baseline/benchmark" / name).read_bytes()
            sha = workflow.digest(raw)
            opaque = "images/" + sha[:24] + ".png"
            target = work / "blinded" / opaque
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists() and workflow.digest(target.read_bytes()) != sha:
                raise ValueError("Opaque revision image collision")
            if not target.exists():
                target.write_bytes(raw)
            # Existing previews are technical, gold-independent exact crops.
            preview = WORK / "blinded/previews" / sha
            destination = work / "blinded/previews" / sha
            if preview.exists() and not destination.exists():
                shutil.copytree(preview, destination)
            images.append({"file": opaque, "sha256": sha})
        request = {"schema": "independent-claim-input-1", "instructions": workflow.RULES,
                   "claim_id": key, "clinical_text": candidate["clinical_text"],
                   "claim": candidate["claim"], "images": images}
        target = work / "blinded/inputs" / (key + ".json")
        workflow.write(target, request)
        item = {"input_file": target.relative_to(work / "blinded").as_posix(),
                "input_sha256": workflow.digest(target.read_bytes()),
                "image_sha256": [i["sha256"] for i in images]}
        campaign["inputs"][key] = item
        text = (candidate["clinical_text"], candidate["claim"])
        image_keys = set(item["image_sha256"])
        slot = next((b for b in slots if len(b["ids"]) < size and text not in b["texts"] and
                     not image_keys & b["images"]), None)
        if slot is None:
            slot = {"ids": [], "texts": set(), "images": set()}
            slots.append(slot)
        slot["ids"].append(key)
        slot["texts"].add(text)
        slot["images"].update(image_keys)
    added = []
    for slot in slots:
        batch_id = f"r{len(campaign['batches']) + 1:03d}"
        description = {"batch_id": batch_id,
                       "entries": [{"claim_id": key, **campaign["inputs"][key]} for key in slot["ids"]]}
        workflow.write(work / "blinded/batches" / (batch_id + ".json"), description)
        entry = {"batch_id": batch_id, "claim_ids": slot["ids"]}
        campaign["batches"].append(entry)
        added.append(entry)
    archive = work / "proposals" / f"wave-{len(campaign['proposal_archives']) + 1:03d}.jsonl"
    archive.parent.mkdir(parents=True, exist_ok=True)
    if archive.exists():
        raise ValueError("Proposal archive already exists")
    archive.write_bytes(proposals.read_bytes())
    campaign["proposal_archives"].append({"file": archive.relative_to(work).as_posix(),
                                          "sha256": workflow.digest(archive.read_bytes())})
    workflow.write(path, campaign)
    return {"records_added": len(incoming), "batches_added": added,
            "campaign_records": len(campaign["inputs"])}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--proposals", type=Path, required=True)
    parser.add_argument("--size", type=int, default=12)
    args = parser.parse_args()
    print(json.dumps(prepare(args.proposals, args.size), ensure_ascii=False))
