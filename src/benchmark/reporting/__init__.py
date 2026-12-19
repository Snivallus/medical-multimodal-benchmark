"""Metrics, uncertainty, and offline recomputation for bound runs."""

from importlib import import_module

from benchmark.reporting.metrics import (
    average,
    bound_rows,
    result_documents,
    scoring_catalog,
    selection_score,
    summarize_run,
)
from benchmark.reporting.uncertainty import DEFAULT_SAMPLES, DEFAULT_SEED, analyze_run

__all__ = [
    "DEFAULT_SAMPLES",
    "DEFAULT_SEED",
    "analyze_run",
    "analyze_saved",
    "average",
    "bound_rows",
    "result_documents",
    "scoring_catalog",
    "selection_score",
    "summarize_run",
]


def __getattr__(name):
    if name == "analyze_saved":
        value = getattr(import_module("benchmark.reporting.report"), name)
        globals()[name] = value
        return value
    raise AttributeError(name)
