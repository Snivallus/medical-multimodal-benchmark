"""Online evaluation entry point. Tests inject replies; no evaluation run here."""

import argparse
import copy
import os
from pathlib import Path
import subprocess
import sys
import time

from benchmark.data import dataset as ds
from benchmark.evaluation import execution as ex
from benchmark.evaluation.state import RunStore
from benchmark.reporting import metrics
from benchmark.evaluation import simulation as offline
from benchmark.data import prepare as rt
from benchmark.evaluation import transport as tr
from benchmark.reporting import uncertainty


def binding(metadata):
    return {**tr.implementation_hashes(),
            "@code/" + Path(__file__).name: rt.sha256(Path(__file__).read_bytes()),
            "@loaded/" + Path(__file__).name: ex.loaded_implementation_hash(sys.modules[__name__]),
            "@transport/context": rt.fingerprint(metadata)}


def make_spec(dataset, *, transport_identity, **conditions):
    spec = ds.make_spec(dataset, **conditions)
    rt.require(spec["model"]["endpoint_id"] != "offline-simulation", "Production service identity required")
    spec["dataset_files"].update(binding(transport_identity))
    return spec


def validate_binding(dataset, spec, transport_identity):
    ds.validate_binding(dataset, spec)
    rt.require(spec["model"]["endpoint_id"] != "offline-simulation" and all(
        spec["dataset_files"].get(k) == v for k, v in
        {**ex.implementation_hashes(), **binding(transport_identity)}.items()), "Production binding changed")


def run(root, dataset, spec, transport, *, management,
        samples=uncertainty.DEFAULT_SAMPLES, seed=uncertainty.DEFAULT_SEED,
        should_stop=lambda: False, pause=time.sleep, continue_on_service_error=False):
    """Serial production scheduling using the same locks/parser/store/scorer.

    Separate from execute_simulated to keep its offline-only endpoint invariant.
    No IDs, repeats, gold, provenance or previous answers reach the adapter.
    """
    spec = copy.deepcopy(spec)
    root = Path(root).resolve()
    settings = rt.management_settings(management)
    rt.positive_int(samples)
    rt.require(type(seed) is int and seed >= 0, "Invalid bootstrap seed")
    rt.require(type(transport) is tr.ChatTransport, "Expected bound HTTPS adapter")
    metadata = transport.identity
    validate_binding(dataset, spec, metadata)
    if should_stop():
        return {"status": "stopped", "complete": False}
    context_file = rt.io_path(root / spec["experiment_id"] / (rt.fingerprint(spec) + ".context.json"))
    with ex.run_lock(root, spec):
        offline.checked_context(context_file, metadata)
        store = RunStore(root, spec, management=settings)
        tasks = {t.key: t for t in dataset.inputs.tasks}
        stopped = False
        for repeat in range(1, spec["repeats"] + 1):
            for key in store.pending(repeat):
                for attempt in range(settings["retries"]):
                    if should_stop():
                        stopped = True
                        break
                    try:
                        response = transport(store.messages(tasks[key], repeat),
                            model=dict(spec["model"]), inference=dict(spec["inference"]),
                            timeout_s=settings["timeout_s"])
                    except (ex.RetryableError, TimeoutError, ConnectionError):
                        store.record(repeat, key, "technical_error")
                        if attempt + 1 < settings["retries"]:
                            pause(min(60, 2 ** min(attempt, 6)))
                        continue
                    except tr.ServiceError:
                        # Count every attempted call, even when retrying automatically
                        # would be inappropriate. Resume keeps this failure history.
                        store.record(repeat, key, "technical_error")
                        if continue_on_service_error:
                            break
                        raise
                    status, prediction = ex.parse_response(response, tasks[key].task)
                    store.record(repeat, key, status, prediction)
                    break
                if stopped:
                    break
            if stopped:
                break
        validate_binding(dataset, spec, transport.identity)
        documents = metrics.result_documents(store)
        analysis = ds.analyze(dataset, spec, documents, samples=samples, seed=seed)
        report = {"schema": "benchmark-eval-report", "transport": metadata, "analysis": analysis}
        name = "report-" + analysis["analysis_identity_sha256"] + ".json"
        rt.atomic_json(store.path / name, report)
        return {"complete": analysis["complete"], "stopped": stopped, "progress": store.progress(),
                "run_identity_sha256": store.sha, "report": name}


