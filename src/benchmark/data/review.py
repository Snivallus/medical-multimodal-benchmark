"""Validate the compact per-record audit evidence for the current package."""
from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from benchmark._core import IntegrityError, canonical, require, sha256, text_field
from benchmark.data.artifacts import records


REVIEW_FILES = (
    "first_set_reviews.jsonl",
    "second_set_pre_review_items.jsonl",
    "second_set_initial_blind_reviews.jsonl",
    "second_set_review_inputs.jsonl",
    "second_set_independent_reviews.jsonl",
)


def _load(root, manifest, name):
    path = "audits/" + name
    try:
        raw = (Path(root) / path).read_bytes()
    except OSError as exc:
        raise IntegrityError("Unreadable audit evidence") from exc
    require(manifest.get(path) == sha256(raw), "Audit evidence differs from manifest")
    return records(raw)


def validate_audits(root, manifest, first_set, second_set, sources):
    """Require one applicable review for every current first- and second-set item."""
    require({"audits/" + name for name in REVIEW_FILES} <= set(manifest),
            "Missing public audit evidence")
    first_reviews = _load(root, manifest, "first_set_reviews.jsonl")
    baseline = _load(root, manifest, "second_set_pre_review_items.jsonl")
    legacy_reviews = _load(root, manifest, "second_set_initial_blind_reviews.jsonl")
    inputs = _load(root, manifest, "second_set_review_inputs.jsonl")
    reviews = _load(root, manifest, "second_set_independent_reviews.jsonl")

    # First set: one review record per item, agreeing with its gold label and images.
    require(len(first_reviews) == len(first_set) and
            {row["item_id"] for row in first_reviews} == {row["item_id"] for row in first_set},
            "First-set audit coverage")
    first_by_id = {row["item_id"]: row for row in first_reviews}
    for record in first_set:
        review = first_by_id[record["item_id"]]
        require(review["source_url"] == record["source_url"] and
                review["case_idx"] == record["source_case_idx"] and
                review["expert_adjudicated"] is False and review["blind_reviews"] and
                set(review["blind_reviews"][-1]["selected"]) == set(record["correct_option_ids"]),
                "First-set review/gold mismatch")
        require({image["file"] for image in review["images"]} == set(record["image_paths"]) and
                all(manifest[image["file"]] == image["output_sha256"] for image in review["images"]),
                "First-set image audit mismatch")

    current = {row["claim_id"]: row for row in second_set}
    require(len(current) == len(second_set), "Duplicate second-set claim identifiers")
    image_digests = {digest for name, digest in manifest.items() if name.startswith("images/")}

    # Newer records: retain only inputs and independent `clear` reviews bound to a
    # current record's claim text, clinical text, identifier, label and image bytes.
    by_input = {}
    for wrapper in inputs:
        request = wrapper["input"]
        key = wrapper["input_sha256"]
        require(key == sha256((canonical(request) + "\n").encode("utf-8")) and key not in by_input,
                "Duplicate or altered blind-review input")
        require(set(request) == {"schema", "instructions", "claim_id", "clinical_text", "claim_text", "image_paths"},
                "Unexpected blind-review input fields")
        require(request["schema"] == "independent-claim-input-1" and request["image_paths"],
                "Invalid blind-review input schema")
        for image in request["image_paths"]:
            require(set(image) == {"file", "sha256"} and image["sha256"] in image_digests and
                    image["file"] == "images/" + image["sha256"][:24] + ".png",
                    "Unbound review image")
        for name in ("instructions", "clinical_text", "claim_text", "claim_id"):
            text_field(request[name])
        by_input[key] = request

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
                review["image_sha256"] == [img["sha256"] for img in request["image_paths"]],
                "Independent review input/image binding mismatch")
        require(review["label"] in {"支持", "反驳", "信息不足"} and review["quality"] == "clear" and
                isinstance(review.get("image_necessary"), bool), "Invalid final independent review judgment")
        require(isinstance(review.get("visible_evidence"), list) and review["visible_evidence"] and
                all(isinstance(x, str) and x.strip() for x in review["visible_evidence"]),
                "Missing visible independent review evidence")
        for name in ("reviewer_id", "rationale", "ambiguity", "leakage"):
            text_field(review.get(name))
        record = current.get(review["claim_id"])
        require(record is not None and review["label"] == record["label"] and
                request["clinical_text"] == record["clinical_text"] and request["claim_text"] == record["claim_text"] and
                [img["sha256"] for img in request["image_paths"]] ==
                [manifest[name] for name in record["image_paths"]],
                "Independent review does not bind to final record")
        by_claim[review["claim_id"]].append(review)
    require(all(len(rows) == 1 for rows in by_claim.values()),
            "Each independently reviewed record needs exactly one applicable review")
    independent_ids = set(by_claim)

    # The legacy 74: the retained baseline must equal the current record and the
    # retained final blind review must agree with its label and image bytes.
    original = {row["claim_id"]: row for row in baseline}
    require(len(original) == len(baseline) and set(original) <= set(current),
            "Unexpected pre-review baseline rows")
    legacy_by_claim = {}
    for row in legacy_reviews:
        require(row.get("version") == "final_or_deleted" and len(row["claim_ids"]) == 1,
                "Unexpected legacy blind-review row")
        claim_id = row["claim_ids"][0]
        require(claim_id in current and claim_id not in legacy_by_claim and claim_id not in independent_ids,
                "Overlapping or dangling legacy blind-review coverage")
        audit = row["audit"]
        result = audit.get("result", audit)
        images = [manifest[name] for name in current[claim_id]["image_paths"]]
        require(audit.get("agent_id") == "independent_agent" and audit.get("fork_turns") == "none" and
                str(audit.get("disposition", "")).startswith("accepted") and
                audit.get("input_image_sha256") in images and
                result.get("label") == current[claim_id]["label"] and
                result.get("expert_adjudicated") is False,
                "Legacy second-set blind-review mismatch")
        legacy_by_claim[claim_id] = row
    require(set(legacy_by_claim) == set(original) == set(current) - independent_ids,
            "Incomplete legacy blind-review coverage")
    for claim_id in legacy_by_claim:
        require(original[claim_id] == current[claim_id], "Legacy claim changed after its blind review")

    grouped = defaultdict(list)
    for record in second_set:
        if record.get("group_id") is not None:
            grouped[record["group_id"]].append(record)
    return {"items": len(first_set), "claims": len(second_set), "groups": len(grouped),
            "standalone": sum(record.get("group_id") is None for record in second_set),
            "labels": dict(Counter(record["label"] for record in second_set)),
            "images": sum(name.startswith("images/") for name in manifest),
            "sources": len(sources), "audits": len(REVIEW_FILES),
            "independently_reviewed_claims": len(second_set)}
