"""Offline-only synthetic evaluation CLI and transport; never imports a model client."""

import argparse
import copy
from functools import partial
import json
from pathlib import Path
import platform
import subprocess
import sys
import types
import zlib

import PIL as pillow
from PIL import Image, features

from benchmark.data import dataset as ds
from benchmark.evaluation import execution as ex
from benchmark.evaluation.state import RunStore
from benchmark.reporting import metrics
from benchmark.data import prepare as rt
from benchmark.reporting import uncertainty


SCENARIOS = ("success", "mixed", "refusal", "parse_error", "truncated_unparseable", "technical_error")
MODEL = {"name": "synthetic-response-generator", "version": "1", "endpoint_id": "offline-simulation"}


def environment():
    """Record local dependency versions and code hashes, without paths or config.

    This is reproducibility identity, not a signed environment or full inventory
    of OS/transitive libraries. Initialize Pillow plugins before taking identity.
    """
    Image.init()
    codecs = {name: features.version(name) for name in sorted(features.get_supported())}
    modules = {name: rt.sha256(Path(module.__file__).read_bytes())
               for name, module in sorted(sys.modules.items())
               if name == "PIL" or name.startswith("PIL.")
               if getattr(module, "__file__", None)}
    return {"python": {"version": sys.version, "implementation": sys.implementation.name,
                       "cache_tag": sys.implementation.cache_tag,
                       "executable_sha256": rt.sha256(Path(sys.executable).read_bytes())},
            "platform": {"system": platform.system(), "machine": platform.machine()},
            "pillow": {"version": pillow.__version__, "modules": modules,
                       "features": codecs},
            "zlib": {"build": zlib.ZLIB_VERSION, "runtime": zlib.ZLIB_RUNTIME_VERSION}}


def loaded_code_hash():
    # Structural representation avoids marshal's mutable string-intern flags.
    def value(x):
        if isinstance(x, types.CodeType):
            return {n: value(getattr(x, n)) for n in ("co_code", "co_consts", "co_names", "co_varnames",
                "co_freevars", "co_cellvars", "co_flags", "co_argcount", "co_posonlyargcount",
                "co_kwonlyargcount", "co_stacksize", "co_exceptiontable")}
        if isinstance(x, types.FunctionType):
            return [value(x.__code__), value(x.__defaults__), value(x.__kwdefaults__)]
        if isinstance(x, bytes):
            return {"bytes": x.hex()}
        if isinstance(x, (tuple, list)):
            return [value(v) for v in x]
        if isinstance(x, dict):
            return {k: value(v) for k, v in x.items()}
        if isinstance(x, frozenset):
            return {"frozenset": sorted((value(v) for v in x), key=rt.canonical)}
        if isinstance(x, slice):
            return {"slice": [value(x.start), value(x.stop), value(x.step)]}
        return x
    return rt.fingerprint({name: value(member) for name, member in vars(sys.modules[__name__]).items()
                           if (isinstance(member, types.FunctionType) and member.__module__ == __name__)
                           or name.isupper()})


def context(scenario):
    rt.require(scenario in SCENARIOS, "Unknown synthetic scenario")
    return {"schema": "benchmark-offline-context", "synthetic_only": True,
            "environment": environment(), "scenario": scenario,
            "transport": "stateless request-hash fixture; no gold lookup, network or model"}


def binding(metadata):
    return {"@code/" + Path(__file__).name: rt.sha256(Path(__file__).read_bytes()),
            "@loaded/" + Path(__file__).name: loaded_code_hash(), "@offline/context": rt.fingerprint(metadata)}


def make_spec(dataset, *, scenario="success", **conditions):
    rt.require("model" not in conditions, "Offline model identity is fixed")
    spec = ds.make_spec(dataset, model=dict(MODEL), **conditions)
    spec["dataset_files"].update(binding(context(scenario)))
    return spec


def validate_binding(dataset, spec, scenario):
    ds.validate_binding(dataset, spec)
    metadata = context(scenario)
    rt.require(spec["model"] == MODEL and all(spec["dataset_files"].get(k) == v
               for k, v in binding(metadata).items()), "Offline adapter, scenario or environment changed")
    return metadata


def synthetic_response(scenario, messages, *, model, inference, timeout_s):
    """Stateless fixture. It sees only the executor's normal safe arguments.

    Mixed failures are deterministic by request content. Technical failures
    stay pending on resume; changing fixture policy creates a different run.
    """
    rt.require(model == MODEL and scenario in SCENARIOS, "Synthetic transport required")
    rt.validate_inference(inference)
    rt.positive_int(timeout_s)
    prompt = messages[1]["content"][0]["text"]
    item = prompt.startswith(rt.ITEM_PROMPT.split("{target}")[0])
    rt.require(item or prompt.startswith(rt.CLAIM_PROMPT.split("{data}")[0]), "Unknown safe prompt")
    digest = rt.fingerprint(messages)
    outcome = SCENARIOS[2 + int(digest[:8], 16) % 4] if scenario == "mixed" else scenario
    if scenario == "mixed" and int(digest[-2:], 16) % 2 == 0:
        outcome = "success"
    if outcome == "technical_error":
        raise ex.RetryableError()
    if outcome == "refusal":
        return ex.Response(None, refused=True)
    if outcome in ("parse_error", "truncated_unparseable"):
        return ex.Response("{", finish_reason="length" if outcome == "truncated_unparseable" else "stop")
    result = ({"selected": ["ABCDE"[int(digest[:8], 16) % 5]], "reason": "synthetic fixture"} if item else
              {"verdict": "ABC"[int(digest[:8], 16) % 3], "why": "synthetic fixture"})
    return ex.Response(rt.canonical(result))


