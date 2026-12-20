"""Explicit HTTPS Chat Completions adapter. Importing never reads credentials.

Only safe messages reach the wire. No dotenv, proxy discovery, redirects,
implicit retries, provider fallback, or response/error body logging.
"""

import copy
from dataclasses import dataclass
import http.client
from pathlib import Path
import socket
import ssl
import sys
from urllib.parse import urlsplit

from benchmark.evaluation import execution as ex
from benchmark.data import prepare as rt


class ServiceError(RuntimeError):
    """Non-retryable service/configuration/protocol error; message is redacted."""


def endpoint(base_url, *, allow_insecure_http=False):
    rt.require(isinstance(base_url, str) and base_url == base_url.strip() and
               not any(ord(c) < 33 or ord(c) > 126 for c in base_url) and
               "\\" not in base_url, "Invalid HTTPS endpoint")
    parsed = urlsplit(base_url)
    rt.require((parsed.scheme == "https" or
                (allow_insecure_http is True and parsed.scheme == "http")) and
               parsed.hostname and not parsed.username and
               not parsed.password and not parsed.query and not parsed.fragment and
               parsed.path.startswith("/") and not any(p in (".", "..") for p in parsed.path.split("/")),
               "Explicit HTTPS base URL required (plain HTTP requires explicit opt-in)")
    port = parsed.port if parsed.port is not None else (443 if parsed.scheme == "https" else 80)
    rt.require(1 <= port <= 65535, "Invalid HTTPS port")
    return parsed.hostname, port, parsed.path.rstrip("/") + "/chat/completions"


def adapter_identity(base_url, token_parameter, *, allow_insecure_http=False,
                     accepted_response_models=()):
    from benchmark.evaluation import simulation as offline

    host, port, path = endpoint(base_url, allow_insecure_http=allow_insecure_http)
    rt.require(token_parameter in ("max_tokens", "max_completion_tokens"), "Unknown token parameter")
    dependencies = (http.client, ssl, socket)
    identity = {"schema": "benchmark-https-chat-1", "endpoint_sha256": rt.fingerprint([host, port, path]),
            "token_parameter": token_parameter, "environment": offline.environment(),
            "openssl": ssl.OPENSSL_VERSION,
            "dependencies": {m.__name__: rt.sha256(Path(m.__file__).read_bytes()) for m in dependencies},
            "tls": "stdlib default trust; no proxy/redirect; HTTP/1.1; serial nonstreaming",
            "response_model": "must equal declared version, or requested name when version unavailable"}
    if accepted_response_models:
        rt.require(isinstance(accepted_response_models, (tuple, list)) and
                   all(isinstance(x, str) and x.strip() for x in accepted_response_models) and
                   len(set(accepted_response_models)) == len(accepted_response_models),
                   "Invalid accepted response model alias")
        identity["accepted_response_models"] = sorted(accepted_response_models)
    if allow_insecure_http is True:
        identity["schema"] = "benchmark-plain-http-chat-1"
        identity["tls"] = "NONE: explicit plain HTTP opt-in for a local/test CFFF endpoint; no proxy/redirect"
    return identity


def implementation_hashes():
    from benchmark.evaluation import simulation as offline

    return {"@code/" + Path(__file__).name: rt.sha256(Path(__file__).read_bytes()),
            "@loaded/" + Path(__file__).name: ex.loaded_implementation_hash(sys.modules[__name__]),
            "@code/" + Path(offline.__file__).name: rt.sha256(Path(offline.__file__).read_bytes()),
            "@loaded/" + Path(offline.__file__).name: offline.loaded_code_hash()}


