"""Validate a saved three-round run and publish it under evaluation_results/."""

from __future__ import annotations

import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

from benchmark._core import IntegrityError, canonical, fingerprint, require, strict_json
from benchmark.reporting.report import analyze_saved


CHANNELS = ("cfff_api", "local_vlm", "openrouter_api")
BATCH = re.compile(r"batch_[1-9][0-9]*")
MODEL_DIRECTORY = re.compile(r"[a-z0-9][a-z0-9._-]{0,79}")


def _checked_identity(run, report, channel):
    """Reopen the run identity after analyze_saved and enforce publication gates."""
    document = strict_json((Path(run) / "run_manifest.json").read_bytes())
    spec = document["identity"]
    require(document["identity_sha256"] == fingerprint(spec) and
            document["identity_sha256"] == report["run_identity_sha256"], "Run identity mismatch")
    require(report.get("model") == spec["model"], "Report model differs from the run identity")
    require(report["complete"] is True, "Run is incomplete")
    require(report["synthetic_only"] is False and
            spec["model"]["endpoint_id"] != "offline-simulation", "Synthetic runs cannot be published")
    require(spec["git"]["dirty"] is False, "Run records a dirty Git worktree")
    required_rounds = 1 if channel == "openrouter_api" else 3
    require(spec["repeats"] == required_rounds,
            "Official publication requires one round for OpenRouter and three rounds for other channels")
    name = spec["model"]["name"]
    require(isinstance(name, str) and MODEL_DIRECTORY.fullmatch(name) is not None,
            "Model name is not safe as a directory name")
    return spec


def _openrouter_evidence(run, spec, dataset_root, expected_manifest_sha256):
    """Validate the retained raw Batch rows and return evidence files to copy."""
    from collections import defaultdict

    from benchmark.data.dataset import load_dataset
    from openrouter_batch_eval import runner as batch_runner
    from openrouter_batch_eval import transport as batch_transport

    require(spec["model"]["endpoint_id"] == "openrouter-batch", "OpenRouter endpoint identity required")
    job = strict_json((Path(run) / "openrouter_job.json").read_bytes())
    results = strict_json((Path(run) / "r1" / "openrouter_results.json").read_bytes())
    identity = fingerprint(spec)
    require(isinstance(job, dict) and job.get("schema") == "openrouter-batch-job-1" and
            job.get("identity_sha256") == identity and isinstance(job.get("batch_id"), str),
            "Invalid OpenRouter batch job evidence")
    adapter = job.get("adapter_identity")
    require(isinstance(adapter, dict) and adapter == batch_transport.adapter_identity(),
            "Invalid OpenRouter adapter evidence")
    require(fingerprint(adapter) == spec["dataset_files"].get("@openrouter/adapter"),
            "OpenRouter adapter differs from the run identity")
    require(all(spec["dataset_files"].get(key) == value
                for key, value in batch_runner.implementation_hashes().items()),
            "OpenRouter implementation differs from the run identity")
    custom_ids = {batch_transport.custom_id(spec, 1, task): task["key"] for task in spec["tasks"]}
    batch_transport.validate_stored_results(results, identity, job["batch_id"], custom_ids)
    require(fingerprint(results["results"]) == job.get("result_sha256"),
            "OpenRouter result rows differ from their job digest")
    modes = defaultdict(set)
    for task in spec["tasks"]:
        modes[task["task"]].add(task["mode"])
    caps = {task["preprocessing"]["max_pixels"] for task in spec["tasks"]}
    require(len(caps) == 1, "Mixed preprocessing conditions")
    data = load_dataset(dataset_root, expected_manifest_sha256,
                        modes={key: sorted(value) for key, value in modes.items()},
                        preprocessing={"max_pixels": caps.pop()})
    payload, rebound_ids = batch_transport.submission(spec, data.inputs.tasks, dataset_root, adapter)
    require(rebound_ids == custom_ids and fingerprint(payload) == job.get("request_sha256"),
            "Stored Batch request differs from the bound public-URL projection")
    return job, results


