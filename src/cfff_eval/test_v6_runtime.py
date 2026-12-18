"""Synthetic-only request and persistence tests; no model/API client imports."""

import base64
import copy
from io import BytesIO
import json
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch
import uuid

from PIL import Image, PngImagePlugin

from src.cfff_eval import v6_runtime as runtime


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        temporary_root = Path(__file__).resolve().parents[2] / ".tmp" / "v6_build" / "tests"
        temporary_root.mkdir(parents=True, exist_ok=True)
        # tempfile uses mode 0700, which denies child access in the managed
        # Windows sandbox. Inherit the workspace ACL with a normal mkdir.
        self.root = temporary_root / ("runtime-" + uuid.uuid4().hex)
        self.root.mkdir()
        self.addCleanup(self.clean_temporary, temporary_root)
        self.images = self.root / "frozen"
        self.images.mkdir()
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Comment", "synthetic-metadata-not-for-model")
        Image.new("RGB", (12, 8), "grey").save(self.images / "private-name.png", pnginfo=metadata)
        self.item = {"item_id": "synthetic-item", "stem": "合成病例背景。", "type": "diagnosis",
                     "clinical_findings": "合成客观所见。",
                     "options": {k: "合成选项" + k for k in "ABCDE"},
                     "images": ["private-name.png"], "correct_ids": ["D"],
                     "source_url": "SOURCE-URL-SENTINEL", "source_case_idx": "SOURCE-ID-SENTINEL",
                     "main_diagnosis": "GOLD-SENTINEL", "audit": "AUDIT-SENTINEL"}
        self.conflict = {"conflict_id": "synthetic-conflict", "pair_id": "PAIR-SENTINEL",
                         "clinical_text": "合成病例文本。", "claim": "合成待核对主张。",
                         "images": ["private-name.png"], "label": "LABEL-SENTINEL",
                         "answer": "ANSWER-SENTINEL", "rationale": "RATIONALE-SENTINEL",
                         "text_source_url": "TEXT-SOURCE-SENTINEL",
                         "image_source_url": "IMAGE-SOURCE-SENTINEL",
                         "anatomy": "ANATOMY-SENTINEL", "packet": "PACKET-SENTINEL"}
        self.management = {"workers": 1, "retries": 3, "timeout_s": 30}

    def clean_temporary(self, temporary_root):
        self.assertTrue(self.root.resolve().is_relative_to(temporary_root.resolve()))
        shutil.rmtree(self.root)

    def prepare(self, record=None, task="items", mode="clinical_image", **kwargs):
        return runtime.prepare_task(record or self.item, task, mode, self.images, **kwargs)

    def spec(self, tasks=None, **kwargs):
        config = {"dataset_files": {"synthetic.jsonl": "a" * 64}, "experiment_id": "synthetic-test",
                  "model": {"name": "fake-model", "version": None, "endpoint_id": "offline-fake"},
                  "inference": {"temperature": 0, "top_p": 1, "max_tokens": 256, "seed": 7},
                  "git_commit": "synthetic-commit", "git_dirty": True}
        config.update(kwargs)
        return runtime.make_spec(tasks or [self.prepare()], **config)

    def store(self, spec=None, **kwargs):
        return runtime.RunStore(self.root / "runs", spec or self.spec(),
                                management=kwargs.get("management", self.management))

    def test_item_whitelist_strips_gold_provenance_and_filename(self):
        task = self.prepare()
        payload = runtime.canonical(task.messages())
        for forbidden in ("SENTINEL", "synthetic-item", "private-name", "correct_ids", "source_url"):
            self.assertNotIn(forbidden, payload)
        self.assertIn("合成病例背景", payload)
        self.assertNotIn("合成客观所见", payload)
        self.assertEqual([m["role"] for m in task.messages()], ["system", "user"])

    def test_conflict_whitelist_and_same_text_counterfactual(self):
        task = self.prepare(self.conflict, "conflicts")
        payload = runtime.canonical(task.messages())
        self.assertNotIn("SENTINEL", payload)
        self.assertNotIn("synthetic-conflict", payload)
        self.assertIn("合成待核对主张", payload)
        changed = copy.deepcopy(self.conflict)
        changed.update(label="other gold", pair_id="another pair", conflict_id="another id")
        self.assertEqual(task.messages(), self.prepare(changed, "conflicts").messages())

    def test_text_modes_never_read_images_or_original_text(self):
        self.item["images"] = ["missing.png"]
        self.item["original_text"] = "ORIGINAL-SENTINEL"
        plain = self.prepare(mode="clinical_only").messages()
        findings = self.prepare(mode="clinical_findings").messages()
        self.assertEqual(len(plain[-1]["content"]), 1)
        self.assertIn("合成客观所见", runtime.canonical(findings))
        self.assertNotIn("ORIGINAL-SENTINEL", runtime.canonical(findings))
        del self.item["clinical_findings"]
        with self.assertRaises(runtime.IntegrityError):
            self.prepare(mode="clinical_findings")

    def test_finding_and_conflict_modes_are_restricted(self):
        self.item["type"] = "finding"
        self.assertIn("征象", runtime.canonical(self.prepare(mode="clinical_only").messages()))
        for record, task in ((self.item, "items"), (self.conflict, "conflicts")):
            with self.subTest(task=task), self.assertRaises(runtime.IntegrityError):
                self.prepare(record, task, "clinical_findings")
        with self.assertRaises(runtime.IntegrityError):
            self.prepare(mode="text_a")

    def test_options_remain_A_to_E_and_reject_invalid_structure(self):
        self.item["options"] = dict(reversed(list(self.item["options"].items())))
        content = self.prepare(mode="clinical_only").messages()[-1]["content"][0]["text"]
        self.assertLess(content.index("合成选项A"), content.index("合成选项B"))
        self.item["options"]["E"] = self.item["options"]["A"]
        with self.assertRaises(runtime.IntegrityError):
            self.prepare()

    def test_image_reencoding_strips_metadata_and_preserves_pixels(self):
        task = self.prepare()
        url = task.messages()[-1]["content"][1]["image_url"]["url"]
        with Image.open(BytesIO(base64.b64decode(url.split(",", 1)[1]))) as image:
            self.assertEqual(image.info, {})
            self.assertEqual(image.size, (12, 8))
            self.assertEqual(image.getpixel((0, 0)), (128, 128, 128))
        identity = task.identity()["images"][0]
        self.assertNotEqual(identity["source_sha256"], identity["payload_sha256"])

    def test_missing_corrupt_and_out_of_root_images_halt_setup(self):
        (self.images / "bad.png").write_bytes(b"corrupt")
        Image.new("RGB", (2, 2)).save(self.root / "outside.png")
        for images in (["missing.png"], ["bad.png"], ["../outside.png"], []):
            with self.subTest(images=images), self.assertRaises(runtime.IntegrityError):
                self.prepare({**self.item, "images": images})

    def test_transparency_orientation_and_animation_require_review(self):
        Image.new("RGBA", (4, 4), (255, 0, 0, 0)).save(self.images / "alpha.png")
        oriented = Image.new("RGB", (6, 3), "grey")
        exif = Image.Exif()
        exif[274] = 6
        oriented.save(self.images / "oriented.jpg", exif=exif)
        palette = Image.new("P", (4, 4))
        palette.save(self.images / "palette.png", transparency=0)
        Image.new("RGB", (4, 4), "red").save(self.images / "animation.gif", save_all=True,
            append_images=[Image.new("RGB", (4, 4), "blue")])
        for name in ("alpha.png", "oriented.jpg", "palette.png", "animation.gif"):
            with self.subTest(name=name), self.assertRaises(runtime.IntegrityError):
                self.prepare({**self.item, "images": [name]})

    def test_preprocessing_is_explicit_and_hashed(self):
        small = self.prepare(preprocessing={"max_pixels": 24})
        self.assertNotEqual(small.identity(), self.prepare().identity())
        url = small.messages()[-1]["content"][1]["image_url"]["url"]
        with Image.open(BytesIO(base64.b64decode(url.split(",", 1)[1]))) as image:
            self.assertLessEqual(image.width * image.height, 24)
        Image.new("RGB", (1, 100)).save(self.images / "narrow.png")
        thin = self.prepare({**self.item, "images": ["narrow.png"]}, preprocessing={"max_pixels": 1})
        url = thin.messages()[-1]["content"][1]["image_url"]["url"]
        with Image.open(BytesIO(base64.b64decode(url.split(",", 1)[1]))) as image:
            self.assertEqual(image.size, (1, 1))
        with self.assertRaises(runtime.IntegrityError):
            self.prepare(preprocessing={"api_key": "must-not-persist"})

    def test_messages_are_fresh_and_not_shared_between_records_or_rounds(self):
        task = self.prepare()
        store = self.store(self.spec([task]))
        messages = store.messages(task, 1)
        messages.append({"role": "assistant", "content": "previous answer"})
        messages[1]["content"][0]["text"] = "MUTATED"
        self.assertEqual(store.messages(task, 1), store.messages(task, 2))
        self.assertNotIn("MUTATED", runtime.canonical(store.messages(task, 3)))
        changed = self.prepare({**self.item, "stem": "changed"})
        with self.assertRaises(runtime.IntegrityError):
            store.messages(changed, 1)

    def test_identical_conditions_resume_and_rounds_are_independent(self):
        task = self.prepare()
        spec = self.spec([task])
        first = self.store(spec)
        first.record(1, task.key, "success", ["A"])
        resumed = self.store(spec)
        self.assertEqual(first.path, resumed.path)
        self.assertEqual(resumed.pending(1), [])
        self.assertEqual(resumed.pending(2), [task.key])
        self.assertEqual(resumed.pending(3), [task.key])
        self.assertEqual(resumed.spec["repeats"], 3)
        self.assertEqual(resumed.rows[1][task.key]["prediction"], ["A"])

    def test_condition_changes_always_create_new_run_directory(self):
        task = self.prepare()
        base = self.spec([task])
        first = self.store(base)
        first.record(1, task.key, "success", ["A"])
        mutations = [lambda d: d["inference"].update(temperature=0.1),
                     lambda d: d["inference"].update(top_p=0.9),
                     lambda d: d["inference"].update(max_tokens=512),
                     lambda d: d["inference"].update(seed=8),
                     lambda d: d["model"].update(name="other-model"),
                     lambda d: d["model"].update(version="known-version"),
                     lambda d: d["model"].update(endpoint_id="other-service"),
                     lambda d: d["dataset_files"].update({"synthetic.jsonl": "b" * 64}),
                     lambda d: d.update(prompt_sha256="c" * 64),
                     lambda d: d.update(repeats=1),
                     lambda d: d["git"].update(commit="other-commit")]
        for mutation in mutations:
            changed = copy.deepcopy(base)
            mutation(changed)
            with self.subTest(changed=changed):
                other = self.store(changed)
                self.assertNotEqual(first.path, other.path)
                self.assertEqual(other.pending(1), [task.key])

    def test_changed_pixels_stem_options_findings_mode_and_image_cap_fork_run(self):
        first = self.store()
        tasks = [self.prepare({**self.item, "stem": "different stem"}),
                 self.prepare({**self.item, "options": {k: "different " + k for k in "ABCDE"}}),
                 self.prepare(mode="clinical_only"), self.prepare(mode="clinical_findings"),
                 self.prepare(preprocessing={"max_pixels": 10})]
        Image.new("RGB", (12, 8), "white").save(self.images / "private-name.png")
        tasks.append(self.prepare())
        for task in tasks:
            with self.subTest(task=task.identity()):
                self.assertNotEqual(first.path, self.store(self.spec([task])).path)

    def test_management_change_keeps_results_and_records_history(self):
        task = self.prepare()
        spec = self.spec([task])
        initial = self.store(spec)
        initial.record(1, task.key, "success", ["B"])
        changed = {"workers": 2, "retries": 4, "timeout_s": 40}
        resumed = self.store(spec, management=changed)
        self.assertEqual(resumed.path, initial.path)
        self.assertEqual(resumed.pending(1), [])
        self.assertEqual([h["settings"] for h in resumed.document["management_history"]],
                         [self.management, changed])

    def test_secret_and_unknown_config_fields_are_rejected(self):
        for group, value in (("model", {"name": "fake", "version": None, "endpoint_id": "offline",
                                          "api_key": "secret"}),
                             ("inference", {"temperature": 0, "api_key": "secret"})):
            with self.subTest(group=group), self.assertRaises(runtime.IntegrityError):
                self.spec(**{group: value})
        with self.assertRaises(runtime.IntegrityError):
            self.store(management={**self.management, "headers": {"Authorization": "secret"}})
        for mutate in (lambda d: d.update(experiment_id="../outside"),
                       lambda d: d["model"].update(api_key="secret"),
                       lambda d: d["tasks"][0]["preprocessing"].update(api_key="secret"),
                       lambda d: d["inference"].update(seed={"api_key": "secret"}),
                       lambda d: d["inference"].update(temperature={"api_key": "secret"}),
                       lambda d: d["inference"].update(top_p=0),
                       lambda d: d["inference"].update(max_tokens=False),
                       lambda d: d["git"].update(commit={"api_key": "secret"}),
                       lambda d: d["git"].update(dirty={"api_key": "secret"})):
            spec = self.spec()
            mutate(spec)
            with self.assertRaises(runtime.IntegrityError):
                self.store(spec)
        serialized = (self.store().path / "run_manifest.json").read_text(encoding="utf-8")
        self.assertNotIn("合成病例", serialized)
        self.assertNotIn("SENTINEL", serialized)

    def test_default_and_custom_repeat_counts_validate(self):
        self.assertEqual(self.spec()["repeats"], 3)
        self.assertEqual(self.spec(repeats=1)["repeats"], 1)
        self.assertEqual(self.spec(repeats=5)["repeats"], 5)
        for value in (0, -1, True, 1.5, "3"):
            with self.subTest(value=value), self.assertRaises(runtime.IntegrityError):
                self.spec(repeats=value)

    def test_wrong_refused_malformed_and_truncated_answers_are_terminal(self):
        for status in runtime.FINAL_STATUSES:
            with self.subTest(status=status):
                store = self.store(self.spec(experiment_id="test-" + status))
                key = next(iter(store.tasks))
                store.record(1, key, status, ["A"] if status == "success" else None)
                self.assertEqual(store.pending(1), [])
                with self.assertRaisesRegex(runtime.IntegrityError, "immutable"):
                    store.record(1, key, "success", ["D"])

    def test_technical_failure_is_pending_then_resumable(self):
        store = self.store()
        key = next(iter(store.tasks))
        store.record(1, key, "technical_error")
        self.assertEqual(store.pending(1), [key])
        self.assertEqual(store.progress()["rounds"]["1"]["technical_failures"], 1)
        resumed = self.store(store.spec)
        resumed.record(1, key, "success", ["A"])
        self.assertEqual(resumed.rows[1][key]["attempt"], 2)
        self.assertEqual(resumed.rows[1][key]["prior_attempts"], [
            {"status": "technical_error", "at": store.rows[1][key]["updated_at"]}])
        self.assertEqual(resumed.pending(1), [])
        self.assertFalse(resumed.progress()["complete"])

    def test_invalid_result_unknown_task_and_repeat_are_rejected(self):
        store = self.store()
        key = next(iter(store.tasks))
        for repeat, row_key, status, prediction in ((0, key, "success", ["A"]),
                (4, key, "success", ["A"]), (1, "unknown", "success", ["A"]),
                (1, key, "success", ["A", "F"]), (1, key, "success", ["A", "A"]),
                (1, key, "success", []), (1, key, "unknown-status", None),
                (1, key, "technical_error", ["A"])):
            with self.subTest(repeat=repeat, status=status, prediction=prediction), self.assertRaises(runtime.IntegrityError):
                store.record(repeat, row_key, status, prediction)

    def test_conflict_predictions_and_full_completion(self):
        task = self.prepare(self.conflict, "conflicts", "clinical_only")
        store = self.store(self.spec([task], repeats=1))
        with self.assertRaises(runtime.IntegrityError):
            store.record(1, task.key, "success", "D")
        store.record(1, task.key, "success", "支持")
        self.assertTrue(store.progress()["complete"])

    def test_foreign_result_and_torn_file_do_not_silently_resume(self):
        store = self.store()
        key = next(iter(store.tasks))
        store.record(1, key, "success", ["A"])
        path = store.result_path(1)
        original = json.loads(path.read_text(encoding="utf-8"))
        for mutation in (lambda d: d.update(identity_sha256="foreign"),
                         lambda d: d["rows"][key].update(repeat=2),
                         lambda d: d["rows"][key].update(request_sha256="foreign"),
                         lambda d: d["rows"][key].update(api_key="secret")):
            changed = copy.deepcopy(original)
            mutation(changed)
            path.write_text(json.dumps(changed), encoding="utf-8")
            with self.subTest(changed=changed), self.assertRaises(runtime.IntegrityError):
                self.store(store.spec)
        path.write_text('{"torn":', encoding="utf-8")
        with self.assertRaisesRegex(runtime.IntegrityError, "unreadable"):
            self.store(store.spec)
        self.assertEqual(path.read_text(encoding="utf-8"), '{"torn":')

    def test_manifest_identity_and_missing_manifest_are_checked(self):
        store = self.store()
        path = store.path / "run_manifest.json"
        doc = json.loads(path.read_text(encoding="utf-8"))
        doc["identity"]["inference"]["seed"] = 99
        path.write_text(json.dumps(doc), encoding="utf-8")
        with self.assertRaisesRegex(runtime.IntegrityError, "identity"):
            self.store(store.spec)
        path.unlink()
        with self.assertRaisesRegex(runtime.IntegrityError, "lacks its manifest"):
            self.store(store.spec)

    def test_missing_or_changed_completed_results_cannot_be_resampled(self):
        store = self.store()
        key = next(iter(store.tasks))
        store.record(1, key, "success", ["A"])
        path = store.result_path(1)
        saved = json.loads(path.read_text(encoding="utf-8"))
        saved["rows"][key]["prediction"] = ["B"]
        path.write_text(json.dumps(saved), encoding="utf-8")
        with self.assertRaisesRegex(runtime.IntegrityError, "changed"):
            self.store(store.spec)
        path.unlink()
        with self.assertRaisesRegex(runtime.IntegrityError, "missing"):
            self.store(store.spec)

    def test_crash_between_result_and_manifest_write_can_resume(self):
        store = self.store()
        key = next(iter(store.tasks))
        store.record(1, key, "technical_error")
        with patch.object(store, "_write_manifest", side_effect=OSError("simulated interruption")):
            with self.assertRaises(OSError):
                store.record(1, key, "success", ["A"])
        resumed = self.store(store.spec)
        self.assertEqual(resumed.pending(1), [])
        self.assertEqual(resumed.rows[1][key]["prediction"], ["A"])
        self.assertEqual(resumed.rows[1][key]["attempt"], 2)

    def test_unknown_order_does_not_change_identity_and_duplicate_tasks_rejected(self):
        one = self.prepare()
        two = self.prepare(self.conflict, "conflicts")
        self.assertEqual(self.spec([one, two]), self.spec([two, one]))
        with self.assertRaises(runtime.IntegrityError):
            self.spec([one, one])


if __name__ == "__main__":
    unittest.main()