def completion_response(raw, model, accepted_response_models=()):
    """Validate the provider envelope; malformed envelopes remain technical.

    Malformed model *content* is terminal parse_error, handled by parse_response.
    The response model is enforced to avoid silently mixing deployed versions.
    """
    try:
        data = ex.strict_json(raw)
        accepted_models = {model["version"] or model["name"], *accepted_response_models}
        rt.require(isinstance(data, dict) and "error" not in data and
                data.get("model") in accepted_models, "Invalid response model")
        choices = data["choices"]
        rt.require(isinstance(choices, list) and len(choices) == 1, "Expected one completion")
        choice = choices[0]
        message = choice["message"]
        rt.require(isinstance(message, dict) and message.get("role") == "assistant", "Invalid message")
        refused = message.get("refusal")
        rt.require(refused is None or isinstance(refused, str), "Invalid refusal")
        reasoning = message.get("reasoning_content")
        if reasoning is None:
            reasoning = message.get("reasoning")
        rt.require(reasoning is None or isinstance(reasoning, str), "Invalid reasoning content")
        finish = choice.get("finish_reason")
        # Unsupported tool calls are model output failures, never retried.
        if finish in ("tool_calls", "function_call"):
            return ex.Response(None, raw_message=message, raw_finish_reason=finish)
        content = message.get("content")
        rt.require(finish in ("stop", "length", "content_filter") and
                   (content is None or isinstance(content, str)), "Invalid completion envelope")
        return ex.Response(content, finish_reason=finish, refused=bool(refused),
                           reasoning_content=reasoning, raw_message=message,
                           raw_finish_reason=finish)
    except (KeyError, IndexError, TypeError, ValueError, RecursionError):
        raise ServiceError("Invalid service response") from None


@dataclass(frozen=True, repr=False)
class ChatTransport:
    """One attempt per call; caller owns retry scheduling and persistence."""

    _endpoint: tuple
    _api_key: str
    _identity_json: str
    _token_parameter: str
    _plain_http: bool
    _accepted_response_models: tuple

    def __init__(self, base_url, api_key, *, token_parameter="max_tokens", allow_insecure_http=False,
                 accepted_response_models=()):
        object.__setattr__(self, "_endpoint", endpoint(base_url, allow_insecure_http=allow_insecure_http))
        rt.require(isinstance(api_key, str) and api_key and
                   all(33 <= ord(c) <= 126 for c in api_key), "Invalid credential")
        object.__setattr__(self, "_api_key", api_key)
        object.__setattr__(self, "_identity_json", rt.canonical(
            adapter_identity(base_url, token_parameter, allow_insecure_http=allow_insecure_http,
                             accepted_response_models=accepted_response_models)))
        object.__setattr__(self, "_token_parameter", token_parameter)
        object.__setattr__(self, "_plain_http", allow_insecure_http is True)
        object.__setattr__(self, "_accepted_response_models", tuple(accepted_response_models))

    @property
    def identity(self):
        return ex.strict_json(self._identity_json)

    def __call__(self, messages, *, model, inference, timeout_s):
        rt.validate_inference(inference)
        rt.positive_int(timeout_s)
        payload = {"model": model["name"], "messages": copy.deepcopy(messages),
                   "temperature": inference["temperature"], "top_p": inference["top_p"],
                   self._token_parameter: inference["max_tokens"], "seed": inference["seed"],
                   "stream": False, "n": 1, "store": False}
        connection = None
        try:
            host, port, path = self._endpoint
            if self._plain_http:
                connection = http.client.HTTPConnection(host, port, timeout=timeout_s)
            else:
                connection = http.client.HTTPSConnection(host, port, timeout=timeout_s,
                                                         context=ssl.create_default_context())
            connection.request("POST", path, body=rt.canonical(payload).encode("utf8"),
                               headers={"Content-Type": "application/json", "Accept": "application/json",
                                        "Authorization": "Bearer " + self._api_key})
            response = connection.getresponse()
            if response.status in (408, 429) or 500 <= response.status <= 599:
                raise ex.RetryableError()  # No error body or headers persisted.
            if response.status != 200:
                raise ServiceError("Service rejected request")
            raw = response.read(8 * 1024 * 1024 + 1)
            if len(raw) > 8 * 1024 * 1024:
                raise ServiceError("Service response too large")
            return completion_response(raw, model, self._accepted_response_models)
        except ssl.SSLCertVerificationError:
            raise ServiceError("TLS verification failed") from None
        except (OSError, http.client.HTTPException):
            raise ex.RetryableError() from None
        finally:
            if connection is not None:
                try:
                    connection.close()
                except (OSError, http.client.HTTPException):
                    # A socket cleanup error must not discard a parsed response,
                    # resample a terminal answer, or replace a redacted exception.
                    pass
