"""Trusted complete-directory input/scoring binding. Offline, no evaluation CLI.

The caller supplies an independently accepted manifest digest. Integrity checks
do not replace medical, source eligibility, privacy or blind-review acceptance.
"""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
import types
from urllib.parse import urlsplit

from . import v6_execution as ex
from . import v6_metrics as m
from . import v6_runtime as rt


RECORD_FILES = ("items.jsonl", "conflict_items.jsonl", "sources.jsonl")
MANIFEST = "MANIFEST.json"


def portable_path(name):
    rt.require(isinstance(name, str) and name and not name.startswith(("/", "@")) and
               not any(c in name for c in '\\:<>"|?*') and
               all(p not in ("", ".", "..") and p == p.rstrip(" .") and
                   not any(ord(c) < 32 for c in p) and
                   p.split(".")[0].upper() not in
                   ("CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                    *(f"LPT{i}" for i in range(1, 10))) for p in name.split("/")),
               "Invalid portable dataset path")
    return name


def directory_files(root):
    """Reject links/junctions and file aliases, including unlisted files."""
    result = {}
    for path in root.rglob("*"):
        rt.require(not path.is_symlink() and not path.is_junction(), "Linked dataset artifact")
        if path.is_file():
            rt.require(path.stat().st_nlink == 1, "Hard-linked dataset artifact")
            name = portable_path(path.relative_to(root).as_posix())
            rt.require(name.casefold() not in result, "Dataset path alias")
            result[name.casefold()] = name
        else:
            rt.require(path.is_dir(), "Unsupported dataset artifact")
    return set(result.values())


def checked_directory(root, expected_manifest_sha256):
    """Hash every shipped file, not only files selected for model input."""
    rt.require(isinstance(expected_manifest_sha256, str) and
               re.fullmatch(r"[a-f0-9]{64}", expected_manifest_sha256), "Trusted manifest digest required")
    raw = ex.contained_file(root, MANIFEST).read_bytes()
    rt.require(rt.sha256(raw) == expected_manifest_sha256, "Frozen manifest changed")
    try:
        manifest = ex.strict_json(raw)
    except (ValueError, TypeError, RecursionError) as exc:
        raise rt.IntegrityError("Unreadable dataset manifest") from exc
    rt.require(isinstance(manifest, dict) and manifest, "Invalid dataset manifest")
    for name, digest in manifest.items():
        portable_path(name)
        rt.require(name.casefold() != MANIFEST.casefold() and isinstance(digest, str) and
                   re.fullmatch(r"[a-f0-9]{64}", digest), "Invalid dataset digest entry")
    rt.require(len({n.casefold() for n in manifest}) == len(manifest), "Manifest path alias")
    rt.require(set(RECORD_FILES) <= set(manifest), "Missing dataset record file")
    rt.require(directory_files(root) == set(manifest) | {MANIFEST}, "Dataset directory differs from manifest")
    data = {}
    for name, digest in manifest.items():
        raw_file = ex.contained_file(root, name).read_bytes()
        rt.require(rt.sha256(raw_file) == digest, "Frozen dataset artifact changed")
        # Retain the exact checked JSONL bytes, never re-read records for scoring.
        if name in RECORD_FILES:
            data[name] = raw_file
    return manifest, data


def records(raw):
    try:
        result = [ex.strict_json(line) for line in raw.splitlines() if line.strip()]
    except (ValueError, TypeError, RecursionError) as exc:
        raise rt.IntegrityError("Unreadable dataset JSONL") from exc
    rt.require(all(isinstance(r, dict) for r in result), "Dataset record must be an object")
    return result


def source_url(value):
    rt.text_field(value)
    try:
        parsed = urlsplit(value)
        rt.require(parsed.scheme in ("http", "https") and parsed.hostname and
                   parsed.username is None and parsed.password is None and
                   not any(c.isspace() for c in value), "Invalid original source URL")
        parsed.port
    except ValueError as exc:
        raise rt.IntegrityError("Invalid original source URL") from exc
    return value


def image_names(record, manifest):
    images = record.get("images")
    rt.require(isinstance(images, list) and images and all(isinstance(i, str) for i in images) and
               len(set(images)) == len(images), "Invalid dataset image list")
    for name in images:
        portable_path(name)
        rt.require(name.startswith("images/") and name in manifest, "Unmanifested dataset image")
    return images


def eligible_record(record):
    blocked = ("quarantined", "audit_only", "not_reviewed_budget", "reserved_for_second_set", "excluded",
               "privacy", "quality_limited", "pilot_quality_limited", "legacy_quality_limited_removed")
    rt.require(not any(record.get(k) for k in ("quarantined", "audit_only", "pilot_quality_limited",
                                               "quality_limited")) and
               record.get("scoring_eligible", True) is True and
               record.get("status") not in blocked and record.get("state") not in blocked,
               "Ineligible dataset record")


def validate_records(items, conflicts, sources, manifest):
    rt.require(items and sources, "Dataset needs first-set items and sources")
    catalog = m.scoring_catalog(items, conflicts)
    source_map, ownership = {}, {}
    for record in sources:
        eligible_record(record)
        key = m.source_key(record.get("case_idx"))
        rt.require(key not in source_map, "Duplicate source case")
        source_map[key] = source_url(record.get("source_url"))
        if "images" in record:
            for image in image_names(record, manifest):
                rt.require(image not in ownership or ownership[image] == key, "Ambiguous image ownership")
                ownership[image] = key
    rt.require(len(set(source_map.values())) == len(source_map), "Duplicate source URL")
    used, referenced = set(), set()
    for record in items:
        eligible_record(record)
        key = m.source_key(record["source_case_idx"])
        rt.require(key in source_map and record.get("source_url") == source_map[key], "Item source mismatch")
        used.add(key)
        rt.require(bool(record.get("clinical_findings")) == (record["type"] == "diagnosis"),
                   "Findings mode/type mismatch")
        for image in image_names(record, manifest):
            referenced.add(image)
            rt.require(image not in ownership or ownership[image] == key, "Ambiguous image ownership")
            ownership[image] = key
    groups = {}
    for record in conflicts:
        eligible_record(record)
        rt.text_field(record.get("rationale"))
        for role in ("text", "image"):
            key = m.source_key(record[role + "_source_case_idx"])
            rt.require(key in source_map and record.get(role + "_source_url") == source_map[key],
                       "Conflict source mismatch")
            used.add(key)
        images = image_names(record, manifest)
        referenced.update(images)
        rt.require(all(ownership.get(i) == m.source_key(record["image_source_case_idx"]) for i in images),
                   "Conflict image ownership mismatch")
        pair = record.get("pair_id")
        if pair is not None:
            signature = frozenset(manifest[i] for i in images)
            rt.require(signature not in groups.setdefault(pair, set()), "Duplicate group image evidence")
            groups[pair].add(signature)
    rt.require(used == set(source_map), "Unreferenced source records")
    rt.require(referenced == set(ownership) == {n for n in manifest if n.startswith("images/")},
               "Unreferenced or unowned dataset images")
    return catalog


@dataclass(frozen=True)
class Dataset:
    """Scoring metadata stays outside the separate safe inputs object."""
    inputs: ex.FrozenInputs
    _items_json: str
    _conflicts_json: str

    @property
    def items(self):
        return json.loads(self._items_json)

    @property
    def conflicts(self):
        return json.loads(self._conflicts_json)


def load_dataset(root, expected_manifest_sha256, *, modes=None, preprocessing=None):
    """Validate the whole directory and build both projections from identical bytes.

    modes selects whole sets/conditions only, never individual records. An
    omitted set gets no requests but its complete metadata still binds identity.
    Sources/audits are validated for integrity but never sent to a transport.
    """
    root = Path(root)
    rt.require(not root.is_symlink() and not root.is_junction(), "Linked dataset root")
    root = root.resolve()
    manifest, data = checked_directory(root, expected_manifest_sha256)
    items, conflicts, sources = (records(data[name]) for name in RECORD_FILES)
    validate_records(items, conflicts, sources, manifest)
    modes = {"items": rt.MODES, "conflicts": rt.MODES[:2]} if modes is None else modes
    rt.require(isinstance(modes, dict) and modes and set(modes) <= {"items", "conflicts"},
               "Invalid dataset selection")
    for kind, selected in modes.items():
        allowed = rt.MODES if kind == "items" else rt.MODES[:2]
        rt.require(isinstance(selected, (tuple, list)) and selected and
                   all(isinstance(v, str) and v in allowed for v in selected) and
                   len(set(selected)) == len(selected), "Invalid selected modes")
    # Check image decodability even when only text controls were selected.
    settings = rt.image_settings(preprocessing)
    prepare_settings = {"max_pixels": settings["max_pixels"]} if settings["max_pixels"] is not None else None
    payloads = {}
    for image in sorted(n for n in manifest if n.startswith("images/")):
        _, identity = rt.encode_image(root, image, settings)
        rt.require(identity["source_sha256"] == manifest[image], "Image changed during decoding")
        payloads[image] = identity["payload_sha256"]
    group_payloads = {}
    for record in conflicts:
        if record.get("pair_id") is not None:
            signature = frozenset(payloads[i] for i in record["images"])
            seen = group_payloads.setdefault(record["pair_id"], set())
            rt.require(signature not in seen, "Duplicate rendered group image evidence")
            seen.add(signature)
    tasks = []
    for kind, rows in (("items", items), ("conflicts", conflicts)):
        for record in rows:
            # Validate all safe fields even for an unselected condition/set.
            rt.prepare_task(record, kind, "clinical_only", root, preprocessing=prepare_settings)
            if kind == "items" and record["type"] == "diagnosis":
                rt.prepare_task(record, kind, "clinical_findings", root, preprocessing=prepare_settings)
            for mode in modes.get(kind, ()):
                if mode == "clinical_findings" and record["type"] == "finding":
                    continue
                task = rt.prepare_task(record, kind, mode, root, preprocessing=prepare_settings)
                if mode == "clinical_image":
                    rt.require([i["source_sha256"] for i in task.identity()["images"]] ==
                               [manifest[i] for i in record["images"]], "Image changed during preparation")
                tasks.append(task)
    rt.require(tasks, "No applicable selected tasks")
    # Detect changes while preparing/encoding; score only the original checked bytes.
    final_manifest, final_data = checked_directory(root, expected_manifest_sha256)
    rt.require(manifest == final_manifest and data == final_data, "Dataset changed during loading")
    item_fields = ("item_id", "source_case_idx", "type", "correct_ids")
    conflict_fields = ("conflict_id", "pair_id", "label", "answer", "clinical_text", "claim",
                       "text_source_case_idx", "image_source_case_idx")
    return Dataset(ex.FrozenInputs(tuple(tasks), rt.canonical({**manifest, "@manifest": expected_manifest_sha256})),
                   rt.canonical([{k: r[k] for k in item_fields} for r in items]),
                   rt.canonical([{k: r.get(k) for k in conflict_fields} for r in conflicts]))


def implementation_hashes():
    """Include loaded loader methods and constants, independent of marshal state."""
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
    definitions = {}
    for name, member in vars(sys.modules[__name__]).items():
        if isinstance(member, types.FunctionType) and member.__module__ == __name__:
            definitions[name] = value(member)
        elif name.isupper():
            definitions[name] = value(member)
    # Dataset generated dataclass methods aren't loader behavior; explicit properties are.
    definitions["Dataset"] = {n: value(v.fget) for n, v in vars(Dataset).items() if isinstance(v, property)}
    return {"@code/v6_dataset.py": rt.sha256(Path(__file__).read_bytes()),
            "@loaded/v6_dataset.py": rt.fingerprint(definitions)}


def make_spec(dataset, **conditions):
    rt.require(isinstance(dataset, Dataset), "Expected checked Dataset")
    spec = m.make_scored_spec(dataset.inputs, items=dataset.items, conflicts=dataset.conflicts, **conditions)
    spec["dataset_files"].update(implementation_hashes())
    return spec


def validate_binding(dataset, spec):
    rt.require(isinstance(dataset, Dataset), "Expected checked Dataset")
    rt.validate_spec(spec)
    rt.require(all(spec["dataset_files"].get(k) == v for k, v in
                   {**dataset.inputs.files, **implementation_hashes()}.items()), "Dataset binding changed")
    rt.require(sorted((t.identity() for t in dataset.inputs.tasks), key=lambda x: x["key"]) == spec["tasks"],
               "Dataset requests differ from run")
    m.validate_inputs(spec, {}, m.scoring_catalog(dataset.items, dataset.conflicts))


def execute_simulated(root, dataset, spec, transport, **kwargs):
    validate_binding(dataset, spec)
    return ex.execute_simulated(root, spec, dataset.inputs.tasks, transport, **kwargs)


def summarize(dataset, spec, documents):
    validate_binding(dataset, spec)
    return m.summarize_run(spec, documents, items=dataset.items, conflicts=dataset.conflicts)


def analyze(dataset, spec, documents, **kwargs):
    from . import v6_uncertainty as uncertainty
    validate_binding(dataset, spec)
    return uncertainty.analyze_run(spec, documents, items=dataset.items, conflicts=dataset.conflicts, **kwargs)
