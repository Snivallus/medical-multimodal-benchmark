import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from benchmark._core import IntegrityError, sha256
from benchmark.data import validate_dataset, verify_manifest
from benchmark.data.artifacts import checked_directory, json_records, records
from benchmark.data.dataset import validate_records
from benchmark.data.validation import _validate_safe_fields, validate_public_audits
from tests.benchmark._fixtures import DATA, digest


class PublicDataContractTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.digest = digest()
        manifest, raw = checked_directory(DATA, cls.digest)
        cls.manifest = manifest
        cls.first_set = json_records(raw["first_set/items.json"])
        cls.second_set = json_records(raw["second_set/items.json"])
        cls.sources = records(raw["sources/index.jsonl"])
        cls.excerpts = records(raw["sources/reviewed_excerpts.jsonl"])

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

    def test_json_record_schema_and_order(self):
        for record in self.first_set:
            expected = ["item_id", "question_type"]
            if "diagnostic_scope" in record:
                expected.append("diagnostic_scope")
            expected.extend(["question_text"])
            if record["question_type"] == "diagnosis":
                expected.append("clinical_findings")
            expected.extend(["options", "correct_option_ids", "image_paths", "source_case_idx", "source_url"])
            self.assertEqual(list(record), expected)
        self.assertEqual([record["question_type"] for record in self.first_set],
                         ["diagnosis"] * 131 + ["finding"] * 125)
        for part in (self.first_set[:131], self.first_set[131:]):
            self.assertEqual([record["source_case_idx"] for record in part],
                             sorted(record["source_case_idx"] for record in part))

        second_keys = ["claim_id", "group_id", "clinical_text", "anatomical_region", "modality",
                       "claim_text", "label", "rationale", "expert_adjudicated", "image_paths",
                       "image_source_case_idx", "image_source_url", "text_source_case_idx", "text_source_url"]
        self.assertTrue(all(list(record) == second_keys for record in self.second_set))
        order = {"支持": 0, "反驳": 1, "信息不足": 2}
        keys = [(0 if record["group_id"] is not None else 1, record["group_id"] or "",
                 order[record["label"]], record["claim_id"]) for record in self.second_set]
        self.assertEqual(keys, sorted(keys))

    def test_semantic_tampering_is_rejected_by_record_validation(self):
        first_set = copy.deepcopy(self.first_set)
        second_set = copy.deepcopy(self.second_set)
        sources = copy.deepcopy(self.sources)
        manifest = copy.deepcopy(self.manifest)
        # Refuse a changed gold label before changing any manifest bytes, a
        # label/answer mismatch, a text difference inside a group, and a claim
        # with another source's image.
        bad = copy.deepcopy(first_set)
        bad[0]["correct_option_ids"] = ["A"]
        with self.assertRaises(IntegrityError):
            validate_public_audits(DATA, manifest, bad, second_set, sources, self.excerpts)
        bad = copy.deepcopy(second_set)
        bad[0]["label"] = "反驳"
        with self.assertRaises(IntegrityError):
            validate_records(first_set, bad, sources, manifest)
        bad = copy.deepcopy(second_set)
        group_id = next(r["group_id"] for r in bad if r["group_id"] is not None)
        member = next(r for r in bad if r["group_id"] == group_id)
        member["claim_text"] = member["claim_text"] + "（被改写）"
        with self.assertRaises(IntegrityError):
            validate_records(first_set, bad, sources, manifest)
        bad = copy.deepcopy(second_set)
        bad[0]["image_paths"] = [next(r["image_paths"][0] for r in first_set
                                      if r["source_case_idx"] != bad[0]["image_source_case_idx"])]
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
            path = root / "audits/second_set_independent_reviews.jsonl"
            rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            rows[0]["quality"] = "ambiguous"
            path.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"
                                    for row in rows), encoding="utf-8")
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
