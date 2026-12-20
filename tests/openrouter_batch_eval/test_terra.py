import unittest

from benchmark._core import fingerprint
from benchmark.data import prepare as rt
from openrouter_batch_eval import terra
from openrouter_batch_eval import transport as shared


class TerraProtocolTest(unittest.TestCase):
    def test_fixed_effort_and_shared_output_budget_are_sent_with_supported_fields_only(self):
        body = terra.request_body([{"role": "user", "content": "test"}])
        self.assertEqual(body["reasoning"], {"effort": "medium"})
        self.assertEqual(body["max_tokens"], 16384)
        self.assertEqual(body["seed"], 0)
        self.assertFalse(body["stream"])
        self.assertEqual(body["n"], 1)
        self.assertNotIn("max_completion_tokens", body)
        self.assertNotIn("temperature", body)
        self.assertNotIn("top_p", body)
        self.assertNotIn("max_tokens", body["reasoning"])

    def test_identity_is_model_specific_and_inference_has_no_untransported_fields(self):
        identity = terra.adapter_identity()
        self.assertEqual(identity["model_id"], "openai/gpt-6.1-terra:batch")
        self.assertEqual(identity["provider"], {"only": ["openai"], "allow_fallbacks": False})
        self.assertEqual(identity["token_parameter"], "max_tokens")
        self.assertEqual(identity["reasoning"], {"effort": "medium"})
        self.assertEqual(terra.INFERENCE, {"max_tokens": 16384, "seed": 0})
        self.assertNotEqual(fingerprint(identity), fingerprint(shared.adapter_identity()))
        rt.validate_inference(terra.INFERENCE)
        with self.assertRaises(ValueError):
            terra.request_body([{"role": "user", "content": "test"}],
                               {**terra.INFERENCE, "max_tokens": 4096})

    def test_only_terra_aliases_and_successful_chat_envelopes_are_accepted(self):
        for model in ("openai/gpt-6.1-terra:batch", "openai/gpt-6.1-terra",
                      "openai/gpt-6.1-terra-20261026", "openai/gpt-6.1-terra-20261026:batch"):
            self.assertTrue(terra.expected_model(model))
        self.assertFalse(terra.expected_model("openai/gpt-6.1-terra-pro:batch"))
        self.assertFalse(terra.expected_model("google/gemini-4-hydrogen:batch"))
        row = {"id": "r", "custom_id": "cid", "error": None, "response": {"status_code": 200, "body": {
            "model": terra.MODEL_VERSION,
            "choices": [{"finish_reason": "stop", "message": {
                "role": "assistant", "content": '{"selected":["A"],"reason":"合成"}'}}]}}}
        response = terra.response_from_row(row, "first_set")
        self.assertEqual(terra.scored_row(response, "first_set")["status"], "success")
        bad = {**row, "response": {**row["response"], "body": {**row["response"]["body"],
                                                            "model": "openai/gpt-6.1-terra-pro:batch"}}}
        with self.assertRaises(shared.ResultTechnicalError):
            terra.response_from_row(bad, "first_set")


if __name__ == "__main__":
    unittest.main()
