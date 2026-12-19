"""Public data-contract validation and CLI reporting."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from benchmark._core import canonical, require, sha256
from benchmark.data.artifacts import checked_directory, json_records, records
from benchmark.data.dataset import validate_records


def _read_record_sets(data):
    return (
        json_records(data["first_set/items.json"]),
        json_records(data["second_set/items.json"]),
        records(data["sources/index.jsonl"]),
        records(data["sources/reviewed_excerpts.jsonl"]),
    )


def _validate_safe_fields(root, first_set, second_set):
    """Check the complete prompt projection, including fields unused by scoring."""
    from benchmark.data import prepare as runtime

    for record in first_set:
        runtime.prepare_task(record, "first_set", "clinical_only", root)
        if record.get("question_type") == "diagnosis":
            runtime.prepare_task(record, "first_set", "clinical_findings", root)
    for record in second_set:
        runtime.prepare_task(record, "second_set", "clinical_only", root)


def validate_public_audits(root, manifest, first_set, second_set, sources, excerpts):
    """Validate the retained per-record audit evidence for both current sets."""
    from benchmark.data.review import validate_audits

    return validate_audits(root, manifest, first_set, second_set, sources)


def validate_dataset(root, expected_manifest_sha256=None):
    """Validate package membership, bytes and every public contract/audit link."""
    from benchmark.data import prepare as rt

    root = Path(root).resolve()
    manifest_path = root / "MANIFEST.json"
    digest = (sha256(manifest_path.read_bytes()) if expected_manifest_sha256 is None
              else expected_manifest_sha256)
    manifest, data = checked_directory(root, digest)
    first_set, second_set, source_index, excerpts = _read_record_sets(data)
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
    from benchmark.data.artifacts import directory_files

    root = Path(data_dir).resolve()
    files = directory_files(root) - {"MANIFEST.json"}
    require(set(record for record in ("first_set/items.json", "second_set/items.json",
                                      "sources/index.jsonl", "sources/reviewed_excerpts.jsonl")) <= files,
            "Missing required records")
    manifest = {name: sha256((root / name).read_bytes()) for name in sorted(files)}
    data = {name: (root / name).read_bytes() for name in ("first_set/items.json", "second_set/items.json",
                                                         "sources/index.jsonl", "sources/reviewed_excerpts.jsonl")}
    first_set, second_set, source_index, excerpts = _read_record_sets(data)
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
