"""Synthetic statistical oracles; no real patient data or model calls."""

import copy
from itertools import product
import unittest

from src.cfff_eval import v6_metrics as m
from src.cfff_eval import v6_runtime as rt
from src.cfff_eval import v6_uncertainty as u
from src.cfff_eval import test_v6_metrics as fixtures
from src.cfff_eval.test_v6_metrics import item, conflict


class BootstrapTests(unittest.TestCase):
    # Reuse only synthetic fixture helpers, without inheriting old test cases.
    setUp = fixtures.RunMetricTests.setUp
    cleanup = fixtures.RunMetricTests.cleanup
    setup_run = fixtures.RunMetricTests.setup_run
    put = fixtures.RunMetricTests.put
    fill = fixtures.RunMetricTests.fill

    def documents(self):
        return {r: {"identity_sha256": self.rows_identity, "rows": rows} for r, rows in self.rows.items()}

    def analyze(self, **kwargs):
        return u.analyze_run(self.spec, self.documents(), items=self.items, conflicts=self.conflicts, **kwargs)

    def test_default_10000_three_round_seed_reproducibility(self):
        self.setup_run([item("a"), item("b")], modes=["clinical_image", "clinical_only"])
        self.fill()
        for repeat in self.rows:
            self.put(repeat, "b", "clinical_image", ["B"])
        a, b = self.analyze(), self.analyze()
        self.assertEqual(a, b)
        self.assertEqual((a["settings"]["samples"], a["settings"]["seed"]), (10000, 20261218))
        data = a["items"]["Overall"]["clinical_image_exact_accuracy"]
        self.assertEqual((data["eligible_cases"], data["usable_case_rounds"]), (2, 6))
        self.assertEqual((data["estimate"], data["ci95"], data["valid_resamples"]), (.5, [0, 1], 10000))
        changed = self.analyze(samples=15, seed=2)
        self.assertNotEqual(a["analysis_identity_sha256"], changed["analysis_identity_sha256"])

    def test_case_means_equal_weight_and_same_round_pairing(self):
        self.setup_run([item("a"), item("b")], repeats=3, modes=["clinical_image", "clinical_only"])
        self.put(1, "a", "clinical_image", ["A"])
        self.put(2, "a", "clinical_only", ["A"])  # No cross-round pair for a.
        for repeat in self.rows:
            self.put(repeat, "b", "clinical_image", ["B"])
        self.put(1, "b", "clinical_only", status="refusal")  # valid zero paired difference
        self.put(2, "b", "clinical_only", ["A"])
        self.put(3, "b", "clinical_only", status="technical_error")
        result = self.analyze(samples=40)
        block = result["items"]["Overall"]
        self.assertEqual(block["clinical_image_exact_accuracy"]["estimate"], .5)  # 2 cases, not 4 calls
        delta = block["image_gain_pp"]
        self.assertEqual((delta["scheduled_cases"], delta["eligible_cases"], delta["usable_case_rounds"]), (2, 1, 2))
        self.assertEqual((delta["estimate"], delta["ci95"]), (-50, [-50, -50]))
        self.assertFalse(result["complete"])

    def test_findings_strata_and_terminal_failures(self):
        self.setup_run([item("d"), item("f", "finding")], repeats=1)
        self.fill()
        self.put(1, "d", "clinical_image", status="parse_error")
        self.put(1, "d", "clinical_only", status="truncated_unparseable")
        self.put(1, "f", "clinical_image", status="refusal")
        r = self.analyze(samples=20)
        for s in ("Overall", "Finding"):
            self.assertFalse(r["items"][s]["findings_gain_pp"]["applicable"])
            self.assertEqual(r["items"][s]["findings_gain_pp"]["ci95"], [None, None])
        self.assertEqual(r["items"]["Diagnosis"]["findings_gain_pp"]["ci95"], [100, 100])
        self.assertEqual(r["items"]["Diagnosis"]["findings_minus_image_pp"]["ci95"], [100, 100])
        self.assertEqual(r["items"]["Overall"]["clinical_image_exact_accuracy"]["ci95"], [0, 0])

    def test_identical_round_repetition_does_not_increase_cases_or_narrow_intervals(self):
        records = [item("a"), item("b"), item("c", "finding")]
        def run(repeats):
            self.setup_run(records, repeats=repeats, modes=["clinical_image"])
            self.fill()
            for repeat in self.rows:
                self.put(repeat, "b", "clinical_image", ["C"])
            return self.analyze(samples=200)["items"]["Overall"]["clinical_image_exact_accuracy"]
        one, many = run(1), run(4)
        self.assertEqual(one["ci95"], many["ci95"])
        self.assertEqual(one["estimate"], many["estimate"])
        self.assertEqual((one["eligible_cases"], many["eligible_cases"]), (3, 3))

    def test_group_default_10000_matches_round_metrics_with_unequal_sizes(self):
        records = [conflict("a", "支持", "g"), conflict("b", "反驳", "g"),
                   conflict("c", "支持", "h"), conflict("d", "反驳", "h"),
                   conflict("e", "信息不足", "h"), conflict("solo", "信息不足")]
        self.setup_run(conflicts=records)
        self.fill()
        self.put(2, "a", "clinical_image", status="refusal", kind="conflicts")
        self.put(3, "d", "clinical_image", "支持", kind="conflicts")
        report = self.analyze()
        block = report["conflicts"]["clinical_image"]
        self.assertEqual((block["resampling_units"], block["contrast_groups"], block["standalone_units"]), (3, 2, 1))
        summary = report["point_report"]["summary"]
        for name, values in block["metrics"].items():
            self.assertAlmostEqual(values["estimate"], summary["conflicts/clinical_image/" + name]["mean"])
            self.assertEqual(values["valid_resamples"] + values["undefined_resamples"], 10000)
        self.assertGreater(block["metrics"]["groups/all"]["undefined_resamples"], 0)
        self.assertTrue(report["complete"])

    def test_exact_enumerated_group_multiplicity_and_macro_f1(self):
        # Independent hand oracle: two units, both possible repeated draws.
        catalog = m.scoring_catalog(conflicts=[conflict("a", "支持", "g"), conflict("b", "反驳", "g"),
                                               conflict("c", "信息不足")])["conflicts"]
        identities, rows = {}, {1: {}}
        for k, prediction in (("a", "支持"), ("b", "支持"), ("c", "信息不足")):
            identities["conflicts", k, "clinical_image"] = {"key": k}
            rows[1][k] = {"status": "success", "prediction": prediction}
        units = u.contrast_units(catalog)
        strata, vectors = u.conflict_vectors(catalog, units, identities, rows, 1, "clinical_image")
        for draw in product(range(2), repeat=2):
            weights = [draw.count(i) for i in range(2)]
            actual = u.weighted_conflict_metrics(vectors, weights, strata, 1)
            observations = [(catalog[k]["label"], rows[1][k]["prediction"]) for i in draw for k in units[i]]
            expected = m.class_metrics(observations)
            self.assertEqual(actual["accuracy"], expected["accuracy"])
            self.assertEqual(actual["macro_f1"], expected["macro_f1"])
            self.assertEqual(actual["groups/all"], 0 if weights[0] else None)
        both_g = u.weighted_conflict_metrics(vectors, [2, 0], strata, 1)
        self.assertEqual(both_g["accuracy"], .5)
        self.assertEqual(both_g["macro_f1"], 1/3)  # absent insufficiency excluded

    def test_technical_member_excludes_whole_group_only_from_group_metric(self):
        self.setup_run(conflicts=[conflict("a", "支持", "g"), conflict("b", "反驳", "g"),
                                  conflict("c", "支持", "h"), conflict("d", "反驳", "h")], repeats=1)
        self.fill()
        self.put(1, "b", "clinical_image", status="technical_error", kind="conflicts")
        self.put(1, "d", "clinical_image", status="parse_error", kind="conflicts")
        a = self.analyze(samples=80)
        block = a["conflicts"]["clinical_image"]["metrics"]
        self.assertEqual(block["accuracy"]["estimate"], 2/3)
        self.assertEqual(block["groups/all"]["estimate"], 0)
        self.assertGreater(block["groups/all"]["undefined_resamples"], 0)
        self.assertFalse(a["complete"])
        self.put(1, "b", "clinical_image", "反驳", kind="conflicts")
        b = self.analyze(samples=80)
        self.assertEqual(b["conflicts"]["clinical_image"]["metrics"]["groups/all"]["estimate"], .5)
        self.assertEqual(b["conflicts"]["clinical_image"]["metrics"]["groups/all"]["undefined_resamples"], 0)
        self.assertNotEqual(a["analysis_identity_sha256"], b["analysis_identity_sha256"])

    def test_group_identical_rounds_retain_complete_draw(self):
        records = [conflict("a", "支持", "g"), conflict("b", "反驳", "g"),
                   conflict("c", "支持", "h"), conflict("d", "反驳", "h")]
        def run(repeats):
            self.setup_run(conflicts=records, repeats=repeats, modes=["clinical_image"])
            self.fill()
            for repeat in self.rows:
                self.put(repeat, "b", "clinical_image", "信息不足", kind="conflicts")
            return self.analyze(samples=150)["conflicts"]["clinical_image"]
        self.assertEqual(run(1), run(4))

    def test_empty_unattempted_and_standalone_only_populations(self):
        self.setup_run([item("a")], repeats=2, modes=["clinical_only"])
        a = self.analyze(samples=10)
        self.assertIsNone(a["items"]["Overall"]["image_gain_pp"]["estimate"])
        self.assertEqual(a["conflicts"]["clinical_image"]["resampling_units"], 0)
        self.assertEqual(a["conflicts"]["clinical_image"]["metrics"]["accuracy"]["valid_resamples"], 0)
        self.assertFalse(a["complete"])
        self.setup_run(conflicts=[conflict("solo", "支持")], repeats=1, modes=["clinical_image"])
        self.fill()
        b = self.analyze(samples=10)["conflicts"]["clinical_image"]["metrics"]
        self.assertEqual(b["accuracy"]["ci95"], [1, 1])
        self.assertEqual(b["groups/all"]["ci95"], [None, None])
        self.assertEqual(b["groups/all"]["undefined_resamples"], 10)

    def test_reuse_cross_role_links_components_ties_and_whole_unit_deletion(self):
        records = [conflict("a", "支持", "g"), conflict("b", "反驳", "g"),
                   conflict("c", "支持", "h"), conflict("d", "反驳", "h"),
                   conflict("solo", "支持")]
        # source g is text in group g and image in h; removal must take both whole groups.
        records[2]["image_source_case_idx"] = "g"
        self.setup_run(conflicts=records, repeats=2)
        self.fill()
        self.put(1, "b", "clinical_image", "支持", kind="conflicts")
        r = self.analyze(samples=20)["source_reuse"]
        self.assertEqual(r["component_unit_sizes"], [2, 1])
        self.assertEqual(len(r["cross_unit_shared_sources"]["g"]), 2)
        s = r["sensitivity"]["remove_all_tied_max_text"]
        self.assertEqual(s["removed_sources"], ["g", "h"])
        self.assertEqual((s["removed_units"], s["remaining_units"], s["remaining_records"]), (2, 1, 1))
        self.assertEqual(s["remaining_contrast_groups"], 0)
        self.assertEqual(s["metrics"]["clinical_image"]["after"]["accuracy"], 1)
        self.assertAlmostEqual(s["metrics"]["clinical_image"]["delta"]["accuracy"], .1)
        self.assertIsNone(s["metrics"]["clinical_image"]["after"]["groups/all"])
        self.assertEqual(r["sensitivity"]["remove_all_tied_max_image"]["status"], "not_applicable_no_repeated_source")

    def test_reuse_removal_empty_population_marked_not_a_performance_result(self):
        self.setup_run(conflicts=[conflict("a", "支持", "g"), conflict("b", "反驳", "g")], repeats=1)
        self.fill()
        r = self.analyze(samples=10)["source_reuse"]["sensitivity"]["remove_all_tied_max_text"]
        self.assertEqual(r["status"], "no_remaining_units")
        self.assertEqual(r["remaining_records"], 0)
        self.assertIsNone(r["metrics"]["clinical_image"]["after"]["accuracy"])
        self.assertIsNone(r["metrics"]["clinical_image"]["delta"]["accuracy"])

    def test_foreign_identity_catalog_and_malformed_results_rejected(self):
        self.setup_run([item("a")], repeats=1, modes=["clinical_image"])
        self.fill()
        docs = self.documents()
        docs[1]["identity_sha256"] = "b" * 64
        with self.assertRaises(rt.IntegrityError):
            u.analyze_run(self.spec, docs, items=self.items, samples=5)
        self.items[0]["correct_ids"] = ["B"]
        with self.assertRaises(rt.IntegrityError):
            self.analyze(samples=5)
        self.items[0]["correct_ids"] = ["A"]
        next(iter(self.rows[1].values()))["prediction"] = ["AB"]
        with self.assertRaises(rt.IntegrityError):
            self.analyze(samples=5)

    def test_parameters_quantile_and_inputs_unchanged(self):
        self.setup_run([item("a")], repeats=1, modes=["clinical_image"])
        self.fill()
        before = copy.deepcopy((self.spec, self.rows, self.items))
        self.analyze(samples=10)
        self.assertEqual(before, (self.spec, self.rows, self.items))
        for kwargs in ({"samples": 0}, {"samples": True}, {"samples": 2.5}, {"seed": True}, {"seed": -1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(rt.IntegrityError):
                self.analyze(**kwargs)
        self.assertAlmostEqual(u.percentile([0, 10, 20], .025), .5)

    def test_input_order_does_not_change_intervals(self):
        records = [conflict("a", "支持", "g"), conflict("b", "反驳", "g"), conflict("c", "信息不足")]
        self.setup_run([item("a"), item("b")], records, repeats=1)
        self.fill()
        self.put(1, "a", "clinical_image", ["B"])
        a = self.analyze(samples=50)
        self.items.reverse()
        self.conflicts.reverse()
        b = self.analyze(samples=50)
        self.assertEqual(a, b)

    def test_analysis_loaded_identity_stable_and_detects_code_change(self):
        self.setup_run([item("a")], repeats=1, modes=["clinical_image"])
        self.fill()
        a = u.analysis_implementation()
        self.analyze(samples=10)
        self.assertEqual(a, u.analysis_implementation())
        old = u.percentile.__code__
        try:
            u.percentile.__code__ = (lambda sorted_values, probability: 0).__code__
            self.assertNotEqual(a, u.analysis_implementation())
        finally:
            u.percentile.__code__ = old


if __name__ == "__main__":
    unittest.main()
