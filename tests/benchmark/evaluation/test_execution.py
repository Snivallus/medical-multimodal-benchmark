import json
import unittest
from unittest import mock

from benchmark._core import IntegrityError, canonical
from benchmark.evaluation import (
    ChatTransport, Response, RetryableError, ServiceError, parse_response,
)
from benchmark.evaluation import transport


class ResponseContractTest(unittest.TestCase):
    def test_strict_selection_and_claim_parsing(self):
        self.assertEqual(parse_response(Response('{"selected":["C","A"],"reason":"合成理由"}'), "first_set"),
                         ("success", ["A", "C"]))
        self.assertEqual(parse_response(Response('{"verdict":"B","why":"合成理由"}'), "second_set"),
                         ("success", "反驳"))
        for bad in ('{"selected":["A"],"reason":"x","extra":1}', '{"selected":[],"reason":"x"}',
                    '{"selected":["A","A"],"reason":"x"}', "not json"):
            self.assertEqual(parse_response(Response(bad), "first_set"), ("parse_error", None))
        self.assertEqual(parse_response(Response("{", finish_reason="length"), "first_set"),
                         ("truncated_unparseable", None))
        self.assertEqual(parse_response(Response(None, refused=True), "second_set"), ("refusal", None))
        self.assertEqual(parse_response(Response(None, finish_reason="content_filter"), "second_set"),
                         ("refusal", None))


class TransportContractTest(unittest.TestCase):
    def test_endpoint_validation_and_non_disclosure_of_credentials(self):
        with self.assertRaises(IntegrityError):
            ChatTransport("http://example.test/v1", "secret")
        with self.assertRaises(IntegrityError):
            ChatTransport("https://user:pass@example.test/v1", "secret")
        with self.assertRaises(IntegrityError):
            ChatTransport("https://example.test/v1?q=1", "secret")
        adapter = ChatTransport("https://example.test/v1", "local-secret-token")
        self.assertNotIn("local-secret-token", canonical(adapter.identity))

    def test_retryable_status_vs_non_retryable_status_and_model_envelope(self):
        created = {}

        class FakeResponse:
            status = 429
            def read(self, limit=-1):
                return b"{}"

        class FakeConnection:
            def __init__(self, host, port, timeout=None, context=None):
                created["connection"] = self
                self.response = FakeResponse()
            def request(self, method, path, body, headers):
                created["request"] = (method, path, json.loads(body), headers)
            def getresponse(self):
                return self.response
            def close(self):
                created["closed"] = True

        adapter = ChatTransport("https://api.example.test/v1", "local-secret-token")
        messages = [{"role": "system", "content": "x"}, {"role": "user", "content": [{"type": "text", "text": "x"}]}]
        inference = {"temperature": 0, "top_p": 1, "max_tokens": 16, "seed": 1}
        model = {"name": "demo-model", "version": None, "endpoint_id": "test-endpoint"}
        with mock.patch.object(transport.http.client, "HTTPSConnection", FakeConnection):
            with self.assertRaises(RetryableError):
                adapter(messages, model=model, inference=inference, timeout_s=3)
        self.assertEqual(created["request"][0], "POST")
        self.assertEqual(created["request"][1], "/v1/chat/completions")
        self.assertEqual(created["request"][2]["model"], "demo-model")
        self.assertEqual(created["request"][3]["Authorization"], "Bearer local-secret-token")
        self.assertTrue(created["closed"])

        class FakeOk(FakeConnection):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.response.status = 200
                self.response.read = lambda limit=-1: json.dumps({
                    "model": "demo-model", "choices": [{"message": {"role": "assistant", "content": "ok"},
                                                        "finish_reason": "stop"}],
                }).encode("utf-8")
        with mock.patch.object(transport.http.client, "HTTPSConnection", FakeOk):
            result = adapter(messages, model=model, inference=inference, timeout_s=3)
        self.assertEqual(result.content, "ok")
        self.assertFalse(result.refused)

        class FakeAuth(FakeConnection):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.response.status = 401
        with mock.patch.object(transport.http.client, "HTTPSConnection", FakeAuth):
            with self.assertRaises(ServiceError):
                adapter(messages, model=model, inference=inference, timeout_s=3)


if __name__ == "__main__":
    unittest.main()