def _round_report(report, repeat, result_document):
    """Return the same saved-report schema narrowed to one independently scored round."""
    key = str(repeat)
    require(report.get("complete") is not None and key in report["rounds"],
            "Round is absent from the report")
    block = report["rounds"][key]
    require("complete" in block, "Round report is missing its completion state")
    result = deepcopy(report)
    result["results_sha256"] = fingerprint({repeat: result_document})
    result["complete"] = block["complete"]
    result["rounds"] = {key: deepcopy(block)}
    summary = {}
    for name, metric in report["summary"].items():
        value = metric["round_values"].get(key)
        summary[name] = {
            "round_values": {key: value},
            "available_rounds": int(value is not None),
            "expected_rounds": 1,
            "mean": value,
            "std_sample": None,
            "range": 0 if value is not None else None,
        }
    result["summary"] = summary
    return result


def _next_batch(model_root):
    used = []
    if model_root.exists():
        for child in model_root.iterdir():
            match = re.fullmatch(r"batch_([1-9][0-9]*)", child.name)
            if match and child.is_dir():
                used.append(int(match.group(1)))
    return f"batch_{max(used, default=0) + 1}"


def _write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def publish_run(dataset_root, expected_manifest_sha256, run, *, channel, batch=None,
                results_root=Path("evaluation_results")):
    """Publish one complete, clean, non-synthetic run without overwriting a batch."""
    require(channel in CHANNELS, "Unknown evaluation channel")
    if batch is not None:
        require(isinstance(batch, str) and BATCH.fullmatch(batch) is not None, "Invalid batch name")
    run = Path(run).resolve()
    results_root = Path(results_root).resolve()
    report = analyze_saved(dataset_root, expected_manifest_sha256, run)
    spec = _checked_identity(run, report, channel)
    model = spec["model"]["name"]
    model_root = results_root / channel / model
    chosen = batch or _next_batch(model_root)
    target = model_root / chosen
    require(not target.exists(), "Published batch already exists; refusing to overwrite")

    model_root.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".publish-", dir=model_root))
    done = False
    try:
        _write_json(staging / "run_manifest.json",
                    strict_json((run / "run_manifest.json").read_bytes()))
        _write_json(staging / "report.json", report)
        if channel == "openrouter_api":
            job, results = _openrouter_evidence(run, spec, dataset_root, expected_manifest_sha256)
            _write_json(staging / "openrouter_job.json", job)
        for repeat in range(1, spec["repeats"] + 1):
            name = f"round_{repeat}"
            saved = run / f"r{repeat}" / "results.json"
            document = strict_json(saved.read_bytes())
            round_root = staging / name
            round_root.mkdir()
            _write_json(round_root / "results.json", document)
            _write_json(round_root / "report.json", _round_report(report, repeat, document))
            if channel == "openrouter_api":
                _write_json(round_root / "openrouter_results.json", results)
        require(not target.exists(), "Published batch already exists; refusing to overwrite")
        os.rename(staging, target)
        done = True
    finally:
        if not done:
            shutil.rmtree(staging, ignore_errors=True)
    return {"status": "published", "channel": channel, "model": model, "batch": chosen,
            "rounds": spec["repeats"], "path": (Path(channel) / model / chosen).as_posix(),
            "report_sha256": fingerprint(report)}


def _parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--run", type=Path, required=True,
                        help="one identity directory containing run_manifest.json")
    parser.add_argument("--channel", choices=CHANNELS, required=True)
    parser.add_argument("--batch", help="batch_N name; omit to append the next batch")
    parser.add_argument("--results-root", type=Path, default=Path("evaluation_results"))
    return parser


def main(argv=None):
    args = _parser().parse_args(argv)
    try:
        result = publish_run(args.dataset, args.manifest_sha256, args.run, channel=args.channel,
                             batch=args.batch, results_root=args.results_root)
        print(canonical(result))
        return 0
    except (OSError, ValueError, TypeError, KeyError, IndexError, RecursionError):
        print(canonical({"status": "publish_rejected"}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
