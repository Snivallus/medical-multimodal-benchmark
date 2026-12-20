"""Identity-bound online and synthetic evaluation."""

from importlib import import_module

from benchmark.evaluation.state import RunStore
from benchmark.evaluation.execution import (
    Response, RetryableError, RunBusyError, execute_simulated, parse_response,
    parse_response_detailed, response_artifact,
)
from benchmark.evaluation.transport import ChatTransport, ServiceError

__all__ = [
    "ChatTransport",
    "Response",
    "RetryableError",
    "RunBusyError",
    "RunStore",
    "ServiceError",
    "execute_simulated",
    "make_spec",
    "parse_response",
    "parse_response_detailed",
    "response_artifact",
    "run",
    "run_synthetic",
    "synthesize_spec",
    "validate_binding",
]


_LAZY = {
    "make_spec": ("runner", "make_spec"),
    "run": ("runner", "run"),
    "validate_binding": ("runner", "validate_binding"),
    "run_synthetic": ("simulation", "run"),
    "synthesize_spec": ("simulation", "make_spec"),
}


def __getattr__(name):
    """Load command-bearing modules only when their API is requested."""
    if name in _LAZY:
        module_name, attribute = _LAZY[name]
        module = import_module(f"{__name__}.{module_name}")
        value = getattr(module, attribute)
        globals()[name] = value
        return value
    raise AttributeError(name)