def parser():
    result = argparse.ArgumentParser(description="benchmark evaluation with explicit trusted dataset and HTTPS service")
    result.add_argument("--dataset", required=True, type=Path)
    result.add_argument("--manifest-sha256", required=True, help="digest from independent acceptance")
    result.add_argument("--output", required=True, type=Path)
    result.add_argument("--experiment-id", required=True)
    result.add_argument("--set", dest="task_set", choices=("all", "first_set", "second_set"), default="all")
    result.add_argument("--mode", choices=rt.MODES, action="append")
    result.add_argument("--repeats", type=int, default=3)
    result.add_argument("--temperature", type=float, default=0)
    result.add_argument("--top-p", type=float, default=1)
    result.add_argument("--max-tokens", type=int, default=128)
    result.add_argument("--seed", type=int, default=0)
    result.add_argument("--max-pixels", type=int)
    result.add_argument("--retries", type=int, default=3, help="maximum attempts including first")
    result.add_argument("--timeout-s", type=int, default=30)
    result.add_argument("--bootstrap-samples", type=int, default=uncertainty.DEFAULT_SAMPLES)
    result.add_argument("--bootstrap-seed", type=int, default=uncertainty.DEFAULT_SEED)
    result.add_argument("--stop-file", action="append", type=Path, default=[])
    result.add_argument("--base-url", required=True, help="HTTPS API base including /v1, no credentials/query")
    result.add_argument("--model", required=True)
    result.add_argument("--model-version", default=None, help="expected response model; unavailable defaults to name")
    result.add_argument("--endpoint-id", required=True, help="non-secret service identifier")
    result.add_argument("--api-key-env", default="CFFF_API_KEY", help="environment name; never reads dotenv")
    result.add_argument("--token-parameter", choices=("max_tokens", "max_completion_tokens"), default="max_tokens")
    result.add_argument("--allow-insecure-http", action="store_true",
                        help="explicitly allow plain HTTP for a trusted CFFF endpoint (otherwise HTTPS is required)")
    result.add_argument("--accept-response-model", action="append", default=[],
                        help="additional provider response-model alias to accept (recorded in run identity)")
    result.add_argument("--continue-on-service-error", action="store_true",
                        help="record a non-retryable per-task ServiceError and continue the serial run")
    result.add_argument("--validate-only", action="store_true", help="validate inputs and identity without credentials/network")
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    def stopped():
        return any(p.exists() for p in args.stop_file)
    if stopped():
        print(rt.canonical({"status": "stopped"}))
        return 2
    try:
        dataset_root, output = args.dataset.resolve(), args.output.resolve()
        rt.require(not (output.is_relative_to(dataset_root) or dataset_root.is_relative_to(output)),
                   "Dataset and output directories must be separate")
        kinds = ("first_set", "second_set") if args.task_set == "all" else (args.task_set,)
        modes = {k: args.mode or (rt.MODES if k == "first_set" else rt.MODES[:2]) for k in kinds}
        data = ds.load_dataset(dataset_root, args.manifest_sha256, modes=modes,
                               preprocessing={"max_pixels": args.max_pixels})
        metadata = tr.adapter_identity(args.base_url, args.token_parameter,
                                       allow_insecure_http=args.allow_insecure_http,
                                       accepted_response_models=tuple(args.accept_response_model))
        spec = make_spec(data, transport_identity=metadata, experiment_id=args.experiment_id,
                         model={"name": args.model, "version": args.model_version, "endpoint_id": args.endpoint_id},
                         inference={"temperature": args.temperature, "top_p": args.top_p,
                                    "max_tokens": args.max_tokens, "seed": args.seed},
                         repeats=args.repeats, **offline.git_state())
        settings = rt.management_settings({"workers": 1, "retries": args.retries, "timeout_s": args.timeout_s})
        rt.positive_int(args.bootstrap_samples)
        rt.require(args.bootstrap_seed >= 0, "Invalid bootstrap seed")
        if args.validate_only:
            print(rt.canonical({"status": "validated_only", "run_identity_sha256": rt.fingerprint(spec),
                                "tasks": len(spec["tasks"]), "repeats": spec["repeats"]}))
            return 0
        if stopped():
            print(rt.canonical({"status": "stopped"}))
            return 2
        # Credential access occurs only in the explicit execution path, after all input validation.
        transport = tr.ChatTransport(args.base_url, os.environ.get(args.api_key_env),
                                     token_parameter=args.token_parameter,
                                     allow_insecure_http=args.allow_insecure_http,
                                     accepted_response_models=tuple(args.accept_response_model))
        result = run(output, data, spec, transport, management=settings,
                     samples=args.bootstrap_samples, seed=args.bootstrap_seed, should_stop=stopped,
                     continue_on_service_error=args.continue_on_service_error)
        print(rt.canonical(result))
        return 0 if result["complete"] else 2
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError,
            subprocess.SubprocessError, tr.ServiceError):
        print(rt.canonical({"status": "invalid_input_or_service"}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
