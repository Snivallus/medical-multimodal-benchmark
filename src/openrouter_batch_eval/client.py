"""Small stdlib-only OpenRouter Batch HTTPS client.

The caller owns all state transitions and submission decisions.  This client
performs exactly one HTTP exchange per call: no proxies, redirects, implicit
retries, logging, or automatic batch resubmission.
"""

from __future__ import annotations

import http.client
import json
import ssl
from urllib.parse import urlencode, urlsplit


class HTTPFailure(RuntimeError):
    """A response was not an HTTPS JSON response; no error body is retained here."""

    def __init__(self, status=None):
        super().__init__("OpenRouter HTTP exchange failed")
        self.status = status


class BatchHTTPClient:
    def __init__(self, batches_endpoint, api_key, *, timeout_s=60):
        parsed = urlsplit(batches_endpoint)
        if not (parsed.scheme == "https" and parsed.hostname and parsed.username is None and
                parsed.password is None and not parsed.query and not parsed.fragment and
                parsed.path == "/api/v1/batches"):
            raise ValueError("Expected https://openrouter.ai/api/v1/batches")
        if not isinstance(api_key, str) or not api_key or not all(33 <= ord(c) <= 126 for c in api_key):
            raise ValueError("Invalid OpenRouter credential")
        if type(timeout_s) is not int or timeout_s <= 0:
            raise ValueError("Invalid HTTP timeout")
        self._host = parsed.hostname
        self._port = parsed.port or 443
        self._base_path = parsed.path
        self._api_key = api_key
        self._timeout = timeout_s

    def __repr__(self):
        return "BatchHTTPClient(batches_endpoint=..., credential=redacted)"

    def _once(self, method, suffix, payload=None, query=None):
        path = self._base_path + suffix
        if query:
            path += "?" + urlencode(query)
        body = None if payload is None else json.dumps(
            payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
        headers = {"Authorization": "Bearer " + self._api_key, "Accept": "application/json"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        connection = None
        try:
            connection = http.client.HTTPSConnection(
                self._host, self._port, timeout=self._timeout, context=ssl.create_default_context())
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            raw = response.read(128 * 1024 * 1024 + 1)
            if len(raw) > 128 * 1024 * 1024:
                raise HTTPFailure(response.status)
            return response.status, {k.lower(): v for k, v in response.getheaders()}, raw
        except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
            raise HTTPFailure() from None
        finally:
            if connection is not None:
                try:
                    connection.close()
                except (OSError, http.client.HTTPException):
                    pass

    @staticmethod
    def _json(status, headers, raw):
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, TypeError):
            raise HTTPFailure(status) from None

    def create_batch(self, payload):
        status, headers, raw = self._once("POST", "", payload)
        return status, headers, self._json(status, headers, raw)

    def get_batch(self, batch_id):
        if not isinstance(batch_id, str) or not batch_id or "/" in batch_id or "?" in batch_id:
            raise ValueError("Invalid batch ID")
        status, headers, raw = self._once("GET", "/" + batch_id)
        return status, headers, self._json(status, headers, raw)

    def get_results(self, batch_id, *, cursor=None, limit=500):
        if not isinstance(batch_id, str) or not batch_id or "/" in batch_id or "?" in batch_id:
            raise ValueError("Invalid batch ID")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("Result page limit must be 1..1000")
        query = {"limit": limit}
        if cursor is not None:
            if not isinstance(cursor, str) or not cursor:
                raise ValueError("Invalid result cursor")
            query["cursor"] = cursor
        status, headers, raw = self._once("GET", "/" + batch_id + "/results", query=query)
        return status, headers, self._json(status, headers, raw)
