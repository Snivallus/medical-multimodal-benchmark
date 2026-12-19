"""Recompute a single identity-bound run offline; never calls a model."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
import sys

from benchmark._core import canonical, fingerprint, io_path, require, strict_json
from benchmark.data import prepare as rt
from benchmark.data.dataset import load_dataset
from benchmark.evaluation import execution, state
from benchmark.reporting import uncertainty


class _ArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        print(canonical({"status": "invalid_arguments"}), file=sys.stderr)
        raise SystemExit(1)


def analyze_saved(dataset_root, digest, run, *, samples=10000, seed=20261218):
    """Reopen a saved run after revalidating its data, request and result identities."""
    run = io_path(run)
    document = strict_json(execution.contained_file(run, "run_manifest.json").read_bytes())
    spec = document["identity"]
    rt.validate_spec(spec)
    require(document["identity_sha256"] == fingerprint(spec) and run.name == fingerprint(spec) and
            run.parent.name == spec["experiment_id"], "Foreign run directory")
    modes = defaultdict(set)
    for task in spec["tasks"]:
        modes[task["task"]].add(task["mode"])
    caps = {task["preprocessing"]["max_pixels"] for task in spec["tasks"]}
    require(len(caps) == 1, "Mixed preprocessing conditions")
    data = load_dataset(dataset_root, digest, modes={key: sorted(value) for key, value in modes.items()},
                        preprocessing={"max_pixels": caps.pop()})
    with execution.run_lock(run.parent.parent, spec):
        require(strict_json(execution.contained_file(run, "run_manifest.json").read_bytes()) == document,
                "Run changed while opening report")
        documents = {}
        validator = object.__new__(state.RunStore)
        validator.spec = spec
        validator.sha = fingerprint(spec)
        validator.tasks = {task["key"]: task for task in spec["tasks"]}
        validator.document = document
        validator.rows = {}
        for repeat in range(1, spec["repeats"] + 1):
            name = f"r{repeat}/results.json"
            if (run / name).exists():
                documents[repeat] = strict_json(execution.contained_file(run, name).read_bytes())
            saved = documents.get(repeat, {"identity_sha256": validator.sha, "rows": {}})
            require(saved.get("identity_sha256") == validator.sha and isinstance(saved.get("rows"), dict),
                    "Foreign saved results")
            validator.rows[repeat] = saved["rows"]
            for key, row in saved["rows"].items():
                validator._validate_row(repeat, key, row)
        validator._check_saved_checkpoints()
        from benchmark.data.dataset import analyze

        analysis = analyze(data, spec, documents, samples=samples, seed=seed)
        synthetic = spec["model"]["endpoint_id"] == "offline-simulation"
        return {**analysis, "schema": "benchmark-saved-report", "synthetic_only": synthetic,
                "formal_model_evaluation": not synthetic, "model": dict(spec["model"])}


def parser():
    result = _ArgumentParser(description=__doc__)
    result.add_argument("--dataset", type=Path, required=True)
    result.add_argument("--manifest-sha256", required=True)
    result.add_argument("--run", type=Path, required=True,
                        help="one identity directory containing run_manifest.json")
    result.add_argument("--bootstrap-samples", type=int, default=uncertainty.DEFAULT_SAMPLES)
    result.add_argument("--bootstrap-seed", type=int, default=uncertainty.DEFAULT_SEED)
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = analyze_saved(args.dataset, args.manifest_sha256, args.run,
                               samples=args.bootstrap_samples, seed=args.bootstrap_seed)
        print(canonical(result))
        return 0 if result["complete"] else 2
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
        print(canonical({"status": "invalid_dataset_or_run"}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
