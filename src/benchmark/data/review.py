"""Bind a successor release to sealed independent reviews and dispositions.

Historical construction audits remain immutable evidence about the baseline.
They must not be mistaken for review coverage of a changed claim.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import io
from pathlib import Path

from benchmark._core import canonical, require, sha256, strict_json, text_field
from benchmark.data.artifacts import records


REVIEW_FILES = (
    "second_set_pre_review_items.jsonl",
    "second_set_review_inputs.jsonl",
    "second_set_independent_reviews.jsonl",
    "second_set_review_dispositions.jsonl",
    "second_set_review_groups.jsonl",
    "second_set_review_summary.json",
    "second_set_review_seal.json",
    "second_set_review_access.jsonl",
)

RETAINED_AUDIT_FILES = (
    "first_set_reviews.jsonl",
    "first_set_carryover.json",
    "second_set_initial_blind_reviews.jsonl",
)


def _load(root, manifest, name):
    path = "audits/" + name
    raw = (Path(root) / path).read_bytes()
    require(manifest.get(path) == sha256(raw), "Successor review evidence differs from manifest")
    return records(raw) if name.endswith(".jsonl") else strict_json(raw)


def release_counts(rows):
    groups = defaultdict(list)
    for row in rows:
        if row.get("group_id") is not None:
            groups[row["group_id"]].append(row)
    text_uses = Counter(row["text_source_case_idx"] for row in rows)
    image_uses = Counter(row["image_source_case_idx"] for row in rows)
    return {
        "records": len(rows), "labels": dict(Counter(row["label"] for row in rows)),
        "groups": len(groups), "standalone_records": sum(row.get("group_id") is None for row in rows),
        "group_sizes": {str(size): count for size, count in Counter(map(len, groups.values())).items()},
        "group_label_strata": {str(size): count for size, count in
                               Counter(len({r["label"] for r in rs}) for rs in groups.values()).items()},
        "reuse": {"text_sources": len(text_uses), "image_sources": len(image_uses),
                  "union_sources": len(set(text_uses) | set(image_uses)),
                  "maximum_text_uses": max(text_uses.values(), default=0),
                  "maximum_image_uses": max(image_uses.values(), default=0)},
    }


def field_changes(before, after):
    if after is None:
        return {}
    return {key: {"before": before.get(key), "after": after.get(key)}
            for key in sorted(set(before) | set(after)) if before.get(key) != after.get(key)}


def validate_viewing_preview(root, manifest, proof):
    """Verify every crop's pixels independently of platform PNG encoders.

