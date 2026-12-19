"""Reject altered inputs, unblinded calls and premature review sealing."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


REPOSITORY = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("review_workflow", REPOSITORY / "audit-handoff/review_workflow.py")
workflow = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(workflow)


class ReviewWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.work = self.root / ".tmp/v6_reaudit"
        self.addCleanup(patch.stopall)
        patch.object(workflow, "ROOT", self.root).start()
        patch.object(workflow, "WORK", self.work).start()
        self.image = self.work / "blinded/images/image.png"
        self.image.parent.mkdir(parents=True)
        self.image.write_bytes(b"synthetic-byte-binding-fixture-not-a-medical-image")
        image_sha = workflow.digest(self.image.read_bytes())
        self.input = self.work / "blinded/inputs/claim-test.json"
        workflow.write(self.input, {"claim_id": "claim-test", "clinical_text": "合成测试文本",
                                    "claim": "合成测试主张", "instructions": workflow.RULES,
                                    "images": [{"file": "images/image.png", "sha256": image_sha}]})
        input_sha = workflow.digest(self.input.read_bytes())
        self.batch = self.work / "blinded/batches/b001.json"
        workflow.write(self.batch, {"batch_id": "b001"})
        workflow.write(self.work / "campaign.json", {
            "batches": [{"batch_id": "b001", "claim_ids": ["claim-test"]}],
            "inputs": {"claim-test": {"input_file": "inputs/claim-test.json", "input_sha256": input_sha,
                                      "image_sha256": [image_sha]}},
        })
        self.row = {"claim_id": "claim-test", "review_run_id": "synthetic-test-run",
                    "reviewer_id": "synthetic-test-reviewer", "reviewer_kind": "ai_agent",
                    "blind": True, "independent": True, "human_expert": False,
                    "expert_adjudicated": False, "access_whitelist_followed": True,
                    "input_sha256": input_sha, "image_sha256": [image_sha], "label": "支持",
                    "quality": "clear", "visible_evidence": ["仅用于测试字节绑定的合成证据"],
                    "rationale": "合成测试", "ambiguity": "无", "image_necessary": True,
                    "leakage": "合成测试无患者材料"}
        self.access = {"review_run_id": self.row["review_run_id"], "reviewer_id": self.row["reviewer_id"],
                       "access_whitelist_followed": True, "out_of_bounds": False,
                       "read_paths": [str(self.input), str(self.batch)],
                       "display_operations": [{"path": str(self.image), "tool": "view_image", "success": True}]}
        self.save()

    def save(self, row=None, access=None):
        workflow.write(self.work / "outputs/b001.jsonl", self.row if row is None else row)
        workflow.write(self.work / "outputs/b001.access.json", self.access if access is None else access)

    def test_complete_bound_review_is_counted_but_not_prematurely_sealed(self):
        self.assertEqual(workflow.validate_batch("b001")["records"], 1)
        self.assertEqual(workflow.status()["completed_records"], 1)
        with self.assertRaisesRegex(ValueError, "incomplete/invalid"):
            workflow.seal()
        self.assertFalse((self.work / "initial_seal.json").exists())

    def test_changed_input_or_image_invalidates_completed_review(self):
        original = self.input.read_bytes()
        self.input.write_bytes(original + b" ")
        with self.assertRaisesRegex(ValueError, "Input changed"):
            workflow.validate_batch("b001")
        self.input.write_bytes(original)
        self.image.write_bytes(self.image.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "image changed"):
            workflow.validate_batch("b001")

    def test_review_cannot_claim_a_different_input_hash(self):
        altered = {**self.row, "input_sha256": "0" * 64}
        self.save(row=altered)
        with self.assertRaisesRegex(ValueError, "input hash mismatch"):
            workflow.validate_batch("b001")

    def test_nonblind_result_cannot_be_counted_as_independent(self):
        self.save(row={**self.row, "blind": False})
        with self.assertRaisesRegex(ValueError, "not eligible"):
            workflow.validate_batch("b001")

    def test_conflicting_duplicate_fields_cannot_be_silently_discarded(self):
        path = self.work / "outputs/b001.jsonl"
        original = path.read_bytes()
        path.write_bytes(original.replace(b'{', b'{"label":"contradicting-duplicate",', 1))
        with self.assertRaisesRegex(ValueError, "Duplicate review JSON field"):
            workflow.validate_batch("b001")

    def test_adjudication_does_not_access_gold_before_initial_seal(self):
        spec = importlib.util.spec_from_file_location("adjudication_report",
                                                     REPOSITORY / "audit-handoff/adjudication_report.py")
        report = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(report)
        with patch.object(report, "WORK", self.work), \
                patch.object(report.workflow, "status") as status:
            with self.assertRaisesRegex(ValueError, "No gold comparison"):
                report.create_report()
        status.assert_not_called()

    def test_outside_access_or_missing_display_is_rejected(self):
        outside = copy.deepcopy(self.access)
        outside["read_paths"].append(str(self.root / "benchmark/second_set/items.jsonl"))
        self.save(access=outside)
        with self.assertRaisesRegex(ValueError, "outside path"):
            workflow.validate_batch("b001")
        missing = {**self.access, "display_operations": []}
        self.save(access=missing)
        with self.assertRaisesRegex(ValueError, "missing actual"):
            workflow.validate_batch("b001")
        failed = copy.deepcopy(self.access)
        failed["display_operations"][0]["success"] = False
        self.save(access=failed)
        with self.assertRaisesRegex(ValueError, "missing actual"):
            workflow.validate_batch("b001")

    def test_access_aliases_preserve_the_same_reading_boundary(self):
        alternate = {"review_run_id": self.row["review_run_id"], "reviewer_id": self.row["reviewer_id"],
                     "access_whitelist_followed": True, "out_of_whitelist_access": False,
                     "actual_reads": [{"path": path} for path in self.access["read_paths"]],
                     "displayed_image_paths": [str(self.image)]}
        self.save(access=alternate)
        self.assertEqual(workflow.validate_batch("b001")["records"], 1)


if __name__ == "__main__":
    unittest.main()
