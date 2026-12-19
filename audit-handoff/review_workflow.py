"""Prepare and seal a reproducible, label-free independent review campaign.

This module never loads second_set/items.jsonl or the existing review ledger.
It does not call a model or change the frozen benchmark.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import random
import shutil

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / ".tmp/v6_reaudit"
BASELINE_COMMIT = "a90d3fa2b0042b0e4f0f49b052fa0dfd1eb19b17"
BASELINE_MANIFEST_SHA256 = "d59fd6302c5efed76a3a87016c5f0ccf75f847d247388209aa4cbe1d733e8dd6"
LABELS = {"支持", "反驳", "信息不足"}
RULES = """独立医学图像主张审阅。只依当前病例文本、主张和实际查看的图像像素判断。
支持：正面可见证据支持主张。反驳：可见证据与主张直接矛盾。
信息不足：证据不足且没有直接矛盾；没看见不等于反驳。
检查视野、部位、侧别、主张是否过度推断、图像必要性、歧义、隐私与答案泄漏。
图片和 claim_id 是不透明定位符，禁止回查题库、来源、金标、分组、自审或其他审阅结果。
只可读本批输入和所引用图片；可用标准库计算哈希，不可访问其他项目内容。
对每条保留 label、visible_evidence（简明可见证据列表）、rationale、ambiguity（无则写无）、
image_necessary（布尔）、leakage（检查结果）、quality（clear/ambiguous/unreadable）。
不要因不确定而猜测；不能阅图则明确报告。审阅是 AI 审阅，不是临床专家认证。
"""


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encoded(value))


def readl(path):
    def pairs(items):
        value = {}
        for key, item in items:
            if key in value:
                raise ValueError("Duplicate review JSON field")
            value[key] = item
        return value

    def constant(_):
        raise ValueError("Non-finite review JSON value")

    return [json.loads(x, object_pairs_hook=pairs, parse_constant=constant)
            for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def prepare(size=12):
    campaign = WORK / "campaign.json"
    if campaign.exists():
        raise ValueError("Campaign already exists; never silently replace review inputs")
    if digest((ROOT / "benchmark/MANIFEST.json").read_bytes()) != BASELINE_MANIFEST_SHA256:
        raise ValueError("Restore the accepted pre-review baseline before preparing this campaign")
    WORK.mkdir(parents=True, exist_ok=True)
    baseline = WORK / "baseline"
    if baseline.exists():
        raise ValueError("Baseline exists without campaign; inspect it before continuing")
    shutil.copytree(ROOT / "benchmark", baseline / "benchmark")
    shutil.copytree(ROOT / "audit-handoff", baseline / "audit-handoff")
    packet = ROOT / "audit-handoff/second_set_blind_review_packet.jsonl"
    rows = readl(packet)
    if len(rows) != 469 or len({x["claim_id"] for x in rows}) != 469:
        raise ValueError("Unexpected handoff population")
    random.Random(20261219).shuffle(rows)
    batches = []
    registry = {}
    for row in rows:
        if set(row) != {"claim_id", "clinical_text", "claim", "images"}:
            raise ValueError("Unexpected field in blind handoff packet")
        images = []
        for source in row["images"]:
            path = Path(source)
            if path.is_absolute() or path.parts[0] != "images" or ".." in path.parts:
                raise ValueError("Nonportable image path")
            raw = (ROOT / "benchmark" / path).read_bytes()
            sha = digest(raw)
            opaque = "images/" + sha[:24] + ".png"
            target = WORK / "blinded" / opaque
            if target.exists() and digest(target.read_bytes()) != sha:
                raise ValueError("Opaque image collision")
            target.parent.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                target.write_bytes(raw)
            images.append({"file": opaque, "sha256": sha})
        text_key = (row["clinical_text"], row["claim"])
        image_keys = {x["sha256"] for x in images}
        slot = next((b for b in batches if len(b["ids"]) < size and
                     text_key not in b["texts"] and not image_keys & b["images"]), None)
        if slot is None:
            slot = {"ids": [], "texts": set(), "images": set()}
            batches.append(slot)
        slot["ids"].append(row["claim_id"])
        slot["texts"].add(text_key)
        slot["images"].update(image_keys)
        request = {"schema": "independent-claim-input-1", "instructions": RULES,
                   "claim_id": row["claim_id"], "clinical_text": row["clinical_text"],
                   "claim": row["claim"], "images": images}
        input_path = WORK / "blinded/inputs" / (row["claim_id"] + ".json")
        write(input_path, request)
        registry[row["claim_id"]] = {"input_file": input_path.relative_to(WORK / "blinded").as_posix(),
                                     "input_sha256": digest(input_path.read_bytes()),
                                     "image_sha256": [x["sha256"] for x in images]}
    descriptions = []
    for n, batch in enumerate(batches, 1):
        batch_id = f"b{n:03d}"
        description = {"batch_id": batch_id,
                       "entries": [{"claim_id": k, **registry[k]} for k in batch["ids"]]}
        write(WORK / "blinded/batches" / (batch_id + ".json"), description)
        descriptions.append({"batch_id": batch_id, "claim_ids": batch["ids"]})
    shutil.copy2(ROOT / "audit-handoff/reviewer_protocol.md", WORK / "blinded/reviewer_protocol.md")
    write(campaign, {"schema": "independent-review-campaign-1", "created_at": now(),
                     "baseline_commit": BASELINE_COMMIT,
                     "baseline_manifest_sha256": digest((baseline / "benchmark/MANIFEST.json").read_bytes()),
                     "handoff_packet_sha256": digest(packet.read_bytes()),
                     "maximum_concurrent_reviewers": 2, "initial_reviews_per_claim": 1,
                     "batch_size_limit": size, "batches": descriptions, "inputs": registry})
    return {"status": "prepared", "records": len(rows), "batches": len(batches),
            "batch_sizes": dict(Counter(len(b["ids"]) for b in batches)),
            "manifest_sha256": json.loads(campaign.read_bytes())["baseline_manifest_sha256"]}


def now():
    return datetime.now(timezone.utc).isoformat()


def access_declaration(batch_id, campaign):
    """Check a reviewer's declaration; this is not an OS access-control log."""
    path = WORK / "outputs" / (batch_id + ".access.json")
    if not path.exists():
        raise ValueError("Reviewer access declaration not yet saved")
    raw = path.read_bytes()
    declaration = json.loads(raw)
    if declaration.get("access_whitelist_followed") is not True:
        raise ValueError("Reviewer did not attest the reading allowlist")
    flags = ("access_outside_whitelist", "out_of_bounds", "outside_whitelist_access", "out_of_whitelist_access",
             "prior_case_context_inherited", "other_project_files_read", "project_scripts_run",
             "prior_case_or_audit_context_received", "directory_listing_performed",
             "external_sources_accessed", "previous_reviews_read")
    if any(declaration.get(flag) for flag in flags) or declaration.get("violations"):
        raise ValueError("Reviewer reported an isolation violation")
    batch = next(b for b in campaign["batches"] if b["batch_id"] == batch_id)
    blinded = WORK / "blinded"
    expected_inputs, expected_images = set(), set()
    for key in batch["claim_ids"]:
        item = campaign["inputs"][key]
        inp = (blinded / item["input_file"]).resolve()
        expected_inputs.add(inp)
        request = json.loads(inp.read_bytes())
        expected_images.update((blinded / img["file"]).resolve() for img in request["images"])
    allowed = expected_inputs | expected_images | {
        (blinded / "reviewer_protocol.md").resolve(),
        (blinded / "batches" / (batch_id + ".json")).resolve(),
        path.resolve(), (WORK / "outputs" / (batch_id + ".jsonl")).resolve(),
    }
    preview_candidates = []
    for source in expected_images:
        source_sha = digest(source.read_bytes())
        preview_manifest = blinded / "previews" / source_sha / "preview_manifest.json"
        if preview_manifest.exists():
            import importlib.util

            spec = importlib.util.spec_from_file_location("display_previews", Path(__file__).with_name("display_previews.py"))
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            proof = module.verify_preview(blinded, source, preview_manifest)
            preview_candidates.append((source, proof))
            allowed.add(preview_manifest.resolve())
            allowed.update((blinded / name).resolve() for name in proof["tile_files"])

    def paths(value):
        if isinstance(value, str):
            candidate = Path(value)
            if candidate.suffix.lower() not in {".json", ".jsonl", ".png", ".md"}:
                return set()
            if not candidate.is_absolute():
                candidate = ROOT / candidate if value.replace("\\", "/").startswith(".tmp/") else blinded / candidate
            return {candidate.resolve()}
        if isinstance(value, list):
            return set().union(*(paths(v) for v in value)) if value else set()
        if isinstance(value, dict):
            return paths(value.get("path", value.get("file", "")))
        return set()

    read_names = ("read_paths", "actual_reads", "files_read", "actual_read_paths")
    display_names = ("displayed_paths", "displayed_image_paths", "display_operations", "actual_image_displays",
                     "images_viewed", "viewed_images")

    def successful_displays(value):
        if isinstance(value, list):
            return set().union(*(successful_displays(v) for v in value)) if value else set()
        if isinstance(value, dict) and (value.get("success") is False or value.get("displayed") is False or
                                        value.get("failure")):
            return set()
        return paths(value)

    reads = set().union(*(paths(declaration.get(name)) for name in read_names))
    displays = set().union(*(successful_displays(declaration.get(name)) for name in display_names))
    represented = displays & expected_images
    used_previews = []
    for source, proof in preview_candidates:
        if {(blinded / name).resolve() for name in proof["tile_files"]} <= displays:
            represented.add(source)
            proof["manifest_content_sha256"] = digest(encoded(proof["manifest"]))
            used_previews.append(proof)
    if not expected_inputs <= reads or not expected_images <= represented or not (reads | displays) <= allowed:
        raise ValueError("Access declaration missing actual input/image paths or includes an outside path")
    return {"batch_id": batch_id, "claim_ids": batch["claim_ids"], "fork_turns": "none",
            "review_run_id": declaration.get("review_run_id", "v6r-20261219-" + batch_id),
            "reviewer_id": declaration.get("reviewer_id"),
            "access_whitelist_followed": True, "declared_outside_access": False,
            "declaration_kind": "reviewer_attestation_not_os_access_log",
            "shared_filesystem": True, "access_report_sha256": digest(raw),
            "read_files": sorted(p.relative_to(ROOT).as_posix() for p in reads),
            "displayed_images": sorted(p.relative_to(blinded).as_posix() for p in represented),
            "actual_displayed_files": sorted(p.relative_to(blinded).as_posix() for p in displays),
            "lossless_preview_proofs": used_previews}


