"""Run offline acceptance checks and retain every attempt's logs.

Use the repository's declared Python/dependency environment. On Windows a
workspace-local extended temporary path avoids package-sandbox temp aliases
and permits the tests' deliberately deep run directories.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import subprocess
import sys
import time


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=("baseline", "final"), required=True)
    args = parser.parse_args()
    if sys.version_info[:2] != (3, 13):
        raise SystemExit("Use the declared Python 3.13 environment")
    root = Path(__file__).resolve().parents[1]
    expected = {"Pillow": "12.3.0", "requests": "2.34.2", "beautifulsoup4": "4.15.0"}
    actual = {key: importlib.metadata.version(key) for key in expected}
    if actual != expected:
        raise SystemExit("Dependency versions differ from pyproject.toml")
    if args.stage == "final" and not (root / "benchmark/audits/second_set_review_summary.json").is_file():
        raise SystemExit("Final review package does not exist")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = root / ".tmp/v6_reaudit/checks" / (args.stage + "-" + stamp)
    output.mkdir(parents=True)
    temp = (root / ".tmp/t").resolve()
    if not temp.is_relative_to(root):
        raise SystemExit("Temporary test root escaped workspace")
    temp.mkdir(exist_ok=True)
    temp_string = "\\\\?\\" + str(temp) if os.name == "nt" else str(temp)
    env = dict(os.environ, TEMP=temp_string, TMP=temp_string)
    digest = hashlib.sha256((root / "benchmark/MANIFEST.json").read_bytes()).hexdigest()
    commands = [
        ("compile", [sys.executable, "-X", "utf8", "-m", "compileall", "-q", "src", "audit-handoff"]),
        ("tests", [sys.executable, "-X", "utf8", "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-v"]),
        ("data", [sys.executable, "-X", "utf8", "-m", "benchmark.data", "--data", "benchmark",
                  "--manifest-sha256", digest]),
        ("diff", ["git", "diff", "--check"]),
    ]
    report = {"stage": args.stage, "started_at": stamp, "python": sys.version,
              "dependencies": actual, "manifest_sha256": digest,
              "temporary_directory": ".tmp/t (extended path on Windows)",
              "formal_model_evaluation": False, "commands": []}
    for name, command in commands:
        start = time.monotonic()
        log_path = output / (name + ".log")
        # Stream to disk so a long check leaves useful progress if interrupted.
        with log_path.open("w", encoding="utf-8", newline="\n") as log:
            result = subprocess.run(command, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT)
        raw = log_path.read_bytes()
        row = {"name": name, "command": ["python" if part == sys.executable else part for part in command],
               "exit_code": result.returncode, "elapsed_s": round(time.monotonic() - start, 2),
               "log_sha256": hashlib.sha256(raw).hexdigest(), "tail": raw.decode("utf-8").splitlines()[-6:]}
        report["commands"].append(row)
        report["passed"] = all(check["exit_code"] == 0 for check in report["commands"])
        (output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                           encoding="utf-8")
        print(json.dumps(row, ensure_ascii=False), flush=True)
        if result.returncode:
            break
    print(json.dumps({"passed": report["passed"], "report": output.relative_to(root).as_posix()}))
    return 0 if report["passed"] and len(report["commands"]) == len(commands) else 1


if __name__ == "__main__":
    raise SystemExit(main())
