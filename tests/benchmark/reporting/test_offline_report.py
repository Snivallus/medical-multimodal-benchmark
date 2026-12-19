from contextlib import redirect_stderr
import json
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from benchmark._core import IntegrityError, fingerprint
from benchmark.evaluation import simulation
from benchmark.reporting import analyze_saved
from benchmark.reporting import report
from tests.benchmark._fixtures import DATA, digest, text_dataset


class OfflineReportTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.output = Path(cls.temp.name) / "run-output"
        cls.data = text_dataset()
        cls.spec = simulation.make_spec(
            cls.data,
            scenario="success",
            experiment_id="offline-report-test",
            inference={"temperature": 0, "top_p": 1, "max_tokens": 16, "seed": 1},
            git_commit="test-working-tree", git_dirty=True, repeats=1,
        )
        cls.result = simulation.run(
            cls.output, cls.data, cls.spec, scenario="success",
            management={"workers": 1, "retries": 1, "timeout_s": 1}, samples=16, seed=1,
        )
        cls.run_dir = Path(cls.output) / cls.spec["experiment_id"] / fingerprint(cls.spec)
        cls.saved_path = next(cls.run_dir.glob("synthetic-*.json"))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_saved_offline_report_is_synthetic_complete_and_recomputable(self):
        self.assertTrue(self.result["complete"])
        self.assertTrue(self.result["synthetic_only"])
        saved = json.loads(self.saved_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["schema"], "benchmark-offline-report")
        self.assertTrue(saved["synthetic_only"])
        self.assertFalse(saved["formal_model_evaluation"])
        self.assertTrue(saved["analysis"]["complete"])
        self.assertEqual(saved["analysis"]["run_identity_sha256"], self.result["run_identity_sha256"])
        self.assertNotIn("dataset_version", saved["analysis"]["point_report"])
        self.assertEqual(saved["analysis"]["point_report"]["schema"], "benchmark-metrics")
        recomputed = analyze_saved(DATA, digest(), self.run_dir, samples=16, seed=1)
        self.assertEqual(recomputed["schema"], "benchmark-saved-report")
        self.assertTrue(recomputed["synthetic_only"])
        self.assertFalse(recomputed["formal_model_evaluation"])
        self.assertEqual(recomputed["analysis_identity_sha256"],
                         saved["analysis"]["analysis_identity_sha256"])
        self.assertEqual(recomputed["point_report"]["run_identity_sha256"],
                         self.result["run_identity_sha256"])
        self.assertEqual(recomputed["results_sha256"], saved["analysis"]["results_sha256"])
        with self.assertRaises(IntegrityError):
            analyze_saved(DATA, "0" * 64, self.run_dir, samples=1, seed=1)

    def test_report_argument_errors_use_input_error_exit_code(self):
        stderr = StringIO()
        with redirect_stderr(stderr), self.assertRaises(SystemExit) as raised:
            report.main(["--bootstrap-samples", "not-an-int"])
        self.assertEqual(raised.exception.code, 1)
        self.assertIn('"status":"invalid_arguments"', stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
