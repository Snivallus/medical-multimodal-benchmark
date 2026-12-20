"""Launch one local vLLM server at a time and run the current benchmark client."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from benchmark._core import canonical
from local_vlm_eval.model_sources import MODEL_SOURCES


MODELS = {
    "gemma-4-e4b": {
        "directory": "gemma-4-e4b", "port": 8003, "trust_remote_code": False,
        "max_model_len": 40960, "max_tokens": 16384, "max_pixels": None,
        "reasoning_parser": None, "mm_limits": {"image": 4, "video": 0, "audio": 0},
    },
    "qwen3-vl-8b": {
        "directory": "qwen3-vl-8b", "port": 8000, "trust_remote_code": False,
        "max_model_len": 40960, "max_tokens": 16384, "max_pixels": None,
        "reasoning_parser": None, "mm_limits": {"image": 4, "video": 0},
    },
    "internvl3.5-8b": {
        "directory": "internvl3.5-8b", "port": 8001, "trust_remote_code": True,
        "max_model_len": 40960, "max_tokens": 16384, "max_pixels": None,
        "reasoning_parser": None, "mm_limits": {"image": 4, "video": 0},
    },
    "glm-4.1v-9b-thinking": {
        "directory": "glm-4.1v-9b-thinking", "port": 8002, "trust_remote_code": False,
        "max_model_len": 40960, "max_tokens": 16384, "max_pixels": 2500000,
        "reasoning_parser": "glm45", "mm_limits": {"image": 4, "video": 0},
    },
    "glm-4.6v-flash": {
        "directory": "glm-4.6v-flash", "port": 8004, "trust_remote_code": False,
        "max_model_len": 40960, "max_tokens": 16384, "max_pixels": 2500000,
        "reasoning_parser": "glm45", "mm_limits": {"image": 4, "video": 0},
    },
    "internvl3.5-20b-a4b": {
        "directory": "internvl3.5-20b-a4b", "port": 8005, "trust_remote_code": False,
        "max_model_len": 40960, "max_tokens": 16384, "max_pixels": None,
        "reasoning_parser": None, "mm_limits": {"image": 4, "video": 0},
    },
    "gemma-4-26b-a4b": {
        "directory": "gemma-4-26b-a4b", "port": 8006, "trust_remote_code": False,
        "max_model_len": 40960, "max_tokens": 16384, "max_pixels": None,
        "reasoning_parser": None, "mm_limits": {"image": 4, "video": 0, "audio": 0},
    },
    "qwen3-vl-30b-a3b": {
        "directory": "qwen3-vl-30b-a3b", "port": 8007, "trust_remote_code": False,
        "max_model_len": 40960, "max_tokens": 16384, "max_pixels": None,
        "reasoning_parser": None, "mm_limits": {"image": 4, "video": 0},
    },
}
DEFAULT_MODELS = ",".join(MODELS)


def split_list(value, label):
    items = [item.strip() for item in value.split(",") if item.strip()]
    if not items:
        raise ValueError(f"empty {label} list")
    if len(items) != len(set(items)):
        raise ValueError(f"duplicate {label}")
    return items


def resolve_python(value):
    path = Path(os.path.abspath(os.path.expanduser(value)))
    if path.exists():
        return str(path)
    located = shutil.which(value)
    if located:
        return located
    raise ValueError(f"Python interpreter not found: {value}")


def vllm_command(python):
    sibling = Path(python).parent / "vllm"
    if sibling.exists():
        return [str(sibling)]
    if os.name == "nt":
        windows_sibling = Path(python).parent / "vllm.exe"
        if windows_sibling.exists():
            return [str(windows_sibling)]
    return [python, "-m", "vllm.entrypoints.cli.main"]


def port_is_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(2)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def check_model_weights(model_path):
    model_path = Path(model_path)
    if not model_path.is_dir():
        raise ValueError(f"model directory missing: {model_path}")
    if list(model_path.glob("*.part")):
        raise ValueError(f"model still has unfinished .part files: {model_path}")
    index = model_path / "model.safetensors.index.json"
    if index.exists():
        weight_map = json.loads(index.read_text(encoding="utf-8"))["weight_map"]
        missing = sorted({name for name in weight_map.values() if not (model_path / name).exists()})
        if missing:
            raise ValueError(f"model shards missing in {model_path}: {', '.join(missing[:3])}")
        return "sharded"
    single = model_path / "model.safetensors"
    if single.exists():
        if single.stat().st_size <= 0:
            raise ValueError(f"empty model weights in {model_path}: {single.name}")
        return "single"
    shards = sorted(path for path in model_path.glob("*.safetensors") if path.is_file())
    if not shards:
        raise ValueError(f"no model weights found in {model_path}")
    if any(path.stat().st_size <= 0 for path in shards):
        raise ValueError(f"empty model weight file in {model_path}")
    return "shards"


def server_command(name, model_path, args):
    spec = MODELS[name]
    model_len = args.max_model_len or spec["max_model_len"]
    command = [
        *vllm_command(args.vllm_python), "serve", str(model_path),
        "--served-model-name", name, "--host", "127.0.0.1", "--port", str(spec["port"]),
        "--dtype", "bfloat16", "--max-model-len", str(model_len),
        "--gpu-memory-utilization", str(args.gpu_memory_utilization),
        "--limit-mm-per-prompt", json.dumps(spec["mm_limits"], separators=(",", ":")),
        "--disable-log-requests",
    ]
    if spec["trust_remote_code"]:
        command.append("--trust-remote-code")
    if spec["reasoning_parser"]:
        command += ["--reasoning-parser", spec["reasoning_parser"]]
    if args.max_num_seqs is not None:
        command += ["--max-num-seqs", str(args.max_num_seqs)]
    if args.max_num_batched_tokens is not None:
        command += ["--max-num-batched-tokens", str(args.max_num_batched_tokens)]
    if args.encoder_cache_size is not None:
        command += ["--encoder-cache-size", str(args.encoder_cache_size)]
    if args.tensor_parallel_size > 1:
        command += ["--tensor-parallel-size", str(args.tensor_parallel_size)]
    if args.enforce_eager:
        command.append("--enforce-eager")
    return command


def _urlopen(request, timeout):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    return opener.open(request, timeout=timeout)


def served_model_ids(port):
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/models", headers={"Authorization": "Bearer local-vlm"})
    with _urlopen(request, timeout=10) as response:
        return [item.get("id") for item in json.loads(response.read().decode("utf-8")).get("data", [])
                if isinstance(item, dict)]


def wait_for_server(port, process, log_path, timeout=1800):
    deadline = time.monotonic() + timeout
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/models", headers={"Authorization": "Bearer local-vlm"})
    while time.monotonic() < deadline:
        if process.poll() is not None:
            tail = Path(log_path).read_text(encoding="utf-8", errors="replace")[-3000:]
            raise RuntimeError(f"vLLM exited with {process.returncode}: {tail}")
        try:
            with _urlopen(request, timeout=5) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            pass
        time.sleep(5)
    raise RuntimeError(f"vLLM on port {port} did not become ready within {timeout} seconds")


def _terminate(process):
    if process.poll() is not None:
        return
    try:
        if os.name == "nt":
            process.terminate()
        else:
            os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=30)
    except (ProcessLookupError, subprocess.TimeoutExpired):
        try:
            if os.name == "nt":
                process.kill()
            else:
                os.killpg(process.pid, signal.SIGKILL)
            process.wait(timeout=30)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            pass


def start_server(name, model_path, args, log_path):
    spec = MODELS[name]
    command = server_command(name, model_path, args)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    handle = log_path.open("a", encoding="utf-8", newline="\n")
    handle.write("$ " + " ".join(command) + "\n")
    handle.flush()
    environment = dict(os.environ)
    environment["CUDA_VISIBLE_DEVICES"] = ",".join(args.gpu_ids)
    kwargs = {"stdout": handle, "stderr": subprocess.STDOUT, "env": environment}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    process = subprocess.Popen(command, **kwargs)
    return process, handle


def client_command(name, args, port):
    spec = MODELS[name]
    experiment = "local-vlm-" + name.replace(".", "-")
    max_pixels = args.max_pixels if args.max_pixels is not None else spec["max_pixels"]
    source = MODEL_SOURCES[name]
    command = [
        sys.executable, "-m", "benchmark.evaluation.runner",
        "--dataset", str(Path(args.dataset).resolve()),
        "--manifest-sha256", args.manifest_sha256,
        "--output", str(Path(args.output).resolve()),
        "--experiment-id", experiment,
        "--set", "all", "--repeats", str(args.repeats),
        "--temperature", str(args.temperature), "--top-p", str(args.top_p),
        "--seed", str(args.seed), "--max-tokens", str(args.max_tokens),
        "--base-url", f"http://127.0.0.1:{port}/v1", "--model", name,
        "--model-version", name,
        "--endpoint-id", f"local-vllm-{name}-{source['revision'][:12]}",
        "--api-key-env", "LOCAL_VLM_API_KEY", "--allow-insecure-http",
        "--workers", str(args.workers),
        "--retries", str(args.retries), "--timeout-s", str(args.timeout_s),
    ]
    if max_pixels is not None:
        command += ["--max-pixels", str(max_pixels)]
    if args.continue_on_service_error:
        command.append("--continue-on-service-error")
    return command, experiment


def run_client(name, args, port, log_dir):
    command, experiment = client_command(name, args, port)
    log_path = log_dir / f"{name}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    environment = dict(os.environ)
    environment["LOCAL_VLM_API_KEY"] = "local-vlm"
    environment["PYTHONIOENCODING"] = "utf-8"
    with log_path.open("a", encoding="utf-8", newline="\n") as log:
        log.write("$ " + " ".join(command) + "\n")
        log.flush()
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8", errors="replace",
                                   env=environment)
        result = None
        for line in process.stdout:
            log.write(line)
            print(line.rstrip(), flush=True)
            try:
                candidate = json.loads(line)
            except ValueError:
                continue
            if isinstance(candidate, dict) and "run_identity_sha256" in candidate:
                result = candidate
        code = process.wait()
    if code not in (0, 2) or result is None:
        raise RuntimeError(f"{name} evaluation failed with exit code {code}; see {log_path}")
    run = Path(args.output).resolve() / experiment / result["run_identity_sha256"]
    if code == 2 or result.get("complete") is not True:
        raise RuntimeError(f"{name} evaluation is incomplete; resume the same command; state at {run}")
    return {"model": name, "complete": True, "run": str(run), "rounds": args.repeats}


def run_models(args):
    names = split_list(args.models, "model")
    unknown = [name for name in names if name not in MODELS]
    if unknown:
        raise ValueError(f"unknown model(s): {', '.join(unknown)}")
    if args.tensor_parallel_size < 1:
        raise ValueError("tensor parallel size must be positive")
    if len(args.gpu_ids) != args.tensor_parallel_size:
        raise ValueError("gpu count must equal tensor parallel size")
    if not 0 < args.gpu_memory_utilization <= 1:
        raise ValueError("gpu memory utilization must be in (0, 1]")
    for label, value in (("max model len", args.max_model_len), ("max num seqs", args.max_num_seqs),
                         ("max num batched tokens", args.max_num_batched_tokens),
                         ("encoder cache size", args.encoder_cache_size),
                         ("max tokens", args.max_tokens), ("retries", args.retries),
                         ("timeout", args.timeout_s), ("server start timeout", args.server_start_timeout),
                         ("repeats", args.repeats), ("workers", args.workers)):
        if value is not None and value < 1:
            raise ValueError(f"{label} must be positive")
    if args.max_num_seqs is not None and args.max_num_seqs < args.workers:
        raise ValueError("max num seqs must be at least workers")
    if args.max_pixels is not None and args.max_pixels < 1:
        raise ValueError("max pixels must be positive")
    if args.temperature < 0 or not 0 < args.top_p <= 1:
        raise ValueError("invalid sampling parameters")
    args.vllm_python = resolve_python(args.vllm_python or sys.executable)
    results = []
    output = Path(args.output).resolve()
    log_root = output / "_logs"
    for name in names:
        spec = MODELS[name]
        model_path = Path(args.model_root).resolve() / spec["directory"]
        check_model_weights(model_path)
        if not port_is_free(spec["port"]):
            raise RuntimeError(f"port {spec['port']} is already in use")
        log_dir = log_root / name
        server_log = log_dir / "server.log"
        process, handle = start_server(name, model_path, args, server_log)
        try:
            print(f"[{name}] started vLLM on port {spec['port']}", flush=True)
            wait_for_server(spec["port"], process, server_log, args.server_start_timeout)
            ids = served_model_ids(spec["port"])
            if name not in ids:
                raise RuntimeError(f"local server advertises {ids or 'no model'}, expected {name}")
            results.append(run_client(name, args, spec["port"], log_dir))
        finally:
            _terminate(process)
            handle.close()
    return results


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--models", default=DEFAULT_MODELS, help="comma-separated model names")
    result.add_argument("--dataset", default="benchmark")
    result.add_argument("--manifest-sha256", required=True)
    result.add_argument("--output", default=".tmp/local_vlm_eval")
    result.add_argument("--model-root", default=os.environ.get("MEDBENCH_MODELS", "models"))
    result.add_argument("--vllm-python", default=os.environ.get("MEDBENCH_VLLM_PYTHON") or sys.executable)
    result.add_argument("--gpus", default="0")
    result.add_argument("--tensor-parallel-size", type=int, default=1)
    result.add_argument("--workers", type=int, default=1, help="bounded concurrent benchmark requests")
    result.add_argument("--max-tokens", type=int, default=16384)
    result.add_argument("--max-pixels", type=int)
    result.add_argument("--temperature", type=float, default=0)
    result.add_argument("--top-p", type=float, default=1)
    result.add_argument("--seed", type=int, default=0)
    result.add_argument("--repeats", type=int, default=3)
    result.add_argument("--retries", type=int, default=3)
    result.add_argument("--timeout-s", type=int, default=600)
    result.add_argument("--continue-on-service-error", action="store_true")
    result.add_argument("--gpu-memory-utilization", type=float, default=0.90)
    result.add_argument("--max-num-seqs", type=int)
    result.add_argument("--max-num-batched-tokens", type=int,
                        help="maximum tokens processed in one vLLM iteration")
    result.add_argument("--encoder-cache-size", type=int,
                        help="explicit multimodal encoder cache capacity in tokens")
    result.add_argument("--max-model-len", type=int)
    result.add_argument("--enforce-eager", action="store_true")
    result.add_argument("--server-start-timeout", type=int, default=1800)
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        args.gpu_ids = split_list(args.gpus, "GPU")
        results = run_models(args)
        print(canonical({"status": "complete", "runs": results}), flush=True)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        print(canonical({"status": "local_evaluation_failed"}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
