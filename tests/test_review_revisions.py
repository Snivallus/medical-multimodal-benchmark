"""Check that a second review gets gold-free inputs and immutable identities."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


REPOSITORY = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("prepare_review_revisions",
                                             REPOSITORY / "audit-handoff/prepare_review_revisions.py")
revision = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(revision)


class RevisionPreparationTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.work = self.root / ".tmp/v6_reaudit"
        self.addCleanup(patch.stopall)
        patch.object(revision, "ROOT", self.root).start()
        patch.object(revision, "WORK", self.work).start()
        (self.root / "audit-handoff").mkdir()
        (self.root / "audit-handoff/reviewer_protocol.md").write_text("synthetic protocol", encoding="utf-8")
        image = self.work / "baseline/benchmark/images/fixture.png"
        image.parent.mkdir(parents=True)
        image.write_bytes(b"synthetic medical-image binding fixture")
        revision.workflow.write(self.work / "baseline/benchmark/second_set/items.jsonl", {"claim_id": "old"})
        revision.workflow.write(self.work / "campaign.json", {
            "inputs": {"old": {}}, "baseline_commit": "synthetic", "baseline_manifest_sha256": "synthetic"})
        revision.workflow.write(self.work / "initial_seal.json", {
            "campaign_sha256": revision.workflow.digest((self.work / "campaign.json").read_bytes())})
        self.proposal = {"original_claim_id": "old", "operator": "synthetic-adjudicator",
                         "trigger": "synthetic-disagreement", "reason": "synthetic medical reason",
                         "candidate": {"claim_id": "new-1", "clinical_text": "synthetic text",
                                       "claim": "synthetic proposition", "images": ["images/fixture.png"],
                                       "label": "信息不足", "rationale": "secret gold rationale",
                                       "group_id": "secret group"}}
        self.input = self.work / "proposal.jsonl"
        self.save([self.proposal])

    def save(self, rows):
        self.input.write_bytes(b"".join(revision.workflow.encoded(r) for r in rows))

    def test_gold_is_archived_but_never_sent_to_the_fresh_reviewer(self):
        result = revision.prepare(self.input)
        self.assertEqual(result["records_added"], 1)
        request = json.loads((self.work / "revisions/blinded/inputs/new-1.json").read_bytes())
        self.assertEqual(set(request), {"schema", "instructions", "claim_id", "clinical_text", "claim", "images"})
        self.assertNotIn("fixture", request["images"][0]["file"])
        self.assertEqual((self.work / "revisions/proposals/wave-001.jsonl").read_bytes(), self.input.read_bytes())

    def test_existing_version_cannot_be_replaced_and_prior_bytes_stay_identical(self):
        revision.prepare(self.input)
        campaign = self.work / "revisions/campaign.json"
        original = campaign.read_bytes()
        self.proposal["candidate"]["claim"] = "changed after reviewing"
        self.save([self.proposal])
        with self.assertRaisesRegex(ValueError, "already exists"):
            revision.prepare(self.input)
        self.assertEqual(campaign.read_bytes(), original)

    def test_same_claim_and_image_are_never_compared_inside_one_context(self):
        second = json.loads(json.dumps(self.proposal))
        second["candidate"]["claim_id"] = "new-2"
        self.save([self.proposal, second])
        result = revision.prepare(self.input)
        self.assertEqual(len(result["batches_added"]), 2)
        self.assertTrue(all(len(b["claim_ids"]) == 1 for b in result["batches_added"]))

    def test_missing_seal_or_reusing_original_identity_is_rejected(self):
        seal = self.work / "initial_seal.json"
        raw = seal.read_bytes()
        seal.unlink()
        with self.assertRaisesRegex(ValueError, "Seal all"):
            revision.prepare(self.input)
        seal.write_bytes(raw)
        self.proposal["candidate"]["claim_id"] = "old"
        self.save([self.proposal])
        with self.assertRaisesRegex(ValueError, "already exists"):
            revision.prepare(self.input)


if __name__ == "__main__":
    unittest.main()
