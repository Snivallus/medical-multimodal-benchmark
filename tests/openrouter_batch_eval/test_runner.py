from pathlib import Path
import tempfile
import unittest

from PIL import Image

from benchmark._core import atomic_json, fingerprint, load_json
from benchmark.evaluation.state import RunStore
from openrouter_batch_eval import runner as br
from openrouter_batch_eval import transport as tr
from openrouter_batch_eval.client import HTTPFailure
from tests.benchmark.reporting.test_metrics import SyntheticRun, item


class FakeClient:
    def __init__(self, *, pages=None, create_result=None, create_failure=False, metadata=None):
        self.calls = []
        self.pages = pages or {}
        self.create_result = create_result
        self.create_failure = create_failure
        self.metadata = metadata or {}

    def create_batch(self, payload):
        self.calls.append(("create", payload["model"], len(payload["requests"])))
        if self.create_failure:
            raise HTTPFailure()
        return 202, {}, self.create_result

    def get_results(self, batch_id, *, cursor=None, limit=500):
        self.calls.append(("results", batch_id, cursor))
        return self.pages[cursor]

    def get_batch(self, batch_id):
        self.calls.append(("get", batch_id))
        return 200, {}, self.metadata


class BatchRunnerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.work = SyntheticRun(self.root, [item("d")], modes=["clinical_only"], repeats=1)
        self.spec = self.work.spec
        self.identity = fingerprint({"test": True})
        self.payload = {"model": tr.MODEL_ID, "requests": [{"custom_id": "x"}]}
        self.cid = tr.custom_id(self.spec, 1, self.spec["tasks"][0])
        self.success = {"id": "r", "custom_id": self.cid, "error": None,
                        "response": {"status_code": 200, "body": {
                            "model": tr.MODEL_VERSION,
                            "choices": [{"finish_reason": "stop", "message": {
                                "role": "assistant", "content": '{"selected":["A"],"reason":"合成"}'}}]}}}

    def test_submit_once_persists_intent_and_never_posts_a_second_time(self):
        client = FakeClient(create_result={"id": "batch-1", "status": "validating",
                                           "model": tr.MODEL_VERSION})
        job_path, intent_path = self.root / "job.json", self.root / "intent.json"
        job, created = br.submit_once(client, intent_path, job_path, self.identity, self.payload)
        self.assertTrue(created)
        self.assertEqual(job["batch_id"], "batch-1")
        self.assertEqual(len(client.calls), 1)
        job2, created2 = br.submit_once(client, intent_path, job_path, self.identity, self.payload)
        self.assertFalse(created2)
        self.assertEqual(job2["batch_id"], "batch-1")
        self.assertEqual(len(client.calls), 1)

    def test_lost_submission_response_is_ambiguous_and_is_not_retried(self):
        client = FakeClient(create_failure=True)
        job_path, intent_path = self.root / "job.json", self.root / "intent.json"
        with self.assertRaises(br.SubmissionBlocked):
            br.submit_once(client, intent_path, job_path, self.identity, self.payload)
        self.assertFalse(job_path.exists())
        self.assertEqual(load_json(intent_path)["state"], "ambiguous_transport_failure")
        with self.assertRaises(br.SubmissionBlocked):
            br.submit_once(client, intent_path, job_path, self.identity, self.payload)
        self.assertEqual(len(client.calls), 1)

    def test_completed_batch_is_collected_by_custom_id_across_pages_and_scored_once(self):
        client = FakeClient(pages={None: (200, {}, {"data": [], "has_more": True, "next_cursor": "p2"}),
                                   "p2": (200, {}, {"data": [self.success], "has_more": False,
                                                    "next_cursor": None})})
        path = self.root / "results.json"
        ids = {self.cid: self.spec["tasks"][0]["key"]}
        results = br._collect(client, path, self.identity, "batch-1", ids)
        self.assertEqual({r["custom_id"] for r in results}, {self.cid})
        self.assertEqual([c for c in client.calls if c[0] == "results"], [
            ("results", "batch-1", None), ("results", "batch-1", "p2")])
        store = RunStore(self.root / "work", self.spec, management=br.MANAGEMENT)
        br._ingest(store, self.spec, results, ids)
        self.assertTrue(store.progress()["complete"])
        before = fingerprint(store.rows[1])
        br._ingest(store, self.spec, results, ids)
        self.assertEqual(fingerprint(store.rows[1]), before)

    def test_transport_row_failure_is_technical_and_reingest_does_not_add_attempts(self):
        error_row = {"custom_id": self.cid, "error": {"message": "provider failed"}, "response": None}
        store = RunStore(self.root / "work", self.spec, management=br.MANAGEMENT)
        ids = {self.cid: self.spec["tasks"][0]["key"]}
        br._ingest(store, self.spec, [error_row], ids)
        row = store.rows[1][self.spec["tasks"][0]["key"]]
        self.assertEqual((row["status"], row["attempt"]), ("technical_error", 1))
        br._ingest(store, self.spec, [error_row], ids)
        row = store.rows[1][self.spec["tasks"][0]["key"]]
        self.assertEqual((row["status"], row["attempt"]), ("technical_error", 1))
        self.assertFalse(store.progress()["complete"])

    def test_retained_raw_results_are_validated_before_reingest(self):
        document = {"schema": "openrouter-batch-results-1", "identity_sha256": self.identity,
                    "batch_id": "batch-1", "received_at": "t", "results": [self.success]}
        id_path = self.root / "raw.json"
        atomic_json(id_path, document)
        client = FakeClient()
        rows = br._collect(client, id_path, self.identity, "batch-1", {self.cid: self.cid})
        self.assertEqual(len(rows), 1)
        self.assertFalse(client.calls)
        changed = dict(document, results=[])
        atomic_json(id_path, changed)
        with self.assertRaises(ValueError):
            br._collect(client, id_path, self.identity, "batch-1", {self.cid: self.cid})

    def test_smoke_retries_read_only_results_after_completed_becomes_visible(self):
        smoke_root = self.root / "smoke-root"
        smoke_root.mkdir()
        Image.new("RGB", (2, 2), "gray").save(smoke_root / "image.png")
        (smoke_root / "images").mkdir()
        (smoke_root / "images/case.png").write_bytes((smoke_root / "image.png").read_bytes())
        atomic_json(smoke_root / "MANIFEST.json", {"images/case.png": br.tr.sha256(
            (smoke_root / "images/case.png").read_bytes())})
        work = SyntheticRun(smoke_root, [item("d")], modes=["clinical_only", "clinical_image"],
                            repeats=1)
        work.conditions["inference"] = dict(br.tr.INFERENCE)
        work.spec = br.metrics.make_scored_spec(
            work.inputs, first_set=work.first_set, second_set=work.second_set, **work.conditions)

        class DelayedClient:
            def __init__(self):
                self.created = 0
                self.result_calls = 0
                self.requests = []

            def create_batch(self, payload):
                self.created += 1
                self.requests = payload["requests"]
                return 202, {}, {"id": "batch-smoke", "status": "validating"}

            def get_results(self, batch_id, *, cursor=None, limit=500):
                self.result_calls += 1
                if self.result_calls == 1:
                    return 200, {}, {"data": [], "has_more": False, "next_cursor": None}
                rows = [{"id": "row", "custom_id": request["custom_id"], "error": None,
                         "response": {"status_code": 200, "body": {
                             "model": br.tr.MODEL_ID,
                             "choices": [{"finish_reason": "stop", "message": {
                                 "role": "assistant", "content": '{"selected":["A"],"reason":"合成"}'}}]}}}
                        for request in self.requests]
                return 200, {}, {"data": rows, "has_more": False, "next_cursor": None}

            def get_batch(self, batch_id):
                return 200, {}, {"id": "batch-smoke", "status": "completed"}

        client = DelayedClient()
        result = br.smoke_submit(
            client, self.root / "smoke-output", work, smoke_root, br.tr.adapter_identity(),
            poll_interval=0.01, wait_seconds=2, sleep=lambda _: None)
        self.assertEqual(result["status"], "collected")
        self.assertEqual(client.created, 1)
        self.assertEqual(client.result_calls, 2)
        self.assertEqual({entry["kind"] for entry in result["parsed"]}, {"text", "image"})
        self.assertTrue((self.root / "smoke-output/smoke_results.json").exists())


if __name__ == "__main__":
    unittest.main()
