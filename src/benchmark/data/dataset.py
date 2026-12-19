"""Dataset contract, byte-exact loading and trusted scoring binding."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import sys
import types
from urllib.parse import urlsplit

from benchmark._core import IntegrityError, canonical, fingerprint, require, sha256, text_field
from benchmark.data import prepare as rt
from benchmark.data.artifacts import (
    RECORD_FILES, FrozenInputs, checked_directory, records,
)


def source_url(value):
    text_field(value)
    try:
        parsed = urlsplit(value)
        require(parsed.scheme in ("http", "https") and parsed.hostname and
                parsed.username is None and parsed.password is None and
                not any(c.isspace() for c in value), "Invalid original source URL")
        parsed.port
    except ValueError as exc:
        raise IntegrityError("Invalid original source URL") from exc
    return value


def image_names(record, manifest):
    images = record.get("images")
    require(isinstance(images, list) and images and all(isinstance(image, str) for image in images) and
            len(set(images)) == len(images), "Invalid dataset image list")
    for name in images:
        require(name.startswith("images/") and name in manifest, "Unmanifested dataset image")
    return images


def eligible_record(record):
    blocked = ("quarantined", "audit_only", "not_reviewed_budget", "reserved_for_second_set", "excluded",
               "privacy", "quality_limited", "pilot_quality_limited", "legacy_quality_limited_removed")
    require(not any(record.get(k) for k in ("quarantined", "audit_only", "pilot_quality_limited",
                                            "quality_limited")) and
            record.get("scoring_eligible", True) is True and
            record.get("status") not in blocked and record.get("state") not in blocked,
            "Ineligible dataset record")


def validate_records(first_set, second_set, sources, manifest):
    """Validate identifiers, source links, image ownership and group structure."""
    from benchmark.reporting import metrics

    require(first_set and sources, "Dataset needs first-set items and sources")
    catalog = metrics.scoring_catalog(first_set=first_set, second_set=second_set)
    source_map, ownership = {}, {}
    for record in sources:
        eligible_record(record)
        key = metrics.source_key(record.get("case_idx"))
        require(key not in source_map, "Duplicate source case")
        source_map[key] = source_url(record.get("source_url"))
        if "images" in record:
            for image in image_names(record, manifest):
                require(image not in ownership or ownership[image] == key, "Ambiguous image ownership")
                ownership[image] = key
    require(len(set(source_map.values())) == len(source_map), "Duplicate source URL")
    used, referenced = set(), set()
    for record in first_set:
        eligible_record(record)
        key = metrics.source_key(record["source_case_idx"])
        require(key in source_map and record.get("source_url") == source_map[key], "Item source mismatch")
        used.add(key)
        require(bool(record.get("clinical_findings")) == (record["type"] == "diagnosis"),
                "Findings mode/type mismatch")
        for image in image_names(record, manifest):
            referenced.add(image)
            require(image not in ownership or ownership[image] == key, "Ambiguous image ownership")
            ownership[image] = key
    groups = {}
    for record in second_set:
        eligible_record(record)
        require(record.get("expert_adjudicated") is False,
                "Second-set records must not claim expert adjudication")
        text_field(record.get("rationale"))
        for role in ("text", "image"):
            key = metrics.source_key(record[role + "_source_case_idx"])
            require(key in source_map and record.get(role + "_source_url") == source_map[key],
                    "Claim source mismatch")
            used.add(key)
        images = image_names(record, manifest)
        referenced.update(images)
        require(all(ownership.get(image) == metrics.source_key(record["image_source_case_idx"]) for image in images),
                "Claim image ownership mismatch")
        group_id = record.get("group_id")
        if group_id is not None:
            signature = frozenset(manifest[image] for image in images)
            require(signature not in groups.setdefault(group_id, set()), "Duplicate group image evidence")
            groups[group_id].add(signature)
    require(used == set(source_map), "Unreferenced source records")
    require(referenced == set(ownership) == {name for name in manifest if name.startswith("images/")},
            "Unreferenced or unowned dataset images")
    # The public grouping contract: group_id is present exactly for real groups
    # of two or three claims, with at least two distinct labels.
    grouped = {}
    for record in second_set:
        if record.get("group_id") is not None:
            grouped.setdefault(record["group_id"], []).append(record)
    for group_id, members in grouped.items():
        require(2 <= len(members) <= 3, "Group size outside 2..3")
        require(len({record["label"] for record in members}) >= 2, "Group lacks distinct labels")
    require(sum(record.get("group_id") is None for record in second_set) >= 1, "Dataset needs standalone claims")
    return catalog


@dataclass(frozen=True)
class Dataset:
    """Scoring metadata stays outside the separate safe-inputs object."""

    inputs: object
    _first_set_json: str
    _second_set_json: str
    _source_index_json: str
    _reviewed_excerpts_json: str

    @property
    def first_set(self):
        return json.loads(self._first_set_json)

    @property
    def second_set(self):
        return json.loads(self._second_set_json)

    @property
    def source_index(self):
        return json.loads(self._source_index_json)

    @property
    def reviewed_excerpts(self):
        return json.loads(self._reviewed_excerpts_json)


def load_dataset(root, expected_manifest_sha256, *, modes=None, preprocessing=None):
    """Validate the complete package and build safe inputs from the same bytes.

    Modes select whole sets/conditions only, never individual records. An omitted
    set gets no requests but its complete metadata still binds run identity.
    Sources and audits are validated for integrity but never sent to a transport.
    """
    from benchmark.data.validation import validate_public_audits

    root = Path(root)
    require(not root.is_symlink() and not root.is_junction(), "Linked dataset root")
    root = root.resolve()
    manifest, data = checked_directory(root, expected_manifest_sha256)
    first_set, second_set, source_index, excerpts = (records(data[name]) for name in RECORD_FILES)
    validate_records(first_set, second_set, source_index, manifest)
    validate_public_audits(root, manifest, first_set, second_set, source_index, excerpts)
    modes = {"first_set": rt.MODES, "second_set": rt.MODES[:2]} if modes is None else modes
    require(isinstance(modes, dict) and modes and set(modes) <= {"first_set", "second_set"},
            "Invalid dataset selection")
    for kind, selected in modes.items():
        allowed = rt.MODES if kind == "first_set" else rt.MODES[:2]
        require(isinstance(selected, (tuple, list)) and selected and
                all(isinstance(value, str) and value in allowed for value in selected) and
                len(set(selected)) == len(selected), "Invalid selected modes")
    settings = rt.image_settings(preprocessing)
    prepare_settings = {"max_pixels": settings["max_pixels"]} if settings["max_pixels"] is not None else None
    payloads = {}
    for image in sorted(name for name in manifest if name.startswith("images/")):
        _, identity = rt.encode_image(root, image, settings)
        require(identity["source_sha256"] == manifest[image], "Image changed during decoding")
        payloads[image] = identity["payload_sha256"]
    group_payloads = {}
    for record in second_set:
        if record.get("group_id") is not None:
            signature = frozenset(payloads[image] for image in record["images"])
            seen = group_payloads.setdefault(record["group_id"], set())
            require(signature not in seen, "Duplicate rendered group image evidence")
            seen.add(signature)
    tasks = []
    for kind, rows in (("first_set", first_set), ("second_set", second_set)):
        for record in rows:
            # Validate every safe field even for an unselected condition/set.
            rt.prepare_task(record, kind, "clinical_only", root, preprocessing=prepare_settings)
            if kind == "first_set" and record["type"] == "diagnosis":
                rt.prepare_task(record, kind, "clinical_findings", root, preprocessing=prepare_settings)
            for mode in modes.get(kind, ()):
                if mode == "clinical_findings" and record["type"] == "finding":
                    continue
                task = rt.prepare_task(record, kind, mode, root, preprocessing=prepare_settings)
                if mode == "clinical_image":
                    require([item["source_sha256"] for item in task.identity()["images"]] ==
                            [manifest[image] for image in record["images"]],
                            "Image changed during preparation")
                tasks.append(task)
    require(tasks, "No applicable selected tasks")
    final_manifest, final_data = checked_directory(root, expected_manifest_sha256)
    require(manifest == final_manifest and data == final_data, "Dataset changed during loading")
    item_fields = ("item_id", "source_case_idx", "type", "correct_ids")
    claim_fields = ("claim_id", "group_id", "label", "answer", "clinical_text", "claim",
                    "text_source_case_idx", "image_source_case_idx")
    return Dataset(
        FrozenInputs(tuple(tasks), canonical({**manifest, "@manifest": expected_manifest_sha256})),
        canonical([{key: record[key] for key in item_fields} for record in first_set]),
        canonical([{key: record.get(key) for key in claim_fields} for record in second_set]),
        canonical([{key: record.get(key) for key in ("case_idx", "source_url", "retrieved_url")}
                   for record in source_index]),
        canonical([{key: record.get(key) for key in ("case_idx", "source_url", "retrieved_url")}
                   for record in excerpts]),
    )


def implementation_hashes():
    """Include this loader's source and loaded code in the run identity."""
    def value(item):
        if isinstance(item, types.CodeType):
            return {name: value(getattr(item, name)) for name in (
                "co_code", "co_consts", "co_names", "co_varnames", "co_freevars", "co_cellvars",
                "co_flags", "co_argcount", "co_posonlyargcount", "co_kwonlyargcount",
                "co_stacksize", "co_exceptiontable")}
        if isinstance(item, types.FunctionType):
            return [value(item.__code__), value(item.__defaults__), value(item.__kwdefaults__)]
        if isinstance(item, bytes):
            return {"bytes": item.hex()}
        if isinstance(item, (tuple, list)):
            return [value(value_) for value_ in item]
        if isinstance(item, dict):
            return {key: value(value_) for key, value_ in item.items()}
        if isinstance(item, frozenset):
            return {"frozenset": sorted((value(value_) for value_ in item), key=canonical)}
        if isinstance(item, slice):
            return {"slice": [value(item.start), value(item.stop), value(item.step)]}
        return item
    definitions = {}
    for name, member in vars(sys.modules[__name__]).items():
        if isinstance(member, types.FunctionType) and member.__module__ == __name__:
            definitions[name] = value(member)
        elif name.isupper():
            definitions[name] = value(member)
    definitions["Dataset"] = {name: value(member.fget) for name, member in vars(Dataset).items()
                             if isinstance(member, property)}
    return {"@code/" + Path(__file__).name: sha256(Path(__file__).read_bytes()),
            "@loaded/" + Path(__file__).name: fingerprint(definitions)}


