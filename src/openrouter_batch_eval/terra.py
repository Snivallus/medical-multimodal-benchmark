"""Fixed OpenRouter Batch protocol for the standard GPT-6.1 Terra model.

The batch endpoint advertises ``max_tokens`` (not ``max_completion_tokens``)
and does not advertise temperature or top_p.  Its unified ``reasoning.effort``
control is used instead of a separate reasoning token budget.
"""

from __future__ import annotations

from copy import deepcopy
import re
import sys
from pathlib import Path

from benchmark._core import fingerprint, require, sha256
from benchmark.evaluation import execution as ex
from openrouter_batch_eval import transport as shared
from openrouter_batch_eval.client import BatchHTTPClient


MODEL_ID = "openai/gpt-6.1-terra:batch"
MODEL_VERSION = "openai/gpt-6.1-terra-20261026"
MODEL_NAME = "gpt-6.1-terra"
ENDPOINT_ID = "openrouter-batch"
ENDPOINT = "/v1/chat/completions"
PROVIDER = "openai"
INFERENCE = {"max_tokens": 16384, "seed": 0}
REASONING_EFFORT = "medium"


def adapter_identity(image_commit=shared.IMAGE_COMMIT):
    require(image_commit == shared.IMAGE_COMMIT, "Only the approved frozen image commit is allowed")
    return {
        "schema": "openrouter-batch-chat-1",
        "batches_endpoint": shared.BATCHES_ENDPOINT,
        "endpoint": ENDPOINT,
        "model_id": MODEL_ID,
        "provider": {"only": [PROVIDER], "allow_fallbacks": False},
        "token_parameter": "max_tokens",
        "reasoning": {"effort": REASONING_EFFORT},
        "requested_parameters": {**INFERENCE, "reasoning": {"effort": REASONING_EFFORT},
                                 "stream": False, "n": 1},
        "image_commit": image_commit,
        "image_prefix": shared.IMAGE_PREFIX.format(commit=image_commit),
        "image_transport": "public URL only; never inline base64 or data URI",
        "route": "single asynchronous batch per sub-batch; no automatic resubmission",
    }


def implementation_hashes():
    """Hash the reviewed transport, shared projection, and HTTP client."""
    modules = (sys.modules[__name__], shared, sys.modules[BatchHTTPClient.__module__])
    return {"@code/openrouter_terra/" + Path(module.__file__).name:
            sha256(Path(module.__file__).read_bytes()) for module in modules}


def expected_model(actual):
    """Accept the requested batch alias or its dated OpenAI version."""
    if not isinstance(actual, str):
        return False
    base = MODEL_ID.removesuffix(":batch")
    return actual in (MODEL_ID, base, MODEL_VERSION, MODEL_VERSION + ":batch") or \
        re.fullmatch(re.escape(base) + r"-\d{8}(?::batch)?", actual) is not None


def request_body(messages, inference=INFERENCE):
    """Return the exact supported Chat Completions request body for Terra."""
    from benchmark.data import prepare as rt

    rt.validate_inference(inference)
    require(inference == INFERENCE, "GPT-6.1 Terra inference differs from the approved fixed configuration")
    require(isinstance(messages, list) and messages, "Messages are required")
    return {
        "messages": messages,
        "max_tokens": inference["max_tokens"],
        "seed": inference["seed"],
        "reasoning": {"effort": REASONING_EFFORT},
        "stream": False,
        "n": 1,
    }


def request_item(spec, task, locations, image_commit=shared.IMAGE_COMMIT):
    """Bind one task to the logical run and build its public-URL batch row."""
    task_identity = task.identity()
    cid = shared.custom_id(spec, 1, task_identity)
    require(task_identity["key"] == task.key and task_identity in spec["tasks"],
            "Task differs from the bound run")
    body = request_body(shared.outbound_messages(task, locations, image_commit), spec["inference"])
    return {"custom_id": cid, "body": body}


def payload(requests):
    """Wrap request rows with the top-level fields required by the Batch API."""
    require(isinstance(requests, list) and requests, "Batch needs at least one request")
    return {"endpoint": ENDPOINT, "model": MODEL_ID, "provider": deepcopy(
        {"only": [PROVIDER], "allow_fallbacks": False}), "requests": requests}


def response_from_row(row, requested_task):
    """Normalize a verified Terra row; service errors remain technical."""
    return shared.response_from_row(row, requested_task, accept_model=expected_model)


def scored_row(response, requested_task):
    """Return the benchmark parser's terminal status and raw artifact."""
    status, prediction, mode = ex.parse_response_detailed(response, requested_task)
    return {"status": status, "prediction": prediction, "parse_mode": mode,
            "raw_output": ex.response_artifact(response)}
