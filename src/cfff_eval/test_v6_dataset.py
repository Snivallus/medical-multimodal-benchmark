"""Trusted directory and execution/scoring integration; synthetic fixtures only."""

import copy
import json
import os
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch
import uuid

from PIL import Image
from PIL.PngImagePlugin import PngInfo

from src.cfff_eval import v6_dataset as ds
from src.cfff_eval import v6_execution as ex
from src.cfff_eval import v6_metrics as m
from src.cfff_eval import v6_runtime as rt


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.parent = Path(__file__).resolve().parents[2] / ".tmp/v6_build/tests"
        self.root = self.parent / ("dataset-" + uuid.uuid4().hex)
        self.frozen = self.root / "frozen"
        (self.frozen / "images").mkdir(parents=True)
        self.addCleanup(self.cleanup)
        for name, color in (("a", "gray"), ("b", "white"), ("c", "black")):
            Image.new("RGB", (8, 6), color).save(self.frozen / "images" / (name + ".png"))
        self.items = [self.item("d", 1), self.item("f", 2, "finding"), self.item("d2", 3)]
        self.conflicts = [self.conflict("a", 1, "支持"), self.conflict("b", 2, "反驳")]
        self.sources = [{"case_idx": i, "source_url": f"https://example.invalid/source/{i}",
                         "source_text": "SOURCE-SENTINEL"} for i in (1, 2, 3)]
        (self.frozen / "audit.txt").write_text("AUDIT-SENTINEL", encoding="utf8")
        self.conditions = {"experiment_id": "synthetic-dataset",
            "model": {"name": "synthetic", "version": None, "endpoint_id": "offline-simulation"},
            "inference": {"temperature": 0, "top_p": 1, "max_tokens": 64, "seed": 7},
            "git_commit": "synthetic", "git_dirty": True}
        self.write_records()

    def cleanup(self):
        self.assertTrue(self.root.resolve().is_relative_to(self.parent.resolve()))
        shutil.rmtree(self.root)

    def item(self, key, source, kind="diagnosis"):
        return {"item_id": key, "source_case_idx": source, "type": kind,
                "source_url": f"https://example.invalid/source/{source}",
                "correct_ids": ["D"], "stem": "合成背景。", "clinical_findings": "合成所见。" if kind == "diagnosis" else "",
                "options": {k: "合成选项" + k for k in "ABCDE"},
                "images": ["images/" + "abc"[source - 1] + ".png"], "audit": "ITEM-AUDIT-SENTINEL"}

    def conflict(self, key, source, label):
        return {"conflict_id": key, "pair_id": "PAIR-SENTINEL", "label": label, "answer": label,
                "clinical_text": "合成背景。", "claim": "合成可见主张。", "rationale": "RATIONALE-SENTINEL",
                "text_source_case_idx": 1, "image_source_case_idx": source,
                "text_source_url": "https://example.invalid/source/1",
                "image_source_url": f"https://example.invalid/source/{source}",
                "images": ["images/" + "abc"[source - 1] + ".png"]}

    def write_records(self):
        for name, rows in zip(ds.RECORD_FILES, (self.items, self.conflicts, self.sources)):
            (self.frozen / name).write_text("\n".join(rt.canonical(r) for r in rows) + "\n", encoding="utf8")
        self.seal()

    def seal(self):
        manifest = {p.relative_to(self.frozen).as_posix(): rt.sha256(p.read_bytes())
                    for p in self.frozen.rglob("*") if p.is_file() and p.name != ds.MANIFEST}
        rt.atomic_json(self.frozen / ds.MANIFEST, manifest)
        self.digest = rt.sha256((self.frozen / ds.MANIFEST).read_bytes())

    def load(self, **kwargs):
        return ds.load_dataset(self.frozen, self.digest, **kwargs)

    def test_default_projection_and_gold_isolation(self):
        data = self.load()
        self.assertEqual(len(data.inputs.tasks), 12)  # 2*3 + finding*2 + 2 conflicts*2
        for task in data.inputs.tasks:
            body = rt.canonical(task.messages())
            for secret in ("SENTINEL", "example.invalid", "source_case_idx", "correct_ids", "pair_id"):
                self.assertNotIn(secret, body)
        self.assertEqual(m.scoring_catalog(data.items, data.conflicts), m.scoring_catalog(self.items, self.conflicts))
        self.assertNotIn("SENTINEL", data._items_json)
        self.assertNotIn("RATIONALE-SENTINEL", data._conflicts_json)
        changed = data.items
        changed[0]["correct_ids"] = ["A"]
        self.assertEqual(data.items[0]["correct_ids"], ["D"])

    def test_every_file_verified_even_unselected_audits_and_sources(self):
        for name in ("audit.txt", "sources.jsonl", "conflict_items.jsonl", "images/b.png"):
            path = self.frozen / name
            original = path.read_bytes()
            path.write_bytes(original + b" ")
            with self.subTest(name=name), self.assertRaises(rt.IntegrityError):
                self.load(modes={"items": ["clinical_only"]})
            path.write_bytes(original)

    def test_exact_directory_membership_and_manifest_digest(self):
        extra = self.frozen / "extra.txt"
        extra.write_text("synthetic", encoding="utf8")
        with self.assertRaises(rt.IntegrityError):
            self.load()
        extra.unlink()
        with self.assertRaises(rt.IntegrityError):
            ds.load_dataset(self.frozen, "a" * 64)
        path = self.frozen / "audit.txt"
        path.unlink()
        with self.assertRaises(rt.IntegrityError):
            self.load()

    def test_portable_paths_and_reserved_namespace(self):
        for name in ("../x", "/x", "x\\a", "@scoring_catalog", "x:y", "x/./a", "x//a", "x. ", "NUL.txt", "x\n"):
            with self.subTest(name=name), self.assertRaises(rt.IntegrityError):
                ds.portable_path(name)
        path = self.frozen / ds.MANIFEST
        old = path.read_bytes()
        doc = json.loads(old)
        doc["IMAGES/A.PNG"] = doc["images/a.png"]
        rt.atomic_json(path, doc)
        self.digest = rt.sha256(path.read_bytes())
        with self.assertRaises(rt.IntegrityError):
            self.load()

    def test_duplicate_json_keys_and_nonfinite_json_rejected(self):
        path = self.frozen / "items.jsonl"
        old = path.read_bytes()
        for content in (b'{"item_id":"a","item_id":"b"}', b'{"n":NaN}', b'null'):
            path.write_bytes(content)
            self.seal()
            with self.subTest(content=content), self.assertRaises(rt.IntegrityError):
                self.load()
        path.write_bytes(old)

    def test_modes_are_whole_sets_and_findings_scope(self):
        only = self.load(modes={"items": ["clinical_findings"]})
        self.assertEqual(len(only.inputs.tasks), 2)
        for modes in ({}, {"other": ["clinical_only"]}, {"items": []}, {"items": ["clinical_only"] * 2},
                      {"items": "clinical_only"}, {"conflicts": ["clinical_findings"]}):
            with self.subTest(modes=modes), self.assertRaises(rt.IntegrityError):
                self.load(modes=modes)
        self.items = [self.items[1]]
        self.sources = [self.sources[1]]
        self.conflicts = []
        for p in (self.frozen / "images").iterdir():
            if p.name != "b.png": p.unlink()
        self.write_records()
        with self.assertRaises(rt.IntegrityError):
            self.load(modes={"items": ["clinical_findings"]})

    def test_invalid_unselected_records_still_rejected(self):
        self.conflicts[0]["answer"] = "反驳"
        self.write_records()
        with self.assertRaises(rt.IntegrityError):
            self.load(modes={"items": ["clinical_only"]})

    def test_source_urls_ownership_and_unreviewed_states(self):
        for scope, key, value in (("items", "source_url", "https://example.invalid/wrong"),
                ("items", "state", "not_reviewed_budget"), ("items", "pilot_quality_limited", True),
                ("sources", "state", "reserved_for_second_set"),
                ("sources", "source_url", "https://user:pass@example.invalid/x"),
                ("conflicts", "image_source_case_idx", 3), ("conflicts", "rationale", ""),
                ("conflicts", "audit_only", True)):
            rows = getattr(self, scope)
            old = copy.deepcopy(rows[0])
            rows[0][key] = value
            self.write_records()
            with self.subTest(scope=scope, key=key), self.assertRaises(rt.IntegrityError):
                self.load()
            rows[0] = old
        self.items[1]["images"] = self.items[0]["images"]
        self.write_records()
        with self.assertRaises(rt.IntegrityError): self.load()

    def test_source_only_supplement_ownership_and_standalone_supported(self):
        self.items.pop()
        self.sources[2]["images"] = ["images/c.png"]
        third = self.conflict("c", 3, "信息不足")
        third.pop("pair_id")
        self.conflicts.append(third)
        self.write_records()
        data = self.load()
        self.assertIsNone(data.conflicts[-1]["pair_id"])

    def test_groups_require_identical_context_and_different_image_evidence(self):
        self.conflicts[1]["claim"] += "不同"
        self.write_records()
        with self.assertRaises(rt.IntegrityError): self.load()
        self.conflicts[1]["claim"] = self.conflicts[0]["claim"]
        self.conflicts[1].update(image_source_case_idx=1, image_source_url=self.conflicts[0]["image_source_url"],
                                 images=self.conflicts[0]["images"])
        self.write_records()
        with self.assertRaises(rt.IntegrityError): self.load()

    def test_corrupt_image_stops_text_only_loading(self):
        (self.frozen / "images/a.png").write_bytes(b"synthetic corrupt image")
        self.seal()
        with self.assertRaises(rt.IntegrityError): self.load(modes={"items": ["clinical_only"]})

    def test_same_rendered_group_images_with_different_metadata_rejected(self):
        metadata = PngInfo()
        metadata.add_text("note", "synthetic alternate metadata")
        Image.new("RGB", (8, 6), "gray").save(self.frozen / "images/b.png", pnginfo=metadata)
        self.seal()
        with self.assertRaisesRegex(rt.IntegrityError, "rendered group"):
            self.load(modes={"conflicts": ["clinical_only"]})

    def test_preprocessing_is_bound_and_different_cap_changes_requests(self):
        data = self.load(preprocessing={"max_pixels": 12})
        self.assertEqual(len(data.inputs.tasks), 12)
        self.assertNotEqual(ds.make_spec(data, **self.conditions), ds.make_spec(self.load(), **self.conditions))

    def test_hardlink_and_quarantined_state_aliases_rejected(self):
        extra = self.frozen / "images/alias.png"
        os.link(self.frozen / "images/a.png", extra)
        self.seal()
        with self.assertRaises(rt.IntegrityError): self.load()
        extra.unlink()
        for scope in ("items", "conflicts", "sources"):
            rows = getattr(self, scope)
            rows[0]["state"] = "quarantined"
            self.write_records()
            with self.subTest(scope=scope), self.assertRaises(rt.IntegrityError): self.load()
            rows[0].pop("state")

    def test_changed_during_preparation_rejected(self):
        original = rt.prepare_task
        def change(*args, **kwargs):
            result = original(*args, **kwargs)
            (self.frozen / "audit.txt").write_text("changed", encoding="utf8")
            return result
        with patch.object(rt, "prepare_task", change), self.assertRaises(rt.IntegrityError): self.load()

    def test_bad_safe_fields_in_unselected_set_rejected(self):
        self.items[0]["options"]["B"] = self.items[0]["options"]["A"]
        self.write_records()
        with self.assertRaises(rt.IntegrityError): self.load(modes={"conflicts": ["clinical_only"]})

    def test_run_identity_stable_gold_and_selection_changes_fork(self):
        data = self.load()
        first = ds.make_spec(data, **self.conditions)
        self.assertEqual(first, ds.make_spec(self.load(), **self.conditions))
        self.items[0]["correct_ids"] = ["B"]
        self.write_records()
        changed = self.load()
        self.assertNotEqual(first, ds.make_spec(changed, **self.conditions))
        with self.assertRaises(rt.IntegrityError): ds.validate_binding(changed, first)
        reduced = self.load(modes={"items": ["clinical_only"]})
        with self.assertRaises(rt.IntegrityError): ds.validate_binding(reduced, ds.make_spec(changed, **self.conditions))
        spec = ds.make_spec(reduced, **self.conditions)
        spec["tasks"].pop()
        with self.assertRaises(rt.IntegrityError): ds.validate_binding(reduced, spec)

    def test_mock_execution_default_three_rounds_score_resume_and_analyze(self):
        data = self.load()
        spec = ds.make_spec(data, **self.conditions)
        calls = []
        def transport(messages, **kwargs):
            calls.append(messages)
            # No gold lookup: intentionally wrong on items and one conflict.
            text = messages[1]["content"][0]["text"]
            return ex.Response('{"selected":["A"],"reason":"synthetic"}' if '"选项"' in text else
                               '{"verdict":"A","why":"synthetic"}')
        management = {"workers": 1, "retries": 1, "timeout_s": 2}
        progress = ds.execute_simulated(self.root / "runs", data, spec, transport, management=management)
        self.assertEqual(len(calls), 36)
        ds.execute_simulated(self.root / "runs", data, spec, transport, management=management)
        self.assertEqual(len(calls), 36)
        store = rt.RunStore(self.root / "runs", spec, management=management)
        docs = m.result_documents(store)
        report = ds.summarize(data, spec, docs)
        self.assertTrue(report["complete"])
        result = ds.analyze(data, spec, docs, samples=31, seed=17)
        self.assertIsInstance(result, dict)
        self.assertEqual(ds.implementation_hashes(), ds.implementation_hashes())
        for body in calls:
            self.assertNotIn("SENTINEL", rt.canonical(body))
        foreign = copy.deepcopy(spec)
        foreign["model"]["name"] = "other"
        with self.assertRaises(rt.IntegrityError): ds.summarize(data, foreign, docs)


if __name__ == "__main__":
    unittest.main()
