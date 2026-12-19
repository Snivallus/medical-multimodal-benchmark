from contextlib import ExitStack
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from benchmark._core import IntegrityError, canonical
from benchmark.evaluation import (
    ChatTransport, Response, RetryableError, RunStore, ServiceError, execute_simulated, parse_response,
)
from benchmark.evaluation import simulation, transport
from tests.benchmark._fixtures import digest, text_dataset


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


class SimulationResumeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = text_dataset()
        cls.spec = simulation.make_spec(
            cls.data,
            scenario="success",
            experiment_id="resume-test",
            inference={"temperature": 0, "top_p": 1, "max_tokens": 16, "seed": 7},
            git_commit="test-working-tree",
            git_dirty=True,
            repeats=1,
        )

    def test_simulation_spec_uses_only_safe_task_identity_and_expected_tasks(self):
        self.assertEqual(len(self.spec["tasks"]), 799)
        self.assertEqual(self.spec["schema"], "benchmark-run")
        self.assertNotIn("dataset_version", self.spec)
        self.assertEqual(self.spec["model"]["endpoint_id"], "offline-simulation")
        blob = canonical(self.spec)
        self.assertNotIn("胸腰交界", blob)
        self.assertNotIn("https://m.iiyi.com", blob)
        self.assertNotIn("正确", blob)

    def test_technical_failure_resumes_only_pending_and_terminal_rows_are_immutable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            state = {"calls": 0}

            def flaky(messages, *, model, inference, timeout_s):
                state["calls"] += 1
                if state["calls"] == 1:
                    raise RetryableError()
                return Response('{"selected":["A"],"reason":"合成"}'
                                if "待核对主张" not in messages[1]["content"][0]["text"]
                                else '{"verdict":"A","why":"合成"}')

            management = {"workers": 1, "retries": 1, "timeout_s": 1}
            first = execute_simulated(root, self.spec, self.data.inputs.tasks, flaky, management=management)
            self.assertFalse(first["complete"])
            self.assertEqual((first["rounds"]["1"]["completed"], first["rounds"]["1"]["technical_failures"],
                              first["rounds"]["1"]["pending"]), (798, 1, 1))
            self.assertEqual(state["calls"], 799)

            resumed = execute_simulated(root, self.spec, self.data.inputs.tasks, flaky, management=management)
            self.assertTrue(resumed["complete"])
            self.assertEqual(state["calls"], 800)
            store = RunStore(root, self.spec, management=management)
            progress = store.progress()
            self.assertEqual(progress["rounds"]["1"]["completed"], 799)
            rows = store.rows[1]
            replaced = [row for row in rows.values() if row["attempt"] > 1]
            self.assertEqual(len(replaced), 1)
            self.assertEqual([event["status"] for event in replaced[0]["prior_attempts"]], ["technical_error"])
            self.assertEqual(sum(row["attempt"] == 1 for row in rows.values()), 798)

            # All rows are terminal now. A resume calls no transport and cannot
            # replace an accepted or rejected answer.
            def forbidden(*args, **kwargs):
                raise AssertionError("terminal rows must not be sampled again")

            again = execute_simulated(root, self.spec, self.data.inputs.tasks, forbidden, management=management)
            self.assertTrue(again["complete"])
            self.assertEqual(store.sha, RunStore(root, self.spec, management=management).sha)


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
