"""Offline loading, tolerant answer parsing and serialized execution machinery.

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

from benchmark.data import prepare as rt
from benchmark.evaluation import state
from benchmark.evaluation.state import RunStore
from benchmark._core import IntegrityError, canonical, fingerprint, sha256, io_path
from benchmark.data.artifacts import FrozenInputs, contained_file, json_records, strict_json


@dataclass(frozen=True)
class Response:
    content: str | None
    finish_reason: str = "stop"
    refused: bool = False
    reasoning_content: str | None = None
    raw_message: dict | None = None
    raw_finish_reason: str | None = None


PARSE_MODES = state.PARSE_MODES


def response_artifact(response):
    """Return the persisted raw assistant output without normalizing it."""
    message = response.raw_message
    if message is None:
        message = {"role": "assistant", "content": response.content}
        if response.reasoning_content is not None:
            message["reasoning_content"] = response.reasoning_content
        if response.refused:
            message["refusal"] = "refused"
    return {
        "message": copy.deepcopy(message),
        "finish_reason": response.raw_finish_reason or response.finish_reason,
        "refused": bool(response.refused),
    }


def _strict_decoder():
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError("Duplicate JSON field")
            result[key] = value
        return result

    def constant(_):
        raise ValueError("Non-finite JSON number")

    return json.JSONDecoder(object_pairs_hook=pairs, parse_constant=constant)


def _json_values(text):
    """Find top-level JSON objects/arrays embedded in surrounding text."""
    decoder = _strict_decoder()
    values = []
    index = 0
    while index < len(text):
        positions = [position for position in (text.find("{", index), text.find("[", index))
                     if position >= 0]
        if not positions:
            break
        start = min(positions)
        try:
            value, end = decoder.raw_decode(text, start)
        except (ValueError, TypeError, RecursionError):
            index = start + 1
            continue
        values.append(value)
        index = end
    return values


def _walk_dicts(value):
    if isinstance(value, dict):
        yield value
        for item in value.values():
            yield from _walk_dicts(item)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_dicts(item)


_FENCE = re.compile(r"(`{3,}|~{3,})\s*(?:json)?\s*$", re.IGNORECASE)
_SELECTION = re.compile(
    r"""^\s*(?:(?:(?:正确)?答案|选择|选项|selected|应选|故选)\s*(?:是|为)?\s*[:：=]?\s*)?
    ((?:[A-E1-5](?:(?:\s*[,，、;；和及与]\s*|\s+)[A-E1-5])*)|(?:[A-E1-5]{1,5}))
    \s*[。.]?\s*$""", re.IGNORECASE | re.VERBOSE)
_VERDICT = re.compile(
    r"""^\s*(?:(?:(?:正确)?答案|判断|结论|verdict|应判断|应判定)\s*(?:是|为)?\s*[:：=]?\s*)?
    (?:([ABC1-3])(?:\s*[,，、;；:：=\-—]?\s*(支持|反驳|信息不足|证据不足))?|(支持|反驳|信息不足|证据不足))
    \s*[。.]?\s*$""", re.IGNORECASE | re.VERBOSE)
_VERDICT_PHRASE = re.compile(
    r"""^\s*(?:该|此)?(?:主张|说法|陈述)?\s*(?:被|为|是)?\s*
    (支持|反驳|信息不足|证据不足)\s*[。.]?\s*$""", re.IGNORECASE | re.VERBOSE)
_LABEL_BY_VERDICT = {"A": "支持", "B": "反驳", "C": "信息不足"}
_LABEL_ALIAS = {"证据不足": "信息不足"}
_SELECTION_TOKEN = {"1": "A", "2": "B", "3": "C", "4": "D", "5": "E"}
_SELECTED_KEYS = ("selected", "selection", "answer", "answers", "choice", "choices",
                  "options", "选项", "选择", "答案")
_VERDICT_KEYS = ("verdict", "answer", "label", "conclusion", "判断", "结论", "答案")


def _strip_wrappers(text):
    text = text.lstrip("\ufeff").strip()
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"^\s*</think>\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"</?answer>", "", text, flags=re.IGNORECASE).strip()
    lines = text.splitlines()
    if len(lines) >= 2 and _FENCE.fullmatch(lines[0].strip()) and re.fullmatch(r"(`{3,}|~{3,})", lines[-1].strip()):
        if lines[0].strip()[0] == lines[-1].strip()[0]:
            return "\n".join(lines[1:-1]).strip()
    return text


def _selected_from_value(value, *, relaxed):
    if isinstance(value, str):
        if not relaxed:
            return None
        match = _SELECTION.fullmatch(value)
        if not match:
            return None
        tokens = re.findall(r"[A-E1-5]", match.group(1).upper())
        value = [_SELECTION_TOKEN.get(token, token) for token in tokens]
    if isinstance(value, list) and relaxed:
        items = []
        for item in value:
            if isinstance(item, str):
                token = item.strip().strip(".。").upper()
                items.append(_SELECTION_TOKEN.get(token, token))
            elif type(item) is int and 1 <= item <= 5:
                items.append(_SELECTION_TOKEN[str(item)])
            else:
                items.append(item)
        value = items
    minimum = 0 if relaxed else 1
    if not (isinstance(value, list) and minimum <= len(value) <= 5 and
            all(isinstance(item, str) and item in tuple("ABCDE") for item in value) and
            len(value) == len(set(value))):
        return None
    return sorted(value)


def _verdict_from_value(value):
    if type(value) is int and 1 <= value <= 3:
        return _LABEL_BY_VERDICT["ABC"[value - 1]]
    if not isinstance(value, str):
        return None
    match = _VERDICT.fullmatch(value)
    if match:
        token = match.group(1)
        label = match.group(2) or match.group(3)
        letter = _SELECTION_TOKEN.get(token, token.upper()) if token else None
    else:
        match = _VERDICT_PHRASE.fullmatch(value)
        if not match:
            return None
        letter = None
        label = match.group(1)
    label = _LABEL_ALIAS.get(label, label) if label else None
    if letter and label and _LABEL_BY_VERDICT[letter] != label:
        return None
    if label:
        return label
    return _LABEL_BY_VERDICT[letter]


def _answer_from_value(value, task, *, exact):
    if not isinstance(value, dict):
        return None
    if task == "first_set":
        if exact:
            if set(value) != {"selected", "reason"} or not isinstance(value.get("reason"), str) or not value["reason"].strip():
                return None
            return _selected_from_value(value.get("selected"), relaxed=False)
        for key in _SELECTED_KEYS:
            if key in value:
                selected = _selected_from_value(value.get(key), relaxed=True)
                if selected is not None:
                    return selected
        return None
    if exact:
        if set(value) != {"verdict", "why"} or not isinstance(value.get("why"), str) or not value["why"].strip():
            return None
        return _LABEL_BY_VERDICT.get(value.get("verdict"))
    for key in _VERDICT_KEYS:
        if key in value:
            verdict = _verdict_from_value(value.get(key))
            if verdict is not None:
                return verdict
    return None


def _parse_json_payload(text, task, *, exact):
    try:
        value = strict_json(text)
    except (ValueError, TypeError, RecursionError):
        return None
    return _answer_from_value(value, task, exact=exact)


def _extract_json_answer(text, task):
    candidates = []
    answer_keys = _SELECTED_KEYS if task == "first_set" else _VERDICT_KEYS
    for value in _json_values(text):
        for item in _walk_dicts(value):
            if any(key in item for key in answer_keys):
                candidates.append(item)
    if len(candidates) != 1:
        return None
    return _answer_from_value(candidates[0], task, exact=False)


def _parse_bare_answer(text, task):
    stripped = text.strip()
    if stripped.startswith(("[", '"')):
        try:
            value = strict_json(stripped)
        except (ValueError, TypeError, RecursionError):
            pass
        else:
            if task == "first_set":
                return _selected_from_value(value, relaxed=True)
            return _verdict_from_value(value)
    if task == "first_set":
        return _selected_from_value(text, relaxed=True)
    return _verdict_from_value(text)


def _parse_text(text, task):
    result = _parse_json_payload(text, task, exact=True)
    if result is not None:
        return result, "strict"
    result = _parse_json_payload(text, task, exact=False)
    if result is not None:
        return result, "normalized"
    normalized = _strip_wrappers(text)
    if normalized != text:
        result = _parse_json_payload(normalized, task, exact=True)
        if result is not None:
            return result, "normalized"
        result = _parse_json_payload(normalized, task, exact=False)
        if result is not None:
            return result, "normalized"
    result = _extract_json_answer(normalized, task)
    if result is not None:
        return result, "extracted"
    result = _parse_bare_answer(normalized, task)
    if result is not None:
        return result, "bare"
    return None, None


def parse_response_detailed(response, task):
    """Parse an answer with deterministic recovery of common wrapper mistakes.

    The answer-bearing value is always validated. Recovery removes Markdown
    fences and reasoning/answer tags, finds one unique JSON object in
    surrounding text, accepts an unambiguous bare selection/verdict or common
    Chinese answer phrase, and relaxes rationale/extra-field/lowercase/numeric
    and common alternate-key variations. If the final content is empty, the
    reasoning channel is tried as a last resort. Full model output is retained
    separately in the persisted result, so recovery remains auditable.
    """
    rt.require(task in rt.TASK_KINDS, "Unknown task")
    rt.require(isinstance(response, Response) and type(response.refused) is bool and
               response.finish_reason in ("stop", "length", "content_filter") and
               (response.content is None or isinstance(response.content, str)),
               "Invalid transport response envelope")
    if response.refused or response.finish_reason == "content_filter":
        return "refusal", None, None
    content = response.content or ""
    result, mode = _parse_text(content, task)
    if result is None and not content.strip() and response.reasoning_content:
        result, _ = _parse_text(response.reasoning_content, task)
        mode = "reasoning" if result is not None else None
    if result is not None:
        return "success", result, mode
    failure = "truncated_unparseable" if response.finish_reason == "length" else "parse_error"
    return failure, None, None


def parse_response(response, task):
    """Compatibility wrapper returning only the terminal status and prediction."""
    status, prediction, _ = parse_response_detailed(response, task)
    return status, prediction


def load_frozen(root, manifest_name, expected_manifest_sha256, selections, *, preprocessing=None):
    """Read selected JSON record arrays only after checking a trusted manifest digest.

    Manifest format is {relative_path: SHA256}. It must cover each selected
    record file and every referenced image, including text-only controls. Source and
    audit files need not be opened. This is an integrity/input projection
    boundary, not a medical or privacy approval and not the dataset-level validation CLI.
    Selections are (record path, 'first_set'|'second_set', mode) tuples.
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
        records = json_records(record_bytes)
        ids = set()
        for record in records:
            rt.require(isinstance(record, dict), "Invalid frozen record")
            images = record.get("image_paths")
            rt.require(isinstance(images, list) and images and
                       all(isinstance(image, str) for image in images) and
                       len(images) == len(set(images)), "Invalid frozen images")
            for image in images:
                checked(image)
            if task_type == "first_set" and mode == "clinical_findings" and record.get("question_type") == "finding":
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
    modules = (rt, state, sys.modules[__name__])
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
        store = RunStore(root, spec, management=settings)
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
                    status, prediction, mode = parse_response_detailed(response, task_map[key].task)
                    store.record(repeat, key, status, prediction,
                                 raw_output=response_artifact(response), parse_mode=mode)
                    break
        return store.progress()
