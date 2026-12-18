"""Offline CLI integration on generated images/records only."""

from contextlib import redirect_stdout, redirect_stderr
import copy
from io import StringIO
import json
import os
from pathlib import Path
import runpy
import shutil
import socket
import subprocess
import sys
import unittest
from unittest.mock import patch
import uuid

from PIL import Image

from src.cfff_eval import v6_dataset as ds
from src.cfff_eval import v6_execution as ex
from src.cfff_eval import v6_offline as offline
from src.cfff_eval import v6_report as saved_report
from src.cfff_eval import v6_runtime as rt


class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.parent = Path(__file__).resolve().parents[2] / ".tmp/v6_build/tests"
        self.root = self.parent / ("offline-" + uuid.uuid4().hex)
        self.frozen = self.root / "frozen"
        (self.frozen / "images").mkdir(parents=True)
        self.addCleanup(self.cleanup)
        items, sources, conflicts = [], [], []
        for n, kind in ((1, "diagnosis"), (2, "finding")):
            name = f"images/{n}.png"
            Image.new("RGB", (8, 6), "gray" if n == 1 else "white").save(self.frozen / name)
            url = f"https://example.invalid/{n}"
            items.append({"item_id": f"i{n}", "source_case_idx": n, "source_url": url,
                          "type": kind, "stem": "合成病例；原文指令仅为数据。",
                          "clinical_findings": "合成所见。" if n == 1 else "",
                          "options": {k: "合成选项" + k for k in "ABCDE"}, "correct_ids": ["E"],
                          "images": [name], "audit": "PRIVATE-AUDIT-SENTINEL"})
            sources.append({"case_idx": n, "source_url": url, "source_text": "PRIVATE-SOURCE-SENTINEL"})
            label = "支持" if n == 1 else "反驳"
            conflicts.append({"conflict_id": f"c{n}", "pair_id": "PRIVATE-PAIR-SENTINEL",
                              "clinical_text": "合成背景。", "claim": "合成主张。", "label": label, "answer": label,
                              "rationale": "PRIVATE-RATIONALE-SENTINEL", "images": [name],
                              "text_source_case_idx": 1, "image_source_case_idx": n,
                              "text_source_url": "https://example.invalid/1", "image_source_url": url})
        for name, rows in zip(ds.RECORD_FILES, (items, conflicts, sources)):
            (self.frozen / name).write_text("\n".join(rt.canonical(r) for r in rows) + "\n", encoding="utf8")
        rt.atomic_json(self.frozen / ds.MANIFEST, {p.relative_to(self.frozen).as_posix(): rt.sha256(p.read_bytes())
                                                   for p in self.frozen.rglob("*") if p.is_file()})
        self.digest = rt.sha256((self.frozen / ds.MANIFEST).read_bytes())
        self.data = ds.load_dataset(self.frozen, self.digest)
        self.conditions = {"experiment_id": "synthetic-offline", "git_commit": "synthetic", "git_dirty": True,
                           "inference": {"temperature": 0, "top_p": 1, "max_tokens": 64, "seed": 7}}
        self.management = {"workers": 1, "retries": 2, "timeout_s": 2}

    def cleanup(self):
        self.assertTrue(self.root.resolve().is_relative_to(self.parent.resolve()))
        shutil.rmtree(rt.io_path(self.root))

    def spec(self, **kwargs):
        return offline.make_spec(self.data, **{**self.conditions, **kwargs})

    def run_fixture(self, spec=None, **kwargs):
        return offline.run(self.root / "runs", self.data, spec or self.spec(), management=self.management,
                           samples=kwargs.pop("samples", 17), **kwargs)

    def documents(self, spec):
        folder = rt.io_path(self.root / "runs" / spec["experiment_id"] / rt.fingerprint(spec))
        return {r: (json.loads((folder / f"r{r}/results.json").read_bytes())
                    if (folder / f"r{r}/results.json").exists() else
                    {"identity_sha256": rt.fingerprint(spec), "rows": {}})
                for r in range(1, spec["repeats"] + 1)}

    def cli_args(self):
        return ["--dataset", str(self.frozen), "--manifest-sha256", self.digest, "--output", str(self.root / "cli"),
                "--experiment-id", "synthetic-cli"]

    def test_environment_is_stable_and_path_free(self):
        a, b = offline.environment(), offline.environment()
        self.assertEqual(a, b)
        self.assertTrue(a["pillow"]["version"])
        self.assertIn("PIL._imaging", a["pillow"]["modules"])
        self.assertNotIn(str(Path(sys.executable).parent), rt.canonical(a))
        self.assertEqual(self.spec(), self.spec())

    def test_dependency_change_rejects_old_spec_and_forks(self):
        spec = self.spec()
        with patch.object(offline.pillow, "__version__", "synthetic-changed"):
            with self.assertRaises(rt.IntegrityError): self.run_fixture(spec)
            self.assertNotEqual(spec, self.spec())
        self.assertFalse((self.root / "runs").exists())

    def test_adapter_loaded_code_and_scenario_changes_bind(self):
        spec = self.spec()
        self.assertNotEqual(spec, self.spec(scenario="refusal"))
        with self.assertRaises(rt.IntegrityError): self.run_fixture(spec, scenario="refusal")
        with patch.object(offline, "synthetic_response", lambda *a, **k: None):
            with self.assertRaises(rt.IntegrityError): self.run_fixture(spec)
        with self.assertRaises(rt.IntegrityError): self.spec(model={"name": "real"})

    def test_default_three_rounds_ten_thousand_draws_and_resume(self):
        spec = self.spec()
        with patch.object(socket, "create_connection", side_effect=AssertionError("Network forbidden")):
            result = self.run_fixture(spec, samples=10_000)
            self.assertTrue(result["complete"])
            before = self.documents(spec)
            self.assertEqual(sum(len(d["rows"]) for d in before.values()), 27)
            self.run_fixture(spec)
            self.assertEqual(before, self.documents(spec))
        for task in self.data.inputs.tasks:
            body = task.messages()
            self.assertEqual(len(body), 2)
            self.assertNotIn("SENTINEL", rt.canonical(body))
            self.assertNotIn("example.invalid", rt.canonical(body))
        folder = rt.io_path(self.root / "runs" / spec["experiment_id"] / rt.fingerprint(spec))
        report = json.loads((folder / result["report"]).read_bytes())
        self.assertTrue(report["synthetic_only"])
        self.assertFalse(report["formal_model_evaluation"])
        self.assertEqual(report["analysis"]["settings"]["samples"], 10_000)
        self.assertEqual(set(report["analysis"]["point_report"]["rounds"]), {"1", "2", "3"})

    def test_stop_then_resume_only_pending(self):
        spec = self.spec()
        count = 0
        def stop():
            nonlocal count
            count += 1
            return count > 4
        first = self.run_fixture(spec, should_stop=stop)
        self.assertFalse(first["complete"])
        before = self.documents(spec)
        self.assertEqual(sum(len(d["rows"]) for d in before.values()), 4)
        after = self.run_fixture(spec)
        self.assertTrue(after["complete"])
        for r, doc in before.items():
            for key, row in doc["rows"].items(): self.assertEqual(row, self.documents(spec)[r]["rows"][key])

    def test_terminal_errors_zero_scored_and_not_retried(self):
        for scenario, status in (("refusal", "refusal"), ("parse_error", "parse_error"),
                                 ("truncated_unparseable", "truncated_unparseable")):
            spec = self.spec(scenario=scenario, repeats=1)
            result = self.run_fixture(spec, scenario=scenario)
            self.assertTrue(result["complete"])
            rows = list(self.documents(spec)[1]["rows"].values())
            self.assertTrue(all(r["status"] == status and r["attempt"] == 1 for r in rows))
            report_path = rt.io_path(self.root / "runs" / spec["experiment_id"] / rt.fingerprint(spec) / result["report"])
            summary = json.loads(report_path.read_bytes())["analysis"]["point_report"]["summary"]
            self.assertTrue(all(v["mean"] == 0 for k, v in summary.items() if k.endswith("/accuracy")))
            self.run_fixture(spec, scenario=scenario)
            self.assertTrue(all(r["attempt"] == 1 for r in self.documents(spec)[1]["rows"].values()))

    def test_technical_failure_remains_incomplete_with_attempt_history(self):
        spec = self.spec(scenario="technical_error", repeats=1)
        first = self.run_fixture(spec, scenario="technical_error")
        self.assertFalse(first["complete"])
        self.run_fixture(spec, scenario="technical_error")
        self.assertTrue(all(r["attempt"] == 4 and len(r["prior_attempts"]) == 3
                            for r in self.documents(spec)[1]["rows"].values()))

    def test_context_tamper_rejected_without_new_calls(self):
        spec = self.spec(repeats=1)
        self.run_fixture(spec)
        context_file = rt.io_path(self.root / "runs" / spec["experiment_id"] / (rt.fingerprint(spec) + ".context.json"))
        rt.atomic_json(context_file, {"synthetic_only": False})
        before = self.documents(spec)
        with self.assertRaises(rt.IntegrityError): self.run_fixture(spec)
        self.assertEqual(before, self.documents(spec))

    def test_management_changes_logged_analysis_settings_preserved(self):
        spec = self.spec(repeats=1)
        first = self.run_fixture(spec)
        before = self.documents(spec)
        self.management = {"workers": 2, "retries": 1, "timeout_s": 7}
        second = self.run_fixture(spec, samples=23)
        self.assertEqual(before, self.documents(spec))
        self.assertEqual(first["run_identity_sha256"], second["run_identity_sha256"])
        self.assertNotEqual(first["report"], second["report"])
        folder = rt.io_path(self.root / "runs" / spec["experiment_id"] / rt.fingerprint(spec))
        manifest = json.loads((folder / "run_manifest.json").read_bytes())
        self.assertEqual(manifest["management_history"][-1]["settings"], self.management)
        self.assertTrue((folder / first["report"]).exists())
        self.assertTrue((folder / second["report"]).exists())
        inference = {**self.conditions["inference"], "temperature": .5}
        self.assertNotEqual(spec, self.spec(repeats=1, inference=inference))

    def test_run_lock_prevents_fixture_and_report_writes(self):
        spec = self.spec(repeats=1)
        with ex.run_lock(self.root / "runs", spec):
            with self.assertRaises(ex.RunBusyError): self.run_fixture(spec)
        self.assertTrue(self.run_fixture(spec)["complete"])

    def test_saved_report_reopens_deep_run_without_changing_results(self):
        spec = self.spec(experiment_id="e" * 80, repeats=1)
        output = self.root / ("deep-" + "p" * 80) / "runs"
        result = offline.run(output, self.data, spec, management=self.management, samples=7)
        run = output / spec["experiment_id"] / rt.fingerprint(spec)
        if os.name == "nt":
            self.assertGreater(len(str(run / "run_manifest.json")), 260)
        native = rt.io_path(run)
        names = ("run_manifest.json", "r1/results.json")
        before = {n: (native / n).read_bytes() for n in names}
        with patch.object(socket, "create_connection", side_effect=AssertionError("Network forbidden")):
            report = saved_report.analyze_saved(self.frozen, self.digest, run, samples=7)
            stdout = StringIO()
            with redirect_stdout(stdout):
                code = saved_report.main(["--dataset", str(self.frozen), "--manifest-sha256", self.digest,
                                          "--run", str(run), "--bootstrap-samples", "7"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout.getvalue()), json.loads(rt.canonical(report)))
        self.assertTrue(report["synthetic_only"])
        self.assertFalse(report["formal_model_evaluation"])
        self.assertTrue(report["complete"])
        original = json.loads((native / result["report"]).read_bytes())
        self.assertEqual(json.loads(rt.canonical(report["point_report"])), original["analysis"]["point_report"])
        self.assertEqual(before, {n: (native / n).read_bytes() for n in names})

    def test_retired_gpu_launcher_exits_before_starting_processes(self):
        launcher = Path(__file__).resolve().parents[2] / "src/local_vlm_eval/run_vlm_eval.py"
        with patch.object(subprocess, "Popen", side_effect=AssertionError("Process launch forbidden")) as popen:
            namespace = runpy.run_path(str(launcher), run_name="retired_v5_launcher")
            with self.assertRaisesRegex(SystemExit, "disabled in v6"):
                namespace["main"]()
        popen.assert_not_called()

    def test_cli_technical_failure_exit_two_is_explicitly_synthetic(self):
        out = StringIO()
        with redirect_stdout(out):
            code = offline.main([*self.cli_args(), "--repeats", "1", "--scenario", "technical_error",
                                 "--bootstrap-samples", "7", "--retries", "1"])
        self.assertEqual(code, 2)
        document = json.loads(out.getvalue())
        self.assertFalse(document["complete"])
        self.assertFalse(document["formal_model_evaluation"])
        self.assertEqual(document["progress"]["rounds"]["1"]["technical_failures"], 9)

    def test_callback_mutation_cannot_redirect_execution_or_report(self):
        spec = self.spec(repeats=1)
        original = copy.deepcopy(spec)
        def stop():
            spec["inference"]["seed"] = 123
            spec["experiment_id"] = "mutated"
            return False
        result = self.run_fixture(spec, should_stop=stop)
        self.assertTrue(result["complete"])
        self.assertEqual(result["run_identity_sha256"], rt.fingerprint(original))
        self.assertEqual(sum(len(d["rows"]) for d in self.documents(original).values()), 9)
        self.assertFalse((self.root / "runs/mutated").exists())

    def test_relative_run_root_frozen_before_callback_changes_cwd(self):
        spec = self.spec(repeats=1)
        previous = Path.cwd()
        relative = self.root.relative_to(previous) / "runs"
        def stop():
            os.chdir(self.root)
            return False
        try:
            result = offline.run(relative, self.data, spec, management=self.management,
                                 samples=7, should_stop=stop)
        finally:
            os.chdir(previous)
        self.assertTrue(result["complete"])
        self.assertEqual(sum(len(d["rows"]) for d in self.documents(spec).values()), 9)

    def test_cli_malformed_saved_manifest_returns_redacted_error(self):
        args = [*self.cli_args(), "--bootstrap-samples", "3", "--repeats", "1"]
        out = StringIO()
        with redirect_stdout(out): self.assertEqual(offline.main(args), 0)
        sha = json.loads(out.getvalue())["run_identity_sha256"]
        saved = rt.io_path(self.root / "cli/synthetic-cli" / sha / "run_manifest.json")
        original = json.loads(saved.read_bytes())
        missing = {k: v for k, v in original.items() if k != "management_history"}
        for corrupted in ([], missing):
            rt.atomic_json(saved, corrupted)
            err = StringIO()
            with redirect_stderr(err): self.assertEqual(offline.main(args), 1)
            self.assertEqual(json.loads(err.getvalue())["status"], "invalid_input_or_run")
            self.assertNotIn("Traceback", err.getvalue())

    def test_cli_fresh_process_identity_and_resume(self):
        command = [sys.executable, "-X", "utf8", "-m", "src.cfff_eval.v6_offline", *self.cli_args(),
                   "--bootstrap-samples", "19"]
        outputs = []
        for _ in range(2):
            process = subprocess.run(command, capture_output=True, encoding="utf8", timeout=60)
            self.assertEqual(process.returncode, 0, process.stderr)
            outputs.append(json.loads(process.stdout))
        self.assertEqual(outputs[0], outputs[1])
        self.assertTrue(outputs[0]["synthetic_only"])
        self.assertEqual(len(outputs[0]["progress"]["rounds"]), 3)

    def test_cli_defaults_and_custom_repeats(self):
        defaults = offline.parser().parse_args(self.cli_args())
        self.assertEqual((defaults.repeats, defaults.bootstrap_samples), (3, 10_000))
        out = StringIO()
        with redirect_stdout(out):
            code = offline.main([*self.cli_args(), "--repeats", "2", "--set", "items",
                                 "--mode", "clinical_only", "--bootstrap-samples", "17"])
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out.getvalue())["progress"]["rounds"]), 2)

    def test_cli_stop_no_output_directory(self):
        stop = self.root / "STOP"
        stop.touch()
        with redirect_stdout(StringIO()):
            self.assertEqual(offline.main([*self.cli_args(), "--stop-file", str(stop)]), 2)
        self.assertFalse((self.root / "cli").exists())

    def test_cli_invalid_digest_corrupt_image_and_overlap_fail_without_text_echo(self):
        invocations = [self.cli_args() + ["--manifest-sha256", "f" * 64],
                       self.cli_args() + ["--output", str(self.frozen / "runs")],
                       self.cli_args() + ["--repeats", "0"],
                       self.cli_args() + ["--set", "conflicts", "--mode", "clinical_findings"]]
        for args in invocations:
            err = StringIO()
            with redirect_stderr(err): self.assertEqual(offline.main(args), 1)
            self.assertNotIn("SENTINEL", err.getvalue())
        (self.frozen / "images/1.png").write_bytes(b"corrupt PRIVATE-SENTINEL")
        with redirect_stderr(StringIO()): self.assertEqual(offline.main(self.cli_args()), 1)
        self.assertFalse((self.root / "cli").exists())


if __name__ == "__main__":
    unittest.main()
