"""Successor evidence must survive re-signing and bind the actual final scenes."""
import copy
import json
from pathlib import Path
import tempfile
import unittest

from benchmark._core import IntegrityError, canonical, sha256
from benchmark.data.review import REVIEW_FILES, field_changes, release_counts, validate_successor_audits


def encoded(value):
    return (canonical(value) + "\n").encode()


class SuccessorReviewTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "audits").mkdir()
        self.manifest = {f"images/synthetic-{i}.png": sha256(str(i).encode()) for i in range(12)}
        self.original = [{"claim_id": f"claim-{i:04d}", "clinical_text": f"synthetic text {i}",
                          "claim": f"synthetic assertion {i}", "images": [f"images/synthetic-{i % 12}.png"],
                          "label": "支持", "answer": "支持", "group_id": None,
                          "text_source_case_idx": i, "image_source_case_idx": i}
                         for i in range(1, 544)]
        self.current = copy.deepcopy(self.original)
        pending = self.original[74:]
        inputs, reviews, batches, accesses, dispositions = [], [], [], [], []
        for start in range(0, 469, 12):
            group = pending[start:start + 12]
            batch_id = f"b{start // 12 + 1:03d}"
            run = "synthetic-" + batch_id
            reviewer = "/synthetic/" + batch_id
            raw = []
            displayed = []
            for row in group:
                image_sha = self.manifest[row["images"][0]]
                image = "images/" + image_sha[:24] + ".png"
                request = {"schema": "independent-claim-input-1", "instructions": "synthetic protocol",
                           "claim_id": row["claim_id"], "clinical_text": row["clinical_text"],
                           "claim": row["claim"], "images": [{"file": image, "sha256": image_sha}]}
                key = sha256(encoded(request))
                inputs.append({"input_sha256": key, "input": request})
                review = {"claim_id": row["claim_id"], "review_run_id": run, "reviewer_id": reviewer,
                          "blind": True, "independent": True, "access_whitelist_followed": True,
                          "reviewer_kind": "ai_agent", "human_expert": False, "expert_adjudicated": False,
                          "input_sha256": key, "image_sha256": [image_sha], "label": "支持",
                          "quality": "clear", "image_necessary": True, "visible_evidence": ["synthetic evidence"],
                          "rationale": "synthetic rationale", "ambiguity": "none", "leakage": "none"}
                reviews.append(review)
                raw.append(encoded(review))
                displayed.append(image)
                dispositions.append({"original_claim_id": row["claim_id"], "before": copy.deepcopy(row),
                                     "after": copy.deepcopy(row), "final_claim_id": row["claim_id"],
                                     "field_changes": {}, "status": "retained", "reason": "synthetic reason",
                                     "operator": "synthetic adjudicator", "at": "synthetic timestamp",
                                     "remaining_label_ambiguity": False, "ambiguity_resolution": "synthetic resolution",
                                     "review_references": [{"review_run_id": run, "claim_id": row["claim_id"]}]})
            access_sha = sha256(batch_id.encode())
            batches.append({"batch_id": batch_id, "records": len(group), "output_sha256": sha256(b"".join(raw)),
                            "access_report_sha256": access_sha})
            accesses.append({"batch_id": batch_id, "claim_ids": [r["claim_id"] for r in group],
                             "review_run_id": run, "reviewer_id": reviewer, "fork_turns": "none",
                             "access_whitelist_followed": True, "declared_outside_access": False,
                             "declaration_kind": "reviewer_attestation_not_os_access_log", "shared_filesystem": True,
                             "access_report_sha256": access_sha, "displayed_images": displayed})
        self.docs = {
            "second_set_pre_review_items.jsonl": self.original,
            "second_set_review_inputs.jsonl": inputs,
            "second_set_independent_reviews.jsonl": reviews,
            "second_set_review_dispositions.jsonl": dispositions,
            "second_set_review_groups.jsonl": [],
            "second_set_review_access.jsonl": accesses,
            "second_set_review_seal.json": {"records": 469, "batches": batches,
                                            "gold_comparison_permitted_after_this_seal": True},
            "second_set_review_summary.json": {},
        }
        for name in REVIEW_FILES:
            if name != "second_set_review_summary.json":
                self.write(name, self.docs[name])
        self.docs["second_set_review_summary.json"] = {
            "counts": release_counts(self.current), "initial_review_records": 469,
            "legacy_unchanged_records": 74, "all_final_have_independent_review": True,
            "expert_adjudicated": False, "dispositions": {"retained": 469}, "review_calls": 469,
            "initial_review_seal_sha256": self.manifest["audits/second_set_review_seal.json"],
        }
        self.write("second_set_review_summary.json", self.docs["second_set_review_summary.json"])

    def write(self, name, value):
        raw = b"".join(encoded(r) for r in value) if name.endswith(".jsonl") else encoded(value)
        (self.root / "audits" / name).write_bytes(raw)
        self.manifest["audits/" + name] = sha256(raw)

    def check(self):
        return validate_successor_audits(self.root, self.manifest, [], self.current, [])

    def test_complete_history_and_final_scenes_are_accepted(self):
        self.assertEqual(self.check()["independently_reviewed_claims"], 543)

    def test_resigning_cannot_hide_changed_initial_review(self):
        reviews = copy.deepcopy(self.docs["second_set_independent_reviews.jsonl"])
        reviews[0]["label"] = "反驳"
        self.write("second_set_independent_reviews.jsonl", reviews)
        with self.assertRaisesRegex(IntegrityError, "changed after sealing"):
            self.check()

    def test_every_original_needs_a_disposition(self):
        self.write("second_set_review_dispositions.jsonl", self.docs["second_set_review_dispositions.jsonl"][:-1])
        with self.assertRaisesRegex(IntegrityError, "exactly one final disposition"):
            self.check()

    def test_unchanged_version_cannot_be_relabelled_behind_the_review(self):
        row = self.current[74]
        row["label"] = row["answer"] = "反驳"
        decision = self.docs["second_set_review_dispositions.jsonl"][0]
        decision["after"] = copy.deepcopy(row)
        decision["field_changes"] = field_changes(decision["before"], row)
        self.write("second_set_review_dispositions.jsonl", self.docs["second_set_review_dispositions.jsonl"])
        with self.assertRaisesRegex(IntegrityError, "Retained claim was modified"):
            self.check()

    def test_new_version_cannot_reuse_stale_scene_review(self):
        row = self.current[74]
        row["claim_id"] = "revision-synthetic"
        row["claim"] += " changed scope"
        decision = self.docs["second_set_review_dispositions.jsonl"][0]
        decision.update(status="revised", after=copy.deepcopy(row), final_claim_id=row["claim_id"])
        decision["field_changes"] = field_changes(decision["before"], row)
        self.write("second_set_review_dispositions.jsonl", self.docs["second_set_review_dispositions.jsonl"])
        with self.assertRaisesRegex(IntegrityError, "lacks applicable clear matching independent review"):
            self.check()

    def test_retained_scene_cannot_keep_unresolved_label_dispute(self):
        self.docs["second_set_review_dispositions.jsonl"][0]["remaining_label_ambiguity"] = True
        self.write("second_set_review_dispositions.jsonl", self.docs["second_set_review_dispositions.jsonl"])
        with self.assertRaisesRegex(IntegrityError, "unresolved label ambiguity"):
            self.check()

    def test_final_version_requires_clear_review_not_just_an_adjudication_claim(self):
        reviews = copy.deepcopy(self.docs["second_set_independent_reviews.jsonl"])
        reviews[0]["quality"] = "ambiguous"
        self.write("second_set_independent_reviews.jsonl", reviews)
        seal = copy.deepcopy(self.docs["second_set_review_seal.json"])
        seal["batches"][0]["output_sha256"] = sha256(b"".join(encoded(row) for row in reviews[:12]))
        self.write("second_set_review_seal.json", seal)
        with self.assertRaisesRegex(IntegrityError, "clear matching"):
            self.check()

    def test_every_baseline_group_needs_an_explicit_terminal_disposition(self):
        for row in self.current[74:76]:
            row["group_id"] = "synthetic-missing-disposition"
        for row in self.original[74:76]:
            row["group_id"] = "synthetic-missing-disposition"
        for decision, row in zip(self.docs["second_set_review_dispositions.jsonl"][:2], self.current[74:76]):
            decision["before"] = copy.deepcopy(row)
            decision["after"] = copy.deepcopy(row)
        self.write("second_set_pre_review_items.jsonl", self.original)
        self.write("second_set_review_dispositions.jsonl", self.docs["second_set_review_dispositions.jsonl"])
        with self.assertRaisesRegex(IntegrityError, "needs a terminal disposition"):
            self.check()

    def test_a_withdrawn_group_cannot_still_be_counted(self):
        for row in self.current[74:76]:
            row["group_id"] = "synthetic-withdrawn"
        for row in self.original[74:76]:
            row["group_id"] = "synthetic-withdrawn"
        for decision, row in zip(self.docs["second_set_review_dispositions.jsonl"][:2], self.current[74:76]):
            decision["before"] = copy.deepcopy(row)
            decision["after"] = copy.deepcopy(row)
        self.write("second_set_pre_review_items.jsonl", self.original)
        self.write("second_set_review_dispositions.jsonl", self.docs["second_set_review_dispositions.jsonl"])
        self.write("second_set_review_groups.jsonl", [{"group_id": "synthetic-withdrawn", "status": "withdrawn",
                                                       "claim_ids": [], "scoring_eligible": False}])
        with self.assertRaisesRegex(IntegrityError, "Withdrawn group still counted"):
            self.check()


if __name__ == "__main__":
    unittest.main()
