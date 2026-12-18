"""Offline v6 loading, strict parsing and serialized execution machinery.

No client, credentials, network call or evaluation CLI is provided. The caller
supplies a transport; this module is tested only with synthetic transports.
"""

from contextlib import contextmanager
import copy
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sys
import types

from . import v6_runtime as rt


def strict_json(text):
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError("Duplicate JSON field")
            result[key] = value
        return result

    def constant(_):
        raise ValueError("Non-finite JSON number")

    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


@dataclass(frozen=True)
class Response:
    content: str | None
    finish_reason: str = "stop"
    refused: bool = False


def parse_response(response, task):
    """Parse the entire JSON object, without salvaging letters from prose.

    Valid JSON at a length limit remains usable. Refusals and all malformed
    responses are terminal. Selecting all five options is valid syntax.
    """
    rt.require(task in ("items", "conflicts"), "Unknown task")
    rt.require(isinstance(response, Response) and type(response.refused) is bool and
               response.finish_reason in ("stop", "length", "content_filter") and
               (response.content is None or isinstance(response.content, str)),
               "Invalid transport response envelope")
    if response.refused or response.finish_reason == "content_filter":
        return "refusal", None
    failure = "truncated_unparseable" if response.finish_reason == "length" else "parse_error"
    try:
        value = strict_json(response.content or "")
        if task == "items":
            rt.require(isinstance(value, dict) and set(value) == {"selected", "reason"}, "Invalid fields")
            chosen = value["selected"]
            rt.text_field(value["reason"])
            rt.require(isinstance(chosen, list) and 1 <= len(chosen) <= 5 and
                       all(isinstance(v, str) and v in tuple("ABCDE") for v in chosen) and
                       len(chosen) == len(set(chosen)), "Invalid selections")
            return "success", sorted(chosen)
        rt.require(isinstance(value, dict) and set(value) == {"verdict", "why"}, "Invalid fields")
        rt.text_field(value["why"])
        rt.require(isinstance(value["verdict"], str) and value["verdict"] in ("A", "B", "C"),
                   "Invalid verdict")
        return "success", dict(zip("ABC", rt.LABELS))[value["verdict"]]
    except (ValueError, TypeError, RecursionError):
        return failure, None


def contained_file(root, relative):
    # Only portable, canonical repository-relative paths are accepted.
    rt.require(isinstance(relative, str) and relative and "\\" not in relative and
               ":" not in relative and not relative.startswith("/") and
               all(part not in ("", ".", "..") for part in relative.split("/")),
               "Invalid frozen artifact path")
    path = (root / relative).resolve()
    rt.require(path.is_relative_to(root) and path.is_file(), "Missing or out-of-root frozen artifact")
    return path


@dataclass(frozen=True)
class FrozenInputs:
    tasks: tuple
    _files_json: str

    @property
    def files(self):
        return json.loads(self._files_json)


def load_frozen(root, manifest_name, expected_manifest_sha256, selections, *, preprocessing=None):
    """Read selected JSONL files only after checking a trusted manifest digest.

    Manifest format is {relative_path: SHA256}. It must cover each selected
    JSONL and every referenced image, including text-only controls. Source and
    audit files need not be opened. This is an integrity/input projection
    boundary, not a medical or privacy approval and not the final v6 loader CLI.
    Selections are (JSONL path, 'items'|'conflicts', mode) tuples.
    """
    root = Path(root).resolve()
    path = contained_file(root, manifest_name)
    raw = path.read_bytes()
    rt.require(rt.sha256(raw) == expected_manifest_sha256, "Frozen manifest changed")
    try:
        manifest = strict_json(raw)
    except (ValueError, TypeError) as exc:
        raise rt.IntegrityError("Unreadable frozen manifest") from exc
    rt.require(isinstance(manifest, dict) and manifest and all(
        isinstance(k, str) and isinstance(v, str) and re.fullmatch(r"[0-9a-f]{64}", v)
        for k, v in manifest.items()), "Invalid frozen hash map")
    # All hashes (including unopened source/gold files) bind the run identity.
    files = {**manifest, "@manifest": rt.sha256(raw)}
    cache = {}

    def checked(relative):
        rt.require(relative in manifest, "Unmanifested frozen artifact")
        if relative not in cache:
            data = contained_file(root, relative).read_bytes()
            rt.require(rt.sha256(data) == manifest[relative], "Frozen artifact changed")
            cache[relative] = data
        return cache[relative]

    tasks = []
    for relative, task_type, mode in selections:
        record_bytes = checked(relative)
        try:
            records = [strict_json(line) for line in record_bytes.splitlines() if line.strip()]
        except (ValueError, TypeError) as exc:
            raise rt.IntegrityError("Unreadable frozen records") from exc
        rt.require(records, "Empty frozen records")
        ids = set()
        for record in records:
            rt.require(isinstance(record, dict), "Invalid frozen record")
            images = record.get("images")
            rt.require(isinstance(images, list) and images and
                       all(isinstance(image, str) for image in images) and
                       len(images) == len(set(images)), "Invalid frozen images")
            for image in images:
                checked(image)
            if task_type == "items" and mode == "clinical_findings" and record.get("type") == "finding":
                continue
            prepared = rt.prepare_task(record, task_type, mode, root, preprocessing=preprocessing)
            rt.require(prepared.key not in ids, "Duplicate frozen record")
            ids.add(prepared.key)
            if mode == "clinical_image":
                # encode_image reads the file again; detect changes between checking and encoding.
                rt.require([i["source_sha256"] for i in prepared.identity()["images"]] ==
                           [manifest[i] for i in images], "Image changed during preparation")
            tasks.append(prepared)
    rt.require(tasks and len({t.key for t in tasks}) == len(tasks), "Duplicate or empty tasks")
    return FrozenInputs(tuple(tasks), rt.canonical(files))


