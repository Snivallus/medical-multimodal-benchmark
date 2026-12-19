"""Retained audit evidence must cover and bind every current record."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from benchmark._core import IntegrityError, canonical, sha256
from benchmark.data.review import REVIEW_FILES, validate_audits


def encoded(value):
    return (canonical(value) + "\n").encode()


class AuditEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "audits").mkdir()
        self.manifest = {f"images/synthetic-{i}.png": sha256(str(i).encode()) for i in range(2)}
        self.legacy = {"claim_id": "claim-legacy", "group_id": None, "clinical_text": "legacy text",
                       "anatomical_region": "synthetic region", "modality": "synthetic modality",
                       "claim_text": "legacy assertion", "label": "支持", "rationale": "synthetic rationale",
                       "expert_adjudicated": False, "image_paths": ["images/synthetic-0.png"],
                       "image_source_case_idx": 0, "image_source_url": "https://example.test/0",
                       "text_source_case_idx": 0, "text_source_url": "https://example.test/0"}
        self.current = [copy.deepcopy(self.legacy)]
        inputs, reviews = [], []
        for i in (1, 2):
            record = {"claim_id": f"claim-new-{i}", "group_id": None, "clinical_text": f"new text {i}",
                      "anatomical_region": f"synthetic region {i}", "modality": "synthetic modality",
                      "claim_text": f"new assertion {i}",
                      "label": "支持" if i == 1 else "反驳", "rationale": "synthetic rationale",
                      "expert_adjudicated": False,
                      "image_paths": [f"images/synthetic-{i % 2}.png"],
                      "image_source_case_idx": i, "image_source_url": f"https://example.test/{i}",
                      "text_source_case_idx": i, "text_source_url": f"https://example.test/{i}"}
            self.current.append(record)
            image_sha = self.manifest[record["image_paths"][0]]
            request = {"schema": "independent-claim-input-1", "instructions": "synthetic protocol",
                       "claim_id": record["claim_id"], "clinical_text": record["clinical_text"],
                       "claim_text": record["claim_text"],
                       "image_paths": [{"file": "images/" + image_sha[:24] + ".png", "sha256": image_sha}]}
            key = sha256(encoded(request))
            inputs.append({"input_sha256": key, "input": request})
            reviews.append({"claim_id": record["claim_id"], "review_run_id": f"run-{i}",
                            "reviewer_id": f"/synthetic/{i}", "reviewer_kind": "ai_agent",
                            "human_expert": False, "expert_adjudicated": False, "blind": True,
                            "independent": True, "access_whitelist_followed": True,
                            "input_sha256": key, "image_sha256": [image_sha], "label": record["label"],
                            "quality": "clear", "image_necessary": True,
                            "visible_evidence": ["synthetic evidence"], "rationale": "synthetic rationale",
                            "ambiguity": "none", "leakage": "none"})
        self.docs = {
            "first_set_reviews.jsonl": [],
            "second_set_pre_review_items.jsonl": [copy.deepcopy(self.legacy)],
            "second_set_initial_blind_reviews.jsonl": [{
                "claim_ids": [self.legacy["claim_id"]], "version": "final_or_deleted",
                "audit": {"agent_id": "independent_agent", "disposition": "accepted_without_revision",
                          "fork_turns": "none",
                          "input_image_sha256": self.manifest[self.legacy["image_paths"][0]],
                          "result": {"label": self.legacy["label"], "expert_adjudicated": False}}}],
            "second_set_review_inputs.jsonl": inputs,
            "second_set_independent_reviews.jsonl": reviews,
        }
        for name in REVIEW_FILES:
            self.write(name, self.docs[name])

    def write(self, name, value):
        raw = b"".join(encoded(row) for row in value) if name.endswith(".jsonl") else encoded(value)
        (self.root / "audits" / name).write_bytes(raw)
        self.manifest["audits/" + name] = sha256(raw)

    def check(self):
        return validate_audits(self.root, self.manifest, [], self.current, [])

    def test_compact_evidence_covers_every_current_record(self):
        summary = self.check()
        self.assertEqual(summary["audits"], 5)
        self.assertEqual(summary["independently_reviewed_claims"], 3)
        self.assertEqual(summary["labels"], {"支持": 2, "反驳": 1})

    def test_only_clear_final_reviews_are_retained(self):
        reviews = copy.deepcopy(self.docs["second_set_independent_reviews.jsonl"])
        reviews[0]["quality"] = "ambiguous"
        self.write("second_set_independent_reviews.jsonl", reviews)
        with self.assertRaisesRegex(IntegrityError, "Invalid final independent review judgment"):
            self.check()

    def test_changed_claim_cannot_reuse_a_stale_review(self):
        self.current[1]["claim_text"] += " changed"
        with self.assertRaisesRegex(IntegrityError, "does not bind to final record"):
            self.check()

    def test_missing_or_duplicate_coverage_is_rejected(self):
        reviews = copy.deepcopy(self.docs["second_set_independent_reviews.jsonl"])
        self.write("second_set_independent_reviews.jsonl", reviews[:-1])
        with self.assertRaisesRegex(IntegrityError, "coverage"):
            self.check()
        extra = copy.deepcopy(reviews[0])
        extra["review_run_id"] = "run-extra"
        self.write("second_set_independent_reviews.jsonl", reviews + [extra])
        with self.assertRaisesRegex(IntegrityError, "exactly one applicable review"):
            self.check()

    def test_legacy_claim_must_match_its_baseline_and_review(self):
        self.current[0]["claim_text"] += " changed"
        with self.assertRaisesRegex(IntegrityError, "Legacy claim changed"):
            self.check()

    def test_altered_blind_input_is_rejected(self):
        inputs = copy.deepcopy(self.docs["second_set_review_inputs.jsonl"])
        inputs[0]["input"]["claim_text"] += " changed"
        self.write("second_set_review_inputs.jsonl", inputs)
        with self.assertRaisesRegex(IntegrityError, "Duplicate or altered blind-review input"):
            self.check()


if __name__ == "__main__":
    unittest.main()
