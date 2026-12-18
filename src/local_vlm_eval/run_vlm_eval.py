"""Serve one or more local VLMs with vLLM and run the benchmark against them.

The benchmark itself is unchanged: every model gets the same prompt, the same
images and the same scoring rule. This script only automates the plumbing:

    vllm serve <model> --port <p> ...   # one server per GPU
    python src/cfff_eval/evaluate.py --variants photo,text_b,text_a --max-tokens 16384 --resume
    python src/cfff_eval/evaluate.py --mode conflicts --max-tokens 16384 --resume
    python src/cfff_eval/evaluate.py --mode conflicts --conflict-text-only ...

    python src/local_vlm_eval/run_vlm_eval.py --models qwen3-vl-8b-instruct
    python src/local_vlm_eval/run_vlm_eval.py --models qwen3-vl-8b-instruct,internvl3.5-8b --smoke
    python src/local_vlm_eval/run_vlm_eval.py --gpus 0,1,2
    python src/local_vlm_eval/run_vlm_eval.py --gpus 0,1,2,3,4,5 --tensor-parallel-size 2

By default every model is evaluated for three repeats. Each repeat writes the
three diagnosis variants, both scoreable conflict conditions, and separate
``*_quarantined.jsonl`` audit files for rows that remain excluded from scoring.

Model paths default to ``$MEDBENCH_MODELS`` (``<repo>/models/medbench``) and
can be overridden with ``--model-root``. By default the interpreter running
this script (and its vLLM) is used; pass ``--python`` or set
``MEDBENCH_PYTHON`` to point at an existing vLLM virtual environment.
"""

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from importlib import metadata
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EVALUATE = REPO_ROOT / "src" / "cfff_eval" / "evaluate.py"
RESULTS = REPO_ROOT / "data" / "eval_results" / "local_vlm"
SMOKE = RESULTS / "_smoke"

MODELS = {
    "qwen3-vl-8b-instruct": {
        "dir": "qwen3-vl-8b-instruct",
        "port": 8000,
        "trust": False,
        "max_len": 40960,
    },
    "internvl3.5-8b": {
        "dir": "internvl3.5-8b",
        "port": 8001,
        "trust": True,
        "max_len": 40960,
    },
    "glm-4.1v-9b-thinking": {
        "dir": "glm-4.1v-9b-thinking",
        "port": 8002,
        "trust": False,
        "max_len": 40960,
    },
}


def resolve_python(value):
    """Return an absolute interpreter path for ``--python``/MEDBENCH_PYTHON."""

    if os.sep in value or Path(value).expanduser().exists():
        # Keep the symlink path: a venv's python is a symlink to the base
        # interpreter, and resolving it would leave the venv behind.
        path = Path(os.path.abspath(os.path.expanduser(value)))

        if path.exists():
            return str(path)

    found = shutil.which(value)

    if found:
        return found

    raise SystemExit(f"python interpreter not found: {value}")


def vllm_command(python):
    """Build the command prefix that launches vLLM inside ``python``'s env.

    A virtual environment has a ``vllm`` console script next to its python
    interpreter. A bare interpreter without the script (for example one where
    vLLM was installed with a different entry point) falls back to the module
    launcher.
    """

    sibling = Path(python).parent / "vllm"

    if sibling.exists():
        return [str(sibling)]

    return [python, "-m", "vllm.entrypoints.cli.main"]


