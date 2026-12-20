import json
from pathlib import Path
import tempfile
import threading
import time
import unittest

from PIL import Image

from benchmark.evaluation import execution as ex
from benchmark.evaluation import runner
from benchmark.evaluation.state import RunStore
from tests.benchmark.reporting.test_metrics import SyntheticRun, item


class ConcurrentRunnerTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        Image.new("RGB", (3, 2), "gray").save(self.root / "image.png")

    def test_worker_option_defaults_to_serial_and_is_configurable(self):
        required = [
            "--dataset", "benchmark", "--manifest-sha256", "a" * 64,
            "--output", ".tmp/test", "--experiment-id", "demo",
            "--base-url", "http://127.0.0.1:8000/v1", "--model", "demo",
            "--endpoint-id", "demo-endpoint",
        ]
        self.assertEqual(runner.parser().parse_args(required).workers, 1)
        self.assertEqual(
            runner.parser().parse_args([*required, "--workers", "16"]).workers, 16)

    def run_concurrent(self, work, transport, *, workers=3, retries=1, should_stop=lambda: False,
                       pause=lambda delay: None):
        settings = {"workers": workers, "retries": retries, "timeout_s": 5}
        store = RunStore(self.root / "work", work.spec, management=settings)
        tasks = {task.key: task for task in work.inputs.tasks}
        stopped = runner._run_pending_concurrent(
            store, tasks, 1, transport, work.spec, settings,
            should_stop=should_stop, pause=pause, continue_on_service_error=False)
        return store, stopped

    def test_bounded_concurrency_and_main_thread_single_writer(self):
        work = SyntheticRun(self.root, [item(str(index)) for index in range(12)],
                            modes=["clinical_only"], repeats=1)
        lock = threading.Lock()
        seen_two = threading.Event()
        active = 0
        maximum = 0
        calls = 0

        def transport(messages, *, model, inference, timeout_s):
            nonlocal active, maximum, calls
            with lock:
                active += 1
                calls += 1
                maximum = max(maximum, active)
                if active >= 2:
                    seen_two.set()
            self.assertTrue(seen_two.wait(2), "two requests did not run concurrently")
            time.sleep(0.01)
            with lock:
                active -= 1
            return ex.Response(json.dumps({"selected": ["A"], "reason": "合成理由"}))

        settings = {"workers": 3, "retries": 1, "timeout_s": 5}
        store = RunStore(self.root / "work", work.spec, management=settings)
        tasks = {task.key: task for task in work.inputs.tasks}
        main = threading.current_thread()
        record_threads = []
        original = store.record

        def checked_record(*args, **kwargs):
            record_threads.append(threading.current_thread())
            return original(*args, **kwargs)

        store.record = checked_record
        stopped = runner._run_pending_concurrent(
            store, tasks, 1, transport, work.spec, settings,
            should_stop=lambda: False, pause=lambda delay: None,
            continue_on_service_error=False)
        self.assertFalse(stopped)
        self.assertEqual(calls, 12)
        self.assertLessEqual(maximum, 3)
        self.assertGreaterEqual(maximum, 2)
        self.assertTrue(record_threads)
        self.assertTrue(all(thread is main for thread in record_threads))
        self.assertTrue(store.progress()["complete"])

    def test_terminal_parse_error_is_not_retried_or_resampled(self):
        work = SyntheticRun(self.root, [item("bad")], modes=["clinical_only"], repeats=1)
        calls = 0

        def transport(messages, *, model, inference, timeout_s):
            nonlocal calls
            calls += 1
            return ex.Response("not json")

        store, _ = self.run_concurrent(work, transport, retries=3)
        key = next(iter(store.rows[1]))
        self.assertEqual(store.rows[1][key]["status"], "parse_error")
        self.assertEqual(store.rows[1][key]["raw_output"]["message"]["content"], "not json")
        self.assertIsNone(store.rows[1][key]["parse_mode"])
        self.assertEqual(calls, 1)
        self.assertTrue(store.progress()["complete"])

        def forbidden(messages, *, model, inference, timeout_s):
            raise AssertionError("a terminal answer was resampled")

        store, _ = self.run_concurrent(work, forbidden, retries=3)
        self.assertEqual(calls, 1)
        self.assertEqual(store.rows[1][key]["status"], "parse_error")

    def test_technical_errors_resume_and_successes_are_not_resampled(self):
        work = SyntheticRun(self.root, [item(str(index)) for index in range(5)],
                            modes=["clinical_only"], repeats=1)
        failed_calls = 0

        def fail(messages, *, model, inference, timeout_s):
            nonlocal failed_calls
            failed_calls += 1
            raise ex.RetryableError()

        store, _ = self.run_concurrent(work, fail, retries=1)
        self.assertEqual(failed_calls, 5)
        self.assertFalse(store.progress()["complete"])
        self.assertEqual({row["status"] for row in store.rows[1].values()}, {"technical_error"})
        self.assertTrue(all(row["raw_output"] is None for row in store.rows[1].values()))

        success_calls = 0

        def succeed(messages, *, model, inference, timeout_s):
            nonlocal success_calls
            success_calls += 1
            return ex.Response(json.dumps({"selected": ["A"], "reason": "合成理由"}))

        store, _ = self.run_concurrent(work, succeed, retries=2)
        self.assertEqual(success_calls, 5)
        self.assertTrue(store.progress()["complete"])
        self.assertEqual({row["status"] for row in store.rows[1].values()}, {"success"})
        self.assertTrue(all(row["parse_mode"] == "strict" for row in store.rows[1].values()))
        self.assertTrue(all(row["raw_output"]["message"]["content"].startswith("{")
                            for row in store.rows[1].values()))

        def forbidden(messages, *, model, inference, timeout_s):
            raise AssertionError("a successful terminal answer was resampled")

        store, _ = self.run_concurrent(work, forbidden, retries=3)
        self.assertEqual(success_calls, 5)
        self.assertTrue(store.progress()["complete"])

    def test_retryable_error_uses_attempt_budget_and_backoff(self):
        work = SyntheticRun(self.root, [item("retry")], modes=["clinical_only"], repeats=1)
        calls = 0
        pauses = []
        first = True

        def transport(messages, *, model, inference, timeout_s):
            nonlocal calls, first
            calls += 1
            if first:
                first = False
                raise ex.RetryableError()
            return ex.Response(json.dumps({"selected": ["A"], "reason": "合成理由"}))

        store, _ = self.run_concurrent(work, transport, retries=2, pause=pauses.append)
        key = next(iter(store.rows[1]))
        self.assertEqual(calls, 2)
        self.assertEqual(pauses, [1])
        self.assertEqual(store.rows[1][key]["status"], "success")
        self.assertEqual(store.rows[1][key]["attempt"], 2)
        self.assertEqual(store.rows[1][key]["prior_attempts"][0]["status"], "technical_error")

    def test_stop_drains_inflight_without_dispatching_new_work(self):
        work = SyntheticRun(self.root, [item(str(index)) for index in range(10)],
                            modes=["clinical_only"], repeats=1)
        stop = threading.Event()
        calls = 0

        def transport(messages, *, model, inference, timeout_s):
            nonlocal calls
            calls += 1
            stop.set()
            time.sleep(0.02)
            return ex.Response(json.dumps({"selected": ["A"], "reason": "合成理由"}))

        store, stopped = self.run_concurrent(work, transport, workers=3, should_stop=stop.is_set)
        self.assertTrue(stopped)
        self.assertGreaterEqual(calls, 1)
        self.assertLessEqual(calls, 3)
        self.assertFalse(store.progress()["complete"])
        self.assertEqual(len(store.rows[1]), calls)
        self.assertTrue(all(row["status"] == "success" for row in store.rows[1].values()))

    def test_continue_on_service_error_leaves_only_that_slot_pending(self):
        work = SyntheticRun(self.root, [item("service")], modes=["clinical_only"], repeats=1)
        calls = 0

        def transport(messages, *, model, inference, timeout_s):
            nonlocal calls
            calls += 1
            raise runner.tr.ServiceError("test")

        settings = {"workers": 2, "retries": 3, "timeout_s": 5}
        store = RunStore(self.root / "work", work.spec, management=settings)
        tasks = {task.key: task for task in work.inputs.tasks}
        stopped = runner._run_pending_concurrent(
            store, tasks, 1, transport, work.spec, settings,
            should_stop=lambda: False, pause=lambda delay: None,
            continue_on_service_error=True)
        self.assertFalse(stopped)
        self.assertEqual(calls, 1)
        key = next(iter(store.rows[1]))
        self.assertEqual(store.rows[1][key]["status"], "technical_error")
        self.assertFalse(store.progress()["complete"])


if __name__ == "__main__":
    unittest.main()
