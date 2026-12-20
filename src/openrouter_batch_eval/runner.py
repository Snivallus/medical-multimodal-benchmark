"""Durable, review-gated OpenRouter Batch runner.

Submission is explicit.  Polling/collection is read-only and resumable.  This
module never submits a replacement batch after a rejection, timeout, lost
response, or failed/expired job.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from copy import deepcopy
import os
from pathlib import Path
import sys
import time

from benchmark._core import atomic_json, canonical, fingerprint, load_json, require, strict_json, utc_now
from benchmark.data import dataset as ds
from benchmark.evaluation import execution as ex
from benchmark.evaluation import simulation as offline
from benchmark.evaluation.state import RunStore
from benchmark.reporting import metrics
from openrouter_batch_eval import transport as tr
from openrouter_batch_eval.client import BatchHTTPClient, HTTPFailure


MANAGEMENT = {"workers": 1, "retries": 1, "timeout_s": 60}


class SubmissionBlocked(RuntimeError):
    pass


class BatchNotReady(Exception):
    pass


def implementation_hashes():
    modules = (tr, sys.modules[__name__], sys.modules[BatchHTTPClient.__module__])
    return {"@code/" + Path(module.__file__).name: metrics.rt.sha256(Path(module.__file__).read_bytes())
            for module in modules}


def make_spec(data, experiment_id):
    identity = tr.adapter_identity()
    spec = ds.make_spec(
        data, experiment_id=experiment_id,
        model={"name": tr.MODEL_NAME, "version": None, "endpoint_id": tr.ENDPOINT_ID},
        inference=dict(tr.INFERENCE), repeats=1, **offline.git_state())
    spec["dataset_files"].update(implementation_hashes())
    spec["dataset_files"]["@openrouter/adapter"] = fingerprint(identity)
    return spec, identity


def validate_binding(data, spec, identity):
    ds.validate_binding(data, spec)
    require(spec["repeats"] == 1 and spec["inference"] == tr.INFERENCE and
            spec["model"] == {"name": tr.MODEL_NAME, "version": None, "endpoint_id": tr.ENDPOINT_ID},
            "OpenRouter run conditions changed")
    require(all(spec["dataset_files"].get(k) == v for k, v in implementation_hashes().items()),
            "OpenRouter implementation changed; create a new run identity")
    require(spec["dataset_files"].get("@openrouter/adapter") == fingerprint(identity),
            "OpenRouter adapter identity changed")


def _atomic(path, value):
    atomic_json(path, value)


def _message(response_json):
    try:
        message = response_json["error"]["message"]
        return message[:1000] if isinstance(message, str) else None
    except (KeyError, TypeError):
        return None


def _submission_result(status, headers, data):
    return {"http_status": status, "batch_id": data.get("id") if isinstance(data, dict) else None,
            "response": {k: data.get(k) for k in ("id", "object", "endpoint", "model", "status",
                                                  "created_at", "expires_at", "request_counts", "error")
                         if isinstance(data, dict) and k in data},
            "message": _message(data)}


def _write_job(path, identity_sha256, request_sha256, data, context=None):
    job = {
        "schema": "openrouter-batch-job-1",
        "identity_sha256": identity_sha256,
        "request_sha256": request_sha256,
        "batch_id": data["id"],
        "endpoint": tr.ENDPOINT,
        "model": tr.MODEL_ID,
        "provider": deepcopy(tr.PROVIDER),
        "submitted_at": utc_now(),
        "status": data.get("status"),
        "created_at": data.get("created_at"),
        "expires_at": data.get("expires_at"),
        "request_counts": data.get("request_counts"),
        "metadata": {k: data.get(k) for k in ("object", "endpoint", "model", "provider", "completion_window",
                                              "usage", "finalized_at", "error") if k in data},
    }
    if context is not None:
        job["adapter_identity"] = deepcopy(context)
    _atomic(path, job)
    return job


def _retain_job_update(path, job, data):
    """Persist non-result job metadata only; full result rows live separately."""
    if not isinstance(data, dict):
        return
    old_id = job["batch_id"]
    updated = deepcopy(job)
    for key in ("status", "created_at", "expires_at", "request_counts", "usage", "error", "finalized_at"):
        if key in data:
            updated[key] = data[key]
    updated["metadata"] = {k: data.get(k) for k in
                           ("object", "endpoint", "model", "provider", "completion_window",
                            "usage", "finalized_at", "error") if k in data}
    require(updated["batch_id"] == old_id, "Batch metadata changed its identity")
    _atomic(path, updated)
    return updated


def _mark_results_received(path, job, results):
    updated = deepcopy(job)
    # Receiving rows is not proof that the provider marked a partial/expired
    # job completed. Preserve the last server-reported status separately.
    updated["results_collected"] = True
    updated["result_row_count"] = len(results)
    updated["result_sha256"] = fingerprint(results)
    _atomic(path, updated)
    return updated


@contextmanager
def _smoke_lock(root):
    """Serialize the whole smoke attempt, including its pre-POST intent write."""
    root.mkdir(parents=True, exist_ok=True)
    stream = (root / "smoke.lock").open("a+b")
    acquired = False
    try:
        if os.name == "nt":
            import msvcrt
            if (root / "smoke.lock").stat().st_size == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise SubmissionBlocked("Smoke batch already owned by another process") from exc
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise SubmissionBlocked("Smoke batch already owned by another process") from exc
        acquired = True
        yield
    finally:
        try:
            if acquired:
                if os.name == "nt":
                    stream.seek(0)
                    msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(stream.fileno(), fcntl.LOCK_UN)
        finally:
            stream.close()


def submit_once(client, intent_path, job_path, identity_sha256, payload, *, context=None):
    """Persist intent, POST exactly once, and preserve ambiguous outcomes."""
    if job_path.exists():
        job = load_json(job_path)
        require(job.get("identity_sha256") == identity_sha256, "Foreign batch job")
        require(job.get("request_sha256") == fingerprint(payload), "Stored batch differs from bound request")
        return job, False
    if intent_path.exists():
        intent = load_json(intent_path)
        raise SubmissionBlocked("A previous submission attempt exists without a confirmed batch ID; "
                                "refusing to submit again (state=%s)" % intent.get("state"))
    request_sha256 = fingerprint(payload)
    intent = {"schema": "openrouter-batch-intent-1", "identity_sha256": identity_sha256,
              "request_sha256": request_sha256, "state": "posting", "created_at": utc_now()}
    _atomic(intent_path, intent)
    try:
        status, headers, data = client.create_batch(payload)
    except HTTPFailure:
        intent["state"] = "ambiguous_transport_failure"
        _atomic(intent_path, intent)
        raise SubmissionBlocked("Submission outcome is unknown; refusing an automatic new POST") from None
    result = _submission_result(status, headers, data)
    if status == 202 and result["batch_id"]:
        job = _write_job(job_path, identity_sha256, request_sha256, data, context)
        intent.update({"state": "accepted", "batch_id": data["id"]})
        _atomic(intent_path, intent)
        return job, True
    confirmed_rejected = 400 <= status < 500 and status not in (408, 409, 429)
    intent.update({"state": "rejected" if confirmed_rejected else "ambiguous_http_response",
                   "observed": result})
    _atomic(intent_path, intent)
    raise SubmissionBlocked("OpenRouter did not accept the batch: " + canonical(result))


def _results_page(client, batch_id, cursor=None):
    status, headers, page = client.get_results(batch_id, cursor=cursor, limit=500)
    if status in (409, 503):
        raise BatchNotReady(status)
    if status != 200:
        raise HTTPFailure(status)
    require(isinstance(page, dict) and isinstance(page.get("data"), list) and
            type(page.get("has_more")) is bool, "Invalid paginated results page")
    next_cursor = page.get("next_cursor")
    require(not page["has_more"] or isinstance(next_cursor, str) and bool(next_cursor),
            "Missing result cursor")
    return page["data"], page["has_more"], next_cursor


def _store_results(path, identity_sha256, batch_id, rows, custom_ids):
    document = {"schema": "openrouter-batch-results-1", "identity_sha256": identity_sha256,
                "batch_id": batch_id, "received_at": utc_now(), "results": rows}
    # Keep an incomplete completed batch as evidence. Missing rows become
    # technical failures during ingestion; they are never zero-scored answers.
    tr.validate_stored_results(document, identity_sha256, batch_id, custom_ids, require_complete=False)
    _atomic(path, document)
    return document["results"]


def _collect(client, path, identity_sha256, batch_id, custom_ids):
    if path.exists():
        saved = tr.validate_stored_results(
            load_json(path), identity_sha256, batch_id, custom_ids, require_complete=False)
        require(saved, "Stored batch results are empty")
        return saved
    rows, cursor, seen = [], None, set()
    while True:
        batch_rows, more, next_cursor = _results_page(client, batch_id, cursor)
        for row in batch_rows:
            require(isinstance(row, dict) and isinstance(row.get("custom_id"), str),
                    "Invalid batch result row")
            cid = row["custom_id"]
            require(cid in custom_ids and cid not in seen, "Unexpected or duplicate custom_id")
            seen.add(cid)
            rows.append(row)
        if not more:
            break
        cursor = next_cursor
    if not rows:
        # Failed/expired/cancelled batches may return an empty 200 page.
        raise BatchNotReady("empty_batch_results")
    return _store_results(path, identity_sha256, batch_id, rows, custom_ids)


def _ingest(store, spec, results, custom_ids):
    """Score terminal model outputs; keep transport failures technical, never retry."""
    reverse = {cid: key for cid, key in custom_ids.items()}
    by_cid = {row["custom_id"]: row for row in results}
    tasks = {task["key"]: task for task in spec["tasks"]}
    for cid, key in reverse.items():
        previous = store.rows[1].get(key)
        if previous and previous["status"] in metrics.rt.FINAL_STATUSES:
            continue
        row = by_cid.get(cid)
        if row is None or (isinstance(row, dict) and row.get("error") is not None):
            if previous and previous["status"] == "technical_error":
                continue
            store.record(1, key, "technical_error")
            continue
        try:
            response = tr.response_from_row(row, tasks[key]["task"])
        except tr.ResultTechnicalError:
            if previous and previous["status"] == "technical_error":
                continue
            store.record(1, key, "technical_error")
            continue
        status, prediction, mode = ex.parse_response_detailed(response, tasks[key]["task"])
        store.record(1, key, status, prediction, raw_output=ex.response_artifact(response), parse_mode=mode)


def _write_report(run_dir, data, spec, store):
    documents = metrics.result_documents(store)
    summary = ds.summarize(data, spec, documents)
    report = {**summary, "schema": "benchmark-saved-report", "synthetic_only": False,
              "formal_model_evaluation": True, "model": dict(spec["model"])}
    _atomic(Path(run_dir) / "report.json", report)
    return report


def _sync(client, run_dir, data, dataset_root, spec, identity, store, *, deadline=None, sleep=time.sleep,
          poll_interval=10.0):
    validate_binding(data, spec, identity)
    run_dir = Path(run_dir)
    job_path = run_dir / "openrouter_job.json"
    results_path = run_dir / "r1" / "openrouter_results.json"
    require(job_path.exists(), "Batch has not been submitted")
    job = load_json(job_path)
    require(job.get("identity_sha256") == fingerprint(spec), "Foreign batch job")
    payload, custom_ids = tr.submission(spec, data.inputs.tasks, dataset_root, identity)
    require(job.get("request_sha256") == fingerprint(payload), "Stored batch differs from bound request")
    if results_path.exists():
        results = _collect(client, results_path, fingerprint(spec), job["batch_id"], custom_ids)
        job = _mark_results_received(job_path, job, results)
        _ingest(store, spec, results, custom_ids)
        report = _write_report(run_dir, data, spec, store)
        return {"status": "collected", "batch_id": job["batch_id"], "complete": report["complete"],
                "progress": store.progress()}
    while True:
        try:
            results = _collect(client, results_path, fingerprint(spec), job["batch_id"], custom_ids)
            job = _mark_results_received(job_path, job, results)
            _ingest(store, spec, results, custom_ids)
            report = _write_report(run_dir, data, spec, store)
            return {"status": "collected", "batch_id": job["batch_id"],
                    "complete": report["complete"], "progress": store.progress()}
        except BatchNotReady:
            # A 409 is in-progress; a 503 is the just-accepted indexing window.
            if deadline is not None and time.monotonic() >= deadline:
                return {"status": "waiting", "batch_id": job["batch_id"], "progress": store.progress()}
            sleep(poll_interval)
            meta = None
            try:
                status, headers, meta = client.get_batch(job["batch_id"])
            except HTTPFailure:
                continue
            if status == 200:
                job = _retain_job_update(job_path, job, meta)
                if meta.get("status") in ("failed", "expired", "cancelled"):
                    return {"status": meta["status"], "batch_id": job["batch_id"],
                            "progress": store.progress()}
                if meta.get("status") == "completed":
                    raise ValueError("Completed batch returned no result rows")


def submit_run(client, output, data, dataset_root, spec, identity):
    with ex.run_lock(output, spec):
        validate_binding(data, spec, identity)
        payload, custom_ids = tr.submission(spec, data.inputs.tasks, dataset_root, identity)
        run = RunStore(output, spec, management=MANAGEMENT)
        job, created = submit_once(client, run.path / "openrouter_intent.json",
                                   run.path / "openrouter_job.json", run.sha, payload, context=identity)
        return {"batch_id": job["batch_id"], "created": created, "run": str(run.path),
                "tasks": len(custom_ids), "progress": run.progress()}


def sync_run(client, output, data, dataset_root, spec, identity, *, wait_seconds=0,
             poll_interval=10.0, sleep=time.sleep):
    with ex.run_lock(output, spec):
        validate_binding(data, spec, identity)
        run = RunStore(output, spec, management=MANAGEMENT)
        require(type(wait_seconds) is int and wait_seconds >= 0, "wait-seconds must be non-negative")
        require(type(poll_interval) in (int, float) and poll_interval > 0, "poll-interval must be positive")
        deadline = time.monotonic() + wait_seconds
        return _sync(client, run.path, data, dataset_root, spec, identity, run, deadline=deadline,
                     sleep=sleep, poll_interval=poll_interval)


def _smoke_tasks(tasks):
    grouped = {}
    for task in tasks:
        if task.task != "first_set":
            continue
        kind, record_id, mode = strict_json(task.key)
        grouped.setdefault((kind, record_id), {})[mode] = task
    candidates = [(key, modes["clinical_only"], modes["clinical_image"])
                  for key, modes in sorted(grouped.items())
                  if "clinical_only" in modes and "clinical_image" in modes]
    require(candidates, "No paired smoke task")
    return candidates[0][1:]


def smoke_submit(client, output, data, dataset_root, identity, poll_interval=5.0, wait_seconds=0,
                 sleep=time.sleep):
    """Submit exactly one two-request smoke batch and never resubmit it."""
    text_task, image_task = _smoke_tasks(data.inputs.tasks)
    locations = tr.image_locations(dataset_root)
    requests = []
    for tag, task in (("text", text_task), ("image", image_task)):
        cid = fingerprint({"smoke": tag, "request_sha256": task.identity()["request_sha256"],
                           "image_commit": identity["image_commit"]})
        requests.append({"custom_id": cid, "body": tr.request_body(
            tr.outbound_messages(task, locations, identity["image_commit"]), tr.INFERENCE)})
    requests_by_id = {request["custom_id"]: (tag, task)
                      for request, (tag, task) in zip(requests, (("text", text_task), ("image", image_task)))}
    payload = {"endpoint": tr.ENDPOINT, "model": tr.MODEL_ID,
               "provider": deepcopy(identity["provider"]), "requests": requests}
    root = Path(output)
    with _smoke_lock(root):
        identity_sha = fingerprint({"smoke": True, "identity": identity, "requests": requests})
        job_path, intent_path, results_path = (root / "smoke_job.json", root / "smoke_intent.json",
                                               root / "smoke_results.json")
        job, created = submit_once(client, intent_path, job_path, identity_sha, payload, context=identity)
        custom_ids = {request["custom_id"]: request["custom_id"] for request in requests}
        require(type(wait_seconds) is int and wait_seconds >= 0, "wait-seconds must be non-negative")
        require(type(poll_interval) in (int, float) and poll_interval > 0, "poll-interval must be positive")
        deadline = time.monotonic() + wait_seconds
        while True:
            try:
                results = _collect(client, results_path, identity_sha, job["batch_id"], custom_ids)
                job = _mark_results_received(job_path, job, results)
                parsed = []
                for row in results:
                    tag, task = requests_by_id[row["custom_id"]]
                    response = tr.response_from_row(row, task.task)
                    status, prediction, mode = ex.parse_response_detailed(response, task.task)
                    parsed.append({"kind": tag, "status": status, "prediction": prediction,
                                   "parse_mode": mode, "raw_output": ex.response_artifact(response),
                                   "row": row})
                document = {"schema": "openrouter-batch-smoke-1", "batch_id": job["batch_id"],
                            "created": created, "parsed": parsed}
                _atomic(root / "smoke_parsed.json", document)
                return {"status": "collected", "batch_id": job["batch_id"], "created": created,
                        "parsed": [{k: v for k, v in item.items() if k != "row"} for item in parsed]}
            except BatchNotReady:
                if deadline is not None and time.monotonic() >= deadline:
                    return {"status": "waiting", "batch_id": job["batch_id"], "created": created}
                sleep(poll_interval)
                try:
                    status, headers, meta = client.get_batch(job["batch_id"])
                except HTTPFailure:
                    continue
                if status == 200:
                    job = _retain_job_update(job_path, job, meta)
                    if meta.get("status") in ("failed", "expired", "cancelled"):
                        return {"status": meta["status"], "batch_id": job["batch_id"]}
                    if meta.get("status") == "completed":
                        raise ValueError("Completed smoke batch returned no result rows")


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    sub = result.add_subparsers(dest="command", required=True)
    for name in ("submit", "sync"):
        p = sub.add_parser(name)
        p.add_argument("--dataset", required=True, type=Path)
        p.add_argument("--manifest-sha256", required=True)
        p.add_argument("--output", required=True, type=Path)
        p.add_argument("--experiment-id", required=True)
        p.add_argument("--api-key-env", default="OPENROUTER_API_KEY")
        p.add_argument("--validate-only", action="store_true")
        p.add_argument("--wait-seconds", type=int, default=0)
        p.add_argument("--poll-interval", type=float, default=10.0)
    smoke = sub.add_parser("smoke")
    smoke.add_argument("--dataset", required=True, type=Path)
    smoke.add_argument("--manifest-sha256", required=True)
    smoke.add_argument("--output", required=True, type=Path)
    smoke.add_argument("--api-key-env", default="OPENROUTER_API_KEY")
    smoke.add_argument("--validate-only", action="store_true")
    smoke.add_argument("--wait-seconds", type=int, default=0)
    smoke.add_argument("--poll-interval", type=float, default=10.0)
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        data = ds.load_dataset(args.dataset, args.manifest_sha256)
        identity = tr.adapter_identity()
        if args.command == "smoke":
            tasks = _smoke_tasks(data.inputs.tasks)
            tr.image_locations(args.dataset)
            if args.validate_only:
                print(canonical({"status": "validated_only", "requests": 2,
                                 "modes": [tasks[0].mode, tasks[1].mode]}))
                return 0
            client = BatchHTTPClient(tr.BATCHES_ENDPOINT, os.environ.get(args.api_key_env))
            result = smoke_submit(client, args.output.resolve(), data, args.dataset.resolve(), identity,
                                  poll_interval=args.poll_interval, wait_seconds=args.wait_seconds)
            print(canonical(result))
            return 0
        spec, identity = make_spec(data, args.experiment_id)
        if args.validate_only:
            print(canonical({"status": "validated_only", "run_identity_sha256": fingerprint(spec),
                             "tasks": len(spec["tasks"]), "repeats": spec["repeats"]}))
            return 0
        client = BatchHTTPClient(tr.BATCHES_ENDPOINT, os.environ.get(args.api_key_env))
        if args.command == "submit":
            result = submit_run(client, args.output.resolve(), data, args.dataset.resolve(), spec, identity)
        else:
            result = sync_run(client, args.output.resolve(), data, args.dataset.resolve(), spec, identity,
                              wait_seconds=args.wait_seconds, poll_interval=args.poll_interval)
        print(canonical(result))
        return 0
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError,
            SubmissionBlocked, HTTPFailure) as exc:
        detail = str(exc) if isinstance(exc, (SubmissionBlocked, ValueError)) else type(exc).__name__
        print(canonical({"status": "blocked_or_invalid", "detail": detail}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
