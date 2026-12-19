"""Validate, load, and freeze the benchmark data package."""

from benchmark._core import IntegrityError
from benchmark.data.dataset import Dataset, load_dataset
from benchmark.data.validation import rebuild_manifest, validate_dataset, verify_manifest

__all__ = [
    "Dataset",
    "IntegrityError",
    "load_dataset",
    "rebuild_manifest",
    "validate_dataset",
    "verify_manifest",
]
