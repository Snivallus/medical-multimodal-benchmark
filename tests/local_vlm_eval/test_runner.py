from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

from local_vlm_eval import MODEL_SOURCES, MODELS
from local_vlm_eval import runner


class ConfigurationTest(unittest.TestCase):
    def args(self, *extra):
        return runner.parser().parse_args([
            "--manifest-sha256", "a" * 64, "--model-root", "/models", "--vllm-python", "/venv/bin/python",
            *extra,
        ])

    def test_eight_local_models_sources_and_formal_defaults(self):
        expected = [
            "gemma-4-e4b", "qwen3-vl-8b", "internvl3.5-8b", "glm-4.1v-9b-thinking",
            "glm-4.6v-flash", "internvl3.5-20b-a4b", "gemma-4-26b-a4b", "qwen3-vl-30b-a3b",
        ]
        self.assertEqual(list(MODELS), expected)
        self.assertEqual(list(MODEL_SOURCES), expected)
        self.assertEqual(runner.DEFAULT_MODELS, ",".join(expected))
        self.assertEqual(self.args().repeats, 3)
        self.assertEqual(self.args().max_tokens, 16384)
        self.assertEqual(self.args().workers, 1)
        self.assertEqual(self.args().model_root, "/models")
        self.assertEqual(self.args().gpus, "0")
        self.assertIsNone(self.args().encoder_cache_size)
        self.assertIsNone(self.args().max_num_batched_tokens)
        self.assertEqual(self.args().tensor_parallel_size, 1)
        self.assertEqual(MODELS["glm-4.1v-9b-thinking"]["max_pixels"], 2500000)
        self.assertEqual(MODELS["glm-4.6v-flash"]["max_pixels"], 2500000)
        self.assertIsNone(MODELS["qwen3-vl-8b"]["max_pixels"])
        self.assertEqual(MODELS["glm-4.1v-9b-thinking"]["reasoning_parser"], "glm45")
        self.assertEqual(MODELS["glm-4.6v-flash"]["reasoning_parser"], "glm45")
        self.assertIsNone(MODELS["qwen3-vl-8b"]["reasoning_parser"])
        self.assertEqual(MODELS["gemma-4-e4b"]["mm_limits"],
                         {"image": 4, "video": 0, "audio": 0})
        self.assertEqual(MODELS["qwen3-vl-8b"]["mm_limits"], {"image": 4, "video": 0})

    def test_model_root_has_no_obsolete_medbench_suffix_by_default(self):
        args = runner.parser().parse_args(["--manifest-sha256", "a" * 64])
        self.assertEqual(args.model_root, "models")

    def test_source_pins_feed_client_endpoint_identity(self):
        args = self.args()
        args.gpu_ids = ["0"]
        for name in MODELS:
            command, _ = runner.client_command(name, args, 8123)
            revision = MODEL_SOURCES[name]["revision"]
            self.assertEqual(command[command.index("--model") + 1], name)
            self.assertEqual(command[command.index("--model-version") + 1], name)
            self.assertEqual(command[command.index("--endpoint-id") + 1],
                             f"local-vllm-{name}-{revision[:12]}")

    def test_server_arguments_preserve_model_specific_settings(self):
        args = self.args("--gpus", "0,1", "--tensor-parallel-size", "2", "--enforce-eager")
        args.gpu_ids = ["0", "1"]
        gemma = runner.server_command("gemma-4-e4b", "/models/gemma", args)
        self.assertNotIn("--trust-remote-code", gemma)
        self.assertIn("--tensor-parallel-size", gemma)
        self.assertIn("--enforce-eager", gemma)
        self.assertIn('{"image":4,"video":0,"audio":0}', gemma)
        self.assertNotIn("--reasoning-parser", gemma)
        internvl = runner.server_command("internvl3.5-8b", "/models/internvl", args)
        self.assertIn("--trust-remote-code", internvl)
        self.assertIn('{"image":4,"video":0}', internvl)
        glm = runner.server_command("glm-4.1v-9b-thinking", "/models/glm", args)
        self.assertIn("--reasoning-parser", glm)
        self.assertEqual(glm[glm.index("--reasoning-parser") + 1], "glm45")
        glm_flash = runner.server_command("glm-4.6v-flash", "/models/glm46", args)
        self.assertEqual(glm_flash[glm_flash.index("--reasoning-parser") + 1], "glm45")

    def test_client_uses_local_endpoint_same_schema_and_model_specific_pixels(self):
        args = self.args("--gpus", "0,1", "--tensor-parallel-size", "2", "--workers", "16")
        args.gpu_ids = ["0", "1"]
        for name in MODELS:
            command, experiment = runner.client_command(name, args, 8123)
            self.assertRegex(experiment, r"^[A-Za-z0-9_-]{1,80}$")
            self.assertEqual(command[command.index("--set") + 1], "all")
            self.assertEqual(command[command.index("--repeats") + 1], "3")
            self.assertEqual(command[command.index("--workers") + 1], "16")
            self.assertEqual(command[command.index("--base-url") + 1], "http://127.0.0.1:8123/v1")
            self.assertIn("--allow-insecure-http", command)
            self.assertEqual(command[command.index("--api-key-env") + 1], "LOCAL_VLM_API_KEY")
            self.assertEqual(command[command.index("--model-version") + 1], name)
            if name in ("glm-4.1v-9b-thinking", "glm-4.6v-flash"):
                self.assertEqual(command[command.index("--max-pixels") + 1], "2500000")
            else:
                self.assertNotIn("--max-pixels", command)

    def test_workers_and_batch_sequence_are_bounded(self):
        args = self.args("--gpus", "0", "--workers", "4", "--max-num-seqs", "2")
        args.gpu_ids = ["0"]
        with self.assertRaisesRegex(ValueError, "at least workers"):
            runner.run_models(args)
        args = self.args("--gpus", "0", "--workers", "16", "--max-num-seqs", "32")
        args.gpu_ids = ["0"]
        command = runner.server_command("qwen3-vl-8b", "/models/qwen", args)
        self.assertEqual(command[command.index("--max-num-seqs") + 1], "32")

    def test_explicit_encoder_cache_size_is_forwarded_to_server_command(self):
        args = self.args("--encoder-cache-size", "0")
        args.gpu_ids = ["0"]
        with self.assertRaisesRegex(ValueError, "encoder cache size"):
            runner.run_models(args)
        args = self.args("--max-num-batched-tokens", "0")
        args.gpu_ids = ["0"]
        with self.assertRaisesRegex(ValueError, "max num batched tokens"):
            runner.run_models(args)
        args = self.args("--encoder-cache-size", "16384", "--max-num-batched-tokens", "16384")
        command = runner.server_command("internvl3.5-20b-a4b", "/models/internvl20", args)
        self.assertEqual(command[command.index("--encoder-cache-size") + 1], "16384")
        self.assertEqual(command[command.index("--max-num-batched-tokens") + 1], "16384")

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
        args = self.args("--models", "gemma-4-e4b,qwen3-vl-8b")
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
             mock.patch.object(runner, "served_model_ids", return_value=["gemma-4-e4b", "qwen3-vl-8b"]), \
             mock.patch.object(runner, "run_client", side_effect=lambda name, args, port, log: order.append((name, port)) or {"model": name}), \
             mock.patch.object(runner, "_terminate"):
            results = runner.run_models(args)
        self.assertEqual(order, ["gemma-4-e4b", ("gemma-4-e4b", 8003),
                                 "qwen3-vl-8b", ("qwen3-vl-8b", 8000)])
        self.assertEqual(len(results), 2)


if __name__ == "__main__":
    unittest.main()
