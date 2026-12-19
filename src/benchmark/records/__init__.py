"""Publish verified evaluation runs into the tracked results layout."""

from importlib import import_module

__all__ = ["publish_run"]


def __getattr__(name):
    if name == "publish_run":
        value = getattr(import_module("benchmark.records.publish"), name)
        globals()[name] = value
        return value
    raise AttributeError(name)
