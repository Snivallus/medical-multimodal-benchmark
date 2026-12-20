import json
import unittest
from unittest import mock

from benchmark._core import IntegrityError, canonical
from benchmark.evaluation import (
    ChatTransport, Response, RetryableError, ServiceError, parse_response,
    parse_response_detailed,
)
from benchmark.evaluation import transport
from benchmark.evaluation.execution import response_artifact


class ResponseContractTest(unittest.TestCase):
    def test_tolerant_selection_and_claim_parsing(self):
        self.assertEqual(parse_response_detailed(
            Response('{"selected":["C","A"],"reason":"合成理由"}'), "first_set"),
            ("success", ["A", "C"], "strict"))
        self.assertEqual(parse_response_detailed(
            Response('{"selected":["A"],"reason":"x","extra":1}'), "first_set"),
            ("success", ["A"], "normalized"))
        self.assertEqual(parse_response_detailed(
            Response('{"selected":"A,C","reason":"x"}'), "first_set"),
            ("success", ["A", "C"], "normalized"))
        self.assertEqual(parse_response_detailed(
            Response('{"selected":["a"],"reason":"x"}'), "first_set"),
            ("success", ["A"], "normalized"))
        self.assertEqual(parse_response_detailed(
            Response('{"answer":["A"],"reason":"x"}'), "first_set"),
            ("success", ["A"], "normalized"))
        self.assertEqual(parse_response_detailed(
            Response('{"selected":[1,3],"reason":"x"}'), "first_set"),
            ("success", ["A", "C"], "normalized"))
        self.assertEqual(parse_response_detailed(
            Response('{"selected":[],"reason":"x"}'), "first_set"),
            ("success", [], "normalized"))
        self.assertEqual(parse_response_detailed(
            Response('{"selected":["A"]}'), "first_set"),
            ("success", ["A"], "normalized"))
        self.assertEqual(parse_response_detailed(
            Response('```json\n{"selected":["A"],"reason":"x"}\n```'), "first_set"),
            ("success", ["A"], "normalized"))
        self.assertEqual(parse_response_detailed(
            Response('<answer>{"selected":["A"],"reason":"x"}'), "first_set"),
            ("success", ["A"], "normalized"))
        self.assertEqual(parse_response_detailed(
            Response('答案是 {"selected":["B"],"reason":"x"}'), "first_set"),
            ("success", ["B"], "extracted"))
        self.assertEqual(parse_response_detailed(Response("A,C"), "first_set"),
                         ("success", ["A", "C"], "bare"))
        self.assertEqual(parse_response_detailed(Response("正确答案是A和C"), "first_set"),
                         ("success", ["A", "C"], "bare"))
        self.assertEqual(parse_response_detailed(Response('["A","C"]'), "first_set"),
                         ("success", ["A", "C"], "bare"))
        self.assertEqual(parse_response_detailed(Response('{"verdict":"B","why":"合成理由"}'), "second_set"),
                         ("success", "反驳", "strict"))
        self.assertEqual(parse_response_detailed(Response('{"verdict":"b","why":"合成理由"}'), "second_set"),
                         ("success", "反驳", "normalized"))
        self.assertEqual(parse_response_detailed(Response('{"answer":"B","why":"x"}'), "second_set"),
                         ("success", "反驳", "normalized"))
        self.assertEqual(parse_response_detailed(Response('{"verdict":"证据不足","why":"x"}'), "second_set"),
                         ("success", "信息不足", "normalized"))
        self.assertEqual(parse_response_detailed(Response("B：反驳"), "second_set"),
                         ("success", "反驳", "bare"))
        self.assertEqual(parse_response_detailed(Response("A = 支持"), "second_set"),
                         ("success", "支持", "bare"))
        self.assertEqual(parse_response_detailed(Response("该主张被反驳"), "second_set"),
                         ("success", "反驳", "bare"))
        for bad in ('{"selected":["A","A"],"reason":"x"}',
                    "not json",
                    '{"selected":["A"],"reason":"x"} {"selected":["B"],"reason":"y"}'):
            self.assertEqual(parse_response(Response(bad), "first_set"), ("parse_error", None))
        self.assertEqual(parse_response(Response('{"verdict":"D","why":"x"}'), "second_set"),
                         ("parse_error", None))
        self.assertEqual(parse_response(Response("{", finish_reason="length"), "first_set"),
                         ("truncated_unparseable", None))
        self.assertEqual(parse_response(Response(None, refused=True), "second_set"), ("refusal", None))
        self.assertEqual(parse_response(Response(None, finish_reason="content_filter"), "second_set"),
                         ("refusal", None))
        self.assertEqual(parse_response_detailed(Response("", reasoning_content='{"verdict":"A","why":"x"}'),
                                                 "second_set"),
                         ("success", "支持", "reasoning"))

    def test_raw_artifact_retains_message_and_reasoning(self):
        raw = response_artifact(Response(
            '<answer>{"selected":["A"],"reason":"x"}',
            raw_message={"role": "assistant", "content": "<answer>...",
                         "reasoning_content": "思考"},
            raw_finish_reason="stop"))
        self.assertEqual(raw["message"]["content"], "<answer>...")
        self.assertEqual(raw["message"]["reasoning_content"], "思考")
        self.assertEqual(raw["finish_reason"], "stop")
        self.assertFalse(raw["refused"])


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
                    "model": "demo-model", "choices": [{"message": {"role": "assistant", "content": "ok",
                                                                    "reasoning_content": "思考"},
                                                        "finish_reason": "stop"}],
                }).encode("utf-8")
        with mock.patch.object(transport.http.client, "HTTPSConnection", FakeOk):
            result = adapter(messages, model=model, inference=inference, timeout_s=3)
        self.assertEqual(result.content, "ok")
        self.assertEqual(result.reasoning_content, "思考")
        self.assertEqual(result.raw_message["reasoning_content"], "思考")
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
