"""Synthetic metric oracles and integration; never read the patient dataset."""

import copy
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
import uuid

from PIL import Image

from src.cfff_eval import v6_execution as ex
from src.cfff_eval import v6_runtime as rt
from src.cfff_eval import v6_metrics as m


def item(key, kind="diagnosis", gold=None):
    return {"item_id": key, "source_case_idx": key, "type": kind,
            "correct_ids": gold or ["A"], "stem": "合成病例。", "clinical_findings": "合成所见。",
            "options": {k: "合成选项" + k for k in "ABCDE"}, "images": ["image.png"]}


def conflict(key, label, pair=None):
    return {"conflict_id": key, "pair_id": pair, "label": label, "answer": label,
            "clinical_text": "合成病例。", "claim": "合成主张。", "images": ["image.png"],
            "text_source_case_idx": pair or key, "image_source_case_idx": key}


class ScoringTests(unittest.TestCase):
    def test_exact_partial_penalty_and_all_five(self):
        self.assertEqual(m.selection_score(["A", "B"], ["B", "A"]), {"exact": 1, "partial": 1})
        self.assertEqual(m.selection_score(["A", "B"], ["A"]), {"exact": 0, "partial": .5})
        self.assertAlmostEqual(m.selection_score(["A", "B"], ["A", "C"])["partial"], 1/6)
        self.assertEqual(m.selection_score(["A"], ["C"])["partial"], 0)
        for gold in (["A"], ["A", "C"], ["B", "D", "E"]):
            self.assertEqual(m.selection_score(gold, list("ABCDE")), {"exact": 0, "partial": 0})

    def test_invalid_sets_are_not_silently_coerced(self):
        for bad in ([], ["A", "A"], ["AB"], "A", [True], ["F"]):
            with self.subTest(bad=bad), self.assertRaises(rt.IntegrityError):
                m.selection_score(["A"], bad)
        with self.assertRaises(rt.IntegrityError):
            m.selection_score(list("ABCD"), ["A"])

    def test_missing_class_f1_excluded_but_false_positive_penalizes_present_class(self):
        r = m.class_metrics([("支持", "支持"), ("支持", "信息不足"), ("反驳", "支持"), ("反驳", None)])
        self.assertEqual(r["covered_classes"], ["支持", "反驳"])
        self.assertIsNone(r["per_class"]["信息不足"]["f1"])
        self.assertEqual(r["per_class"]["信息不足"]["predicted"], 1)
        self.assertEqual(r["per_class"]["支持"]["precision"], .5)
        self.assertEqual(r["per_class"]["支持"]["recall"], .5)
        self.assertEqual(r["macro_f1"], .25)
        self.assertEqual(r["accuracy"], .25)
        self.assertEqual(r["confusion_matrix"]["反驳"]["invalid"], 1)

    def test_empty_population_is_na(self):
        r = m.class_metrics([])
        self.assertIsNone(r["macro_f1"])
        self.assertIsNone(r["accuracy"])
        self.assertEqual(r["covered_classes"], [])

    def test_group_metadata_and_exclusion_validation(self):
        for field, value in (("claim", "不同主张"), ("clinical_text", "不同背景"),
                             ("text_source_case_idx", "other")):
            a, b = conflict("a", "支持", "g"), conflict("b", "反驳", "g")
            b[field] = value
            with self.subTest(field=field), self.assertRaises(rt.IntegrityError):
                m.scoring_catalog(conflicts=[a, b])
        for field, value in (("answer", "反驳"), ("audit_only", True), ("quarantined", True),
                             ("scoring_eligible", False), ("status", "quarantined")):
            a = {**conflict("a", "支持"), field: value}
            with self.subTest(field=field), self.assertRaises(rt.IntegrityError):
                m.scoring_catalog(conflicts=[a])

    def test_duplicate_source_and_ids_rejected(self):
        a, b = item("a"), item("b")
        for records in ([a, a], [a, {**b, "source_case_idx": "a"}]):
            with self.assertRaises(rt.IntegrityError):
                m.scoring_catalog(items=records)
        with self.assertRaises(rt.IntegrityError):
            m.scoring_catalog(conflicts=[conflict("a", "支持"), conflict("a", "反驳")])


