from pathlib import Path
import shutil
import tempfile
import unittest

from PIL import Image

from benchmark._core import fingerprint, sha256
from benchmark.evaluation import execution as ex
from benchmark.reporting import metrics
from openrouter_batch_eval import transport as tr
from tests.benchmark.reporting.test_metrics import SyntheticRun, item


COMMIT = tr.IMAGE_COMMIT


class TransportTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        Image.new("RGB", (2, 2), "gray").save(self.root / "image.png")
        (self.root / "images").mkdir()
        shutil.copyfile(self.root / "image.png", self.root / "images/case.png")
        self.manifest = {"images/case.png": sha256((self.root / "images/case.png").read_bytes())}
        self.record = item("d")
        self.work = SyntheticRun(self.root, [self.record], modes=["clinical_only", "clinical_image"],
                                 repeats=1)
        self.work.conditions["inference"] = dict(tr.INFERENCE)
        self.work.spec = metrics.make_scored_spec(
            self.work.inputs, first_set=self.work.first_set, second_set=self.work.second_set,
            **self.work.conditions)

    def submission(self):
        # SyntheticRun normally uses a synthetic frozen-file map; image_locations checks this manifest.
        from benchmark._core import atomic_json
        atomic_json(self.root / "MANIFEST.json", self.manifest)
        return tr.submission(self.work.spec, self.work.inputs.tasks, self.root,
                             tr.adapter_identity(COMMIT))

    def test_projection_uses_pinned_public_urls_and_no_private_filename(self):
        payload, ids = self.submission()
        self.assertEqual(payload["model"], tr.MODEL_ID)
        self.assertEqual(payload["endpoint"], "/v1/chat/completions")
        self.assertEqual(payload["provider"], {"only": ["google-vertex"], "allow_fallbacks": False})
        self.assertEqual(len(payload["requests"]), 2)
        self.assertEqual(len(ids), 2)
        self.assertEqual(len(set(ids)), 2)
        text, image = sorted(payload["requests"],
                             key=lambda request: len(request["body"]["messages"][1]["content"]))
        self.assertEqual([part["type"] for part in text["body"]["messages"][1]["content"]], ["text"])
        self.assertEqual([part["type"] for part in image["body"]["messages"][1]["content"]],
                         ["text", "image_url"])
        self.assertNotIn("base64", str(payload).lower())
        url = image["body"]["messages"][1]["content"][1]["image_url"]["url"]
        self.assertEqual(url, tr.IMAGE_PREFIX.format(commit=COMMIT) + "images/case.png")
        self.assertTrue(url.startswith("https://raw.githubusercontent.com/"))
        for request in payload["requests"]:
            self.assertEqual(request["body"]["max_completion_tokens"], 8192)
            self.assertNotIn("max_tokens", request["body"])
            self.assertEqual(request["body"]["reasoning"], {"effort": "medium"})
            self.assertEqual(request["body"]["temperature"], 0)
            self.assertEqual(request["body"]["top_p"], 1)
            self.assertEqual(request["body"]["seed"], 0)

    def test_wrong_inference_and_unpinned_image_identity_are_rejected(self):
        payload, _ = self.submission()
        changed = dict(payload["requests"][0]["body"])
        with self.assertRaises(ValueError):
            tr.request_body(changed["messages"], {**tr.INFERENCE, "max_tokens": 65536})
        with self.assertRaises(ValueError):
            tr.adapter_identity("main")
        with self.assertRaises(ValueError):
            tr.adapter_identity("b" * 40)
        self.assertTrue(tr.expected_model("google/gemini-4-hydrogen-20261112"))
        self.assertFalse(tr.expected_model("google/another-model"))

    def row(self, cid, content='{"selected":["A"],"reason":"合成"}', *, finish="stop", model=None, error=None):
        return {"id": "r", "custom_id": cid, "error": error,
                "response": {"status_code": 200, "request_id": "q", "body": {
                    "id": "completion", "model": model or tr.MODEL_VERSION,
                    "choices": [{"index": 0, "finish_reason": finish, "message": {
                        "role": "assistant", "content": content,
                        "reasoning": "完整推理", "reasoning_details": [{"type": "reasoning.text", "text": "完整推理"}]}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5}},
                }}

    def test_response_keeps_raw_message_and_business_errors_remain_terminal(self):
        response = tr.response_from_row(self.row("x"), "first_set")
        self.assertEqual(ex.parse_response(response, "first_set"), ("success", ["A"]))
        artifact = ex.response_artifact(response)
        self.assertEqual(artifact["message"]["reasoning_details"], [{"type": "reasoning.text", "text": "完整推理"}])
        self.assertEqual(artifact["message"]["reasoning"], "完整推理")
        truncated = tr.response_from_row(self.row("x", "not-json", finish="length"), "first_set")
        self.assertEqual(ex.parse_response_detailed(truncated, "first_set"),
                         ("truncated_unparseable", None, None))
        self.assertEqual(ex.response_artifact(truncated)["finish_reason"], "length")

    def test_row_errors_are_technical_not_zero_scored_model_answers(self):
        for row in ({"custom_id": "x", "error": {"message": "provider failed"}},
                    {"custom_id": "x", "response": {"status_code": 503, "body": {}}},
                    self.row("x", model="google/another-model")):
            with self.assertRaises(tr.ResultTechnicalError):
                tr.response_from_row(row, "first_set")


if __name__ == "__main__":
    unittest.main()