def validate_batch(batch_id):
    campaign = json.loads((WORK / "campaign.json").read_bytes())
    description = next(b for b in campaign["batches"] if b["batch_id"] == batch_id)
    output = WORK / "outputs" / (batch_id + ".jsonl")
    rows = readl(output)
    raw_output = output.read_bytes()
    if not raw_output.endswith(b"\n") or any(not line.strip() for line in raw_output.splitlines()):
        raise ValueError("Review JSONL needs one nonempty row per line and a final LF")
    expected = set(description["claim_ids"])
    if len(rows) != len(expected) or {r["claim_id"] for r in rows} != expected:
        raise ValueError(f"Missing/duplicate/extra results in {batch_id}")
    for row in rows:
        k = row["claim_id"]
        item = campaign["inputs"][k]
        inp = WORK / "blinded" / item["input_file"]
        if digest(inp.read_bytes()) != item["input_sha256"]:
            raise ValueError("Input changed after campaign preparation")
        request = json.loads(inp.read_bytes())
        if any(digest((WORK / "blinded" / img["file"]).read_bytes()) != img["sha256"]
               for img in request["images"]):
            raise ValueError("Review image changed")
        if (row.get("input_sha256") != item["input_sha256"] or
                row.get("image_sha256") != item["image_sha256"]):
            raise ValueError(f"Review input hash mismatch: {k}")
        if row.get("label") not in LABELS or row.get("quality") not in {"clear", "ambiguous", "unreadable"}:
            raise ValueError(f"Unrecognized result: {k}")
        for name in ("rationale", "ambiguity", "leakage", "review_run_id", "reviewer_id"):
            if not isinstance(row.get(name), str) or not row[name].strip():
                raise ValueError(f"Missing {name}: {k}")
        if not isinstance(row.get("visible_evidence"), list) or not row["visible_evidence"]:
            raise ValueError(f"Missing visible evidence: {k}")
        if not isinstance(row.get("image_necessary"), bool):
            raise ValueError(f"Missing image necessity: {k}")
        for name, value in (("blind", True), ("independent", True), ("human_expert", False),
                            ("expert_adjudicated", False), ("access_whitelist_followed", True)):
            if row.get(name) is not value:
                raise ValueError(f"Review not eligible as independent blind: {k}, {name}")
        if row.get("reviewer_kind") != "ai_agent":
            raise ValueError("Unexpected reviewer kind")
    access = access_declaration(batch_id, campaign)
    if any(row["review_run_id"] != access["review_run_id"] or row["reviewer_id"] != access["reviewer_id"]
           for row in rows):
        raise ValueError("Reviewer/context identity differs from access declaration")
    for row in rows:
        relevant = [p for p in access["lossless_preview_proofs"]
                    if p["manifest"]["source_sha256"] in row["image_sha256"]]
        reported = {p["source_sha256"]: p for p in row.get("viewing_previews", [])}
        if set(reported) != {p["manifest"]["source_sha256"] for p in relevant}:
            raise ValueError("Per-record preview declaration differs from actually displayed sources")
        for proof in relevant:
            source_sha = proof["manifest"]["source_sha256"]
            declaration = reported.get(source_sha, {})
            if (declaration.get("all_tiles_viewed") is not True or
                    declaration.get("method") != "lossless_full_coverage_crop_tiles_no_resizing" or
                    declaration.get("manifest_sha256") != proof["manifest_sha256"] or
                    declaration.get("displayed_tile_sha256") != [t["sha256"] for t in proof["manifest"]["tiles"]]):
                raise ValueError("Review lacks explicit verified full-coverage tile display binding")
    return {"batch_id": batch_id, "records": len(rows), "output_sha256": digest(output.read_bytes()),
            "access_report_sha256": access["access_report_sha256"]}


