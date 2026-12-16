"""Run a repeated diagnostic baseline for one model.

The repeats are written to ``<results-dir>/r1|r2|r3/<model>/`` (the default is
``data/eval_results/cfff``), because ``evaluate.py`` keys its resume state
on ``(item, variant)`` and a second sample in the same file would be skipped as
already finished. One directory per repeat also keeps every number attributable
to the run that produced it. Pass ``--results-dir`` to keep a revised dataset
from mixing with an older baseline.

Every repeat carries both the diagnosis task and the two conflict conditions.
For each conflict condition, the separate scoreable run writes
``conflicts*.jsonl`` and an audit-only run writes
``conflicts*_quarantined.jsonl`` for the rows that remain excluded from the
accuracy denominator. The union is full coverage of the 300 candidate records,
without pretending that the quarantined rows have a scoreable gold label.
"""

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EVAL = Path(__file__).resolve().parent / "evaluate.py"
RESULTS = REPO / "data" / "eval_results" / "cfff"
LOG_DIR = RESULTS / "_logs"


def model_dir(model):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", model).strip("-") or "model"


def run_step(label, command, log_path):
    """Run one evaluate.py call, appending its full output to the model log."""

    started = time.time()

    with open(log_path, "a", encoding="utf-8") as log:
        log.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} {label}\n")
        log.write("    " + " ".join(command) + "\n")
        log.flush()
        completed = subprocess.run(
            command,
            cwd=str(REPO),
            stdout=log,
            stderr=subprocess.STDOUT,
            env=None,
        )

    elapsed = time.time() - started
    status = "ok" if completed.returncode == 0 else f"FAILED ({completed.returncode})"
    print(f"[{label}] {status} in {elapsed / 60:.1f} min", flush=True)

    return completed.returncode == 0


def main():
    parser = argparse.ArgumentParser(description="Run a repeated diagnostic baseline for one model.")
    parser.add_argument("--model", required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--max-tokens", type=int, default=4096)
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=RESULTS,
        help="root for r<N>/<model>/ outputs (default: data/eval_results/cfff)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=600,
        help="seconds to wait for one reply (default: 600)",
    )
    parser.add_argument(
        "--variants",
        default="photo,text_b,text_a",
        help="comma separated variants for the diagnostic task",
    )
    parser.add_argument(
        "--conflict-modes",
        default="photo,text_only",
        help="comma separated conflict conditions (empty string skips them)",
    )
    parser.add_argument(
        "--skip-conflicts",
        action="store_true",
        help="leave the conflict task out entirely",
    )
    parser.add_argument(
        "--first-repeat",
        type=int,
        default=1,
        help="start here; the earlier repeats are assumed done",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="evaluate only the first N items/conflicts of each step (smoke checks)",
    )
    args = parser.parse_args()

    name = model_dir(args.model)
    results_root = args.results_dir
    log_dir = results_root / "_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{name}.log"
    base = [
        sys.executable,
        "-X",
        "utf8",
        str(EVAL),
        "--model",
        args.model,
        "--workers",
        str(args.workers),
        "--retries",
        str(args.retries),
        "--max-tokens",
        str(args.max_tokens),
        "--timeout",
        str(args.timeout),
        "--resume",
    ]
    if args.limit is not None:
        base += ["--limit", str(args.limit)]

    failed = []

    for repeat in range(args.first_repeat, args.repeats + 1):
        output = results_root / f"r{repeat}" / name / "items.jsonl"
        output.parent.mkdir(parents=True, exist_ok=True)
        ok = run_step(
            f"{name} r{repeat} items",
            base + ["--variants", args.variants, "--output", str(output)],
            log_path,
        )
        if not ok:
            failed.append(f"r{repeat} items")

        if args.skip_conflicts or not args.conflict_modes:
            continue

        for mode in [mode.strip() for mode in args.conflict_modes.split(",") if mode.strip()]:
            stem = "conflicts_text_only" if mode == "text_only" else "conflicts"
            output = results_root / f"r{repeat}" / name / f"{stem}.jsonl"
            extra = ["--conflict-text-only"] if mode == "text_only" else []

            common = base + ["--mode", "conflicts", *extra]
            command = common + ["--output", str(output)]
            ok = run_step(f"{name} r{repeat} conflicts/{mode} scoreable", command, log_path)
            if not ok:
                failed.append(f"r{repeat} conflicts/{mode} scoreable")

            audit = output.with_name(f"{stem}_quarantined.jsonl")
            audit_command = common + [
                "--conflict-eligibility", "quarantined", "--output", str(audit)
            ]
            ok = run_step(
                f"{name} r{repeat} conflicts/{mode} quarantined-audit",
                audit_command,
                log_path,
            )
            if not ok:
                failed.append(f"r{repeat} conflicts/{mode} quarantined-audit")

    if failed:
        print(f"[{name}] steps that need a rerun: {', '.join(failed)}", flush=True)
        return 1

    print(f"[{name}] all steps finished", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