Encoded-file hashes remain bound to the sealed review and access declaration.
Decoded RGB hashes permit byte-different lossless encoders on other systems.
"""
    from PIL import Image

    value = proof["manifest"]
    require(proof["manifest_content_sha256"] == sha256((canonical(value) + "\n").encode()),
            "Viewing manifest content changed")
    source_sha = value["source_sha256"]
    names = [name for name in manifest if name.startswith("images/") and manifest[name] == source_sha]
    require(names and value["method"] == "lossless_full_coverage_crop_tiles_no_resizing" and
            value["source_file"] == "images/" + source_sha[:24] + ".png", "Invalid viewing source")
    raw = (Path(root) / names[0]).read_bytes()
    require(sha256(raw) == source_sha, "Viewing source bytes changed")
    with Image.open(io.BytesIO(raw)) as opened:
        image = opened.convert("RGB")
    width, height = image.size
    require(value["source_size"] == [width, height] and sha256(image.tobytes()) == value["source_rgb_sha256"],
            "Viewing source pixel binding changed")
    area, boxes, paths = 0, [], []
    require(len(proof["tile_rgb_sha256"]) == len(value["tiles"]), "Missing viewing pixel identities")
    for index, tile in enumerate(value["tiles"]):
        box = tile["box"]
        require(len(box) == 4 and all(type(x) is int for x in box) and
                0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height,
                "Invalid viewing crop coordinates")
        require(not any(max(box[0], b[0]) < min(box[2], b[2]) and
                        max(box[1], b[1]) < min(box[3], b[3]) for b in boxes), "Viewing crops overlap")
        boxes.append(box)
        area += (box[2] - box[0]) * (box[3] - box[1])
        require(tile["file"].startswith("previews/" + source_sha + "/") and
                ".." not in tile["file"].split("/") and tile["file"].endswith(".png"), "Invalid viewing crop path")
        require(sha256(image.crop(box).tobytes()) == proof["tile_rgb_sha256"][index],
                "Displayed crop does not match original pixels")
        paths.append(tile["file"])
    require(boxes and area == width * height and len(set(paths)) == len(paths) and proof["tile_files"] == paths,
            "Viewing crops do not cover all original pixels")
    return source_sha


def validate_retained_audits(root, manifest, first_set, legacy):
    """Check the small set of baseline evidence still shipped for first set and legacy rows."""
    require({"audits/" + name for name in RETAINED_AUDIT_FILES} <= set(manifest),
            "Missing retained baseline audit evidence")
    first_reviews = _load(root, manifest, "first_set_reviews.jsonl")
    require(len(first_reviews) == len(first_set) and
            {row["item_id"] for row in first_reviews} == {row["item_id"] for row in first_set},
            "First-set audit coverage")
    first_by_id = {row["item_id"]: row for row in first_reviews}
    for record in first_set:
        review = first_by_id[record["item_id"]]
        require(review["source_url"] == record["source_url"] and
                review["case_idx"] == record["source_case_idx"] and
                review["expert_adjudicated"] is False and review["blind_reviews"] and
                set(review["blind_reviews"][-1]["selected"]) == set(record["correct_ids"]),
                "First-set review/gold mismatch")
        require({image["file"] for image in review["images"]} == set(record["images"]) and
                all(manifest[image["file"]] == image["output_sha256"] for image in review["images"]),
                "First-set image audit mismatch")
    proof = _load(root, manifest, "first_set_carryover.json")
    require(proof["first_set_changed"] is False and proof["first_set_changed_in_substance"] is False and
            proof["image_bytes_identical"] is True and proof["expert_adjudicated"] is False,
            "First-set carry-over proof failed")
    expected_proof = {"first_set/items.jsonl", "sources/index.jsonl"} | {
        image for record in first_set for image in record["images"]}
    require(set(proof["files"]) == expected_proof and
            all(manifest.get(name) == digest for name, digest in proof["files"].items()),
            "First-set carry-over proof differs from frozen artifacts")
    blind = _load(root, manifest, "second_set_initial_blind_reviews.jsonl")
    require(len(blind) == 80 and all(row["claim_ids"] for row in blind),
            "Legacy second-set blind-review coverage")
    for record in legacy:
        matches = [row for row in blind if record["claim_id"] in row["claim_ids"] and
                   row["version"] != "initial_superseded"]
        require(matches, "Legacy second-set record lacks independent evidence")
        latest = matches[-1]["audit"]
        result = latest.get("result", latest)
        require(latest.get("fork_turns") == "none" and result.get("label") == record["label"],
                "Legacy second-set blind-review mismatch")


def validate_successor_audits(root, manifest, first_set, second_set, sources):
    """Validate final versions, dispositions and complete group closure."""
    require({"audits/" + name for name in REVIEW_FILES} <= set(manifest),
            "Missing successor review evidence")
    docs = {name: _load(root, manifest, name) for name in REVIEW_FILES}
    baseline = docs["second_set_pre_review_items.jsonl"]
    original = {row["claim_id"]: row for row in baseline}
    current = {row["claim_id"]: row for row in second_set}
    require(len(original) == len(baseline) and len(current) == len(second_set), "Duplicate claim versions")
    inputs = docs["second_set_review_inputs.jsonl"]
    require(len(inputs) >= 469, "Missing initial review inputs")
    pending = {wrapper["input"]["claim_id"] for wrapper in inputs[:469]}
    legacy = set(original) - pending
    require(len(pending) == 469 and len(legacy) == 74 and pending <= set(original),
            "Unexpected baseline review population")
    require(all(current.get(key) == original[key] for key in legacy),
            "Previously accepted legacy claims changed without new review lineage")
    if first_set:
        validate_retained_audits(root, manifest, first_set, [original[key] for key in legacy])

    by_input = {}
    images = {manifest[name] for name in manifest if name.startswith("images/")}
    for wrapper in inputs:
        request = wrapper["input"]
        key = wrapper["input_sha256"]
        require(key == sha256((canonical(request) + "\n").encode("utf-8")) and key not in by_input,
                "Duplicate or altered blind-review input")
        require(set(request) == {"schema", "instructions", "claim_id", "clinical_text", "claim", "images"},
                "Unexpected blind-review input fields")
        require(request["schema"] == "independent-claim-input-1" and request["images"],
                "Invalid blind-review input schema")
        for image in request["images"]:
            require(set(image) == {"file", "sha256"} and image["sha256"] in images and
                    image["file"] == "images/" + image["sha256"][:24] + ".png",
                    "Unbound review image")
        for name in ("instructions", "clinical_text", "claim", "claim_id"):
            text_field(request[name])
        by_input[key] = request

    reviews = docs["second_set_independent_reviews.jsonl"]
    by_claim = defaultdict(list)
    review_keys = set()
    for review in reviews:
        key = (review["review_run_id"], review["claim_id"])
        require(key not in review_keys, "Duplicate independent review call")
        review_keys.add(key)
        require(review.get("blind") is True and review.get("independent") is True and
                review.get("access_whitelist_followed") is True and
                review.get("reviewer_kind") == "ai_agent" and review.get("human_expert") is False and
                review.get("expert_adjudicated") is False, "Review not eligible as independent blind")
        request = by_input.get(review["input_sha256"])
        require(request is not None and request["claim_id"] == review["claim_id"] and
                review["image_sha256"] == [img["sha256"] for img in request["images"]],
                "Independent review input/image binding mismatch")
        require(review["label"] in {"支持", "反驳", "信息不足"} and
                review["quality"] in {"clear", "ambiguous", "unreadable"} and
                isinstance(review.get("image_necessary"), bool), "Invalid independent review judgment")
        require(isinstance(review.get("visible_evidence"), list) and review["visible_evidence"] and
                all(isinstance(x, str) and x.strip() for x in review["visible_evidence"]),
                "Missing visible independent review evidence")
        for name in ("reviewer_id", "rationale", "ambiguity", "leakage"):
            text_field(review.get(name))
        by_claim[review["claim_id"]].append(review)

    seal = docs["second_set_review_seal.json"]
    require(seal["records"] == 469 and seal.get("gold_comparison_permitted_after_this_seal") is True,
            "Missing complete pre-comparison review seal")
    initial_rows = []
    raw_lines = (Path(root) / "audits/second_set_independent_reviews.jsonl").read_bytes().splitlines(keepends=True)
    offset = 0
    for batch in seal["batches"]:
        selected = raw_lines[offset:offset + batch["records"]]
        require(len(selected) == batch["records"] and sha256(b"".join(selected)) == batch["output_sha256"],
                "Initial review results changed after sealing")
        initial_rows.extend(records(b"".join(selected)))
        offset += batch["records"]
    require(len(initial_rows) == 469 and {r["claim_id"] for r in initial_rows} == pending,
            "Incomplete initial independent review coverage")
    for review in initial_rows:
        request = by_input[review["input_sha256"]]
        record = original[review["claim_id"]]
        require(request["clinical_text"] == record["clinical_text"] and request["claim"] == record["claim"] and
                review["image_sha256"] == [manifest[name] for name in record["images"]],
                "Initial review does not bind to original content")

    access_rows = docs["second_set_review_access.jsonl"]
    contexts = {}
    sealed_access = {b["batch_id"]: b["access_report_sha256"] for b in seal["batches"]}
    for access in access_rows:
        key = (access["review_run_id"], access["reviewer_id"])
        require(key not in contexts and access.get("fork_turns") == "none" and
                access.get("access_whitelist_followed") is True and access.get("declared_outside_access") is False and
                access.get("declaration_kind") == "reviewer_attestation_not_os_access_log" and
                access.get("shared_filesystem") is True,
                "Invalid or misrepresented independent review context")
        context_reviews = [r for r in reviews if (r["review_run_id"], r["reviewer_id"]) == key]
        require(context_reviews and set(access["claim_ids"]) == {r["claim_id"] for r in context_reviews},
                "Independent review context/claim coverage mismatch")
        require(len(context_reviews) <= 12, "Independent review context exceeds declared batch limit")
        context_inputs = [by_input[r["input_sha256"]] for r in context_reviews]
        require(len({(r["clinical_text"], r["claim"]) for r in context_inputs}) == len(context_inputs),
                "Same text and claim were compared within one independent context")
        context_images = [image["sha256"] for r in context_inputs for image in r["images"]]
        require(len(context_images) == len(set(context_images)),
                "Same image was compared within one independent context")
        displayed = {image["file"] for r in context_reviews
                     for image in by_input[r["input_sha256"]]["images"]}
        require(displayed <= set(access["displayed_images"]), "Review context lacks image display declaration")
        previews = {}
        for proof in access.get("lossless_preview_proofs", []):
            source_sha = validate_viewing_preview(root, manifest, proof)
            require(source_sha not in previews and set(proof["tile_files"]) <= set(access["actual_displayed_files"]),
                    "Viewing proof lacks actual crop display declaration")
            previews[source_sha] = proof
        for review in context_reviews:
            reported = {p["source_sha256"]: p for p in review.get("viewing_previews", [])}
            required = set(review["image_sha256"]) & set(previews)
            require(set(reported) == required, "Per-record viewing provenance mismatch")
            for source_sha in required:
                declaration, proof = reported[source_sha], previews[source_sha]
                require(declaration.get("all_tiles_viewed") is True and
                        declaration.get("method") == "lossless_full_coverage_crop_tiles_no_resizing" and
                        declaration.get("manifest_sha256") == proof["manifest_sha256"] and
                        declaration.get("displayed_tile_sha256") == [t["sha256"] for t in proof["manifest"]["tiles"]],
                        "Final viewing declaration differs from exact source crops")
        if access["batch_id"] in sealed_access:
            require(access["access_report_sha256"] == sealed_access[access["batch_id"]],
                    "Initial access declaration changed after sealing")
        contexts[key] = access
    require(all((r["review_run_id"], r["reviewer_id"]) in contexts for r in reviews),
            "Independent review lacks context provenance")

    dispositions = docs["second_set_review_dispositions.jsonl"]
    disposition_ids = {d["original_claim_id"] for d in dispositions}
    require(len(dispositions) == len(disposition_ids) == 469 and disposition_ids == pending,
            "Every pending baseline claim needs exactly one final disposition")
    final_ids = set(legacy)
    for decision in dispositions:
        key = decision["original_claim_id"]
        require(decision["before"] == original[key], "Disposition lost original content")
        require(decision["status"] in {"retained", "revised", "deleted"}, "Invalid disposition")
        require(decision["field_changes"] == field_changes(decision["before"], decision["after"]),
                "Disposition field differences changed")
        for name in ("reason", "operator", "at"):
            text_field(decision.get(name))
        require(decision.get("review_references") and
                all((ref["review_run_id"], ref["claim_id"]) in review_keys for ref in decision["review_references"]) and
                any(ref["claim_id"] == key for ref in decision["review_references"]),
                "Disposition lacks applicable independent review evidence")
        if decision["status"] == "deleted":
            require(decision["after"] is None and decision["final_claim_id"] is None and
                    isinstance(decision.get("tombstone"), dict) and
                    decision["tombstone"].get("scoring_eligible") is False and key not in current,
                    "Deleted claim still counted or missing tombstone")
            continue
        final = decision["after"]
        final_id = final["claim_id"]
        require(final_id == decision["final_claim_id"] and final_id not in final_ids and
                current.get(final_id) == final, "Final disposition/current claim mismatch")
        final_ids.add(final_id)
        if decision["status"] == "retained":
            require(final == original[key], "Retained claim was modified")
        else:
            require(final_id not in original and final != original[key], "Revision needs new version identity")
        applicable = [r for r in by_claim[final_id] if
                      by_input[r["input_sha256"]]["clinical_text"] == final["clinical_text"] and
                      by_input[r["input_sha256"]]["claim"] == final["claim"] and
                      r["image_sha256"] == [manifest[name] for name in final["images"]]]
        require(applicable and applicable[-1]["label"] == final["label"] and
                applicable[-1]["quality"] == "clear",
                "Final version lacks applicable clear matching independent review")
        # The owner chose the strict release rule: an adjudication's assertion
        # of no remaining ambiguity cannot promote an ambiguous review into a
        # scoring-eligible final version.
        require(decision.get("remaining_label_ambiguity") is False,
                "Final claim retains unresolved label ambiguity")
        text_field(decision.get("ambiguity_resolution"))
        require(any(ref["claim_id"] == final_id and ref["review_run_id"] == applicable[-1]["review_run_id"]
                    for ref in decision["review_references"]), "Final blind review missing from disposition index")
    require(final_ids == set(current), "Unaccounted final or superseded claim")

    grouped = defaultdict(list)
    for record in second_set:
        if record.get("group_id") is not None:
            grouped[record["group_id"]].append(record)
    group_history = docs["second_set_review_groups.jsonl"]
    require(len({r["group_id"] for r in group_history}) == len(group_history), "Duplicate successor group audit")
    group_reviews = [r for r in group_history if r.get("status") != "withdrawn"]
    baseline_group_members = defaultdict(set)
    for row in baseline:
        if row.get("group_id") is not None:
            baseline_group_members[row["group_id"]].add(row["claim_id"])
    baseline_groups = set(baseline_group_members)
    require(baseline_groups <= {r["group_id"] for r in group_history},
            "Every baseline group needs a terminal disposition")
    for review in group_history:
        require(review.get("status") in {"retained", "revised", "rebuilt", "withdrawn"}, "Invalid group disposition")
        if review["status"] == "withdrawn":
            require(review["group_id"] in baseline_groups and review["group_id"] not in grouped and
                    review.get("scoring_eligible") is False and not (set(review["claim_ids"]) & set(current)),
                    "Withdrawn group still counted or missing withdrawal evidence")
            require(set(review["claim_ids"]) == baseline_group_members[review["group_id"]],
                    "Withdrawn group membership differs from its baseline group")
            for name in ("reason", "at", "operator"):
                text_field(review.get(name))
        if review["status"] == "retained":
            require(review["group_id"] in baseline_group_members and
                    set(review["claim_ids"]) == baseline_group_members[review["group_id"]],
                    "Retained group has changed membership")
    require(len(group_reviews) == len(grouped) and {r["group_id"] for r in group_reviews} == set(grouped),
            "Incomplete successor group review")
    for review in group_reviews:
        members = grouped[review["group_id"]]
        require(set(review["claim_ids"]) == {r["claim_id"] for r in members} and
                review.get("consistent") is True and review.get("unresolved_issues") == [] and
                review["clinical_text_sha256"] == sha256(members[0]["clinical_text"].encode()) and
                review["claim_sha256"] == sha256(members[0]["claim"].encode()),
                "Successor group audit mismatch")
    summary = docs["second_set_review_summary.json"]
    counts = release_counts(second_set)
    require(summary["counts"] == counts and summary["initial_review_records"] == 469 and
            summary["legacy_unchanged_records"] == 74 and summary["all_final_have_independent_review"] is True and
            summary["expert_adjudicated"] is False and
            summary["dispositions"] == dict(Counter(d["status"] for d in dispositions)) and
            summary["review_calls"] == len(reviews) and
            summary["initial_review_seal_sha256"] == manifest["audits/second_set_review_seal.json"],
            "Successor review summary mismatch")
    return {"items": len(first_set), "claims": counts["records"], "groups": counts["groups"],
            "standalone": counts["standalone_records"], "labels": counts["labels"],
            "images": sum(name.startswith("images/") for name in manifest),
            "sources": len(sources),
            "audits": len(REVIEW_FILES) + len(RETAINED_AUDIT_FILES),
            "independently_reviewed_claims": len(second_set)}
