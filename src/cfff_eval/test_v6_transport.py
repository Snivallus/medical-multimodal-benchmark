"""Only generated fixtures and mocked HTTPS. Never reads real credentials."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import ssl
import subprocess
import sys
import unittest
from unittest.mock import patch

from src.cfff_eval import test_v6_offline as fixtures
from src.cfff_eval import v6_eval as ev
from src.cfff_eval import v6_execution as ex
from src.cfff_eval import v6_runtime as rt
from src.cfff_eval import v6_transport as tr


BASE = "https://service.invalid/v1"
MODEL = {"name": "fixture-model", "version": None, "endpoint_id": "fixture-service"}


def envelope(content='{"selected":["A"],"reason":"fixture"}', finish="stop", refusal=None, model="fixture-model"):
    return rt.canonical({"model": model, "choices": [{"message": {"role": "assistant", "content": content,
                          "refusal": refusal}, "finish_reason": finish}]}).encode("utf8")


class TransportTests(unittest.TestCase):
    setUp = fixtures.OfflineTests.setUp
    cleanup = fixtures.OfflineTests.cleanup
    documents = fixtures.OfflineTests.documents

    def adapter(self, **kwargs):
        return tr.ChatTransport(BASE, "SYNTHETIC-CREDENTIAL", **kwargs)

    def spec(self, adapter=None, **kwargs):
        adapter = adapter or self.adapter()
        return ev.make_spec(self.data, transport_identity=adapter.identity,
                            **{**self.conditions, "model": MODEL, **kwargs})

    def fake_connection(self, outcomes=None):
        outcomes = list(outcomes or [])
        requests = []
        connections = []
        class Connection:
            def __init__(self, *args, **kwargs):
                self.args, self.kwargs = args, kwargs
                self.closed = False
                connections.append(self)
            def request(self, method, path, *, body, headers):
                self.payload = json.loads(body)
                requests.append((method, path, self.payload, headers))
            def getresponse(self):
                if outcomes:
                    outcome = outcomes.pop(0)
                    if isinstance(outcome, Exception): raise outcome
                    self.status, self.raw = outcome
                else:
                    self.status = 200
                    prompt = self.payload["messages"][1]["content"][0]["text"]
                    self.raw = envelope() if prompt.startswith(rt.ITEM_PROMPT.split("{target}")[0]) else envelope(
                        '{"verdict":"A","why":"fixture"}')
                return self
            def read(self, size): return self.raw[:size]
            def close(self): self.closed = True
        return Connection, requests, connections

    def execute(self, adapter=None, spec=None, **kwargs):
        adapter = adapter or self.adapter()
        return ev.run(self.root / "runs", self.data, spec or self.spec(adapter), adapter,
                      management=self.management, samples=kwargs.pop("samples", 13), pause=lambda _: None, **kwargs)

    def test_endpoint_and_identity_exclude_credentials(self):
        self.assertEqual(tr.endpoint(BASE), ("service.invalid", 443, "/v1/chat/completions"))
        for url in ("http://service.invalid/v1", "https://name:pass@service.invalid/v1",
                    BASE + "?key=secret", BASE + "#fragment", "https://service.invalid/../v1",
                    BASE + "\n", "https://service.invalid:0/v1", "https://service.invalid\\evil/v1"):
            with self.subTest(url=url), self.assertRaises(ValueError): tr.endpoint(url)
        adapter = self.adapter()
        self.assertNotIn("CREDENTIAL", rt.canonical(adapter.identity))
        self.assertNotIn(BASE, rt.canonical(adapter.identity))
        changed = adapter.identity
        changed["schema"] = "changed"
        self.assertNotEqual(changed, adapter.identity)
        with self.assertRaises(AttributeError): adapter._endpoint = ("other.invalid", 443, "/evil")
        with self.assertRaises(AttributeError): adapter._token_parameter = "other"
        self.assertNotIn("CREDENTIAL", repr(adapter))
        self.assertEqual(self.spec(adapter), self.spec(tr.ChatTransport(BASE, "ROTATED-SYNTHETIC-KEY")))

    def test_plain_http_is_explicit_opt_in_only(self):
        plain = "http://service.invalid:8080/v1"
        with self.assertRaises(ValueError):
            tr.endpoint(plain)
        self.assertEqual(tr.endpoint(plain, allow_insecure_http=True),
                         ("service.invalid", 8080, "/v1/chat/completions"))
        self.assertEqual(tr.adapter_identity(plain, "max_tokens", allow_insecure_http=True)["schema"],
                         "v6-plain-http-chat-1")
        self.assertNotEqual(tr.adapter_identity(plain, "max_tokens", allow_insecure_http=True),
                            tr.adapter_identity(BASE, "max_tokens"))
        with self.assertRaises(ValueError):
            tr.ChatTransport(plain, "SYNTHETIC-CREDENTIAL", allow_insecure_http="yes")

    def test_loaded_code_identity_is_stable_after_execution(self):
        metadata = self.adapter().identity
        before = ev.binding(metadata)
        for _ in range(3):
            ev.binding(metadata)
        self.assertEqual(before, ev.binding(metadata))

    def test_safe_wire_payload_timeout_tls_and_token_mapping(self):
        connection, requests, connections = self.fake_connection()
        adapter = self.adapter(token_parameter="max_completion_tokens")
        task = next(t for t in self.data.inputs.tasks if t.mode == "clinical_image")
        with patch.object(tr.http.client, "HTTPSConnection", connection):
            reply = adapter(task.messages(), model=MODEL, inference=self.conditions["inference"], timeout_s=7)
        self.assertIsInstance(reply, ex.Response)
        method, path, payload, headers = requests[0]
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        self.assertEqual(payload["messages"], task.messages())
        self.assertEqual(payload["max_completion_tokens"], 64)
        self.assertNotIn("max_tokens", payload)
        self.assertEqual(set(payload), {"model", "messages", "temperature", "top_p", "max_completion_tokens",
                                        "seed", "stream", "n", "store"})
        self.assertFalse(payload["store"])
        self.assertEqual(connections[0].kwargs["timeout"], 7)
        self.assertEqual(connections[0].kwargs["context"].verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(connections[0].closed)
        self.assertNotIn("SENTINEL", rt.canonical(payload))
        self.assertNotIn("example.invalid", rt.canonical(payload))

    def test_status_failures_retry_only_transient_and_no_redirect(self):
        for status in (408, 429, 500, 503, 599, 301, 307, 400, 401, 403, 404):
            connection, requests, connections = self.fake_connection([(status, b"SENSITIVE-ERROR")])
            expected = ex.RetryableError if status in (408, 429, 500, 503, 599) else tr.ServiceError
            with self.subTest(status=status), patch.object(tr.http.client, "HTTPSConnection", connection):
                with self.assertRaises(expected) as error:
                    self.adapter()(self.data.inputs.tasks[0].messages(), model=MODEL,
                                   inference=self.conditions["inference"], timeout_s=1)
                self.assertNotIn("SENSITIVE", str(error.exception))
                self.assertEqual(len(requests), 1)
                self.assertTrue(connections[0].closed)

    def test_network_failure_redaction_and_certificate_failure(self):
        for failure, expected in ((TimeoutError("SENSITIVE"), ex.RetryableError),
                                  (ConnectionResetError("SENSITIVE"), ex.RetryableError),
                                  (ssl.SSLCertVerificationError("SENSITIVE"), tr.ServiceError)):
            connection, _, connections = self.fake_connection([failure])
            with patch.object(tr.http.client, "HTTPSConnection", connection), self.assertRaises(expected) as error:
                self.adapter()(self.data.inputs.tasks[0].messages(), model=MODEL,
                               inference=self.conditions["inference"], timeout_s=1)
            self.assertNotIn("SENSITIVE", str(error.exception))
            self.assertTrue(connections[0].closed)

    def test_envelopes_refusal_length_filter_and_tool_calls(self):
        for raw, status in ((envelope(), "success"), (envelope("{", "length"), "truncated_unparseable"),
                            (envelope(None, refusal="refused"), "refusal"),
                            (envelope(None, "content_filter"), "refusal"),
                            (envelope(None, "tool_calls"), "parse_error"),
                            (envelope("not JSON"), "parse_error"),
                            (envelope(finish="length"), "success")):
            self.assertEqual(ex.parse_response(tr.completion_response(raw, MODEL), "items")[0], status)
        for raw in (b"{", b"{}", envelope(model="unexpected-version"), b'{"model":null,"choices":[]}'):
            with self.assertRaises(tr.ServiceError): tr.completion_response(raw, MODEL)
        self.assertIsInstance(tr.completion_response(envelope(model="known-version"),
                              {**MODEL, "version": "known-version"}), ex.Response)

    def test_provider_response_model_alias_is_explicit_and_bound(self):
        self.assertNotEqual(tr.adapter_identity(BASE, "max_tokens"),
                            tr.adapter_identity(BASE, "max_tokens", accepted_response_models=("provider-alias",)))
        raw = envelope(model="provider-alias")
        with self.assertRaises(tr.ServiceError):
            tr.completion_response(raw, MODEL)
        self.assertIsInstance(tr.completion_response(raw, MODEL, ("provider-alias",)), ex.Response)

    def test_cleanup_failure_preserves_response_or_classified_error(self):
        for outcome in ((200, envelope()), (401, b"SENSITIVE")):
            connection, requests, _ = self.fake_connection([outcome])
            def fail_close(self): raise OSError("SYNTHETIC-CLOSE-SECRET")
            connection.close = fail_close
            with patch.object(tr.http.client, "HTTPSConnection", connection):
                if outcome[0] == 200:
                    reply = self.adapter()(self.data.inputs.tasks[0].messages(), model=MODEL,
                                           inference=self.conditions["inference"], timeout_s=1)
                    self.assertEqual(ex.parse_response(reply, "items")[0], "success")
                else:
                    with self.assertRaises(tr.ServiceError) as error:
                        self.adapter()(self.data.inputs.tasks[0].messages(), model=MODEL,
                                       inference=self.conditions["inference"], timeout_s=1)
                    self.assertNotIn("SECRET", str(error.exception))
            self.assertEqual(len(requests), 1)

    def test_default_three_rounds_ten_thousand_bootstrap_resume(self):
        adapter = self.adapter()
        spec = self.spec(adapter)
        self.assertEqual(spec, self.spec(adapter))
        connection, requests, _ = self.fake_connection()
        with patch.object(tr.http.client, "HTTPSConnection", connection):
            result = self.execute(adapter, spec, samples=10000)
            self.assertTrue(result["complete"])
            self.assertEqual(len(requests), 27)
            before = self.documents(spec)
            self.execute(adapter, spec)
            self.assertEqual(len(requests), 27)
            self.assertEqual(before, self.documents(spec))
        directory = rt.io_path(self.root / "runs" / spec["experiment_id"] / rt.fingerprint(spec))
        report = json.loads((directory / result["report"]).read_bytes())
        self.assertEqual(report["analysis"]["settings"]["samples"], 10000)
        self.assertEqual(set(report["analysis"]["point_report"]["rounds"]), {"1", "2", "3"})
        for file in directory.rglob("*.json"):
            self.assertNotIn("CREDENTIAL", file.read_text(encoding="utf8"))

    def test_transient_retry_and_terminal_outputs_never_resampled(self):
        adapter = self.adapter()
        spec = self.spec(adapter, repeats=1)
        connection, requests, _ = self.fake_connection([(503, b"error"), (200, envelope("{", "length")),
                                                       (200, envelope(None, refusal="refused"))])
        with patch.object(tr.http.client, "HTTPSConnection", connection):
            result = self.execute(adapter, spec)
            self.assertTrue(result["complete"])
            rows = list(self.documents(spec)[1]["rows"].values())
            self.assertEqual({r["status"] for r in rows}, {"success", "refusal", "truncated_unparseable"})
            self.assertEqual(max(r["attempt"] for r in rows), 2)
            count = len(requests)
            self.execute(adapter, spec)
            self.assertEqual(len(requests), count)

    def test_technical_failure_resumes_without_replacing_completed_results(self):
        adapter = self.adapter()
        spec = self.spec(adapter, repeats=1)
        connection, _, _ = self.fake_connection([(503, b"error")] * 2)
        with patch.object(tr.http.client, "HTTPSConnection", connection):
            self.assertFalse(self.execute(adapter, spec)["complete"])
        before = self.documents(spec)
        connection, requests, _ = self.fake_connection()
        with patch.object(tr.http.client, "HTTPSConnection", connection):
            self.assertTrue(self.execute(adapter, spec)["complete"])
        self.assertEqual(len(requests), 1)
        for key, row in before[1]["rows"].items():
            if row["status"] != "technical_error": self.assertEqual(row, self.documents(spec)[1]["rows"][key])

    def test_identity_changes_endpoint_parameter_version_and_loaded_code(self):
        adapter = self.adapter()
        spec = self.spec(adapter)
        for alternative in (tr.ChatTransport("https://other.invalid/v1", "FIXTURE"),
                            self.adapter(token_parameter="max_completion_tokens")):
            self.assertNotEqual(spec, self.spec(alternative))
            with self.assertRaises(rt.IntegrityError): self.execute(alternative, spec)
        self.assertNotEqual(spec, self.spec(model={**MODEL, "version": "version-2"}))
        with patch.object(tr, "completion_response", lambda *a: None):
            with self.assertRaises(rt.IntegrityError): self.execute(adapter, spec)
        self.assertFalse((self.root / "runs").exists())

    def test_fatal_service_errors_persist_attempt_before_aborting(self):
        adapter = self.adapter()
        for index, outcome in enumerate(((401, b"SENSITIVE"), (200, b"{"),
                                          (200, envelope(model="unexpected")))):
            spec = self.spec(adapter, repeats=1, experiment_id=f"fatal-{index}")
            connection, requests, _ = self.fake_connection([outcome])
            with patch.object(tr.http.client, "HTTPSConnection", connection), self.assertRaises(tr.ServiceError):
                self.execute(adapter, spec)
            self.assertEqual(len(requests), 1)
            rows = self.documents(spec)[1]["rows"]
            self.assertEqual(len(rows), 1)
            failed_key = next(iter(rows))
            self.assertEqual(rows[failed_key]["status"], "technical_error")
            self.assertEqual(rows[failed_key]["attempt"], 1)
            connection, _, _ = self.fake_connection()
            with patch.object(tr.http.client, "HTTPSConnection", connection): self.execute(adapter, spec)
            self.assertEqual(self.documents(spec)[1]["rows"][failed_key]["attempt"], 2)

    def test_stop_before_output_and_lock_exclusion(self):
        adapter = self.adapter()
        spec = self.spec(adapter)
        self.assertFalse(self.execute(adapter, spec, should_stop=lambda: True)["complete"])
        self.assertFalse((self.root / "runs").exists())
        with ex.run_lock(self.root / "runs", spec), self.assertRaises(ex.RunBusyError):
            self.execute(adapter, spec)

    def test_new_interpreter_has_same_run_identity(self):
        adapter = self.adapter()
        spec = self.spec(adapter)
        code = '''import json,sys
from src.cfff_eval import v6_dataset as ds, v6_eval as ev, v6_transport as tr, v6_runtime as rt
p=json.load(sys.stdin)
data=ds.load_dataset(p['root'],p['digest'])
spec=ev.make_spec(data,transport_identity=tr.adapter_identity(p['base'],'max_tokens'),**p['conditions'])
print(rt.fingerprint(spec))
'''
        result = subprocess.run([sys.executable, "-X", "utf8", "-c", code],
            input=rt.canonical({"root": str(self.frozen), "digest": self.digest, "base": BASE,
                                "conditions": {**self.conditions, "model": MODEL}}),
            text=True, encoding="utf8", capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), rt.fingerprint(spec))

    def test_stop_during_execution_retains_then_resumes_only_pending(self):
        adapter = self.adapter()
        spec = self.spec(adapter, repeats=1)
        connection, requests, _ = self.fake_connection()
        with patch.object(tr.http.client, "HTTPSConnection", connection):
            first = self.execute(adapter, spec, should_stop=lambda: len(requests) >= 4)
            self.assertFalse(first["complete"])
            self.assertTrue(first["stopped"])
            self.assertEqual(len(requests), 4)
            before = self.documents(spec)
            self.assertTrue(self.execute(adapter, spec)["complete"])
        self.assertEqual(len(requests), 9)
        for key, row in before[1]["rows"].items(): self.assertEqual(row, self.documents(spec)[1]["rows"][key])

    def cli_args(self):
        return fixtures.OfflineTests.cli_args(self) + ["--base-url", BASE, "--model", MODEL["name"],
                                                         "--endpoint-id", MODEL["endpoint_id"]]

    def test_validate_only_cli_never_reads_credentials_or_constructs_connection(self):
        out, err = StringIO(), StringIO()
        def no_credential(key, default=None):
            self.assertNotEqual(key, "CFFF_API_KEY", "Credential read forbidden")
            return default
        with patch.object(ev.os.environ, "get", side_effect=no_credential), \
             patch.object(ev.offline, "git_state", return_value={"git_commit": "synthetic", "git_dirty": True}), \
             patch.object(tr.http.client, "HTTPSConnection", side_effect=AssertionError("Network forbidden")), \
             redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(ev.main(self.cli_args() + ["--validate-only"]), 0)
        self.assertEqual(json.loads(out.getvalue())["repeats"], 3)
        self.assertFalse((self.root / "cli").exists())

    def test_cli_mocked_execution_and_redacted_failure(self):
        connection, requests, _ = self.fake_connection()
        out = StringIO()
        with patch.dict(ev.os.environ, {"FIXTURE_API_KEY": "SYNTHETIC-CREDENTIAL"}), \
             patch.object(ev.offline, "git_state", return_value={"git_commit": "synthetic", "git_dirty": True}), \
             patch.object(tr.http.client, "HTTPSConnection", connection), redirect_stdout(out):
            self.assertEqual(ev.main(self.cli_args() + ["--api-key-env", "FIXTURE_API_KEY", "--repeats", "1",
                                                       "--bootstrap-samples", "13"]), 0)
        self.assertTrue(json.loads(out.getvalue())["complete"])
        self.assertEqual(len(requests), 9)
        out, err = StringIO(), StringIO()
        with patch.dict(ev.os.environ, {"FIXTURE_API_KEY": ""}), \
             patch.object(ev.offline, "git_state", return_value={"git_commit": "synthetic", "git_dirty": True}), \
             redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(ev.main(self.cli_args() + ["--api-key-env", "FIXTURE_API_KEY"]), 1)
        self.assertEqual(json.loads(err.getvalue()), {"status": "invalid_input_or_service"})


if __name__ == "__main__":
    unittest.main()
