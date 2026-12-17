"""Exercise budget withdrawals, reserve eligibility and target-sized batches."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from src.crawl.v6_inventory import ROOT, rows_bytes
from src.crawl import v6_scope as scope
from src.crawl import v6_autorun as runner


class ScopeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=ROOT/".tmp")
        self.addCleanup(self.tmp.cleanup)
        self.work = Path(self.tmp.name)
        (self.work/"screen").mkdir()
        done_rows = [dict(case_idx=i, route="priority", url=f"https://example.org/{i}") for i in range(256)]
        extra = [dict(case_idx=256, route="priority", url="https://example.org/256"),
                 dict(case_idx=257, route="recheck", url="https://example.org/257"),
                 dict(case_idx=258, route="hold", url="https://example.org/258")]
        data = rows_bytes(done_rows+extra)
        (self.work/"screen/triage.jsonl").write_bytes(data)
        config = dict(target_cases=256, active_routes=["priority"],
                      withdrawn_routes=["recheck", "hold"],
                      triage_sha256=hashlib.sha256(data).hexdigest())
        (self.work/"scope.json").write_text(json.dumps(config), encoding="utf8")

    def test_at_target_only_reserves_and_withdrawals_remain(self):
        result = scope.allocation(self.work, set(range(256)), 256)
        self.assertEqual(result["pending"], [])
        self.assertEqual(result["counts"]["reserved_for_second_set"], 1)
        self.assertEqual(result["counts"]["not_reviewed_budget"], 2)
        self.assertTrue(all(not x["supplementary_qualified"] and not x["medically_reviewed"]
                            for x in result["dispositions"]))

    def test_deleted_candidate_reopens_priority_pool(self):
        result = scope.allocation(self.work, set(range(256)), 255)
        self.assertEqual(result["remaining"], 1)
        self.assertEqual(result["pending"], [256])
        self.assertEqual(result["counts"]["not_reviewed_budget"], 2)

    def test_no_target_overshoot(self):
        with self.assertRaisesRegex(ValueError, "target exceeded"):
            scope.allocation(self.work, set(range(257)), 257)

    def test_first_batch_respects_slots_remaining(self):
        with patch.object(runner, "WORK", self.work), patch.object(runner, "RUN", self.work/"batch"):
            self.assertEqual(runner.choose([(254, "priority"), (255, "priority"), (256, "priority")], 1),
                             [254])

    def test_changed_triage_rejected(self):
        (self.work/"screen/triage.jsonl").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "snapshot changed"):
            scope.settings(self.work)

    def test_all_phase_prompts_are_usable(self):
        for phase in runner.STAGES:
            prompt = runner.stage_task(phase)
            self.assertIn("256", prompt)
            self.assertIn("not_reviewed_budget", prompt)
            self.assertIn(phase+".json", prompt)


if __name__ == "__main__":
    unittest.main()