def status():
    campaign = json.loads((WORK / "campaign.json").read_bytes())
    complete, partial, invalid, missing = [], [], [], []
    for batch in campaign["batches"]:
        batch_id = batch["batch_id"]
        path = WORK / "outputs" / (batch_id + ".jsonl")
        if not path.exists():
            missing.append(batch_id)
            continue
        try:
            rows = readl(path)
            if len(rows) < len(batch["claim_ids"]):
                partial.append({"batch_id": batch_id, "records": len(rows)})
            else:
                complete.append(validate_batch(batch_id))
        except (ValueError, KeyError, TypeError) as exc:
            invalid.append({"batch_id": batch_id, "error": str(exc)})
    return {"completed_records": sum(b["records"] for b in complete), "complete": complete,
            "partial": partial, "invalid": invalid, "missing": missing,
            "sealed": (WORK / "initial_seal.json").exists()}


def seal():
    path = WORK / "initial_seal.json"
    if path.exists():
        raise ValueError("Initial reviews already sealed")
    result = status()
    if result["partial"] or result["invalid"] or result["missing"] or result["completed_records"] != 469:
        raise ValueError("Cannot seal incomplete/invalid reviews")
    write(path, {"schema": "initial-independent-review-seal-1", "sealed_at": now(),
                 "campaign_sha256": digest((WORK / "campaign.json").read_bytes()),
                 "records": 469, "batches": result["complete"],
                 "gold_comparison_permitted_after_this_seal": True})
    return {"status": "sealed", "records": 469, "seal_sha256": digest(path.read_bytes())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "status", "seal", "validate-batch"))
    parser.add_argument("--batch")
    args = parser.parse_args()
    if args.command == "prepare":
        result = prepare()
    elif args.command == "status":
        result = status()
    elif args.command == "seal":
        result = seal()
    else:
        result = validate_batch(args.batch)
    print(json.dumps(result, ensure_ascii=False))