def check_python_environment(python):
    """Fail early with a clear message when the evaluation dependencies are absent."""

    required = ("vllm", "requests", "PIL")

    missing = []

    for module in required:
        try:
            subprocess.run(
                [python, "-c", f"import {module}"],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except (OSError, subprocess.CalledProcessError):
            missing.append(module)

    if missing:
        raise SystemExit(
            f"{python} is missing {', '.join(missing)}; install the local evaluation "
            "dependencies with: pip install -r src/local_vlm_eval/requirements.txt"
        )


def wait_for_server(port, process, log_path, timeout=1800):
    """Poll ``/v1/models`` until the server answers or the process dies."""

    url = f"http://127.0.0.1:{port}/v1/models"
    deadline = time.time() + timeout

    while time.time() < deadline:

        if process.poll() is not None:
            tail = log_path.read_text(encoding="utf-8", errors="replace")[-3000:]
            raise RuntimeError(f"vLLM exited with {process.returncode}:\n{tail}")

        try:
            request = urllib.request.Request(url, headers={"Authorization": "Bearer dummy"})

            with urllib.request.urlopen(request, timeout=5) as response:
                if response.status == 200:
                    return

        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            pass

        time.sleep(5)

    raise RuntimeError(f"vLLM on port {port} did not become ready in {timeout}s")


def served_model_ids(port):
    """Return the model ids advertised by the local server on ``port``."""

    url = f"http://127.0.0.1:{port}/v1/models"
    request = urllib.request.Request(url, headers={"Authorization": "Bearer dummy"})

    with urllib.request.urlopen(request, timeout=10) as response:
        data = json.loads(response.read().decode("utf-8"))

    return [item.get("id") for item in data.get("data", []) if isinstance(item, dict)]


def verify_local_model(name, port):
    """Ensure requests can only reach this model's local vLLM server."""

    ids = served_model_ids(port)

    if name not in ids:
        raise RuntimeError(
            f"port {port} serves {ids or 'no model'}, expected local model {name!r}; "
            "refusing to evaluate a different endpoint"
        )

    print(f"[{name}] local endpoint http://127.0.0.1:{port}/v1 serves {name}", flush=True)


def port_is_free(port):
    """Return ``False`` when something already answers on ``port``.

    A vLLM server left over from a killed run would answer ``/v1/models`` too,
    so without this check the new run would silently evaluate the old server.
    """

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(2)
        return sock.connect_ex(("127.0.0.1", port)) != 0


def check_model_weights(model_path):
    """Verify the downloaded weights are complete for sharded or single-file layouts."""

    if not model_path.is_dir():
        raise SystemExit(f"model directory missing: {model_path}")

    if list(model_path.glob("*.part")):
        raise SystemExit(f"model still has .part files (download unfinished?): {model_path}")

    index = model_path / "model.safetensors.index.json"
    single = model_path / "model.safetensors"

    if index.exists():
        # The index names every shard; a shard that never arrived fails only
        # after vLLM has spent minutes loading, so check it here instead.
        weight_map = json.loads(index.read_text(encoding="utf-8"))["weight_map"]
        missing = sorted(
            {name for name in weight_map.values() if not (model_path / name).exists()}
        )

        if missing:
            raise SystemExit(
                f"model shard(s) missing in {model_path}: {', '.join(missing[:3])}"
            )

        return "sharded"

    if single.exists():
        if single.stat().st_size <= 0:
            raise SystemExit(f"empty model weights in {model_path}: {single.name}")

        return "single"

    shards = sorted(path for path in model_path.glob("*.safetensors") if path.is_file())

    if not shards:
        raise SystemExit(
            f"no model weights found in {model_path}: expected model.safetensors, "
            "model.safetensors.index.json or *.safetensors"
        )

    empty = [path.name for path in shards if path.stat().st_size <= 0]

    if empty:
        raise SystemExit(f"empty model weight file(s) in {model_path}: {', '.join(empty)}")

    return "single"


def start_server(
    name,
    model_root,
    gpu,
    log_dir,
    python,
    tensor_parallel_size=1,
    gpu_memory_utilization=0.90,
    max_num_seqs=None,
    max_model_len=None,
    enforce_eager=False,
):
    spec = MODELS[name]
    model_path = Path(model_root) / spec["dir"]

    check_model_weights(model_path)

    if not port_is_free(spec["port"]):
        raise SystemExit(
            f"port {spec['port']} is already in use (stale vLLM?); "
            f"stop it before starting {name}"
        )

    log_path = log_dir / "server.log"
    handle = open(log_path, "w", encoding="utf-8")

    # One image slot per item is not enough: 9 items carry four images.
    command = [
        *vllm_command(python),
        "serve",
        str(model_path),
        "--served-model-name",
        name,
        "--host",
        "127.0.0.1",
        "--port",
        str(spec["port"]),
        "--dtype",
        "bfloat16",
        "--max-model-len",
        str(max_model_len or spec["max_len"]),
        "--gpu-memory-utilization",
        str(gpu_memory_utilization),
        "--limit-mm-per-prompt",
        # This benchmark has no video, so the video slot is closed entirely.
        # That also matters for InternVL: with the default video limit its V1
        # dummy-video profiling hits a numpy-int64 -> PIL conversion bug in
        # vLLM 0.11.0, which kills the engine before it serves a request.
        '{"image": 4, "video": 0}',
        "--disable-log-requests",
    ]

    if spec["trust"]:
        command.append("--trust-remote-code")

    if max_num_seqs is not None:
        command += ["--max-num-seqs", str(max_num_seqs)]

    if tensor_parallel_size > 1:
        command += ["--tensor-parallel-size", str(tensor_parallel_size)]

    if enforce_eager:
        # Sharing a GPU with a training job can leave a captured CUDA graph
        # waiting on an event that the other context never gets to signal.
        command.append("--enforce-eager")

    handle.write(" ".join(command) + "\n")
    handle.flush()

    env = dict(os.environ)
    env["CUDA_VISIBLE_DEVICES"] = str(gpu)

    process = subprocess.Popen(
        command,
        stdout=handle,
        stderr=subprocess.STDOUT,
        env=env,
        start_new_session=True,
    )

    print(f"[{name}] server pid {process.pid} on GPU {gpu}, port {spec['port']}", flush=True)
    print(f"[{name}] log -> {log_path}", flush=True)

    return process, handle, log_path


def stop_server(name, process, handle):
    if process.poll() is not None:
        # The vLLM launcher can exit while an engine child remains in its
        # process group; try to reap the group even when the leader is gone.
        try:
            os.killpg(os.getpgid(process.pid), signal.SIGTERM)
        except ProcessLookupError:
            pass

        handle.close()
        return

    print(f"[{name}] stopping server", flush=True)

    try:
        os.killpg(os.getpgid(process.pid), signal.SIGTERM)
    except ProcessLookupError:
        pass

    try:
        process.wait(timeout=120)
    except subprocess.TimeoutExpired:
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        process.wait()

    handle.close()


def validate_output(path, name, mode):
    """Check the result file belongs to this local model and report diagnostics."""

    rows = []

    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()

            if line:
                rows.append(json.loads(line))

    if not rows:
        raise RuntimeError(f"{path} contains no result rows")

    models = sorted({row.get("model") for row in rows})
    unexpected = [model for model in models if model != name]

    if unexpected:
        raise RuntimeError(
            f"{path} reports model(s) {unexpected}; expected local model {name!r}"
        )

    excluded = sum(1 for row in rows if row.get("excluded"))
    truncated = sum(1 for row in rows if row.get("truncated"))

    if mode == "items":
        keys = {(row.get("item_id"), row.get("variant")) for row in rows}
    else:
        keys = {row.get("conflict_id") for row in rows}

    print(
        f"[{name}] {path.name}: rows={len(rows)} unique_keys={len(keys)} "
        f"excluded={excluded} truncated={truncated} model={name}",
        flush=True,
    )

    if len(keys) != len(rows):
        print(
            f"[{name}] warning: {path.name} has duplicate keys "
            f"({len(rows)} rows, {len(keys)} unique)",
            flush=True,
        )

    return {
        "rows": len(rows),
        "unique_keys": len(keys),
        "excluded": excluded,
        "truncated": truncated,
    }


def run_evaluate(name, python, output, extra, log_dir, label, port):
    base_url = f"http://127.0.0.1:{port}/v1"
    env = dict(os.environ)

    # The shared client prefers CFFF_* over LLM_*. A root .env or an inherited
    # CFFF_* variable would silently redirect requests to the hosted endpoint,
    # so pin every endpoint/model name in the child environment and also pass
    # --base-url/--api-key explicitly on the command line.
    env["CFFF_BASE_URL"] = base_url
    env["CFFF_API_KEY"] = "dummy"
    env["CFFF_MODEL"] = name
    env["LLM_BASE_URL"] = base_url
    env["LLM_API_KEY"] = "dummy"
    env["LLM_MODEL"] = name
    # evaluate.py prints Chinese and the parent reads through a pipe; make the
    # encoding explicit instead of relying on the locale of this shell.
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"

    command = [
        python,
        str(EVALUATE),
        "--model",
        name,
        "--output",
        str(output),
        "--resume",
        "--base-url",
        base_url,
        "--api-key",
        "dummy",
        *extra,
    ]

    log_path = log_dir / f"{label}.log"
    print(f"[{name}] {label}: {' '.join(command)}", flush=True)

    # Append: a resumed run should not erase the log of the attempt it resumes.
    with open(log_path, "a", encoding="utf-8") as handle:
        handle.write(
            f"\n### {time.strftime('%Y-%m-%dT%H:%M:%S%z')} {' '.join(command)}\n"
        )
        handle.flush()

        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            cwd=str(REPO_ROOT),
        )

        for line in process.stdout:
            handle.write(line)
            if line.startswith("["):
                print(line.rstrip(), flush=True)

        return_code = process.wait()

    if return_code != 0:
        raise RuntimeError(f"{label} failed with {return_code}; see {log_path}")

    return log_path