def loaded_implementation_hash(module):
    """Hash loaded function/method code, defaults and core JSON constants.

    Disk source alone cannot identify an interpreter that imported older code.
    Normalize filenames recursively so the workspace path is not semantic.
    This is identity tracking, not protection against hostile monkeypatching.
    """
    def normalized(code):
        # Marshal would include CPython 3.13's in-place adaptive-specialization
        # state.  Merely executing a function could then change its "loaded"
        # identity.  Serialize the stable semantic fields explicitly instead;
        # co_code is the deoptimized bytecode and does not include the caches.
        def constant(value):
            if isinstance(value, types.CodeType):
                return normalized(value)
            if isinstance(value, (tuple, list)):
                return [constant(v) for v in value]
            if isinstance(value, frozenset):
                return {"frozenset": [constant(v) for v in sorted(value, key=repr)]}
            if isinstance(value, bytes):
                return {"bytes": value.hex()}
            if isinstance(value, complex):
                return {"complex": [value.real, value.imag]}
            if value is Ellipsis:
                return {"ellipsis": True}
            return value
        return {
            "argcount": code.co_argcount,
            "posonlyargcount": code.co_posonlyargcount,
            "kwonlyargcount": code.co_kwonlyargcount,
            "nlocals": code.co_nlocals,
            "flags": code.co_flags,
            "stacksize": code.co_stacksize,
            "code": rt.sha256(code.co_code),
            "consts": [constant(v) for v in code.co_consts],
            "names": list(code.co_names),
            "varnames": list(code.co_varnames),
            "freevars": list(code.co_freevars),
            "cellvars": list(code.co_cellvars),
            "filename": Path(code.co_filename).name,
            "name": code.co_name,
            "qualname": code.co_qualname,
            "firstlineno": code.co_firstlineno,
            "linetable": rt.sha256(code.co_linetable),
            "exceptiontable": rt.sha256(code.co_exceptiontable),
        }

    def default_value(value, seen=()):
        if isinstance(value, types.FunctionType):
            return function(value, seen)
        try:
            return json.loads(rt.canonical(value))
        except (ValueError, TypeError):
            return {"type": type(value).__name__}

    def function(value, seen=()):
        if id(value) in seen:
            return {"recursive_function": value.__qualname__}
        seen = (*seen, id(value))
        closure = {}
        for name, cell in zip(value.__code__.co_freevars, value.__closure__ or ()):
            try:
                closure[name] = default_value(cell.cell_contents, seen)
            except ValueError:
                closure[name] = {"empty_cell": True}
        result = {"code": rt.fingerprint(normalized(value.__code__)),
            "defaults": [default_value(v, seen) for v in (value.__defaults__ or ())],
            "kwdefaults": {k: default_value(v, seen) for k, v in (value.__kwdefaults__ or {}).items()},
            "closure": closure}
        if hasattr(value, "__wrapped__"):
            result["wrapped"] = default_value(value.__wrapped__, seen)
        return result

    definitions = {}
    for name, value in vars(module).items():
        if isinstance(value, types.FunctionType) and value.__module__ == module.__name__:
            definitions[name] = function(value)
        elif isinstance(value, type) and value.__module__ == module.__name__:
            methods = {}
            for key, member in vars(value).items():
                if isinstance(member, (classmethod, staticmethod)):
                    member = member.__func__
                if isinstance(member, types.FunctionType):
                    methods[key] = function(member)
                elif isinstance(member, property):
                    methods[key] = {part: function(fn) for part, fn in
                        (("get", member.fget), ("set", member.fset), ("del", member.fdel)) if fn}
            definitions[name] = methods
        elif name.isupper():
            definitions[name] = default_value(value)
    return rt.fingerprint(definitions)


