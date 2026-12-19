"""Shared read-only benchmark fixtures for the test process."""

from pathlib import Path

from benchmark.data import verify_manifest


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "benchmark"


def digest():
    return verify_manifest(DATA)["sha256"]