def package_version(python, package):
    """Return the installed version of ``package`` in ``python``'s environment."""

    if Path(python).exists():
        try:
            output = subprocess.check_output(
                [
                    python,
                    "-c",
                    "import importlib.metadata as m; print(m.version(%r))" % package,
                ],
                text=True,
                stderr=subprocess.DEVNULL,
            ).strip()

            if output:
                return output
        except (OSError, subprocess.CalledProcessError):
            pass

    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return None


def model_revision(path):
    """Read the pinned Hugging Face revision written by the download step."""

    manifest = path / "_download_manifest.json"

    if manifest.exists():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

        return data.get("revision") or data.get("commit")

    return None


def git_state():
    try:
        commit = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"], text=True
        ).strip()
        dirty = bool(
            subprocess.check_output(
                ["git", "-C", str(REPO_ROOT), "status", "--porcelain"], text=True
            ).strip()
        )
    except (OSError, subprocess.CalledProcessError):
        commit = None
        dirty = None

    return commit, dirty


def write_manifest(
    root,
    names,
    gpus,
    python,
    model_root,
    max_tokens,
    tensor_parallel_size=1,
    workers=1,
    limit=None,
    skip_conflicts=False,
    gpu_memory_utilization=None,
    max_num_seqs=None,
    max_model_len=None,
    enforce_eager=False,
    max_image_pixels=None,
    repeats=3,
    first_repeat=1,
):
    """Record what was run and merge with an earlier manifest if one exists.

    A split run (one model per invocation) often gets launched more than once.
    Rewriting the file from scratch would drop the models evaluated earlier, so
    existing entries for other models are kept and each model carries its own
    run settings as well as the shared package/git metadata.
    """

    path = Path(root) / "run_manifest.json"
    path.parent.mkdir(parents=True, exist_ok=True)

    previous = {}

    if path.exists():
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            previous = {}

    commit, dirty = git_state()
    versions = {
        "python": python,
        "vllm": package_version(python, "vllm"),
        "torch": package_version(python, "torch"),
        "transformers": package_version(python, "transformers"),
        "requests": package_version(python, "requests"),
        "pillow": package_version(python, "pillow"),
    }

    models = dict(previous.get("models") or {})
    repeat_list = list(range(first_repeat, repeats + 1))

    for name, gpu in zip(names, gpus):
        model_path = Path(model_root) / MODELS[name]["dir"]
        models[name] = {
            "path": str(model_path),
            "revision": model_revision(model_path),
            "port": MODELS[name]["port"],
            "gpu": str(gpu),
            "tensor_parallel_size": tensor_parallel_size,
            "max_model_len": max_model_len or MODELS[name]["max_len"],
            "max_tokens": max_tokens,
            "workers": workers,
            "gpu_memory_utilization": gpu_memory_utilization,
            "max_num_seqs": max_num_seqs,
            "enforce_eager": enforce_eager,
            "max_image_pixels": max_image_pixels,
            "variants": ["photo", "text_b", "text_a"],
            "conflict_modes": ["photo", "text_only"],
            "repeats": repeat_list,
            "limit": limit,
            "skip_conflicts": skip_conflicts,
            "git_commit": commit,
            "git_dirty": dirty,
            **versions,
        }

    manifest = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "git_commit": commit,
        # The harness scripts themselves can be modified while HEAD stays put;
        # without this flag the recorded commit looks like the code that ran.
        "git_dirty": dirty,
        "vllm": versions["vllm"],
        "torch": versions["torch"],
        "transformers": versions["transformers"],
        "max_tokens": max_tokens,
        "tensor_parallel_size": tensor_parallel_size,
        "workers": workers,
        "gpu_memory_utilization": gpu_memory_utilization,
        "max_num_seqs": max_num_seqs,
        "enforce_eager": enforce_eager,
        "max_image_pixels": max_image_pixels,
        # Explicit override; null means the per-model default recorded below.
        "max_model_len": max_model_len,
        "variants": ["photo", "text_b", "text_a"],
        "conflict_modes": ["photo", "text_only"],
        "repeats": repeat_list,
        "limit": limit,
        "skip_conflicts": skip_conflicts,
        "models": models,
    }

    path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    print(f"manifest -> {path}", flush=True)