def make_spec(dataset, **conditions):
    from benchmark.reporting import metrics

    require(isinstance(dataset, Dataset), "Expected checked Dataset")
    spec = metrics.make_scored_spec(dataset.inputs, first_set=dataset.first_set,
                                    second_set=dataset.second_set, **conditions)
    spec["dataset_files"].update(implementation_hashes())
    return spec


def validate_binding(dataset, spec):
    from benchmark.reporting import metrics

    require(isinstance(dataset, Dataset), "Expected checked Dataset")
    rt.validate_spec(spec)
    require(all(spec["dataset_files"].get(key) == value for key, value in
                {**dataset.inputs.files, **implementation_hashes()}.items()), "Dataset binding changed")
    require(sorted((task.identity() for task in dataset.inputs.tasks), key=lambda item: item["key"]) ==
            spec["tasks"], "Dataset requests differ from run")
    metrics.validate_inputs(spec, {}, metrics.scoring_catalog(first_set=dataset.first_set,
                                                              second_set=dataset.second_set))


def execute_simulated(root, dataset, spec, transport, **kwargs):
    from benchmark.evaluation import execution

    validate_binding(dataset, spec)
    return execution.execute_simulated(root, spec, dataset.inputs.tasks, transport, **kwargs)


def summarize(dataset, spec, documents):
    from benchmark.reporting import metrics

    validate_binding(dataset, spec)
    return metrics.summarize_run(spec, documents, first_set=dataset.first_set,
                                 second_set=dataset.second_set)


def analyze(dataset, spec, documents, **kwargs):
    from benchmark.reporting import uncertainty

    validate_binding(dataset, spec)
    return uncertainty.analyze_run(spec, documents, first_set=dataset.first_set,
                                   second_set=dataset.second_set, **kwargs)
