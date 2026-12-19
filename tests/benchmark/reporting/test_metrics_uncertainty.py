from pathlib import Path
import tempfile
import unittest

from PIL import Image

from benchmark._core import canonical, fingerprint, strict_json
from benchmark.data.artifacts import FrozenInputs
from benchmark.data import prepare
from benchmark.reporting import metrics, uncertainty


def item(key, kind="diagnosis", gold=None):
    return {"item_id": key, "source_case_idx": key, "type": kind,
            "correct_ids": gold or ["A"], "stem": "合成病例。", "clinical_findings": "合成所见。",
            "options": {letter: "合成选项" + letter for letter in "ABCDE"}, "images": ["image.png"]}


def claim(key, label, group=None):
    return {"claim_id": key, "group_id": group, "label": label, "answer": label,
            "clinical_text": "合成病例。", "claim": "合成主张。", "images": ["image.png"],
            "text_source_case_idx": group or key, "image_source_case_idx": key}


class SyntheticRun:
    def __init__(self, root, first_set=(), second_set=(), repeats=None, modes=None):
        self.root = root
        self.first_set, self.second_set = list(first_set), list(second_set)
        tasks = []
        for kind, records in (("first_set", self.first_set), ("second_set", self.second_set)):
            for record in records:
                for mode in modes or prepare.MODES:
                    if mode == "clinical_findings" and (kind == "second_set" or record["type"] == "finding"):
                        continue
                    tasks.append(prepare.prepare_task(record, kind, mode, root))
        self.inputs = FrozenInputs(tuple(tasks), canonical({"synthetic": "a" * 64}))
        self.conditions = {
            "experiment_id": "synthetic-metrics",
            "model": {"name": "synthetic", "version": None, "endpoint_id": "offline-simulation"},
            "inference": {"temperature": 0, "top_p": 1, "max_tokens": 64, "seed": 7},
            "git_commit": "synthetic", "git_dirty": True,
        }
        if repeats is not None:
            self.conditions["repeats"] = repeats
        self.spec = metrics.make_scored_spec(self.inputs, first_set=self.first_set,
                                             second_set=self.second_set, **self.conditions)
        self.rows_identity = fingerprint(self.spec)
        self.rows = {r: {} for r in range(1, self.spec["repeats"] + 1)}

    def put(self, repeat, key, mode, prediction=None, status="success", kind="first_set"):
        task_key = canonical([kind, key, mode])
        task = next(task for task in self.spec["tasks"] if task["key"] == task_key)
        self.rows[repeat][task_key] = {
            "repeat": repeat, "key": task_key, "request_sha256": task["request_sha256"],
            "prediction": prediction, "status": status, "attempt": 1,
            "updated_at": "synthetic-time", "prior_attempts": [],
        }

    def fill(self):
        for repeat in self.rows:
            for task in self.spec["tasks"]:
                kind, key, mode = strict_json(task["key"])
                records = self.first_set if kind == "first_set" else self.second_set
                record = next(record for record in records
                              if record["item_id" if kind == "first_set" else "claim_id"] == key)
                self.put(repeat, key, mode, record["correct_ids"] if kind == "first_set" else record["label"], kind=kind)

    def documents(self):
        return {repeat: {"identity_sha256": self.rows_identity, "rows": rows}
                for repeat, rows in self.rows.items()}

    def report(self):
        return metrics.summarize_run(self.spec, self.documents(), first_set=self.first_set,
                                     second_set=self.second_set)


class MetricsOracleTest(unittest.TestCase):
    def test_exact_partial_credit_and_missing_class_macro_f1(self):
        self.assertEqual(metrics.selection_score(["A", "B"], ["B", "A"]), {"exact": 1, "partial": 1})
        self.assertEqual(metrics.selection_score(["A", "B"], ["A"]), {"exact": 0, "partial": 0.5})
        self.assertAlmostEqual(metrics.selection_score(["A", "B"], ["A", "C"])["partial"], 1 / 6)
        self.assertEqual(metrics.selection_score(["A"], list("ABCDE")), {"exact": 0, "partial": 0})
        with self.assertRaises(ValueError):
            metrics.selection_score(["A"], ["A", "A"])
        result = metrics.class_metrics([("支持", "支持"), ("支持", "信息不足"),
                                        ("反驳", "支持"), ("反驳", None)])
        self.assertEqual(result["covered_classes"], ["支持", "反驳"])
        self.assertIsNone(result["per_class"]["信息不足"]["f1"])
        self.assertEqual(result["per_class"]["信息不足"]["predicted"], 1)
        self.assertEqual(result["per_class"]["支持"]["precision"], 0.5)
        self.assertEqual(result["per_class"]["支持"]["recall"], 0.5)
        self.assertEqual(result["macro_f1"], 0.25)
        self.assertEqual(result["accuracy"], 0.25)
        self.assertEqual(result["confusion_matrix"]["反驳"]["invalid"], 1)
        self.assertIsNone(metrics.class_metrics([])["macro_f1"])


class RunMetricTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        Image.new("RGB", (3, 2), "gray").save(self.root / "image.png")

    def build(self, first_set=(), second_set=(), repeats=None, modes=None):
        return SyntheticRun(self.root, first_set, second_set, repeats, modes)

    def test_default_rounds_strata_and_paired_findings_scope(self):
        run = self.build([item("d"), item("f", "finding"), item("d2", gold=["A", "C"])])
        run.fill()
        run.put(1, "f", "clinical_image", ["B"])
        report = run.report()
        self.assertTrue(report["complete"])
        self.assertEqual(set(report["rounds"]), {"1", "2", "3"})
        block = report["rounds"]["1"]["first_set"]
        self.assertEqual(block["Diagnosis"]["modes"]["clinical_image"]["exact_accuracy"], 1)
        self.assertEqual(block["Finding"]["modes"]["clinical_image"]["exact_accuracy"], 0)
        self.assertFalse(block["Finding"]["modes"]["clinical_findings"]["applicable"])
        self.assertIsNone(block["Finding"]["paired"]["findings_gain_pp"]["value"])
        self.assertEqual(block["Diagnosis"]["modes"]["clinical_findings"]["scored"], 2)
        summary = report["summary"]["first_set/Overall/clinical_image/exact_accuracy"]
        self.assertEqual(summary["round_values"], {"1": 2 / 3, "2": 1, "3": 1})
        self.assertAlmostEqual(summary["range"], 1 / 3)

    def test_terminal_failures_zero_technical_and_unattempted_excluded(self):
        run = self.build([item(str(index)) for index in range(6)], repeats=1, modes=["clinical_image"])
        run.put(1, "0", "clinical_image", ["A"])
        for index, status in zip(range(1, 5), ("refusal", "parse_error", "truncated_unparseable", "technical_error")):
            run.put(1, str(index), "clinical_image", status=status)
        report = run.report()
        self.assertFalse(report["complete"])
        block = report["rounds"]["1"]["first_set"]["Overall"]["modes"]["clinical_image"]
        self.assertEqual((block["expected"], block["scored"], block["technical_failures"], block["unattempted"]),
                         (6, 4, 1, 1))
        self.assertEqual((block["exact_accuracy"], block["partial_credit"]), (0.25, 0.25))
        self.assertEqual(block["format_failure_rate"], 0.5)
        self.assertEqual(block["coverage"], 4 / 6)

    def test_group_accuracy_counts_complete_groups_and_excludes_incomplete_group(self):
        records = [claim("c1", "支持", "group-a"), claim("c2", "反驳", "group-a"),
                   claim("c3", "支持", "group-b"), claim("c4", "信息不足", "group-b"),
                   claim("solo", "支持")]
        run = self.build(second_set=records, repeats=1, modes=["clinical_image"])
        run.fill()
        run.put(1, "c1", "clinical_image", "信息不足", kind="second_set")
        block = run.report()["rounds"]["1"]["second_set"]["clinical_image"]
        self.assertEqual(block["accuracy"], 0.8)
        self.assertEqual(block["groups"]["standalone_records"], 1)
        self.assertEqual(block["groups"]["strata"]["all"],
                         {"expected_groups": 2, "scored_groups": 2, "excluded_incomplete_groups": 0,
                          "correct_groups": 1, "accuracy": 0.5})
        run.put(1, "c3", "clinical_image", status="technical_error", kind="second_set")
        block = run.report()["rounds"]["1"]["second_set"]["clinical_image"]
        self.assertEqual(block["groups"]["strata"]["all"]["scored_groups"], 1)
        self.assertEqual(block["groups"]["strata"]["all"]["excluded_incomplete_groups"], 1)


class UncertaintyTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        Image.new("RGB", (3, 2), "gray").save(self.root / "image.png")

    def test_seeded_group_bootstrap_reports_intervals_reuse_and_is_reproducible(self):
        records = [item("a"), item("b"), claim("c1", "支持", "group-a"), claim("c2", "反驳", "group-a"),
                   claim("solo", "信息不足")]
        run = SyntheticRun(self.root, records[:2], records[2:], repeats=2,
                           modes=["clinical_image", "clinical_only"])
        run.fill()
        # Three repeats are not needed: both rounds retain the same boundaries.
        documents = run.documents()
        first = uncertainty.analyze_run(run.spec, documents, first_set=run.first_set,
                                        second_set=run.second_set, samples=64, seed=11)
        second = uncertainty.analyze_run(run.spec, documents, first_set=run.first_set,
                                         second_set=run.second_set, samples=64, seed=11)
        self.assertEqual(first, second)
        self.assertTrue(first["complete"])
        item_interval = first["first_set"]["Overall"]["clinical_image_exact_accuracy"]
        self.assertEqual(item_interval["estimate"], 1)
        self.assertEqual(item_interval["ci95"], [1, 1])
        metrics_interval = first["second_set"]["clinical_image"]["metrics"]
        self.assertEqual(metrics_interval["accuracy"]["estimate"], 1)
        self.assertEqual(metrics_interval["macro_f1"]["estimate"], 1)
        self.assertEqual(metrics_interval["groups/all"]["estimate"], 1)
        self.assertEqual(first["source_reuse"]["analysis_units"], 2)
        self.assertEqual(first["source_reuse"]["role_reuse"]["text"]["used_sources"], 2)
        self.assertEqual(first["source_reuse"]["role_reuse"]["image"]["used_sources"], 3)


if __name__ == "__main__":
    unittest.main()