class RunMetricTests(unittest.TestCase):
    def setUp(self):
        parent = Path(__file__).resolve().parents[2] / ".tmp/v6_build/tests"
        parent.mkdir(parents=True, exist_ok=True)
        self.root = parent / ("metrics-" + uuid.uuid4().hex)
        self.root.mkdir()
        self.addCleanup(self.cleanup, parent)
        Image.new("RGB", (3, 2), "gray").save(self.root / "image.png")
        self.items, self.conflicts = [], []

    def cleanup(self, parent):
        self.assertTrue(self.root.resolve().is_relative_to(parent.resolve()))
        shutil.rmtree(self.root)

    def setup_run(self, items=(), conflicts=(), repeats=None, modes=None):
        self.items, self.conflicts = list(items), list(conflicts)
        tasks = []
        for kind, records in (("items", self.items), ("conflicts", self.conflicts)):
            for record in records:
                for mode in modes or rt.MODES:
                    if mode == "clinical_findings" and (kind == "conflicts" or record["type"] == "finding"):
                        continue
                    tasks.append(rt.prepare_task(record, kind, mode, self.root))
        self.inputs = ex.FrozenInputs(tuple(tasks), rt.canonical({"synthetic": "a" * 64}))
        self.conditions = {"experiment_id": "synthetic-metrics",
            "model": {"name": "synthetic", "version": None, "endpoint_id": "offline-simulation"},
            "inference": {"temperature": 0, "top_p": 1, "max_tokens": 64, "seed": 7},
            "git_commit": "synthetic", "git_dirty": True}
        if repeats is not None:
            self.conditions["repeats"] = repeats
        self.spec = m.make_scored_spec(self.inputs, items=self.items, conflicts=self.conflicts, **self.conditions)
        self.rows_identity = rt.fingerprint(self.spec)
        self.rows = {r: {} for r in range(1, self.spec["repeats"]+1)}

    def put(self, repeat, key, mode, prediction=None, status="success", kind="items"):
        taskkey = rt.canonical([kind, key, mode])
        task = next(t for t in self.spec["tasks"] if t["key"] == taskkey)
        self.rows[repeat][taskkey] = {"repeat": repeat, "key": taskkey,
            "request_sha256": task["request_sha256"], "prediction": prediction, "status": status,
            "attempt": 1, "updated_at": "synthetic-time", "prior_attempts": []}

    def fill(self):
        for r in self.rows:
            for task in self.spec["tasks"]:
                kind, key, mode = ex.strict_json(task["key"])
                records = self.items if kind == "items" else self.conflicts
                record = next(x for x in records if x["item_id" if kind == "items" else "conflict_id"] == key)
                self.put(r, key, mode, record["correct_ids"] if kind == "items" else record["label"], kind=kind)

    def report(self):
        documents = {r: {"identity_sha256": self.rows_identity, "rows": rows} for r, rows in self.rows.items()}
        return m.summarize_run(self.spec, documents, items=self.items, conflicts=self.conflicts)

    def test_default_three_rounds_strata_and_unweighted_item_metrics(self):
        self.setup_run([item("d"), item("f", "finding"), item("d2", gold=["A", "C"])])
        self.fill()
        self.put(1, "f", "clinical_image", ["B"])
        r = self.report()
        self.assertTrue(r["complete"])
        self.assertEqual(set(r["rounds"]), {"1", "2", "3"})
        b = r["rounds"]["1"]["items"]
        self.assertAlmostEqual(b["Overall"]["modes"]["clinical_image"]["exact_accuracy"], 2/3)
        self.assertEqual(b["Diagnosis"]["modes"]["clinical_image"]["exact_accuracy"], 1)
        self.assertEqual(b["Finding"]["modes"]["clinical_image"]["exact_accuracy"], 0)
        for s in ("Overall", "Finding"):
            self.assertFalse(b[s]["modes"]["clinical_findings"]["applicable"])
            self.assertIsNone(b[s]["paired"]["findings_gain_pp"]["value"])
        self.assertEqual(b["Diagnosis"]["modes"]["clinical_findings"]["scored"], 2)

    def test_terminal_failures_zero_technical_and_unattempted_excluded(self):
        self.setup_run([item(str(k)) for k in range(6)], repeats=1, modes=["clinical_image"])
        self.put(1, "0", "clinical_image", ["A"])
        for k, status in zip(range(1, 5), ("refusal", "parse_error", "truncated_unparseable", "technical_error")):
            self.put(1, str(k), "clinical_image", status=status)
        r = self.report()
        self.assertFalse(r["complete"])
        b = r["rounds"]["1"]["items"]["Overall"]["modes"]["clinical_image"]
        self.assertEqual((b["expected"], b["scored"], b["technical_failures"], b["unattempted"]), (6, 4, 1, 1))
        self.assertEqual((b["exact_accuracy"], b["partial_credit"]), (.25, .25))
        self.assertEqual(b["format_failure_rate"], .5)
        self.assertEqual(b["technical_failure_rate"], 1/6)
        self.assertEqual(b["coverage"], 4/6)

    def test_pairing_is_same_item_same_round_and_includes_terminal_failures(self):
        self.setup_run([item("a"), item("b")], repeats=2, modes=["clinical_image", "clinical_only"])
        self.put(1, "a", "clinical_image", ["A"])
        self.put(2, "a", "clinical_only", ["A"])  # must not pair across rounds
        self.put(1, "b", "clinical_image", ["A"])
        self.put(1, "b", "clinical_only", status="refusal")
        self.put(2, "b", "clinical_image", status="technical_error")
        self.put(2, "b", "clinical_only", ["A"])
        r = self.report()
        one = r["rounds"]["1"]["items"]["Overall"]["paired"]["image_gain_pp"]
        two = r["rounds"]["2"]["items"]["Overall"]["paired"]["image_gain_pp"]
        self.assertEqual((one["expected_pairs"], one["scored_pairs"], one["value"]), (2, 1, 100))
        self.assertEqual(two["scored_pairs"], 0)
        self.assertIsNone(two["value"])

    def test_diagnosis_findings_differences_use_same_records(self):
        self.setup_run([item("a"), item("b")], repeats=1)
        self.fill()
        self.put(1, "a", "clinical_only", ["B"])
        self.put(1, "b", "clinical_image", ["B"])
        self.put(1, "b", "clinical_findings", status="technical_error")
        b = self.report()["rounds"]["1"]["items"]["Diagnosis"]["paired"]
        self.assertEqual(b["image_gain_pp"]["value"], 0)
        self.assertEqual(b["findings_gain_pp"]["value"], 100)
        self.assertEqual(b["findings_minus_image_pp"]["value"], 0)

    def test_round_mean_sample_std_and_range_custom_and_single_round(self):
        self.setup_run([item("a")], modes=["clinical_image"])
        for repeat, prediction in enumerate((["A"], ["B"], ["A"]), 1):
            self.put(repeat, "a", "clinical_image", prediction)
        b = self.report()["summary"]["items/Overall/clinical_image/exact_accuracy"]
        self.assertEqual(b["round_values"], {"1": 1, "2": 0, "3": 1})
        self.assertAlmostEqual(b["mean"], 2/3)
        self.assertAlmostEqual(b["std_sample"], (1/3)**.5)
        self.assertEqual(b["range"], 1)
        self.setup_run([item("b")], repeats=1, modes=["clinical_image"])
        self.fill()
        b = self.report()["summary"]["items/Overall/clinical_image/exact_accuracy"]
        self.assertIsNone(b["std_sample"])
        self.assertEqual(b["range"], 0)
        self.setup_run([item("b")], repeats=4, modes=["clinical_image"])
        self.fill()
        self.put(2, "b", "clinical_image", ["B"])
        self.put(3, "b", "clinical_image", ["B"])
        self.put(4, "b", "clinical_image", ["B"])
        b = self.report()["summary"]["items/Overall/clinical_image/exact_accuracy"]
        self.assertEqual(b["available_rounds"], 4)
        self.assertEqual((b["mean"], b["std_sample"], b["range"]), (.25, .5, 1))

    def test_groups_varied_sizes_labels_and_standalone(self):
        records = [conflict("a", "支持", "g"), conflict("b", "反驳", "g"),
                   conflict("c", "支持", "g"), conflict("d", "支持", "h"),
                   conflict("e", "反驳", "h"), conflict("f", "信息不足", "h"),
                   conflict("solo", "支持"), conflict("leftover", "信息不足", "leftover-pair")]
        self.setup_run(conflicts=records, repeats=1)
        self.fill()
        self.put(1, "e", "clinical_image", "支持", kind="conflicts")
        r = self.report()["rounds"]["1"]["conflicts"]["clinical_image"]
        self.assertEqual(r["accuracy"], 7/8)
        g = r["groups"]
        self.assertEqual(g["standalone_records"], 2)
        self.assertEqual(g["strata"]["all"]["accuracy"], .5)
        self.assertEqual(g["strata"]["labels_2"]["accuracy"], 1)
        self.assertEqual(g["strata"]["labels_3"]["accuracy"], 0)
        self.assertEqual(g["strata"]["size_3"]["scored_groups"], 2)
        self.assertEqual(g["strata"]["labels_2_size_3"]["scored_groups"], 1)

    def test_technical_group_is_excluded_whole_then_recomputed_when_recovered(self):
        self.setup_run(conflicts=[conflict("a", "支持", "g"), conflict("b", "反驳", "g"),
                                  conflict("c", "支持", "h"), conflict("d", "反驳", "h")], repeats=1)
        self.fill()
        self.put(1, "b", "clinical_image", status="technical_error", kind="conflicts")
        self.put(1, "d", "clinical_image", status="parse_error", kind="conflicts")
        r = self.report()
        self.assertFalse(r["complete"])
        b = r["rounds"]["1"]["conflicts"]["clinical_image"]
        self.assertEqual(b["accuracy"], 2/3)
        g = b["groups"]["strata"]["all"]
        self.assertEqual((g["expected_groups"], g["scored_groups"], g["correct_groups"]), (2, 1, 0))
        self.put(1, "b", "clinical_image", "反驳", kind="conflicts")
        recovered = self.report()
        self.assertTrue(recovered["complete"])
        self.assertEqual(recovered["rounds"]["1"]["conflicts"]["clinical_image"]["groups"]["strata"]["all"]["accuracy"], .5)

    def test_unattempted_member_excludes_entire_group(self):
        self.setup_run(conflicts=[conflict("a", "支持", "g"), conflict("b", "反驳", "g")], repeats=1)
        self.put(1, "a", "clinical_image", "支持", kind="conflicts")
        r = self.report()
        self.assertFalse(r["complete"])
        b = r["rounds"]["1"]["conflicts"]["clinical_image"]
        self.assertEqual((b["expected"], b["scored"], b["accuracy"]), (2, 1, 1))
        self.assertEqual(b["groups"]["strata"]["all"]["scored_groups"], 0)
        self.assertIsNone(b["groups"]["strata"]["all"]["accuracy"])

    def test_recovered_attempts_require_terminal_call(self):
        self.setup_run([item("a")], repeats=1, modes=["clinical_image"])
        self.put(1, "a", "clinical_image", status="technical_error")
        row = next(iter(self.rows[1].values()))
        row.update(attempt=2, prior_attempts=[{"status": "technical_error", "at": "synthetic-time"}])
        self.assertEqual(self.report()["rounds"]["1"]["recovered_technical_attempts"], 0)
        row.update(status="refusal", attempt=3,
                   prior_attempts=[{"status": "technical_error", "at": "synthetic-time"}]*2)
        self.assertEqual(self.report()["rounds"]["1"]["recovered_technical_attempts"], 2)

    def test_foreign_model_seed_experiment_and_bare_rows_rejected(self):
        self.setup_run([item("a")], repeats=1, modes=["clinical_image"])
        self.fill()
        original = copy.deepcopy(self.spec)
        for field, key, value in (("model", "name", "other-model"), ("model", "version", "new"),
                                  ("inference", "seed", 22), (None, "experiment_id", "other-run")):
            self.spec = copy.deepcopy(original)
            (self.spec[field] if field else self.spec)[key] = value
            with self.subTest(field=field, key=key), self.assertRaisesRegex(rt.IntegrityError, "run identity"):
                self.report()
        self.spec = original
        with self.assertRaisesRegex(rt.IntegrityError, "run identity"):
            m.summarize_run(self.spec, self.rows, items=self.items)

    def test_text_control_marked_and_no_visual_gain_reported(self):
        self.setup_run(conflicts=[conflict("a", "支持")], repeats=1)
        self.fill()
        r = self.report()
        self.assertEqual(r["rounds"]["1"]["conflicts"]["clinical_only"]["purpose"], "bias_and_leakage_control")
        self.assertFalse(any("gain" in key for key in r["summary"] if key.startswith("conflicts/")))

    def test_missing_round_and_zero_coverage_are_incomplete_na(self):
        self.setup_run([item("a")], repeats=3, modes=["clinical_image"])
        self.put(1, "a", "clinical_image", ["A"])
        del self.rows[3]
        r = self.report()
        self.assertFalse(r["complete"])
        self.assertEqual(r["rounds"]["3"]["unattempted"], 1)
        self.assertIsNone(r["rounds"]["2"]["items"]["Overall"]["modes"]["clinical_image"]["exact_accuracy"])
        b = r["summary"]["items/Overall/clinical_image/exact_accuracy"]
        self.assertEqual((b["available_rounds"], b["expected_rounds"]), (1, 3))

    def test_result_foreign_round_key_request_prediction_and_schema_rejected(self):
        self.setup_run([item("a")], repeats=1, modes=["clinical_image"])
        self.fill()
        baseline = copy.deepcopy(self.rows)
        for field, value in (("request_sha256", "b"*64), ("repeat", True), ("prediction", ["AB"]),
                             ("status", "unknown"), ("key", "foreign"), ("extra", "untrusted")):
            self.rows = copy.deepcopy(baseline)
            next(iter(self.rows[1].values()))[field] = value
            with self.subTest(field=field), self.assertRaises(rt.IntegrityError):
                self.report()
        for rows in ({2: baseline[1]}, {True: baseline[1]}, {"1": baseline[1]}, {1: {"foreign": {}}}):
            self.rows = rows
            with self.assertRaises(rt.IntegrityError):
                self.report()

    def test_changed_gold_or_code_does_not_silently_rescore_old_identity(self):
        self.setup_run([item("a")], repeats=1, modes=["clinical_image"])
        self.fill()
        self.items[0]["correct_ids"] = ["B"]
        with self.assertRaisesRegex(rt.IntegrityError, "catalog differs"):
            self.report()
        self.items[0]["correct_ids"] = ["A"]
        self.spec["dataset_files"]["@code/v6_metrics.py"] = "b"*64
        self.rows_identity = rt.fingerprint(self.spec)  # isolate code validation from foreign-run validation
        with self.assertRaisesRegex(rt.IntegrityError, "implementation changed"):
            self.report()

    def test_loaded_identity_is_stable_after_many_summaries_and_in_fresh_process(self):
        self.setup_run([item("a")], modes=["clinical_image"])
        self.fill()
        before = m.implementation_hashes()
        for _ in range(40):
            self.report()
        self.assertEqual(before, m.implementation_hashes())
        result = subprocess.run([sys.executable, "-X", "utf8", "-c",
            "from src.cfff_eval import v6_metrics as m; from src.cfff_eval.v6_runtime import canonical; print(canonical(m.implementation_hashes()))"],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(ex.strict_json(result.stdout), before)

    def test_loaded_identity_changes_when_function_code_changes(self):
        before = m.loaded_metrics_hash()
        original = m.ratio.__code__
        try:
            m.ratio.__code__ = (lambda numerator, denominator: 0).__code__
            self.assertNotEqual(m.loaded_metrics_hash(), before)
        finally:
            m.ratio.__code__ = original
        self.assertEqual(m.loaded_metrics_hash(), before)

    def test_missing_mode_record_rejected_instead_of_shrinking_group(self):
        self.setup_run(conflicts=[conflict("a", "支持", "g"), conflict("b", "反驳", "g")], repeats=1)
        self.spec["tasks"] = self.spec["tasks"][:-1]
        self.rows_identity = rt.fingerprint(self.spec)
        with self.assertRaisesRegex(rt.IntegrityError, "omits catalog"):
            self.report()

    def test_synthetic_executor_resume_to_scoring_default_three_rounds(self):
        self.setup_run([item("a")], [conflict("b", "支持")])
        calls = []
        def transport(messages, **kwargs):
            calls.append(messages)
            text = rt.canonical(messages)
            self.assertNotIn("correct_ids", text)
            self.assertNotIn("source_case", text)
            return ex.Response('{"verdict":"A","why":"synthetic"}' if "待核对主张" in text
                               else '{"selected":["A","B","C","D","E"],"reason":"synthetic"}')
        settings = {"workers": 1, "retries": 1, "timeout_s": 1}
        ex.execute_simulated(self.root / "runs", self.spec, self.inputs.tasks, transport, management=settings)
        store = rt.RunStore(self.root / "runs", self.spec, management=settings)
        self.rows = store.rows
        r = m.summarize_run(self.spec, m.result_documents(store), items=self.items, conflicts=self.conflicts)
        self.assertTrue(r["complete"])
        self.assertEqual(len(calls), 15)  # 3 item conditions + 2 conflict conditions, 3 rounds
        self.assertEqual(r["summary"]["items/Overall/clinical_image/partial_credit"]["mean"], 0)
        self.assertEqual(r["summary"]["conflicts/clinical_image/accuracy"]["mean"], 1)
        before = len(calls)
        ex.execute_simulated(self.root / "runs", self.spec, self.inputs.tasks, transport, management=settings)
        self.assertEqual(len(calls), before)


if __name__ == "__main__":
    unittest.main()
