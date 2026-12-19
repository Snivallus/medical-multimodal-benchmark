import copy
from collections import Counter
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from benchmark._core import IntegrityError, sha256
from benchmark.data import validate_dataset, verify_manifest
from benchmark.data.artifacts import checked_directory, records
from benchmark.data.dataset import validate_records
from benchmark.data.validation import _validate_safe_fields, validate_public_audits
from tests.benchmark._fixtures import DATA, digest


class PublicDataContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.digest = digest()
        manifest, raw = checked_directory(DATA, cls.digest)
        cls.manifest = manifest
        names = ("first_set/items.jsonl", "second_set/items.jsonl",
                 "sources/index.jsonl", "sources/reviewed_excerpts.jsonl")
        cls.first_set, cls.second_set, cls.sources, cls.excerpts = (records(raw[name]) for name in names)
        latest = DATA / "audits/second_set_review_summary.json"
        cls.reviewed = json.loads(latest.read_text(encoding="utf-8")) if latest.exists() else None

    def test_real_package_has_expected_contract(self):
        self.assertEqual(self.digest, sha256((DATA / "MANIFEST.json").read_bytes()))
        self.assertEqual(len(self.manifest), 292 if self.reviewed else 284)
        self.assertEqual(len(self.first_set), 256)
        expected = self.reviewed["counts"] if self.reviewed else {
            "records": 543, "labels": {"支持": 298, "反驳": 219, "信息不足": 26},
            "groups": 207, "group_sizes": {"2": 123, "3": 84}, "standalone_records": 45,
            "reuse": {"union_sources": 255, "text_sources": 252,
                      "maximum_text_uses": 3, "image_sources": 255, "maximum_image_uses": 8},
        }
        self.assertEqual(len(self.second_set), expected["records"])
        self.assertEqual(len(self.sources), 256)
        self.assertEqual(len(self.excerpts), 256)
        self.assertEqual(len({n for n in self.manifest if n.startswith("images/")}), 261)
        self.assertEqual(Counter(r["type"] for r in self.first_set), {"diagnosis": 131, "finding": 125})
        self.assertEqual(Counter(r["label"] for r in self.second_set), expected["labels"])
        grouped = Counter(r["group_id"] for r in self.second_set if r["group_id"] is not None)
        self.assertEqual(len(grouped), expected["groups"])
        self.assertEqual(Counter(grouped.values()), {int(k): v for k, v in expected["group_sizes"].items()})
        self.assertEqual(sum(r["group_id"] is None for r in self.second_set), expected["standalone_records"])
        self.assertEqual(len({r["text_source_case_idx"] for r in self.second_set} |
                             {r["image_source_case_idx"] for r in self.second_set}), expected["reuse"]["union_sources"])
        self.assertEqual(len({r["text_source_case_idx"] for r in self.second_set}), expected["reuse"]["text_sources"])
        self.assertEqual(max(Counter(r["text_source_case_idx"] for r in self.second_set).values()),
                         expected["reuse"]["maximum_text_uses"])
        self.assertEqual(len({r["image_source_case_idx"] for r in self.second_set}), expected["reuse"]["image_sources"])
        self.assertEqual(max(Counter(r["image_source_case_idx"] for r in self.second_set).values()),
                         expected["reuse"]["maximum_image_uses"])
        self.assertEqual(sum(r["expert_adjudicated"] is False for r in self.second_set), len(self.second_set))
        # The public validator checks ids, sources, image ownership, proof and
        # every audit cross-reference; it returns the typed counts above.
        report = validate_dataset(DATA, self.digest)
        self.assertEqual(report["status"], "benchmark_verified")
        self.assertEqual((report["items"], report["claims"], report["groups"], report["standalone"],
                          report["images"], report["audits"]),
                         (256, expected["records"], expected["groups"], expected["standalone_records"],
                          261, 23 if self.reviewed else 15))
        if self.reviewed:
            self.assertEqual(report["independently_reviewed_claims"], len(self.second_set))
            self.assertTrue(self.reviewed["all_final_have_independent_review"])
        self.assertFalse(report["expert_adjudicated"])

    def test_manifest_covers_exact_directory_and_rejects_hash_or_membership_tamper(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "benchmark"
            shutil.copytree(DATA, root)
            manifest, _ = checked_directory(root, self.digest)
            self.assertEqual(set(manifest) | {"MANIFEST.json"}, {p.relative_to(root).as_posix()
                                                                  for p in root.rglob("*") if p.is_file()})
            target = root / "sources/reviewed_excerpts.jsonl"
            original = target.read_bytes()
            target.write_bytes(original + b"\n")
            with self.assertRaises(IntegrityError):
                checked_directory(root, self.digest)
            target.write_bytes(original)
            (root / "unlisted.txt").write_text("extra", encoding="utf-8")
            with self.assertRaises(IntegrityError):
                checked_directory(root, self.digest)
            (root / "unlisted.txt").unlink()
            image = root / "images/case-1373-02.png"
            original_image = image.read_bytes()
            image.unlink()
            with self.assertRaises(IntegrityError):
                checked_directory(root, self.digest)
            image.write_bytes(original_image)
            self.assertEqual(checked_directory(root, self.digest)[0], manifest)
            with self.assertRaises(IntegrityError):
                checked_directory(root, "0" * 64)

    def test_semantic_tampering_is_rejected_by_record_validation(self):
        first_set = copy.deepcopy(self.first_set)
        second_set = copy.deepcopy(self.second_set)
        sources = copy.deepcopy(self.sources)
        manifest = copy.deepcopy(self.manifest)
        # Refuse a changed gold label before changing any manifest bytes, a
        # label/answer mismatch, a text difference inside a group, and a claim
        # with another source's image.
        bad = copy.deepcopy(first_set)
        bad[0]["correct_ids"] = ["A"]
        with self.assertRaises(IntegrityError):
            validate_public_audits(DATA, manifest, bad, second_set, sources, self.excerpts)
        bad = copy.deepcopy(second_set)
        bad[0]["label"] = "反驳"
        with self.assertRaises(IntegrityError):
            validate_records(first_set, bad, sources, manifest)
        bad = copy.deepcopy(second_set)
        group_id = next(r["group_id"] for r in bad if r["group_id"] is not None)
        member = next(r for r in bad if r["group_id"] == group_id)
        member["claim"] = member["claim"] + "（被改写）"
        with self.assertRaises(IntegrityError):
            validate_records(first_set, bad, sources, manifest)
        bad = copy.deepcopy(second_set)
        bad[0]["images"] = [next(r["images"][0] for r in first_set if r["source_case_idx"] != bad[0]["image_source_case_idx"])]
        with self.assertRaises(IntegrityError):
            validate_records(first_set, bad, sources, manifest)
        bad = copy.deepcopy(second_set)
        bad[0]["expert_adjudicated"] = True
        with self.assertRaises(IntegrityError):
            validate_records(first_set, bad, sources, manifest)
        validate_records(first_set, second_set, sources, manifest)

    def test_changed_audit_or_broken_manifest_evidence_is_rejected(self):
        # Re-signing the manifest must not make altered audit evidence acceptable.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "benchmark"
            shutil.copytree(DATA, root)
            path = root / "audits/first_set_carryover.json"
            document = json.loads(path.read_text(encoding="utf-8"))
            document["image_bytes_identical"] = True
            document["files"]["images/case-0001-01.png"] = "0" * 64
            path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
            from benchmark._core import atomic_json
            manifest = json.loads((root / "MANIFEST.json").read_text(encoding="utf-8"))
            manifest[path.relative_to(root).as_posix()] = sha256(path.read_bytes())
            atomic_json(root / "MANIFEST.json", manifest)
            with self.assertRaises(IntegrityError):
                validate_dataset(root)

    def test_missing_audit_row_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(DATA / "audits", root / "audits")
            (root / "sources").mkdir()
            shutil.copy2(DATA / "sources/reviewed_excerpts.jsonl", root / "sources/reviewed_excerpts.jsonl")
            path = root / "audits/first_set_reviews.jsonl"
            lines = path.read_text(encoding="utf-8").splitlines()
            path.write_text("\n".join(lines[:-1]) + "\n", encoding="utf-8")
            with self.assertRaises(IntegrityError):
                validate_public_audits(root, self.manifest, self.first_set, self.second_set,
                                       self.sources, self.excerpts)

    def test_prompt_projection_and_blank_digest_are_validated(self):
        bad = copy.deepcopy(self.first_set)
        del bad[0]["options"]["E"]
        with self.assertRaises(IntegrityError):
            _validate_safe_fields(DATA, bad, self.second_set)
        with self.assertRaises(IntegrityError):
            validate_dataset(DATA, "")

    def test_completion_ledger_must_cover_every_new_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            shutil.copytree(DATA / "audits", root / "audits")
            (root / "sources").mkdir()
            shutil.copy2(DATA / "sources/reviewed_excerpts.jsonl", root / "sources/reviewed_excerpts.jsonl")
            path = root / "audits/second_set_completion_ledger.jsonl"
            lines = path.read_text(encoding="utf-8").splitlines()
            row = json.loads(lines[0])
            row["claim_ids"] = row["claim_ids"][:1]
            lines[0] = json.dumps(row, ensure_ascii=False)
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            manifest = dict(self.manifest)
            manifest["audits/second_set_completion_ledger.jsonl"] = sha256(path.read_bytes())
            with self.assertRaisesRegex(IntegrityError, "Completion ledger does not cover"):
                validate_public_audits(root, manifest, self.first_set, self.second_set,
                                       self.sources, self.excerpts)


if __name__ == "__main__":
    unittest.main()