def main():
    raise SystemExit(
        "The v5 GPU launcher is disabled in v6. Recover the historical runner "
        "from benchmark-v5; current v6 has no supported local GPU runner."
    )
    parser = argparse.ArgumentParser(
        description="Run the benchmark against local vLLM servers."
    )
    parser.add_argument(
        "--models",
        default="qwen3-vl-8b-instruct,internvl3.5-8b,glm-4.1v-9b-thinking",
        help="comma separated model names from " + ", ".join(MODELS),
    )
    parser.add_argument(
        "--gpus",
        default="0,1,2",
        help="comma separated GPU ids; one per model, or tensor_parallel_size "
        "per model when --tensor-parallel-size is used",
    )
    parser.add_argument(
        "--tensor-parallel-size",
        type=int,
        default=1,
        help="GPUs per model; raise it to 2 when one 24GB card cannot hold the "
        "model plus the full 40960-token context (Qwen3-VL/InternVL3.5)",
    )
    parser.add_argument(
        "--model-root",
        default=os.environ.get(
            "MEDBENCH_MODELS", str(REPO_ROOT / "models" / "medbench")
        ),
    )
    parser.add_argument(
        "--python",
        default=os.environ.get("MEDBENCH_PYTHON") or sys.executable,
        help="interpreter whose vLLM/evaluate dependencies should be used "
        "(default: the interpreter running this script, or MEDBENCH_PYTHON)",
    )
    parser.add_argument("--max-tokens", type=int, default=16384)
    parser.add_argument(
        "--workers",
        type=int,
        default=1,
        help="concurrent requests per model passed to evaluate.py",
    )
    parser.add_argument(
        "--gpu-memory-utilization",
        type=float,
        default=0.90,
        help="vLLM's per-server GPU memory cap; lower it to share a busy GPU",
    )
    parser.add_argument(
        "--max-num-seqs",
        type=int,
        default=None,
        help="vLLM concurrency cap; 1 is enough for the sequential evaluation",
    )
    parser.add_argument(
        "--max-model-len",
        type=int,
        default=None,
        help="override the per-model context cap (default: MODELS[...]['max_len'])",
    )
    parser.add_argument(
        "--max-image-pixels",
        type=int,
        default=None,
        help="downscale images above this many pixels before encoding (GLM workaround)",
    )
    parser.add_argument(
        "--enforce-eager",
        action="store_true",
        help="disable CUDA graphs; slower, but more robust when sharing a GPU",
    )
    parser.add_argument(
        "--repeats",
        type=int,
        default=3,
        help="number of repeat directories r1..rN to run (default: 3)",
    )
    parser.add_argument(
        "--first-repeat",
        type=int,
        default=1,
        help="first repeat to run; earlier repeats are assumed already present",
    )
    parser.add_argument("--smoke", action="store_true", help="5 items and 5 conflicts only")
    parser.add_argument("--skip-conflicts", action="store_true")
    args = parser.parse_args()

    names = [name.strip() for name in args.models.split(",") if name.strip()]
    gpus = [gpu.strip() for gpu in args.gpus.split(",") if gpu.strip()]

    unknown = [name for name in names if name not in MODELS]

    if unknown:
        raise SystemExit(f"unknown model(s): {unknown}")

    if args.tensor_parallel_size < 1:
        raise SystemExit("--tensor-parallel-size must be at least 1")

    if len(gpus) < len(names) * args.tensor_parallel_size:
        raise SystemExit(
            f"{len(names)} model(s) need {len(names) * args.tensor_parallel_size} "
            f"GPU id(s) at tensor-parallel-size {args.tensor_parallel_size}"
        )

    gpu_groups = [
        gpus[index * args.tensor_parallel_size : (index + 1) * args.tensor_parallel_size]
        for index in range(len(names))
    ]

    if not 0 < args.gpu_memory_utilization <= 1:
        raise SystemExit("--gpu-memory-utilization must be in (0, 1]")

    if args.max_num_seqs is not None and args.max_num_seqs < 1:
        raise SystemExit("--max-num-seqs must be at least 1")

    if args.workers < 1:
        raise SystemExit("--workers must be at least 1")
    if args.repeats < 1 or args.first_repeat < 1:
        raise SystemExit("--repeats and --first-repeat must be at least 1")
    if args.first_repeat > args.repeats:
        raise SystemExit("--first-repeat must not exceed --repeats")

    python = resolve_python(args.python)
    check_python_environment(python)

    if not EVALUATE.exists():
        raise SystemExit(f"evaluate.py not found: {EVALUATE}")

    root = SMOKE if args.smoke else RESULTS
    running = []

    try:
        for name, gpu_group in zip(names, gpu_groups):
            gpu = ",".join(gpu_group)
            log_dir = root / "_logs" / name
            log_dir.mkdir(parents=True, exist_ok=True)
            process, handle, log_path = start_server(
                name,
                args.model_root,
                gpu,
                log_dir,
                python,
                tensor_parallel_size=args.tensor_parallel_size,
                gpu_memory_utilization=args.gpu_memory_utilization,
                max_num_seqs=args.max_num_seqs,
                max_model_len=args.max_model_len,
                enforce_eager=args.enforce_eager,
            )
            running.append((name, process, handle, log_path))

        for name, process, handle, log_path in running:
            print(f"[{name}] waiting for server ...", flush=True)
            wait_for_server(MODELS[name]["port"], process, log_path)
            verify_local_model(name, MODELS[name]["port"])

        write_manifest(
            root,
            names,
            [",".join(group) for group in gpu_groups],
            python,
            args.model_root,
            args.max_tokens,
            tensor_parallel_size=args.tensor_parallel_size,
            workers=args.workers,
            limit=5 if args.smoke else None,
            skip_conflicts=args.skip_conflicts,
            gpu_memory_utilization=args.gpu_memory_utilization,
            max_num_seqs=args.max_num_seqs,
            max_model_len=args.max_model_len,
            enforce_eager=args.enforce_eager,
            max_image_pixels=args.max_image_pixels,
            repeats=args.repeats,
            first_repeat=args.first_repeat,
        )

        def run_model(name):
            log_dir = root / "_logs" / name
            log_dir.mkdir(parents=True, exist_ok=True)
            limit = ["--limit", "5"] if args.smoke else []
            image_cap = (
                ["--max-image-pixels", str(args.max_image_pixels)]
                if args.max_image_pixels
                else []
            )
            outputs = []

            for repeat in range(args.first_repeat, args.repeats + 1):
                out_dir = root / f"r{repeat}" / name
                out_dir.mkdir(parents=True, exist_ok=True)

                run_evaluate(
                    name,
                    python,
                    out_dir / "items.jsonl",
                    [
                        "--variants",
                        "photo,text_b,text_a",
                        "--max-tokens",
                        str(args.max_tokens),
                        "--workers",
                        str(args.workers),
                        *limit,
                        *image_cap,
                    ],
                    log_dir,
                    f"r{repeat}_items",
                    MODELS[name]["port"],
                )
                validate_output(out_dir / "items.jsonl", name, "items")
                outputs.append(out_dir / "items.jsonl")

                if args.skip_conflicts:
                    continue

                conflict_runs = [
                    ("conflicts", "conflicts.jsonl", []),
                    (
                        "conflicts_text_only",
                        "conflicts_text_only.jsonl",
                        ["--conflict-text-only"],
                    ),
                ]

                for label, filename, extra in conflict_runs:
                    common = [
                        "--mode",
                        "conflicts",
                        *extra,
                        "--max-tokens",
                        str(args.max_tokens),
                        "--workers",
                        str(args.workers),
                        *limit,
                        *image_cap,
                    ]
                    scoreable = out_dir / filename
                    run_evaluate(
                        name,
                        python,
                        scoreable,
                        common,
                        log_dir,
                        f"r{repeat}_{label}",
                        MODELS[name]["port"],
                    )
                    validate_output(scoreable, name, "conflicts")
                    outputs.append(scoreable)

                    audit = out_dir / (filename.removesuffix(".jsonl") + "_quarantined.jsonl")
                    run_evaluate(
                        name,
                        python,
                        audit,
                        common + ["--conflict-eligibility", "quarantined"],
                        log_dir,
                        f"r{repeat}_{label}_quarantined",
                        MODELS[name]["port"],
                    )
                    validate_output(audit, name, "conflicts")
                    outputs.append(audit)

            print(
                f"[{name}] done: {', '.join(str(path) for path in outputs)}",
                flush=True,
            )

        # One server per GPU, so the models can be evaluated at the same time.
        # GLM's chain of thought is the long pole; running the short models
        # first and in sequence would add their wall-clock time on top of it.
        with ThreadPoolExecutor(max_workers=len(running)) as pool:
            futures = {pool.submit(run_model, name): name for name, _, _, _ in running}

            for future in as_completed(futures):
                name = futures[future]
                try:
                    future.result()
                except Exception as error:  # noqa: BLE001 - reported, then re-raised
                    print(f"[{name}] failed: {error}", flush=True)
                    raise

    finally:
        for name, process, handle, _ in running:
            stop_server(name, process, handle)


if __name__ == "__main__":
    main()
