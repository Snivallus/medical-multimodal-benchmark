"""Checks for the review-only audit handoff ledger."""

import json
from collections import Counter
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
HANDOFF = ROOT / "audit-handoff"
AUDITS = ROOT / "benchmark" / "audits"


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


class AuditHandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = jsonl(HANDOFF / "review_ledger.jsonl")
        cls.packet = jsonl(HANDOFF / "second_set_blind_review_packet.jsonl")
        cls.summary = json.loads((HANDOFF / "review_ledger_summary.json").read_text(encoding="utf-8"))
        cls.first_reviews = jsonl(AUDITS / "first_set_reviews.jsonl")
        cls.second_blind = jsonl(AUDITS / "second_set_initial_blind_reviews.jsonl")
        cls.self_reviews = jsonl(AUDITS / "second_set_self_reviews.jsonl")
        cls.group_reviews = jsonl(AUDITS / "second_set_initial_group_reviews.jsonl")
        baseline = AUDITS / "second_set_pre_review_items.jsonl"
        second_path = baseline if baseline.exists() else ROOT / "benchmark/second_set/items.jsonl"
        cls.second_items = {row["claim_id"]: row for row in jsonl(second_path)}

    def test_ledger_is_lossless_event_projection(self):
        self.assertEqual(len(self.ledger), len({row["event_id"] for row in self.ledger}))
        self.assertEqual(Counter(row["review_type"] for row in self.ledger), {
            "independent_blind_review": 413,
            "same_constructor_self_review": 469,
            "constructor_group_review": 64,
        })
        first = [entry for record in self.first_reviews for entry in record["blind_reviews"]]
        self.assertEqual([row["legacy_record"] for row in self.ledger if row["set"] == "first_set"], first)
        self.assertEqual([row["legacy_record"] for row in self.ledger
                          if row["review_type"] == "independent_blind_review" and row["set"] == "second_set"],
                         self.second_blind)
        self.assertEqual([row["legacy_record"] for row in self.ledger
                          if row["review_type"] == "same_constructor_self_review"], self.self_reviews)
        self.assertEqual([row["legacy_record"] for row in self.ledger
                          if row["review_type"] == "constructor_group_review"], self.group_reviews)

    def test_reviewer_modes_and_owner_attestation(self):
        for row in self.ledger:
            blind = row["review_type"] == "independent_blind_review"
            self.assertIs(row["blind"], blind)
            self.assertIs(row["independent"], blind)
            self.assertIs(row["expert_adjudicated"], False)
            self.assertIs(row["human_expert"], False)
            self.assertEqual(row["reviewer"], "independent_agent" if blind else "same_constructor")
            self.assertEqual(row["reviewer_kind"], "ai_agent" if blind else "not_asserted")
        first = [row for row in self.ledger if row["set"] == "first_set"]
        attested = [row for row in first if row["reviewer_origin"].startswith("owner_attestation")]
        self.assertEqual(len(attested), 64)
        self.assertEqual(len({row["subject_ids"][0] for row in attested}), 46)
        self.assertTrue(all(row["reviewer_original"] is None for row in attested))
        self.assertEqual(self.summary["first_set"]["questions_with_no_legacy_reviewer_field"], 45)
        self.assertEqual(self.summary["first_set"]["legacy_reviewer_value_categories"], {
            "canonical_independent_agent": 160,
            "descriptive_agent_label": 13,
            "missing": 64,
            "opaque_reviewer_token": 96,
        })
        self.assertEqual(
            self.summary["first_set"]["questions_with_repeated_same_nonempty_reviewer_label"], 35)
        self.assertEqual(self.summary["second_set"]["pending_independent_blind_review_records"], 469)

    def test_packet_contains_only_pending_blind_inputs(self):
        self.assertEqual(len(self.packet), 469)
        self.assertEqual(len({row["claim_id"] for row in self.packet}), 469)
        self.assertEqual({row["claim_id"] for row in self.packet}, {
            row["subject_ids"][0] for row in self.ledger
            if row["review_type"] == "same_constructor_self_review"})
        for row in self.packet:
            self.assertEqual(set(row), {"claim_id", "clinical_text", "claim", "images"})
            source = self.second_items[row["claim_id"]]
            self.assertEqual(row["clinical_text"], source["clinical_text"])
            self.assertEqual(row["claim"], source["claim"])
            self.assertEqual(row["images"], source["images"])


if __name__ == "__main__":
    unittest.main()