def implementation_hashes():
    modules = (rt, sys.modules[__name__])
    return {**{"@code/" + Path(m.__file__).name: rt.sha256(Path(m.__file__).read_bytes()) for m in modules},
            **{"@loaded/" + Path(m.__file__).name: loaded_implementation_hash(m) for m in modules}}


def make_bound_spec(inputs, **conditions):
    """Bind actual checked artifacts and both core modules, even in dirty worktrees.

    Future transport/scoring adapters must add their own code/config identity
    before being connected. No caller-supplied artifact hashes replace these.
    """
    rt.require(isinstance(inputs, FrozenInputs), "Expected checked frozen inputs")
    rt.require(not any(k.startswith(("@code/", "@loaded/")) for k in inputs.files), "Reserved code namespace")
    return rt.make_spec(inputs.tasks, dataset_files={**inputs.files, **implementation_hashes()}, **conditions)


class RunBusyError(rt.IntegrityError):
    """Another writer owns this experiment and identity."""


@contextmanager
def run_lock(root, spec):
    """OS-backed nonblocking exclusion; close/death releases it, no stale PID rule.

    The persistent lock file is intentionally never unlinked, so two writers
    cannot hold locks on different inodes for the same run.
    """
    rt.validate_spec(spec)
    folder = rt.io_path(Path(root) / spec["experiment_id"])
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (rt.fingerprint(spec) + ".lock")
    stream = path.open("a+b")
    acquired = False
    try:
        if os.name == "nt":
            import msvcrt
            if path.stat().st_size == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RunBusyError("Run already owned by another writer") from exc
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise RunBusyError("Run already owned by another writer") from exc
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


class RetryableError(Exception):
    """An adapter may classify a transient service failure without logging text."""


def execute_simulated(root, spec, tasks, transport, *, management, pause=lambda delay: None,
                      should_stop=lambda: False):
    """Exercise call/retry/resume logic with a caller-supplied offline transport.

    `transport` receives only fresh safe messages, model identity, inference and
    timeout_s. No task ID, labels, source, repeat, other records or history is
    supplied. `retries` is maximum attempts per pending record per invocation
    (the existing positive-int management contract); prior attempts are kept.
    Unknown/programming/integrity errors propagate; only classified transient
    failures retry. This function is not a formal evaluation entry point.
    """
    # Callbacks must never change later requests behind the saved run identity.
    spec = copy.deepcopy(spec)
    rt.validate_spec(spec)
    settings = rt.management_settings(management)
    rt.require(spec["model"]["endpoint_id"] == "offline-simulation", "Simulation endpoint required")
    rt.require(all(spec["dataset_files"].get(k) == v for k, v in implementation_hashes().items()),
               "Execution implementation changed; create a new run spec")
    tasks = list(tasks)
    rt.require(len(tasks) == len(spec["tasks"]) and
               sorted((t.identity() for t in tasks), key=lambda t: t["key"]) == spec["tasks"],
               "Executor tasks differ from run identity")
    task_map = {task.key: task for task in tasks}
    with run_lock(root, spec):
        store = rt.RunStore(root, spec, management=settings)
        for repeat in range(1, spec["repeats"] + 1):
            for key in store.pending(repeat):
                for attempt in range(settings["retries"]):
                    if should_stop():
                        return store.progress()
                    try:
                        response = transport(store.messages(task_map[key], repeat),
                            model=dict(spec["model"]), inference=dict(spec["inference"]),
                            timeout_s=settings["timeout_s"])
                    except (RetryableError, TimeoutError, ConnectionError):
                        store.record(repeat, key, "technical_error")
                        if attempt + 1 < settings["retries"]:
                            pause(min(60, 2 ** min(attempt, 6)))
                        continue
                    status, prediction = parse_response(response, task_map[key].task)
                    store.record(repeat, key, status, prediction)
                    break
        return store.progress()