def checked_context(path, metadata):
    if path.exists():
        rt.require(ex.strict_json(path.read_bytes()) == metadata, "Offline context artifact changed")
    else:
        rt.atomic_json(path, metadata)


def run(root, dataset, spec, *, scenario="success", management,
        samples=uncertainty.DEFAULT_SAMPLES, seed=uncertainty.DEFAULT_SEED, should_stop=lambda: False):
    """Execute synthetic calls and save a locked, identity-bound report snapshot."""
    spec = copy.deepcopy(spec)
    root = Path(root).resolve()
    rt.positive_int(samples)
    rt.require(type(seed) is int and seed >= 0, "Invalid bootstrap seed")
    management = rt.management_settings(management)
    metadata = validate_binding(dataset, spec, scenario)
    context_file = rt.io_path(Path(root) / spec["experiment_id"] / (rt.fingerprint(spec) + ".context.json"))
    with ex.run_lock(root, spec):
        checked_context(context_file, metadata)
    ds.execute_simulated(root, dataset, spec, partial(synthetic_response, scenario),
                         management=management, should_stop=should_stop)
    with ex.run_lock(root, spec):
        validate_binding(dataset, spec, scenario)
        checked_context(context_file, metadata)
        store = RunStore(root, spec, management=management)
        documents = metrics.result_documents(store)
        analysis = ds.analyze(dataset, spec, documents, samples=samples, seed=seed)
        report = {"schema": "benchmark-offline-report", "synthetic_only": True,
                  "formal_model_evaluation": False, "context": metadata, "analysis": analysis}
        # Keep earlier incomplete snapshots and different analysis settings.
        name = "synthetic-" + analysis["analysis_identity_sha256"] + ".json"
        rt.atomic_json(store.path / name, report)
        return {"synthetic_only": True, "formal_model_evaluation": False,
                "complete": analysis["complete"], "progress": store.progress(),
                "run_identity_sha256": store.sha, "report": name}


def git_state():
    root = Path(__file__).resolve().parents[3]
    def git(*args):
        result = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=30)
        rt.require(result.returncode == 0, "Unable to record Git state")
        return result.stdout.decode("utf8").strip()
    return {"git_commit": git("rev-parse", "HEAD"), "git_dirty": bool(git("status", "--porcelain"))}


def parser():
    result = argparse.ArgumentParser(description="benchmark offline synthetic integration only; no model/backend")
    result.add_argument("--dataset", required=True, type=Path)
    result.add_argument("--manifest-sha256", required=True, help="digest from independent acceptance")
    result.add_argument("--output", required=True, type=Path)
    result.add_argument("--experiment-id", required=True)
    result.add_argument("--scenario", choices=SCENARIOS, default="success")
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
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    stops = list(args.stop_file)
    def stopped():
        return any(p.exists() for p in stops)
    if stopped():
        print(rt.canonical({"synthetic_only": True, "status": "stopped"}))
        return 2
    try:
        dataset_root, output = args.dataset.resolve(), args.output.resolve()
        rt.require(not (output.is_relative_to(dataset_root) or dataset_root.is_relative_to(output)),
                   "Dataset and output directories must be separate")
        kinds = ("first_set", "second_set") if args.task_set == "all" else (args.task_set,)
        modes = {k: args.mode or (rt.MODES if k == "first_set" else rt.MODES[:2]) for k in kinds}
        data = ds.load_dataset(args.dataset, args.manifest_sha256, modes=modes,
                               preprocessing={"max_pixels": args.max_pixels})
        spec = make_spec(data, scenario=args.scenario, experiment_id=args.experiment_id,
                         inference={"temperature": args.temperature, "top_p": args.top_p,
                                    "max_tokens": args.max_tokens, "seed": args.seed},
                         repeats=args.repeats, **git_state())
        result = run(output, data, spec, scenario=args.scenario,
                     management={"workers": 1, "retries": args.retries, "timeout_s": args.timeout_s},
                     samples=args.bootstrap_samples, seed=args.bootstrap_seed, should_stop=stopped)
        print(rt.canonical(result))
        return 0 if result["complete"] else 2
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError,
            RecursionError, subprocess.SubprocessError):
        # Never echo raw artifact text, request bodies, or exception contents.
        print(rt.canonical({"synthetic_only": True, "status": "invalid_input_or_run"}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
