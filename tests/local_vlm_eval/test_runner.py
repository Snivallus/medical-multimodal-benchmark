from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from local_vlm_eval import MODELS
from local_vlm_eval import runner


class ConfigurationTest(unittest.TestCase):
    def args(self, *extra):
        return runner.parser().parse_args([
            "--manifest-sha256", "a" * 64, "--model-root", "/models", "--vllm-python", "/venv/bin/python",
            *extra,
        ])

    def test_three_local_models_and_old_baseline_defaults(self):
        self.assertEqual(set(MODELS),
                         {"qwen3-vl-8b-instruct", "internvl3.5-8b", "glm-4.1v-9b-thinking"})
        self.assertEqual(self.args().repeats, 3)
        self.assertEqual(self.args().max_tokens, 16384)
        self.assertEqual(MODELS["glm-4.1v-9b-thinking"]["max_pixels"], 2500000)
        self.assertIsNone(MODELS["qwen3-vl-8b-instruct"]["max_pixels"])

    def test_server_arguments_preserve_model_specific_settings(self):
        args = self.args("--gpus", "0,1", "--tensor-parallel-size", "2", "--enforce-eager")
        args.gpu_ids = ["0", "1"]
        qwen = runner.server_command("qwen3-vl-8b-instruct", "/models/qwen", args)
        self.assertNotIn("--trust-remote-code", qwen)
        self.assertIn("--tensor-parallel-size", qwen)
        self.assertIn("--enforce-eager", qwen)
        internvl = runner.server_command("internvl3.5-8b", "/models/internvl", args)
        self.assertIn("--trust-remote-code", internvl)
        self.assertIn('{"image": 4, "video": 0}', internvl)

    def test_client_uses_local_endpoint_same_schema_and_model_specific_pixels(self):
        args = self.args("--gpus", "0,1", "--tensor-parallel-size", "2")
        args.gpu_ids = ["0", "1"]
        for name in MODELS:
            command, experiment = runner.client_command(name, args, 8123)
            self.assertRegex(experiment, r"^[A-Za-z0-9_-]{1,80}$")
            self.assertEqual(command[command.index("--set") + 1], "all")
            self.assertEqual(command[command.index("--repeats") + 1], "3")
            self.assertEqual(command[command.index("--base-url") + 1], "http://127.0.0.1:8123/v1")
            self.assertIn("--allow-insecure-http", command)
            self.assertEqual(command[command.index("--api-key-env") + 1], "LOCAL_VLM_API_KEY")
            self.assertEqual(command[command.index("--model-version") + 1], name)
            if name == "glm-4.1v-9b-thinking":
                self.assertEqual(command[command.index("--max-pixels") + 1], "2500000")
            else:
                self.assertNotIn("--max-pixels", command)

    def test_weight_checks_and_parameter_validation(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(ValueError, "missing"):
                runner.check_model_weights(root / "missing")
            (root / "empty").mkdir()
            (root / "empty/model.safetensors").touch()
            with self.assertRaisesRegex(ValueError, "empty"):
                runner.check_model_weights(root / "empty")
            (root / "single").mkdir()
            (root / "single/model.safetensors").write_bytes(b"weights")
            self.assertEqual(runner.check_model_weights(root / "single"), "single")
        args = self.args("--gpus", "0,1", "--tensor-parallel-size", "1")
        args.gpu_ids = ["0", "1"]
        with self.assertRaisesRegex(ValueError, "gpu count"):
            runner.run_models(args)
        args = self.args("--models", "not-a-model")
        args.gpu_ids = ["0"]
        with self.assertRaisesRegex(ValueError, "unknown model"):
            runner.run_models(args)

    def test_models_are_served_sequentially_and_clients_use_matching_ports(self):
        args = self.args("--models", "qwen3-vl-8b-instruct,glm-4.1v-9b-thinking")
        args.gpu_ids = ["0"]
        args.vllm_python = sys.executable
        order = []
        class Process:
            pid = 1234
            def poll(self):
                return None
        with mock.patch.object(runner, "check_model_weights", return_value="single"), \
             mock.patch.object(runner, "port_is_free", return_value=True), \
             mock.patch.object(runner, "start_server", side_effect=lambda name, *rest: (order.append(name) or (Process(), mock.MagicMock()))), \
             mock.patch.object(runner, "wait_for_server"), \
             mock.patch.object(runner, "served_model_ids", return_value=["qwen3-vl-8b-instruct", "glm-4.1v-9b-thinking"]), \
             mock.patch.object(runner, "run_client", side_effect=lambda name, args, port, log: order.append((name, port)) or {"model": name}), \
             mock.patch.object(runner, "_terminate"):
            results = runner.run_models(args)
        self.assertEqual(order, ["qwen3-vl-8b-instruct", ("qwen3-vl-8b-instruct", 8000),
                                 "glm-4.1v-9b-thinking", ("glm-4.1v-9b-thinking", 8002)])
        self.assertEqual(len(results), 2)


if __name__ == "__main__":
    unittest.main()
