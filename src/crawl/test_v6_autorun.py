"""Check gate enforcement and source scheduling using isolated synthetic records."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.crawl import v6_autorun as runner


class AutorunTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=runner.ROOT/".tmp")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.work = self.root/".tmp/v6_build"
        self.gates = self.work/"gates"
        self.gates.mkdir(parents=True)
        for name, value in [("ROOT", self.root), ("WORK", self.work),
                            ("GATES", self.gates), ("RUN", self.work/"batch")]:
            mock = patch.object(runner, name, value)
            mock.start()
            self.addCleanup(mock.stop)
        (self.work/"batch").mkdir()
        progress = patch.object(runner.batch, "progress", return_value={"pending": 0})
        self.progress = progress.start()
        self.addCleanup(progress.stop)
        mock = patch.object(runner.batch, "log")
        mock.start()
        self.addCleanup(mock.stop)
        for name in ("reviews", "candidate", "needs_source"):
            (self.work/name).mkdir()
        (self.work/"reviews/1.json").write_text("{}", encoding="utf8")
        (self.root/"src").mkdir()
        (self.root/"src/check.py").write_text("raise SystemExit(0)", encoding="utf8")
        self.evidence = self.gates/"review.md"
        self.evidence.write_text("Synthetic audit evidence", encoding="utf8")
        self.relative = self.evidence.relative_to(self.root).as_posix()
        self.receipt = dict(
            stage="g1_review", status="passed", actor="autonomous_agent", unresolved=[],
            basis=runner.g1_basis(), files={self.relative: runner.digest(self.evidence)},
            evidence={k: [self.relative] for k in ("item_review", "exclusions", "duplicates",
                       "privacy", "source", "text_controls")},
            validation=[["src/check.py"]])

    def write_receipt(self):
        (self.gates/"g1_review.json").write_text(json.dumps(self.receipt), encoding="utf8")

    def test_missing_gate_is_next(self):
        self.assertEqual(runner.next_stage(), "g1_review")

    def test_receipt_requires_evidence(self):
        self.write_receipt()
        self.assertTrue(runner.receipt_valid("g1_review"))
        del self.receipt["evidence"]["privacy"]
        self.write_receipt()
        self.assertEqual(runner.next_stage(), "g1_review")

    def test_changed_first_set_reopens_gate(self):
        self.write_receipt()
        (self.work/"reviews/1.json").write_text('{"changed":true}', encoding="utf8")
        with self.assertRaisesRegex(ValueError, "reopen G1"):
            runner.receipt_valid("g1_review")

    def test_incomplete_ledger_blocks_receipt(self):
        self.write_receipt()
        self.progress.return_value = {"pending": 1}
        with self.assertRaisesRegex(ValueError, "incomplete"):
            runner.receipt_valid("g1_review")

    def test_empty_queue_does_not_prove_target_reached(self):
        self.write_receipt()
        self.progress.return_value = {"pending": 0, "candidate": 255, "target_cases": 256}
        with self.assertRaisesRegex(ValueError, "target not reached"):
            runner.receipt_valid("g1_review")

    def test_changed_evidence_blocks_gate(self):
        self.write_receipt()
        self.evidence.write_text("Changed", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "artifact changed"):
            runner.receipt_valid("g1_review")

    def test_validator_is_actually_run(self):
        self.write_receipt()
        self.assertTrue(runner.validate("g1_review"))
        (self.root/"src/check.py").write_text("raise SystemExit(1)", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "validation failed"):
            runner.validate("g1_review")

    def test_no_external_validation_command(self):
        self.receipt["validation"] = [["../../external.py"]]
        self.write_receipt()
        with self.assertRaisesRegex(ValueError, "Validation must"):
            runner.receipt_valid("g1_review")

    def test_source_wait_does_not_starve_other_cases(self):
        (self.work/"needs_source/1.json").write_text('{"case_idx":1}', encoding="utf8")
        todo = [(1, "priority"), (2, "recheck"), (3, "hold")]
        self.assertEqual(runner.choose(todo), [2, 3])
        cached = self.work/"raw/case_0001"
        cached.mkdir(parents=True)
        (cached/"case.json").write_text("{}")
        self.assertEqual(runner.choose(todo), [1, 2, 3])
        (cached/"case.json").unlink()
        (self.work/"batch/mobile.pause").touch()
        self.assertEqual(runner.choose(todo), [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
