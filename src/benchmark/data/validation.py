"""Public data-contract validation, audit coverage, and CLI reporting."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys

from benchmark._core import IntegrityError, canonical, require, sha256, strict_json
from benchmark.data.dataset import source_url, validate_records
from benchmark.data.artifacts import checked_directory, records


AUDIT_FILES = (
    "first_set_reviews.jsonl",
    "first_set_carryover.json",
    "source_dispositions.jsonl",
    "second_set_initial_blind_reviews.jsonl",
    "second_set_initial_construction.jsonl",
    "second_set_initial_coverage.json",
    "second_set_initial_group_reviews.jsonl",
    "second_set_initial_interpretation.json",
    "second_set_initial_reuse_design.json",
    "second_set_completion_ledger.jsonl",
    "second_set_completion_summary.json",
    "second_set_deleted_claims.jsonl",
    "second_set_self_reviews.jsonl",
    "review_scope.json",
    "source_excerpt_manifest.json",
)


def _load_audits(root: Path, manifest):
    audits = root / "audits"
    values = {}
    for name in AUDIT_FILES:
        path = audits / name
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise IntegrityError("Unreadable audit document") from exc
        require(manifest.get("audits/" + name) == sha256(raw), "Audit evidence differs from manifest")
        try:
            values[name] = records(raw) if name.endswith(".jsonl") else strict_json(raw)
        except (ValueError, TypeError, RecursionError) as exc:
            raise IntegrityError("Unreadable audit document") from exc
    return values


def _validate_safe_fields(root, first_set, second_set):
    """Check the complete prompt projection, including fields unused by scoring."""
    from benchmark.data import prepare as runtime

    for record in first_set:
        runtime.prepare_task(record, "first_set", "clinical_only", root)
        if record.get("type") == "diagnosis":
            runtime.prepare_task(record, "first_set", "clinical_findings", root)
    for record in second_set:
        runtime.prepare_task(record, "second_set", "clinical_only", root)


def validate_public_audits(root, manifest, first_set, second_set, sources, excerpts):
    """Check baseline history and, when present, successor review lineage."""
    from benchmark.data.review import REVIEW_FILES, validate_successor_audits

    if any("audits/" + name in manifest for name in REVIEW_FILES):
        return validate_successor_audits(root, manifest, first_set, second_set, sources, excerpts,
                                         validate_baseline_public_audits)
    return validate_baseline_public_audits(root, manifest, first_set, second_set, sources, excerpts)


def validate_baseline_public_audits(root, manifest, first_set, second_set, sources, excerpts):
    """Check immutable historical construction evidence against baseline rows."""
    require({"audits/" + name for name in AUDIT_FILES} <= set(manifest), "Missing public audit evidence")
    audit = _load_audits(Path(root), manifest)

    # Dataset-level counts are part of this public release's contract.
    require(len(first_set) == 256 and len(second_set) == 543, "Unexpected set sizes")
    require(len(sources) == 256 and len(excerpts) == 256, "Unexpected source-evidence size")
    image_names = {name for name in manifest if name.startswith("images/")}
    require(len(image_names) == 261, "Unexpected image-library size")
    labels = Counter(record["label"] for record in second_set)
    require(labels == {"支持": 298, "反驳": 219, "信息不足": 26}, "Unexpected label counts")
    grouped = defaultdict(list)
    for record in second_set:
        if record.get("group_id") is not None:
            grouped[record["group_id"]].append(record)
    require(len(grouped) == 207, "Unexpected group count")
    group_sizes = Counter(len(members) for members in grouped.values())
    require(group_sizes == {2: 123, 3: 84}, "Unexpected group sizes")
    group_labels = Counter(len({record["label"] for record in members}) for members in grouped.values())
    require(group_labels == {2: 204, 3: 3}, "Unexpected group label strata")
    standalone = [record for record in second_set if record.get("group_id") is None]
    require(len(standalone) == 45, "Unexpected standalone count")

    first_reviews = audit["first_set_reviews.jsonl"]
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

    proof = audit["first_set_carryover.json"]
    require(proof["first_set_changed"] is False and proof["first_set_changed_in_substance"] is False and
            proof["image_bytes_identical"] is True and proof["expert_adjudicated"] is False,
            "First-set carry-over proof failed")
    expected_proof = {"first_set/items.jsonl", "sources/index.jsonl"} | {
        image for record in first_set for image in record["images"]
    }
    require(set(proof["files"]) == expected_proof and
            all(manifest.get(name) == digest for name, digest in proof["files"].items()),
            "First-set carry-over proof differs from frozen artifacts")

    source_manifest = audit["source_excerpt_manifest.json"]
    require(source_manifest["file"] == "benchmark/sources/reviewed_excerpts.jsonl" and
            source_manifest["kind"] == "reviewed_deidentified_extract" and
            source_manifest["not_full_original"] is True and
            source_manifest["records"] == len(excerpts) and
            source_manifest["sha256"] == sha256((Path(root) / "sources/reviewed_excerpts.jsonl").read_bytes()),
            "Reviewed source excerpt manifest changed")
    excerpt_by_source = {row["case_idx"]: row for row in excerpts}
    index_by_source = {row["case_idx"]: row for row in sources}
    require(len(excerpt_by_source) == len(excerpts) == len(index_by_source) == len(sources) == 256,
            "Duplicate source evidence")
    for record in first_set:
        excerpt = excerpt_by_source[record["source_case_idx"]]
        source = index_by_source[record["source_case_idx"]]
        require(excerpt["source_url"] == record["source_url"] and
                excerpt["clinical_text"] == record["stem"] and
                excerpt.get("objective_findings") == record.get("clinical_findings") and
                excerpt["archive_kind"] == "reviewed_deidentified_extract" and
                excerpt["evidence"] == first_by_id[record["item_id"]]["evidence"] and
                source["source_url"] == excerpt["source_url"] and
                source["retrieved_url"] == excerpt["retrieved_url"] and
                source["fetched_at"] == excerpt["fetched_at"] and
                source["html_sha256"] == excerpt["html_sha256"],
                "Source evidence mismatch")

    scope = audit["review_scope.json"]
    require(scope["expert_adjudicated"] is False and
            isinstance(scope.get("formal_model_evaluation_started"), bool) and
            scope["second_set_records"] == len(second_set) and
            scope["labels"] == dict(labels) and
            scope["groups"] == {"standalone_records": len(standalone), "two_label": group_labels[2],
                                "three_label": group_labels[3]},
            "Review scope or final counts mismatch")
    require(scope["second_set_independently_reviewed_records"] == 74 and
            scope["second_set_new_self_reviewed_records"] == 469 and
            scope["second_set_new_records_independent_blind_review"] == 0,
            "Review-mode counts changed")
    reuse = scope["reuse"]
    text_uses = Counter(record["text_source_case_idx"] for record in second_set)
    image_uses = Counter(record["image_source_case_idx"] for record in second_set)
    require(reuse["text"]["used_sources"] == len(text_uses) and
            reuse["text"]["max_uses"] == max(text_uses.values()) and
            reuse["image"]["used_sources"] == len(image_uses) and
            reuse["image"]["max_uses"] == max(image_uses.values()) and
            len(set(text_uses) | set(image_uses)) == 255,
            "Second-set reuse statistics mismatch")

    disposition = audit["source_dispositions.jsonl"]
    public = [row for row in disposition if "case_idx" in row]
    opaque = [row for row in disposition if "internal_id" in row]
    private = [row for row in opaque if row["reason"] == "privacy"]
    require(len(public) + len(opaque) == len(disposition) == 2395 and
            len({row["case_idx"] for row in public}) == len(public) and
            len({row["internal_id"] for row in opaque}) == len(opaque), "Disposition identifiers")
    for row in private:
        require(set(row) == {"internal_id", "state", "risk_category", "reason", "basis"} and
                row["state"] == "excluded" and row["reason"] == "privacy" and
                row["internal_id"].startswith("excluded-") and
                not any(token in json.dumps(row) for token in ("http", "case_")),
                "Private exclusion identity leak")
    by_source = {row["case_idx"]: row for row in public}
    used = {record["source_case_idx"] for record in first_set}
    for record in second_set:
        used.update((record["text_source_case_idx"], record["image_source_case_idx"]))
    require(all(source in by_source and by_source[source]["state"] == "candidate" for source in used),
            "Unqualified source in current dataset")
    for row in disposition:
        if "case_idx" in row:
            source_url(row["source_url"])
        if row["state"] in ("not_reviewed_budget", "reserved_for_second_set"):
            require(row["medically_reviewed"] is False and row["supplementary_qualified"] is False and
                    set(row) == {"internal_id", "state", "reason", "medically_reviewed",
                                 "supplementary_qualified", "basis"},
                    "Administrative source mapping misrepresented")

    blind = audit["second_set_initial_blind_reviews.jsonl"]
    require(len(blind) == scope["second_set_blind_calls"] == 80 and all(row["claim_ids"] for row in blind),
            "Initial blind-review coverage")
    self_reviews = audit["second_set_self_reviews.jsonl"]
    self_by_id = defaultdict(list)
    for review in self_reviews:
        self_by_id[review["claim_id"]].append(review)
    require(len(self_reviews) == len(self_by_id) == 469, "Duplicate or missing second-set self-review row")
    legacy_reviewed = new_self_reviewed = 0
    for record in second_set:
        matches = [row for row in blind if record["claim_id"] in row["claim_ids"] and
                   row["version"] != "initial_superseded"]
        if matches:
            legacy_reviewed += 1
            latest = matches[-1]["audit"]
            result = latest.get("result", latest)
            require(latest.get("fork_turns") == "none" and result.get("label") == record["label"],
                    "Legacy second-set blind-review mismatch")
            continue
        own = self_by_id.get(record["claim_id"], [])
        require(own, "Missing per-record self-review")
        for review in own:
            require(review["review_mode"] == "same_constructor_single_self_review_not_blind" and
                    review["independent_blind_review_performed"] is False and
                    review["single_self_review_performed"] is True and
                    review["self_review"]["actor"] == "same_constructor" and
                    review["self_review"]["formal_blind_review_performed"] is False and
                    review["label"] == record["label"], "Second-set self-review mismatch")
        new_self_reviewed += 1
    require(legacy_reviewed == scope["second_set_independently_reviewed_records"] == 74 and
            new_self_reviewed == scope["second_set_new_self_reviewed_records"] == 469,
            "Review coverage count mismatch")
    legacy_ids = {record["claim_id"] for record in second_set
                  if any(row["version"] != "initial_superseded" and
                         record["claim_id"] in row["claim_ids"] for row in blind)}
    new_ids = {record["claim_id"] for record in second_set} - legacy_ids
    require(scope["second_set_new_records_independent_blind_review"] == 0 and
            set(self_by_id) == new_ids,
            "Self-review population differs from unreviewed new claims")

    group_audits = audit["second_set_initial_group_reviews.jsonl"]
    reviewed_groups = {group_id for row in group_audits for group_id in row["review"].get("groups", {})}
    reviewed_records = {claim for row in group_audits for claim in row["review"].get("record_ids", [])}
    require(len(group_audits) == 64 and reviewed_groups == set(grouped) and
            reviewed_records == {record["claim_id"] for record in second_set},
            "Incomplete group review coverage")
    initial_coverage = audit["second_set_initial_coverage.json"]
    require(any(entry.get("unit") == "group-0001" for entry in initial_coverage["groups"]),
            "Initial coverage lacks public group identifiers")
    summary = audit["second_set_completion_summary.json"]
    require(summary["records"] == len(second_set) and summary["labels"] == dict(labels) and
            summary["groups"] == len(grouped) and summary["standalone_records"] == len(standalone) and
            summary["group_sizes"] == {str(size): count for size, count in sorted(group_sizes.items())} and
            summary["new_records"] == 469 and summary["legacy_retained_records"] == 74,
            "Completion summary does not match final records")
    ledger = audit["second_set_completion_ledger.jsonl"]
    referenced = [row for row in ledger if "group_id" in row]
    require(len(ledger) == 221 and len(referenced) == 217 and
            all(row["claim_ids"] for row in referenced) and
            sum("claim_ids" not in row for row in ledger) == 4, "Completion ledger coverage")
    require({claim for row in referenced for claim in row["claim_ids"]} <=
            {record["claim_id"] for record in second_set}, "Completion ledger references a non-final claim")
    require({row["group_id"] for row in referenced if row["group_id"] is not None} <= set(grouped),
            "Completion ledger references an unknown group")
    ledger_counts = Counter(claim for row in referenced for claim in row["claim_ids"])
    require(set(ledger_counts) == new_ids and all(count == 1 for count in ledger_counts.values()),
            "Completion ledger does not cover every new claim exactly once")
    claim_groups = {record["claim_id"]: record.get("group_id") for record in second_set}
    require(all(claim_groups[claim] == row["group_id"]
                for row in referenced for claim in row["claim_ids"]),
            "Completion ledger group reference differs from final claims")
    legacy_groups = {claim_groups[claim] for claim in legacy_ids if claim_groups[claim] is not None}
    new_groups = set(grouped) - legacy_groups
    require(summary.get("legacy_groups") == len(legacy_groups) and
            summary.get("new_groups") == len(new_groups),
            "Completion summary group lineage differs from final claims")
    group_sequences = sorted(int(group.split("-", 1)[1]) for group in new_groups)
    require(summary.get("new_numbering") == {
        "first_sequence": group_sequences[0], "last_sequence": group_sequences[-1],
        "next_sequence": group_sequences[-1] + 1,
    }, "Completion summary new-group numbering differs from final group IDs")
    deleted_sets = audit["second_set_deleted_claims.jsonl"]
    deleted = [row for group in deleted_sets for row in group["deletions"]]
    require(len(deleted) == 3 and all(row["claim_id"].startswith("deleted-claim-") for row in deleted) and
            not ({row["claim_id"] for row in deleted} & {record["claim_id"] for record in second_set}),
            "Deleted candidate evidence changed")
    return {"items": len(first_set), "claims": len(second_set), "groups": len(grouped),
            "standalone": len(standalone), "labels": dict(labels), "images": len(image_names),
            "sources": len(sources), "audits": len(AUDIT_FILES)}


def validate_dataset(root, expected_manifest_sha256=None):
    """Validate package membership, bytes and every public contract/audit link."""
    from benchmark.data.dataset import validate_records
    from benchmark.data import prepare as rt

    root = Path(root).resolve()
    manifest_path = root / "MANIFEST.json"
    digest = (sha256(manifest_path.read_bytes()) if expected_manifest_sha256 is None
              else expected_manifest_sha256)
    manifest, data = checked_directory(root, digest)
    first_set, second_set, source_index, excerpts = (records(data[name]) for name in (
        "first_set/items.jsonl", "second_set/items.jsonl", "sources/index.jsonl", "sources/reviewed_excerpts.jsonl"))
    validate_records(first_set, second_set, source_index, manifest)
    audit_summary = validate_public_audits(root, manifest, first_set, second_set, source_index, excerpts)
    _validate_safe_fields(root, first_set, second_set)
    settings = rt.image_settings()
    for image in sorted(name for name in manifest if name.startswith("images/")):
        _, identity = rt.encode_image(root, image, settings)
        require(identity["source_sha256"] == manifest[image], "Image changed during decoding")
    final_manifest, _ = checked_directory(root, digest)
    require(final_manifest == manifest, "Dataset changed during validation")
    return {"status": "benchmark_verified", "manifest_sha256": digest,
            **audit_summary, "expert_adjudicated": False}


def verify_manifest(data_dir):
    root = Path(data_dir).resolve()
    digest = sha256((root / "MANIFEST.json").read_bytes())
    manifest, _ = checked_directory(root, digest)
    return {"status": "manifest_verified", "files": len(manifest), "sha256": digest}


def rebuild_manifest(data_dir):
    """Explicitly rebuild the hash map; any previously accepted digest is invalidated."""
    from benchmark.data.artifacts import directory_files, portable_path

    root = Path(data_dir).resolve()
    files = directory_files(root) - {"MANIFEST.json"}
    require(set(record for record in ("first_set/items.jsonl", "second_set/items.jsonl",
                                      "sources/index.jsonl", "sources/reviewed_excerpts.jsonl")) <= files,
            "Missing required records")
    manifest = {name: sha256((root / name).read_bytes()) for name in sorted(files)}
    data = {name: (root / name).read_bytes() for name in ("first_set/items.jsonl", "second_set/items.jsonl",
                                                         "sources/index.jsonl", "sources/reviewed_excerpts.jsonl")}
    first_set, second_set, source_index, excerpts = (records(data[name]) for name in (
        "first_set/items.jsonl", "second_set/items.jsonl", "sources/index.jsonl", "sources/reviewed_excerpts.jsonl"))
    validate_records(first_set, second_set, source_index, manifest)
    validate_public_audits(root, manifest, first_set, second_set, source_index, excerpts)
    _validate_safe_fields(root, first_set, second_set)
    from benchmark.data import prepare as rt
    settings = rt.image_settings()
    for image in sorted(name for name in manifest if name.startswith("images/")):
        _, identity = rt.encode_image(root, image, settings)
        require(identity["source_sha256"] == manifest[image], "Image changed during decoding")
    from benchmark._core import atomic_json
    # JSON is written compact with sorted keys, matching the other machine files.
    atomic_json(root / "MANIFEST.json", manifest)
    return verify_manifest(root)


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("benchmark"))
    parser.add_argument("--manifest-sha256", help="independently accepted manifest digest")
    parser.add_argument("--rebuild-manifest", action="store_true",
                        help="explicitly rebuild the manifest after validating all covered files")
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        if args.rebuild_manifest:
            print(canonical(rebuild_manifest(args.data)))
        else:
            print(canonical(validate_dataset(args.data, args.manifest_sha256)))
        return 0
    except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError):
        print(canonical({"status": "invalid_dataset"}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
