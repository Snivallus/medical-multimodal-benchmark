"""Refill result files after throttling, call failures, or token caps.

Two kinds of row have to be redone rather than kept:

* ``excluded`` -- the call never succeeded (429, timeout, or the image-cap 400
  that survived every redraw). Counting it as a wrong answer would deflate the
  score of whichever variant the throttle happened to hit.
* ``truncated`` -- the reply hit ``--max-tokens`` and often came back empty, so
  the zero is an artefact of the budget rather than an answer.

Both are dropped from the file and then asked again by ``--resume``, which only
revisits keys that are missing. The rerun uses its own (usually larger) token
budget, and every row records that budget, so the repaired rows stay auditable.
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EVALUATE = Path(__file__).resolve().parent / "evaluate.py"
RESULTS = REPO / "data" / "eval_results" / "cfff"

FILES = {
    "items": "items.jsonl",
    "conflicts": "conflicts.jsonl",
    "conflicts_text_only": "conflicts_text_only.jsonl",
}


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write(path, rows):
    path.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )


def repair(path, command):
    rows = read(path)
    broken = [row for row in rows if row.get("excluded") or row.get("truncated")]

    if not broken:
        print(f"[{path.name}] nothing to repair", flush=True)
        return 0

    reason = {"excluded": 0, "truncated": 0}
    for row in broken:
        key = "excluded" if row.get("excluded") else "truncated"
        reason[key] += 1

    kept = [row for row in rows if not (row.get("excluded") or row.get("truncated"))]
    write(path, kept)
    print(f"[{path.name}] dropped {len(broken)} row(s) {reason}; {len(kept)} kept", flush=True)

    completed = subprocess.run(command, cwd=str(REPO))
    return completed.returncode


def main():
    parser = argparse.ArgumentParser(description="Drop failed rows and ask them again.")
    parser.add_argument("--model", required=True)
    parser.add_argument("--repeat", default="r1")
    parser.add_argument("--results-dir", type=Path, default=RESULTS)
    parser.add_argument("--max-tokens", type=int, default=8192)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument(
        "--only",
        default="items",
        help="comma separated: items, conflicts, conflicts_text_only",
    )
    args = parser.parse_args()

    base = [
        sys.executable,
        "-X",
        "utf8",
        str(EVALUATE),
        "--model",
        args.model,
        "--workers",
        str(args.workers),
        "--retries",
        str(args.retries),
        "--timeout",
        str(args.timeout),
        "--max-tokens",
        str(args.max_tokens),
        "--resume",
    ]

    root = args.results_dir / args.repeat / args.model
    status = 0

    for name in [item.strip() for item in args.only.split(",") if item.strip()]:
        path = root / FILES[name]

        if not path.is_file():
            print(f"[{name}] missing {path}", flush=True)
            continue

        if name == "items":
            command = base + ["--variants", "photo,text_b,text_a", "--output", str(path)]
        elif name == "conflicts":
            command = base + ["--mode", "conflicts", "--output", str(path)]
        else:
            command = base + [
                "--mode",
                "conflicts",
                "--conflict-text-only",
                "--output",
                str(path),
            ]

        status |= repair(path, command)

    return status


if __name__ == "__main__":
    sys.exit(main())
