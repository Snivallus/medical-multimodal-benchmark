import copy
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

if __name__ == "__main__":
    unittest.main()
