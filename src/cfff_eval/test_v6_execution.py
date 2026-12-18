"""Synthetic-only tests: no patient data, client, network or credentials."""

import copy
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import types
import unittest
from unittest.mock import patch
import uuid

from PIL import Image

from src.cfff_eval import v6_runtime as rt
from src.cfff_eval import v6_execution as ex


class ParsingTests(unittest.TestCase):
    def test_selection_is_canonical_and_all_five_is_valid(self):
        self.assertEqual(ex.parse_response(ex.Response('{"selected":["C","A"],"reason":"synthetic"}'),
                                           "items"), ("success", ["A", "C"]))
        self.assertEqual(ex.parse_response(ex.Response(
            '{"selected":["A","B","C","D","E"],"reason":"synthetic"}'), "items")[0], "success")

    def test_no_letter_salvage_or_extra_json_fields(self):
        malformed = ["A", '```json\n{"selected":["A"],"reason":"x"}\n```',
            'Text {"selected":["A"],"reason":"x"}',
            '{"selected":["A"],"reason":"x"} trailing',
            '{"selected":["A"],"reason":"x","answer":"B"}',
            '{"selected":["A"],"selected":["B"],"reason":"x"}',
            '{"selected":["A"],"reason":NaN}', 'null', '[]',
            '{"selected":["A"],"reason":""}', '{"selected":["A"]}']
        for body in malformed:
            with self.subTest(body=body):
                self.assertEqual(ex.parse_response(ex.Response(body), "items"), ("parse_error", None))

    def test_invalid_selection_types_duplicates_and_range(self):
        for chosen in ([], ["A", "A"], ["F"], ["AB"], [True], [1], "A", [["A"]], None):
            with self.subTest(chosen=chosen):
                self.assertEqual(ex.parse_response(ex.Response(json.dumps(
                    {"selected": chosen, "reason": "x"})), "items"), ("parse_error", None))

    def test_conflict_mapping_and_strict_why(self):
        for verdict, label in zip("ABC", rt.LABELS):
            self.assertEqual(ex.parse_response(ex.Response(json.dumps(
                {"verdict": verdict, "why": "synthetic"})), "conflicts"), ("success", label))
        for verdict in ("支持", "AB", ["A"], True, None):
            self.assertEqual(ex.parse_response(ex.Response(json.dumps(
                {"verdict": verdict, "why": "x"})), "conflicts"), ("parse_error", None))

    def test_refusal_filter_and_length_limit(self):
        valid = '{"verdict":"A","why":"x"}'
        self.assertEqual(ex.parse_response(ex.Response(valid, "length"), "conflicts"), ("success", "支持"))
        self.assertEqual(ex.parse_response(ex.Response('{"verdict":', "length"), "conflicts"),
                         ("truncated_unparseable", None))
        self.assertEqual(ex.parse_response(ex.Response(valid, refused=True), "conflicts"), ("refusal", None))
        self.assertEqual(ex.parse_response(ex.Response(None, "content_filter"), "items"), ("refusal", None))

    def test_bad_envelope_is_an_adapter_error_not_a_retry(self):
        for response in ("raw response", ex.Response(123), ex.Response("{}", "tool_calls"),
                         ex.Response("{}", refused="true")):
            with self.assertRaises(rt.IntegrityError):
                ex.parse_response(response, "items")


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.parent = Path(__file__).resolve().parents[2] / ".tmp/v6_build/tests"
        self.parent.mkdir(parents=True, exist_ok=True)
        self.root = self.parent / ("execution-" + uuid.uuid4().hex)
        self.root.mkdir()
        self.addCleanup(self.cleanup)
        self.frozen = self.root / "frozen"
        self.frozen.mkdir()
        Image.new("RGB", (8, 6), "gray").save(self.frozen / "image.png")
        self.item = {"item_id": "synthetic", "type": "diagnosis", "stem": "合成病例。",
            "clinical_findings": "合成所见。", "options": {k: "合成选项" + k for k in "ABCDE"},
            "images": ["image.png"], "correct_ids": ["D"], "source_url": "SOURCE-SENTINEL"}
        self.conflict = {"conflict_id": "synthetic-conflict", "clinical_text": "合成病例。",
            "claim": "合成主张。", "images": ["image.png"], "label": "反驳",
            "pair_id": "PAIR-SENTINEL", "rationale": "RATIONALE-SENTINEL"}
        self.records = [self.item]
        self.write_frozen()
        self.settings = {"workers": 1, "retries": 3, "timeout_s": 20}
        self.calls = []

    def cleanup(self):
        self.assertTrue(self.root.resolve().is_relative_to(self.parent.resolve()))
        shutil.rmtree(self.root)

    def write_frozen(self):
        (self.frozen / "items.jsonl").write_text("\n".join(rt.canonical(r) for r in self.records), encoding="utf-8")
        (self.frozen / "conflicts.jsonl").write_text(rt.canonical(self.conflict), encoding="utf-8")
        self.manifest = {name: rt.sha256((self.frozen / name).read_bytes()) for name in
                         ("items.jsonl", "conflicts.jsonl", "image.png")}
        self.write_manifest()

    def write_manifest(self):
        rt.atomic_json(self.frozen / "MANIFEST.json", self.manifest)
        self.digest = rt.sha256((self.frozen / "MANIFEST.json").read_bytes())

    def inputs(self, selections=None):
        return ex.load_frozen(self.frozen, "MANIFEST.json", self.digest,
                              selections or [("items.jsonl", "items", "clinical_image")])

    def spec(self, inputs=None, **kwargs):
        conditions = {"experiment_id": "fake", "model": {"name": "fake-model", "version": None,
            "endpoint_id": "offline-simulation"}, "inference": {"temperature": 0, "top_p": 1,
            "max_tokens": 64, "seed": 7}, "git_commit": "synthetic", "git_dirty": True}
        conditions.update(kwargs)
        return ex.make_bound_spec(inputs or self.inputs(), **conditions)

    def transport(self, messages, **kwargs):
        self.calls.append((messages, kwargs))
        return ex.Response('{"selected":["A"],"reason":"synthetic"}')

    def run_fake(self, spec=None, inputs=None, transport=None, **kwargs):
        inputs = inputs or self.inputs()
        return ex.execute_simulated(self.root / "runs", spec or self.spec(inputs), inputs.tasks,
            transport or self.transport, management=kwargs.pop("management", self.settings), **kwargs)

    def test_frozen_projection_excludes_provenance(self):
        inputs = self.inputs([("items.jsonl", "items", "clinical_only"),
                              ("conflicts.jsonl", "conflicts", "clinical_image")])
        self.assertEqual(len(inputs.tasks), 2)
        for task in inputs.tasks:
            payload = rt.canonical(task.messages())
            self.assertNotIn("SENTINEL", payload)
            self.assertNotIn("synthetic-conflict", payload)
        self.assertEqual(inputs.files["image.png"], self.manifest["image.png"])

    def test_changed_manifest_data_or_image_halts(self):
        original = (self.frozen / "MANIFEST.json").read_bytes()
        (self.frozen / "MANIFEST.json").write_bytes(original + b" ")
        with self.assertRaisesRegex(rt.IntegrityError, "manifest changed"):
            self.inputs()
        (self.frozen / "MANIFEST.json").write_bytes(original)
        (self.frozen / "items.jsonl").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(rt.IntegrityError, "artifact changed"):
            self.inputs()
        self.write_frozen()
        Image.new("RGB", (8, 6), "white").save(self.frozen / "image.png")
        with self.assertRaisesRegex(rt.IntegrityError, "artifact changed"):
            self.inputs([("items.jsonl", "items", "clinical_only")])

    def test_missing_unmanifested_and_escaping_paths_halt(self):
        del self.manifest["image.png"]
        self.write_manifest()
        with self.assertRaisesRegex(rt.IntegrityError, "Unmanifested"):
            self.inputs()
        self.write_frozen()
        (self.frozen / "image.png").unlink()
        with self.assertRaises(rt.IntegrityError):
            self.inputs()
        for name in ("../outside", "/absolute", "a\\b", "C:/image.png", "a//b", "./image.png"):
            with self.subTest(name=name), self.assertRaises(rt.IntegrityError):
                ex.contained_file(self.frozen, name)

    def test_corrupt_image_halts_before_transport(self):
        (self.frozen / "image.png").write_bytes(b"bad-image")
        self.write_frozen()
        with self.assertRaisesRegex(rt.IntegrityError, "Unreadable frozen image"):
            self.run_fake()
        self.assertEqual(self.calls, [])

    def test_image_change_between_check_and_encoding_detected(self):
        original = rt.prepare_task
        def change_then_prepare(*args, **kwargs):
            Image.new("RGB", (8, 6), "white").save(self.frozen / "image.png")
            return original(*args, **kwargs)
        with patch.object(rt, "prepare_task", side_effect=change_then_prepare):
            with self.assertRaisesRegex(rt.IntegrityError, "during preparation"):
                self.inputs()

    def test_duplicate_records_and_malformed_json_are_rejected(self):
        self.records.append(self.item)
        self.write_frozen()
        with self.assertRaisesRegex(rt.IntegrityError, "Duplicate"):
            self.inputs()
        (self.frozen / "items.jsonl").write_text('{"x":1,"x":2}', encoding="utf-8")
        self.manifest["items.jsonl"] = rt.sha256((self.frozen / "items.jsonl").read_bytes())
        self.write_manifest()
        with self.assertRaises(rt.IntegrityError):
            self.inputs()

    def test_findings_mode_selects_only_diagnoses(self):
        self.records.append({**self.item, "item_id": "finding", "type": "finding"})
        self.write_frozen()
        inputs = self.inputs([("items.jsonl", "items", "clinical_findings")])
        self.assertEqual(len(inputs.tasks), 1)
        self.assertIn("客观检查所见", rt.canonical(inputs.tasks[0].messages()))

    def test_actual_core_code_is_bound_and_changed_code_blocks_old_spec(self):
        spec = self.spec()
        self.assertEqual(spec["dataset_files"]["@code/v6_execution.py"],
                         rt.sha256(Path(ex.__file__).read_bytes()))
        altered = {**ex.implementation_hashes(), "@code/v6_execution.py": "a" * 64}
        with patch.object(ex, "implementation_hashes", return_value=altered):
            self.assertNotEqual(rt.fingerprint(spec), rt.fingerprint(self.spec()))
            with self.assertRaisesRegex(rt.IntegrityError, "implementation changed"):
                self.run_fake(spec)
        self.assertEqual(self.calls, [])

    def test_loaded_core_identity_is_stable_in_a_fresh_foreground_interpreter(self):
        child = subprocess.run([sys.executable, "-X", "utf8", "-c",
            "from src.cfff_eval import v6_execution as ex; import json; print(json.dumps(ex.implementation_hashes()))"],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(json.loads(child.stdout), ex.implementation_hashes())

    def clone_modules(self, folder, *, between_imports=lambda: None):
        name = "synthetic_core_" + uuid.uuid4().hex
        package = types.ModuleType(name)
        package.__path__ = [str(folder)]
        sys.modules[name] = package
        self.addCleanup(sys.modules.pop, name, None)
        modules = []
        for filename in ("v6_runtime", "v6_execution"):
            if filename == "v6_execution":
                between_imports()
            qualified = name + "." + filename
            spec = importlib.util.spec_from_file_location(qualified, folder / (filename + ".py"))
            module = importlib.util.module_from_spec(spec)
            sys.modules[qualified] = module
            self.addCleanup(sys.modules.pop, qualified, None)
            setattr(package, filename, module)
            spec.loader.exec_module(module)
            modules.append(module)
        return modules

    def clone_sources(self):
        folder = self.root / "core"
        folder.mkdir()
        for module in (rt, ex):
            shutil.copyfile(module.__file__, folder / Path(module.__file__).name)
        return folder

    def cloned_spec(self, module):
        inputs = module.load_frozen(self.frozen, "MANIFEST.json", self.digest,
                                    [("items.jsonl", "items", "clinical_image")])
        config = self.spec()
        conditions = {k: config[k] for k in ("experiment_id", "model", "inference", "repeats")}
        conditions.update(git_commit=config["git"]["commit"], git_dirty=config["git"]["dirty"])
        return module.make_bound_spec(inputs, **conditions), inputs

    def test_loaded_execution_code_and_disk_drift_have_distinct_identity(self):
        folder = self.clone_sources()
        _, old = self.clone_modules(folder)
        path = folder / "v6_execution.py"
        source = path.read_text(encoding="utf-8")
        self.assertIn('return "success", sorted(chosen)', source)
        path.write_text(source.replace('return "success", sorted(chosen)',
                                       'return "success", ["E"]'), encoding="utf-8")
        old_spec, inputs = self.cloned_spec(old)  # old code, but new bytes on disk
        _, fresh = self.clone_modules(folder)
        new_spec, _ = self.cloned_spec(fresh)
        self.assertEqual(old_spec["dataset_files"]["@code/v6_execution.py"],
                         new_spec["dataset_files"]["@code/v6_execution.py"])
        self.assertNotEqual(old_spec["dataset_files"]["@loaded/v6_execution.py"],
                            new_spec["dataset_files"]["@loaded/v6_execution.py"])
        self.assertNotEqual(rt.fingerprint(old_spec), rt.fingerprint(new_spec))
        response = '{"selected":["A"],"reason":"x"}'
        self.assertEqual(old.parse_response(old.Response(response), "items")[1], ["A"])
        self.assertEqual(fresh.parse_response(fresh.Response(response), "items")[1], ["E"])
        with self.assertRaises(fresh.rt.IntegrityError):
            fresh.execute_simulated(self.root / "runs", old_spec, inputs.tasks, self.transport,
                                    management=self.settings)

    def test_runtime_import_before_disk_change_is_also_bound(self):
        folder = self.clone_sources()
        def change_runtime():
            path = folder / "v6_runtime.py"
            source = path.read_text(encoding="utf-8")
            # Change validation code without changing any prepared message.
            path.write_text(source.replace("return value\n", "return value + 0\n", 1), encoding="utf-8")
        old_runtime, old = self.clone_modules(folder, between_imports=change_runtime)
        old_spec, _ = self.cloned_spec(old)
        fresh_runtime, fresh = self.clone_modules(folder)
        new_spec, _ = self.cloned_spec(fresh)
        self.assertEqual(old_spec["tasks"], new_spec["tasks"])
        self.assertEqual(old_spec["dataset_files"]["@code/v6_runtime.py"],
                         new_spec["dataset_files"]["@code/v6_runtime.py"])
        self.assertNotEqual(old_spec["dataset_files"]["@loaded/v6_runtime.py"],
                            new_spec["dataset_files"]["@loaded/v6_runtime.py"])
        before = fresh.loaded_implementation_hash(fresh_runtime)
        fresh_runtime.SYSTEM += " synthetic constant change"
        self.assertNotEqual(before, fresh.loaded_implementation_hash(fresh_runtime))

    def test_decorated_lock_implementation_is_bound(self):
        folder = self.clone_sources()
        _, old = self.clone_modules(folder)
        path = folder / "v6_execution.py"
        source = path.read_text(encoding="utf-8")
        self.assertIn("msvcrt.LK_NBLCK", source)
        path.write_text(source.replace("msvcrt.LK_NBLCK", "msvcrt.LK_NBRLCK"), encoding="utf-8")
        old_spec, _ = self.cloned_spec(old)
        _, fresh = self.clone_modules(folder)
        fresh_spec, _ = self.cloned_spec(fresh)
        self.assertEqual(old_spec["dataset_files"]["@code/v6_execution.py"],
                         fresh_spec["dataset_files"]["@code/v6_execution.py"])
        self.assertNotEqual(old_spec["dataset_files"]["@loaded/v6_execution.py"],
                            fresh_spec["dataset_files"]["@loaded/v6_execution.py"])

    def test_default_three_rounds_are_fresh_and_terminal_answers_resume(self):
        spec = self.spec()
        result = self.run_fake(spec)
        self.assertTrue(result["complete"])
        self.assertEqual(len(self.calls), 3)
        self.assertTrue(all(call == self.calls[0] for call in self.calls))
        self.assertNotIn("SENTINEL", rt.canonical(self.calls))
        self.assertEqual(set(self.calls[0][1]), {"model", "inference", "timeout_s"})
        self.calls[0][0].append({"role": "assistant", "content": "changed"})
        self.assertEqual(len(self.calls[1][0]), 2)
        self.run_fake(spec)
        self.assertEqual(len(self.calls), 3)  # wrong but valid A must not be sampled again

    def test_callbacks_cannot_change_inference_behind_saved_identity(self):
        spec = self.spec(repeats=2)
        original = copy.deepcopy(spec)
        def mutate_external_spec():
            spec["inference"]["temperature"] = 0.75
            spec["model"]["name"] = "other-model"
            spec["repeats"] = 1
            return False
        result = self.run_fake(spec, should_stop=mutate_external_spec)
        self.assertTrue(result["complete"])
        self.assertEqual(len(self.calls), 2)
        self.assertTrue(all(kw["inference"] == original["inference"] and kw["model"] == original["model"]
                            for _, kw in self.calls))
        stored = rt.RunStore(self.root / "runs", original, management=self.settings)
        self.assertTrue(stored.progress()["complete"])
        self.assertEqual(stored.spec, original)

    def test_all_terminal_failure_types_are_never_retried(self):
        responses = [ex.Response("No", refused=True), ex.Response("bad"), ex.Response("{", "length")]
        for n, response in enumerate(responses):
            count = []
            def fake(*args, **kwargs):
                count.append(1)
                return response
            spec = self.spec(experiment_id="terminal-" + str(n), repeats=1)
            result = self.run_fake(spec, transport=fake)
            self.assertTrue(result["complete"])
            self.run_fake(spec, transport=fake)
            self.assertEqual(len(count), 1)

    def test_second_set_image_and_text_control_parse_without_audit_fields(self):
        inputs = self.inputs([("conflicts.jsonl", "conflicts", "clinical_image"),
                              ("conflicts.jsonl", "conflicts", "clinical_only")])
        spec = self.spec(inputs, repeats=1)
        def fake(messages, **kwargs):
            self.assertNotIn("SENTINEL", rt.canonical(messages))
            self.calls.append(messages)
            return ex.Response('{"verdict":"C","why":"synthetic"}')
        self.assertTrue(self.run_fake(spec, inputs, fake)["complete"])
        self.run_fake(spec, inputs, fake)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(sorted(len(m[1]["content"]) for m in self.calls), [1, 2])
        store = rt.RunStore(self.root / "runs", spec, management=self.settings)
        self.assertTrue(all(row["prediction"] == "信息不足" for row in store.rows[1].values()))

    def test_retryable_failures_persist_then_success(self):
        events = [TimeoutError("SECRET-SENTINEL"), ConnectionError("SECRET-SENTINEL"),
                  ex.Response('{"selected":["B"],"reason":"x"}')]
        delays = []
        def fake(*args, **kwargs):
            event = events.pop(0)
            if isinstance(event, Exception):
                raise event
            return event
        spec = self.spec(repeats=1)
        self.assertTrue(self.run_fake(spec, transport=fake, pause=delays.append)["complete"])
        self.assertEqual(delays, [1, 2])
        store = rt.RunStore(self.root / "runs", spec, management=self.settings)
        row = next(iter(store.rows[1].values()))
        self.assertEqual(row["attempt"], 3)
        self.assertEqual(len(row["prior_attempts"]), 2)
        for path in store.path.rglob("*.json"):
            self.assertNotIn("SECRET-SENTINEL", path.read_text(encoding="utf-8"))

    def test_exhausted_technical_failure_remains_resumable(self):
        def offline(*args, **kwargs):
            raise ex.RetryableError("sensitive service message")
        spec = self.spec(repeats=1)
        result = self.run_fake(spec, transport=offline)
        self.assertFalse(result["complete"])
        self.assertEqual(result["rounds"]["1"]["technical_failures"], 1)
        self.assertTrue(self.run_fake(spec)["complete"])
        row = next(iter(rt.RunStore(self.root / "runs", spec, management=self.settings).rows[1].values()))
        self.assertEqual(row["attempt"], 4)

    def test_unknown_errors_propagate_and_lock_is_released(self):
        def bug(*args, **kwargs):
            raise RuntimeError("programming error")
        spec = self.spec(repeats=1)
        with self.assertRaises(RuntimeError):
            self.run_fake(spec, transport=bug)
        self.assertTrue(self.run_fake(spec)["complete"])

    def test_stop_then_resume_and_management_changes_preserve_terminal_rows(self):
        spec = self.spec(repeats=2)
        result = self.run_fake(spec, should_stop=lambda: len(self.calls) == 1)
        self.assertFalse(result["complete"])
        self.assertEqual(len(self.calls), 1)
        self.run_fake(spec, management={"workers": 2, "retries": 2, "timeout_s": 40})
        self.assertEqual(len(self.calls), 2)
        store = rt.RunStore(self.root / "runs", spec, management={"workers": 2, "retries": 2, "timeout_s": 40})
        self.assertEqual(len(store.document["management_history"]), 2)

    def test_foreign_task_and_non_simulation_endpoint_do_not_call_transport(self):
        spec = self.spec()
        other = rt.prepare_task({**self.item, "stem": "changed"}, "items", "clinical_image", self.frozen)
        with self.assertRaisesRegex(rt.IntegrityError, "tasks differ"):
            ex.execute_simulated(self.root / "runs", spec, [other], self.transport, management=self.settings)
        spec["model"]["endpoint_id"] = "live"
        with self.assertRaisesRegex(rt.IntegrityError, "Simulation endpoint"):
            self.run_fake(spec)
        self.assertEqual(self.calls, [])

    def test_second_writer_blocked_and_lock_reusable_after_failure(self):
        spec = self.spec()
        with ex.run_lock(self.root / "runs", spec):
            with self.assertRaises(ex.RunBusyError):
                self.run_fake(spec)
        self.assertTrue(self.run_fake(spec)["complete"])

    def test_foreground_child_confirms_process_exclusion_and_exit_release(self):
        spec = self.spec()
        rt.atomic_json(self.root / "spec.json", spec)
        script = """import json,sys
from pathlib import Path
from src.cfff_eval.v6_execution import run_lock,RunBusyError
spec=json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
try:
    with run_lock(sys.argv[1],spec):
        print('acquired')
except RunBusyError:
    print('busy')
    sys.exit(23)
"""
        args = [sys.executable, "-X", "utf8", "-c", script, str(self.root / "runs"), str(self.root / "spec.json")]
        with ex.run_lock(self.root / "runs", spec):
            child = subprocess.run(args, capture_output=True, text=True, timeout=30)
            self.assertEqual(child.returncode, 23, child.stderr)
            self.assertEqual(child.stdout.strip(), "busy")
        child = subprocess.run(args, capture_output=True, text=True, timeout=30)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertEqual(child.stdout.strip(), "acquired")
        with ex.run_lock(self.root / "runs", spec):
            pass


if __name__ == "__main__":
    unittest.main()
