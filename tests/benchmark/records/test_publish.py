import copy
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PIL import Image

from benchmark._core import IntegrityError, atomic_json, fingerprint, sha256, strict_json
from benchmark.records import publish_run
from benchmark.reporting import metrics
from tests.benchmark.reporting.test_metrics import SyntheticRun, item


class PublishTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        Image.new("RGB", (2, 2), "gray").save(self.root / "image.png")
        self.run, self.report, self.documents = self.saved_run()
        self.results_root = self.root / "evaluation_results"

    def saved_run(self, *, dirty=False, incomplete=False, model="demo-model"):
        work = SyntheticRun(self.root, [item("d")])
        work.conditions.update(
            model={"name": model, "version": None, "endpoint_id": "local-vllm-demo"},
            git_commit="test-commit", git_dirty=dirty, repeats=3,
        )
        work.spec = metrics.make_scored_spec(work.inputs, first_set=work.first_set,
                                             second_set=work.second_set, **work.conditions)
        work.rows_identity = fingerprint(work.spec)
        work.rows = {repeat: {} for repeat in range(1, 4)}
        work.fill()
        if incomplete:
            work.put(3, "d", "clinical_only", status="technical_error")
        documents = work.documents()
        run = self.root / "work" / "synthetic-metrics" / work.rows_identity
        atomic_json(run / "run_manifest.json",
                    {"identity": work.spec, "identity_sha256": work.rows_identity})
        for repeat, document in documents.items():
            atomic_json(run / f"r{repeat}" / "results.json", document)
        report = {**work.report(), "schema": "benchmark-saved-report", "synthetic_only": False,
                  "formal_model_evaluation": True, "model": dict(work.spec["model"])}
        return run, report, documents

    def publish(self, run=None, report=None, **kwargs):
        options = {"channel": "cfff_api", "results_root": self.results_root}
        options.update(kwargs)
        with mock.patch("benchmark.records.publish.analyze_saved",
                        return_value=report or self.report) as analyze:
            result = publish_run("benchmark", "a" * 64, run or self.run, **options)
        self.assertTrue(analyze.called)
        return result

    def test_published_tree_and_round_reports_are_consistent(self):
        result = self.publish(batch="batch_1")
        self.assertEqual(result["batch"], "batch_1")
        batch = self.results_root / "cfff_api" / "demo-model" / "batch_1"
        self.assertEqual(strict_json((batch / "report.json").read_bytes()), self.report)
        self.assertEqual(strict_json((batch / "run_manifest.json").read_bytes()),
                         strict_json((self.run / "run_manifest.json").read_bytes()))
        self.assertTrue((batch / "report.json").read_text(encoding="utf-8").startswith("{\n  "))
        self.assertTrue((batch / "run_manifest.json").read_text(encoding="utf-8").startswith("{\n  "))
        self.assertEqual(set(self.report["rounds"]), {"1", "2", "3"})
        for repeat in range(1, 4):
            key = str(repeat)
            round_root = batch / f"round_{repeat}"
            document = strict_json((round_root / "results.json").read_bytes())
            self.assertEqual(document, self.documents[repeat])
            self.assertTrue((round_root / "results.json").read_text(encoding="utf-8").startswith("{\n  "))
            report = strict_json((round_root / "report.json").read_bytes())
            self.assertEqual(report["schema"], self.report["schema"])
            self.assertEqual(report["run_identity_sha256"], self.report["run_identity_sha256"])
            self.assertEqual(report["results_sha256"], fingerprint({repeat: document}))
            self.assertEqual(report["rounds"], {key: self.report["rounds"][key]})
            self.assertEqual(report["complete"], self.report["rounds"][key]["complete"])
            for name, metric in report["summary"].items():
                aggregate = self.report["summary"][name]
                self.assertEqual(metric["round_values"], {key: aggregate["round_values"][key]})
                self.assertEqual(metric["expected_rounds"], 1)
                self.assertEqual(metric["available_rounds"], int(aggregate["round_values"][key] is not None))
                self.assertEqual(metric["mean"], aggregate["round_values"][key])
                self.assertIsNone(metric["std_sample"])
                self.assertEqual(metric["range"], 0 if metric["mean"] is not None else None)

    def test_default_batch_appends_and_existing_batch_is_never_overwritten(self):
        self.assertEqual(self.publish()["batch"], "batch_1")
        before = (self.results_root / "cfff_api/demo-model/batch_1/report.json").read_bytes()
        changed = copy.deepcopy(self.report)
        changed["results_sha256"] = "b" * 64
        self.assertEqual(self.publish(report=changed)["batch"], "batch_2")
        self.assertEqual((self.results_root / "cfff_api/demo-model/batch_1/report.json").read_bytes(), before)
        with self.assertRaisesRegex(IntegrityError, "refusing to overwrite"):
            self.publish(batch="batch_1")
        self.assertEqual(list((self.results_root / "cfff_api/demo-model").glob(".publish-*")), [])

    def test_incomplete_dirty_and_synthetic_runs_are_not_published(self):
        incomplete_run, incomplete_report, _ = self.saved_run(incomplete=True)
        self.assertFalse(incomplete_report["complete"])
        with self.assertRaisesRegex(IntegrityError, "incomplete"):
            self.publish(run=incomplete_run, report=incomplete_report)
        dirty_run, dirty_report, _ = self.saved_run(dirty=True)
        with self.assertRaisesRegex(IntegrityError, "dirty Git worktree"):
            self.publish(run=dirty_run, report=dirty_report)
        synthetic = copy.deepcopy(self.report)
        synthetic["synthetic_only"] = True
        with self.assertRaisesRegex(IntegrityError, "Synthetic"):
            self.publish(report=synthetic)
        self.assertFalse(self.results_root.exists())

    def test_channel_model_and_batch_are_validated(self):
        for options, message in (
            ({"channel": "other"}, "channel"),
            ({"batch": "../batch_1"}, "batch"),
        ):
            with self.assertRaisesRegex(IntegrityError, message):
                self.publish(**options)
        bad = copy.deepcopy(self.report)
        bad["model"]["name"] = "../demo"
        with self.assertRaisesRegex(IntegrityError, "model differs"):
            self.publish(report=bad)
        unsafe_run, unsafe_report, _ = self.saved_run(model="../demo")
        with self.assertRaisesRegex(IntegrityError, "directory name"):
            self.publish(run=unsafe_run, report=unsafe_report)
        self.assertFalse(self.results_root.exists())

    def test_openrouter_single_round_publishes_raw_batch_evidence(self):
        from openrouter_batch_eval import runner as batch_runner
        from openrouter_batch_eval.transport import adapter_identity, submission

        work = SyntheticRun(self.root, [item("or")], repeats=1)
        work.conditions.update(
            model={"name": "gemini-4-hydrogen", "version": None, "endpoint_id": "openrouter-batch"},
            inference=dict(batch_runner.tr.INFERENCE), git_commit="test-commit", git_dirty=False)
        work.spec = metrics.make_scored_spec(work.inputs, first_set=work.first_set,
                                             second_set=work.second_set, **work.conditions)
        adapter = adapter_identity()
        work.spec["dataset_files"]["@openrouter/adapter"] = fingerprint(adapter)
        work.spec["dataset_files"].update(batch_runner.implementation_hashes())
        (self.root / "images").mkdir()
        (self.root / "images/case.png").write_bytes((self.root / "image.png").read_bytes())
        atomic_json(self.root / "MANIFEST.json", {
            "images/case.png": sha256((self.root / "images/case.png").read_bytes())})
        work.rows_identity = fingerprint(work.spec)
        work.rows = {1: {}}
        work.fill()
        documents = work.documents()
        run = self.root / "work" / "synthetic-metrics" / work.rows_identity
        atomic_json(run / "run_manifest.json",
                    {"identity": work.spec, "identity_sha256": work.rows_identity})
        atomic_json(run / "r1" / "results.json", documents[1])
        payload, custom_ids = submission(work.spec, work.inputs.tasks, self.root, adapter)
        evidence = [{"custom_id": cid} for cid in custom_ids]
        atomic_json(run / "openrouter_job.json", {
            "schema": "openrouter-batch-job-1", "identity_sha256": work.rows_identity,
            "batch_id": "batch-or-1", "adapter_identity": adapter,
            "request_sha256": fingerprint(payload),
            "result_sha256": fingerprint(evidence)})
        atomic_json(run / "r1" / "openrouter_results.json", {
            "schema": "openrouter-batch-results-1", "identity_sha256": work.rows_identity,
            "batch_id": "batch-or-1", "received_at": "synthetic-time", "results": evidence})
        report = {**work.report(), "schema": "benchmark-saved-report", "synthetic_only": False,
                  "formal_model_evaluation": True, "model": dict(work.spec["model"])}
        changed = copy.deepcopy(strict_json((run / "openrouter_job.json").read_bytes()))
        changed["request_sha256"] = "0" * 64
        atomic_json(run / "openrouter_job.json", changed)
        with mock.patch("benchmark.records.publish.analyze_saved", return_value=report), \
                mock.patch("benchmark.data.dataset.load_dataset", return_value=work):
            with self.assertRaisesRegex(IntegrityError, "request differs"):
                publish_run(self.root, "a" * 64, run, channel="openrouter_api",
                            results_root=self.results_root)
        atomic_json(run / "openrouter_job.json", {
            "schema": "openrouter-batch-job-1", "identity_sha256": work.rows_identity,
            "batch_id": "batch-or-1", "adapter_identity": adapter,
            "request_sha256": fingerprint(payload), "result_sha256": fingerprint(evidence)})
        with mock.patch("benchmark.records.publish.analyze_saved", return_value=report), \
                mock.patch("benchmark.data.dataset.load_dataset", return_value=work):
            result = publish_run(self.root, "a" * 64, run, channel="openrouter_api",
                                 batch="batch_1", results_root=self.results_root)
        self.assertEqual(result["rounds"], 1)
        target = self.results_root / "openrouter_api/gemini-4-hydrogen/batch_1"
        self.assertEqual(set(strict_json((target / "report.json").read_bytes())["rounds"]), {"1"})
        self.assertEqual(strict_json((target / "openrouter_job.json").read_bytes())["batch_id"], "batch-or-1")
        self.assertEqual(len(strict_json((target / "round_1/openrouter_results.json").read_bytes())["results"]), 3)
        with self.assertRaisesRegex(IntegrityError, "requires one round"):
            self.publish(run=run, report=report, channel="cfff_api")


if __name__ == "__main__":
    unittest.main()
