"""Pure OpenRouter Batch request projection and response normalization.

This module performs no I/O.  Its identity and request builders are bound into
the ordinary benchmark run identity; only SafeTask messages enter requests.
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import re
from urllib.parse import quote

from benchmark._core import fingerprint, require, sha256, strict_json
from benchmark.data import prepare as rt
from benchmark.evaluation import execution as ex


MODEL_ID = "google/gemini-4-hydrogen:batch"
MODEL_VERSION = "google/gemini-4-hydrogen-20261112"
MODEL_NAME = "gemini-4-hydrogen"
ENDPOINT_ID = "openrouter-batch"
ENDPOINT = "/v1/chat/completions"
PROVIDER = "google-vertex"
INFERENCE = {"temperature": 0, "top_p": 1, "max_tokens": 8192, "seed": 0}
REASONING_EFFORT = "medium"
NETWORK_BASE = "https://openrouter.ai/api/v1"
BATCHES_ENDPOINT = NETWORK_BASE + "/batches"
IMAGE_PREFIX = ("https://raw.githubusercontent.com/Snivallus/medical-multimodal-benchmark/"
                "{commit}/benchmark/")
IMAGE_COMMIT = "16e3988f374249d802798313ef2312e1563bbc2d"


class ResultTechnicalError(ValueError):
    """One completed batch row is not a usable assistant completion."""


def adapter_identity(image_commit=IMAGE_COMMIT):
    require(image_commit == IMAGE_COMMIT, "Only the approved frozen image commit is allowed")
    return {
        "schema": "openrouter-batch-chat-1",
        "batches_endpoint": BATCHES_ENDPOINT,
        "endpoint": ENDPOINT,
        "model_id": MODEL_ID,
        "provider": {"only": [PROVIDER], "allow_fallbacks": False},
        "token_parameter": "max_completion_tokens",
        "reasoning": {"effort": REASONING_EFFORT},
        "image_commit": image_commit,
        "image_prefix": IMAGE_PREFIX.format(commit=image_commit),
        "image_transport": "public URL only; never inline base64 or data URI",
        "route": "single asynchronous batch; no automatic resubmission or continuation",
    }


def expected_model(actual):
    """Accept the requested batch alias or its dated version, not other models."""
    if not isinstance(actual, str):
        return False
    base = MODEL_ID.removesuffix(":batch")
    return actual in (MODEL_ID, base, MODEL_VERSION, MODEL_VERSION + ":batch") or \
        re.fullmatch(re.escape(base) + r"-\d{8}(?::batch)?", actual) is not None


def image_locations(dataset_root):
    """Map frozen source-image SHA-256 to its manifest-relative image path."""
    root = Path(dataset_root)
    manifest = strict_json((root / "MANIFEST.json").read_bytes())
    require(isinstance(manifest, dict), "Invalid image manifest")
    locations = {}
    for relative, digest in manifest.items():
        if not (isinstance(relative, str) and relative.startswith("images/") and
                relative.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".heic", ".heif"))):
            continue
        raw = (root / relative).read_bytes()
        require(sha256(raw) == digest, "Frozen image changed")
        require(digest not in locations, "Duplicate frozen image digest")
        locations[digest] = relative
    require(locations, "No frozen image locations found")
    return locations


def image_url(relative, image_commit):
    require(isinstance(relative, str) and relative.startswith("images/") and
            ".." not in relative.split("/"), "Invalid frozen image path")
    return IMAGE_PREFIX.format(commit=image_commit) + quote(relative, safe="/._-")


def outbound_messages(task, locations, image_commit):
    """Replace only prepared inline image parts with their pinned public URLs."""
    messages = deepcopy(task.messages())
    identities = task.identity()["images"]
    position = 0
    for message in messages:
        content = message.get("content")
        if not isinstance(content, list):
            continue
        for part in content:
            if not (isinstance(part, dict) and part.get("type") == "image_url"):
                continue
            require(position < len(identities), "Unexpected image part")
            url = part.get("image_url", {}).get("url", "")
            require(isinstance(url, str) and url.startswith("data:image/png;base64,"),
                    "Expected prepared inline PNG")
            source = identities[position]["source_sha256"]
            require(source in locations, "Image absent from frozen manifest")
            part["image_url"]["url"] = image_url(locations[source], image_commit)
            position += 1
    require(position == len(identities), "Prepared image count mismatch")
    return messages


def request_body(messages, inference):
    """OpenRouter Chat Completions request body without a redundant model field."""
    rt.validate_inference(inference)
    require(inference == INFERENCE, "OpenRouter inference differs from the approved fixed configuration")
    require(isinstance(messages, list) and messages, "Messages are required")
    return {
        "messages": messages,
        "temperature": inference["temperature"],
        "top_p": inference["top_p"],
        "max_completion_tokens": inference["max_tokens"],
        "seed": inference["seed"],
        "reasoning": {"effort": REASONING_EFFORT},
        "stream": False,
        "n": 1,
    }


def custom_id(spec, repeat, task):
    """Stable, opaque correlation ID; callers never trust result order."""
    require(repeat == 1 and task["key"] in {item["key"] for item in spec["tasks"]},
            "Task is not bound to this round")
    return fingerprint({"identity_sha256": fingerprint(spec), "repeat": repeat,
                        "task": task["key"], "request_sha256": task["request_sha256"]})


def submission(spec, tasks, dataset_root, identity):
    """Build the complete one-batch request from the identity-bound safe tasks."""
    require(spec["repeats"] == 1, "OpenRouter publication protocol requires exactly one round")
    require(identity == adapter_identity(identity["image_commit"]), "Invalid OpenRouter adapter identity")
    locations = image_locations(dataset_root)
    by_key = {task.key: task for task in tasks}
    require(set(by_key) == {item["key"] for item in spec["tasks"]}, "Task set differs from run identity")
    requests, custom_ids = [], {}
    for task in spec["tasks"]:
        safe = by_key[task["key"]]
        cid = custom_id(spec, 1, task)
        require(cid not in custom_ids, "Duplicate custom_id")
        custom_ids[cid] = task["key"]
        requests.append({
            "custom_id": cid,
            "body": request_body(outbound_messages(safe, locations, identity["image_commit"]),
                                 spec["inference"]),
        })
    payload = {
        "endpoint": ENDPOINT,
        "model": MODEL_ID,
        "provider": deepcopy(identity["provider"]),
        "requests": requests,
    }
    return payload, custom_ids


def response_from_row(row, requested_task, *, accept_model=None):
    """Return a validated benchmark Response or raise ResultTechnicalError.

    Transport/service failures stay technical.  A valid assistant answer is
    returned even if its content is malformed: the benchmark parser, not this
    function, makes the terminal model-quality decision.
    """
    try:
        require(isinstance(row, dict) and isinstance(row.get("custom_id"), str), "Invalid result row")
        if row.get("error") is not None:
            raise ResultTechnicalError("Batch row reports an error")
        response = row.get("response")
        require(isinstance(response, dict) and type(response.get("status_code")) is int,
                "Missing provider response")
        status = response["status_code"]
        if not 200 <= status <= 299:
            raise ResultTechnicalError("Provider returned a non-success HTTP status")
        body = response.get("body")
        require(isinstance(body, dict) and body.get("error") is None, "Provider response error")
        require((expected_model if accept_model is None else accept_model)(body.get("model")),
                "Unexpected response model")
        choices = body.get("choices")
        require(isinstance(choices, list) and len(choices) == 1, "Expected one choice")
        choice = choices[0]
        require(isinstance(choice, dict), "Invalid choice")
        message = choice.get("message")
        require(isinstance(message, dict) and message.get("role") == "assistant", "Invalid assistant message")
        finish = choice.get("finish_reason")
        refused = message.get("refusal")
        require(refused is None or isinstance(refused, str), "Invalid refusal")
        reasoning = message.get("reasoning_content")
        if reasoning is None:
            reasoning = message.get("reasoning")
        require(reasoning is None or isinstance(reasoning, str), "Invalid reasoning content")
        content = message.get("content")
        if finish in ("tool_calls", "function_call"):
            return ex.Response(None, raw_message=message, raw_finish_reason=finish)
        require(finish in ("stop", "length", "content_filter") and
                (content is None or isinstance(content, str)), "Invalid completion envelope")
        require(requested_task in rt.TASK_KINDS, "Unknown task")
        return ex.Response(content, finish_reason=finish, refused=bool(refused),
                           reasoning_content=reasoning, raw_message=message,
                           raw_finish_reason=finish)
    except ResultTechnicalError:
        raise
    except (KeyError, IndexError, TypeError, ValueError, RecursionError):
        raise ResultTechnicalError("Malformed OpenRouter batch result") from None


def validate_stored_results(document, identity_sha256, batch_id, custom_ids, *, require_complete=True):
    """Recheck the raw results artifact before resumable ingestion or publication."""
    require(isinstance(document, dict) and document.get("schema") == "openrouter-batch-results-1" and
            document.get("identity_sha256") == identity_sha256 and document.get("batch_id") == batch_id and
            isinstance(document.get("results"), list), "Invalid stored OpenRouter results")
    seen = set()
    for row in document["results"]:
        require(isinstance(row, dict), "Invalid raw batch result")
        cid = row.get("custom_id")
        require(isinstance(cid, str) and cid in custom_ids and cid not in seen,
                "Unexpected, duplicate, or missing batch result")
        seen.add(cid)
    require(seen <= set(custom_ids), "Stored batch results contain unexpected rows")
    require(not require_complete or seen == set(custom_ids), "Stored batch results are incomplete")
    return document["results"]
