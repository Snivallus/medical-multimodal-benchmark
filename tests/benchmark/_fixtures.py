"""Shared read-only benchmark fixtures for the test process."""

from functools import lru_cache
from pathlib import Path

from benchmark.data import load_dataset, verify_manifest


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "benchmark"


def digest():
    return verify_manifest(DATA)["sha256"]


@lru_cache(maxsize=1)
def text_dataset():
    """Both sets under their text-only conditions; no formal model is involved."""
    return load_dataset(
        DATA,
        digest(),
        modes={"first_set": ("clinical_only",), "second_set": ("clinical_only",)},
    )
