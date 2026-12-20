"""Offline scoring and round summaries. No model client or evaluation CLI.

Gold/group metadata never enters SafeTask. Call make_scored_spec before the
simulated executor, then summarize_run on its validated durable rows. Technical
and unattempted slots are excluded provisionally; terminal failures score zero.
"""

from collections import Counter, defaultdict
import copy
from pathlib import Path
import statistics
import sys
import types

from benchmark.evaluation import execution as ex
from benchmark.evaluation.state import RunStore
from benchmark.data import prepare as rt


STRATA = ("Overall", "Diagnosis", "Finding")
COMPARISONS = (("image_gain_pp", "clinical_image", "clinical_only"),
               ("findings_gain_pp", "clinical_findings", "clinical_only"),
               ("findings_minus_image_pp", "clinical_findings", "clinical_image"))


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def average(values):
    return statistics.mean(values) if values else None


def selection_score(gold, prediction):
    """Validated sets: exact match and Q8.1 partial credit, including all-five=0."""
    def letters(value, maximum, *, minimum=1):
        rt.require(isinstance(value, list) and minimum <= len(value) <= maximum and
                   all(isinstance(x, str) and x in tuple("ABCDE") for x in value) and
                   len(value) == len(set(value)), "Invalid selection set")
        return set(value)
    g, p = letters(gold, 3), letters(prediction, 5, minimum=0)
    return {"exact": int(g == p),
            "partial": max(0.0, len(g & p) / len(g) - len(p - g) / (5 - len(g)))}


def source_key(value):
    rt.require((type(value) is int and value > 0) or
               (isinstance(value, str) and bool(value.strip())), "Missing source case key")
    return str(value)


def scoring_catalog(first_set=(), second_set=()):
    """Project only scoring metadata; verify group text/claim equality before hashing."""
    result = {"first_set": {}, "second_set": {}}
    sources = set()
    for record in first_set:
        key = rt.text_field(record.get("item_id"))
        rt.require(key not in result["first_set"], "Duplicate item ID")
        kind = record.get("question_type")
        rt.require(kind in ("diagnosis", "finding"), "Invalid item type")
        gold = record.get("correct_option_ids")
        selection_score(gold, ["A"])
        source = source_key(record.get("source_case_idx"))
        rt.require(source not in sources, "Multiple first-set items from one source")
        sources.add(source)
        result["first_set"][key] = {"type": kind, "gold": sorted(gold), "source": source}
    groups = defaultdict(list)
    for record in second_set:
        key = rt.text_field(record.get("claim_id"))
        rt.require(key not in result["second_set"], "Duplicate claim ID")
        label = record.get("label")
        rt.require(isinstance(label, str) and label in rt.LABELS, "Invalid claim label")
        group = record.get("group_id")
        rt.require(group is None or (isinstance(group, str) and bool(group.strip())), "Invalid group ID")
        # Exact text equality is required, not whitespace or semantic similarity.
        context = [rt.text_field(record.get("clinical_text")), rt.text_field(record.get("claim_text"))]
        meta = {"label": label, "group_id": group, "context_sha256": rt.fingerprint(context),
                "text_source": source_key(record.get("text_source_case_idx")),
                "image_source": source_key(record.get("image_source_case_idx"))}
        rt.require(not any(record.get(x) for x in ("quarantined", "audit_only")) and
                   record.get("scoring_eligible", True) is True and
                   record.get("status") != "quarantined", "Excluded claim in scoring catalog")
        result["second_set"][key] = meta
        if group is not None:
            groups[group].append(meta)
    for members in groups.values():
        rt.require(len({m["context_sha256"] for m in members}) == 1 and
                   len({m["text_source"] for m in members}) == 1, "Group text or claim differs")
        rt.require(len(members) == 1 or len({m["label"] for m in members}) >= 2,
                   "Contrast group must cover multiple labels")
    return result


def loaded_metrics_hash():
    """Structural code identity avoids marshal's mutable string-intern flags.

    This module has plain functions and JSON defaults, without decorated public
    functions/classes. Runtime/execution keep their previously sealed identity.
    """
    def constant(value):
        if isinstance(value, types.CodeType):
            return code(value)
        if isinstance(value, bytes):
            return {"bytes": value.hex()}
        if isinstance(value, (tuple, frozenset)):
            values = [constant(v) for v in value]
            return {type(value).__name__: sorted(values, key=rt.canonical)
                    if isinstance(value, frozenset) else values}
        return value

    def code(value):
        return {"bytecode": value.co_code.hex(), "constants": [constant(v) for v in value.co_consts],
            "names": value.co_names, "varnames": value.co_varnames,
            "freevars": value.co_freevars, "cellvars": value.co_cellvars,
            "flags": value.co_flags, "argcount": value.co_argcount,
            "posonlyargcount": value.co_posonlyargcount, "kwonlyargcount": value.co_kwonlyargcount,
            "stacksize": value.co_stacksize, "exceptiontable": value.co_exceptiontable.hex()}

    definitions = {}
    for name, value in vars(sys.modules[__name__]).items():
        if isinstance(value, types.FunctionType) and value.__module__ == __name__:
            definitions[name] = {"code": code(value.__code__),
                "defaults": value.__defaults__, "kwdefaults": value.__kwdefaults__}
        elif name.isupper():
            definitions[name] = value
    return rt.fingerprint(definitions)


def implementation_hashes():
    """Extend existing core identity without changing sealed framework_001/002."""
    return {**ex.implementation_hashes(),
            "@code/" + Path(__file__).name: rt.sha256(Path(__file__).read_bytes()),
            "@loaded/" + Path(__file__).name: loaded_metrics_hash()}


def make_scored_spec(inputs, *, first_set=(), second_set=(), **conditions):
    catalog = scoring_catalog(first_set, second_set)
    rt.require("@scoring_catalog" not in inputs.files, "Reserved scoring namespace")
    spec = ex.make_bound_spec(inputs, **conditions)
    spec["dataset_files"].update(implementation_hashes())
    spec["dataset_files"]["@scoring_catalog"] = rt.fingerprint(catalog)
    validate_inputs(spec, {}, catalog)
    return spec


def validate_inputs(spec, rows, catalog):
    rt.validate_spec(spec)
    rt.require(all(spec["dataset_files"].get(k) == v for k, v in implementation_hashes().items()),
               "Scoring implementation changed; create a new run spec")
    rt.require(spec["dataset_files"].get("@scoring_catalog") == rt.fingerprint(catalog),
               "Scoring catalog differs from run identity")
    identities, selected = {}, defaultdict(set)
    for task in spec["tasks"]:
        try:
            parts = ex.strict_json(task["key"])
        except (ValueError, TypeError) as exc:
            raise rt.IntegrityError("Invalid task key") from exc
        rt.require(isinstance(parts, list) and len(parts) == 3 and
                   all(isinstance(p, str) for p in parts), "Invalid task key")
        kind, key, mode = parts
        rt.require(kind == task["task"] and mode == task["mode"] and
                   key in catalog[kind], "Task not in scoring catalog")
        rt.require(mode != "clinical_findings" or
                   (kind == "first_set" and catalog[kind][key]["type"] == "diagnosis"),
                   "Inapplicable findings condition")
        rt.require((kind, key, mode) not in identities, "Duplicate semantic task")
        identities[kind, key, mode] = task
        selected[kind, mode].add(key)
    # A selected mode must contain its entire catalog, preventing reduced groups
    # or accidental item-subset comparisons. A missing mode remains N/A.
    for (kind, mode), ids in selected.items():
        expected = {k for k, m in catalog[kind].items() if mode != "clinical_findings" or
                    m["type"] == "diagnosis"}
        rt.require(ids == expected, "Selected mode omits catalog records")
    rt.require(isinstance(rows, dict) and
               all(type(r) is int and 1 <= r <= spec["repeats"] for r in rows),
               "Invalid result round")
    validator = object.__new__(RunStore)
    validator.tasks = {t["key"]: t for t in spec["tasks"]}
    for repeat, saved in rows.items():
        rt.require(isinstance(saved, dict), "Invalid round results")
        for key, row in saved.items():
            rt.require(isinstance(row, dict) and type(row.get("repeat")) is int,
                       "Invalid result round")
            validator._validate_row(repeat, key, row)
    return identities


def coverage(rows):
    """Rates use expected slots except format failures, which use terminal calls."""
    counts = Counter(row["status"] if row else "unattempted" for row in rows)
    completed = sum(counts[s] for s in rt.FINAL_STATUSES)
    formats = counts["parse_error"] + counts["truncated_unparseable"]
    return {"expected": len(rows), "scored": completed, "unattempted": counts["unattempted"],
            "technical_failures": counts["technical_error"], "format_failures": formats,
            "refusals": counts["refusal"], "parsed": counts["success"],
            "coverage": ratio(completed, len(rows)),
            "technical_failure_rate": ratio(counts["technical_error"], len(rows)),
            "format_failure_rate": ratio(formats, completed),
            "complete": completed == len(rows),
            "recovered_technical_attempts": sum(len(r["prior_attempts"]) for r in rows if terminal(r))}


def terminal(row):
    return row is not None and row["status"] in rt.FINAL_STATUSES


def item_value(meta, row):
    if not terminal(row):
        return None
    return (selection_score(meta["gold"], row["prediction"]) if row["status"] == "success"
            else {"exact": 0, "partial": 0.0})


def first_set_metrics(catalog, identities, saved):
    result = {}
    for stratum in STRATA:
        ids = [k for k, m in catalog.items() if stratum == "Overall" or m["type"] == stratum.lower()]
        block = {"modes": {}, "paired": {}}
        def row(key, mode):
            task = identities.get(("first_set", key, mode))
            return saved.get(task["key"]) if task else None
        for mode in rt.MODES:
            applicable = mode != "clinical_findings" or stratum == "Diagnosis"
            scheduled = [k for k in ids if ("first_set", k, mode) in identities] if applicable else []
            observations = [item_value(catalog[k], row(k, mode)) for k in scheduled]
            values = [v for v in observations if v is not None]
            block["modes"][mode] = {"applicable": applicable,
                **coverage([row(k, mode) for k in scheduled]),
                "exact_accuracy": average([v["exact"] for v in values]),
                "partial_credit": average([v["partial"] for v in values])}
        for name, left, right in COMPARISONS:
            applicable = left != "clinical_findings" or stratum == "Diagnosis"
            eligible = [k for k in ids if all(("first_set", k, m) in identities for m in (left, right))]
            values = []
            if applicable:
                for key in eligible:
                    l, r = (item_value(catalog[key], row(key, m)) for m in (left, right))
                    if l is not None and r is not None:
                        values.append(100 * (l["exact"] - r["exact"]))
            block["paired"][name] = {"applicable": applicable,
                "expected_pairs": len(eligible) if applicable else 0,
                "scored_pairs": len(values), "value": average(values)}
        result[stratum] = block
    return result


def class_metrics(observations):
    """Columns include an explicit invalid output; it contributes false negatives."""
    matrix = {label: {p: 0 for p in (*rt.LABELS, "invalid")} for label in rt.LABELS}
    for gold, predicted in observations:
        matrix[gold][predicted or "invalid"] += 1
    per_class, covered = {}, []
    for label in rt.LABELS:
        support = sum(matrix[label].values())
        predicted = sum(matrix[g][label] for g in rt.LABELS)
        tp = matrix[label][label]
        precision = ratio(tp, predicted) if predicted else 0.0
        recall = ratio(tp, support)
        f1 = 2 * tp / (support + predicted) if support else None
        per_class[label] = {"precision": precision, "recall": recall, "f1": f1,
                            "support": support, "predicted": predicted}
        if support:
            covered.append(label)
    return {"accuracy": ratio(sum(matrix[l][l] for l in rt.LABELS), len(observations)),
            "macro_f1": average([per_class[l]["f1"] for l in covered]),
            "covered_classes": covered, "per_class": per_class, "confusion_matrix": matrix}


def group_metrics(catalog, rows):
    groups = defaultdict(list)
    for key, meta in catalog.items():
        # Use tuple tags, so a real group ID cannot collide with a standalone ID.
        groups[("group", meta["group_id"]) if meta["group_id"] is not None else ("single", key)].append(key)
    strata = defaultdict(list)
    standalone = 0
    for members in groups.values():
        if len(members) == 1:
            standalone += 1
            continue
        label_count = len({catalog[k]["label"] for k in members})
        evaluable = all(terminal(rows[k]) for k in members)
        correct = evaluable and all(rows[k]["status"] == "success" and
                                   rows[k]["prediction"] == catalog[k]["label"] for k in members)
        for name in ("all", f"labels_{label_count}", f"size_{len(members)}",
                     f"labels_{label_count}_size_{len(members)}"):
            strata[name].append((evaluable, correct))
    result = {}
    for name in {"all", "labels_2", "labels_3", *strata}:
        values = strata[name]
        n = sum(v[0] for v in values)
        correct = sum(v[1] for v in values)
        result[name] = {"expected_groups": len(values), "scored_groups": n,
                        "excluded_incomplete_groups": len(values) - n,
                        "correct_groups": correct, "accuracy": ratio(correct, n)}
    return {"standalone_records": standalone, "strata": result}


def claim_metrics(catalog, identities, saved):
    result = {}
    for mode in ("clinical_image", "clinical_only"):
        scheduled = [k for k in catalog if ("second_set", k, mode) in identities]
        rows = {k: saved.get(identities["second_set", k, mode]["key"]) for k in scheduled}
        observations = [(catalog[k]["label"], r["prediction"] if r["status"] == "success" else None)
                        for k, r in rows.items() if terminal(r)]
        result[mode] = {"purpose": "core" if mode == "clinical_image" else "bias_and_leakage_control",
            **coverage(list(rows.values())), **class_metrics(observations),
            "groups": group_metrics({k: catalog[k] for k in scheduled}, rows)}
    return result


def metric_series(round_report):
    """Only rates/metrics enter round summaries; raw denominators stay per round."""
    rate_names = ("coverage", "technical_failure_rate", "format_failure_rate")
    output = {f"run/{name}": round_report[name] for name in rate_names}
    for s, block in round_report["first_set"].items():
        for m, data in block["modes"].items():
            for name in ("exact_accuracy", "partial_credit", *rate_names):
                output[f"first_set/{s}/{m}/{name}"] = data[name]
        for name, data in block["paired"].items():
            output[f"first_set/{s}/{name}"] = data["value"]
    for mode, block in round_report["second_set"].items():
        for name in ("accuracy", "macro_f1", *rate_names):
            output[f"second_set/{mode}/{name}"] = block[name]
        for label, data in block["per_class"].items():
            for name in ("precision", "recall", "f1"):
                output[f"second_set/{mode}/{label}/{name}"] = data[name]
        for s, data in block["groups"]["strata"].items():
            output[f"second_set/{mode}/groups/{s}"] = data["accuracy"]
    return output


def result_documents(store):
    """Snapshot a validated RunStore while retaining its complete run identity.

    Reading an active writer requires the same run lock as execution. Caller
    must not mutate the store's in-memory spec/rows after validation.
    """
    rt.require(store.sha == rt.fingerprint(store.spec) and
               store.document["identity_sha256"] == store.sha and
               store.document["identity"] == store.spec, "Store identity mismatch")
    return {r: {"identity_sha256": store.sha, "rows": copy.deepcopy(rows)}
            for r, rows in store.rows.items()}


def bound_rows(spec, documents):
    """Retain and validate the envelope used by each persisted results.json."""
    rt.require(isinstance(documents, dict) and
               all(type(r) is int and 1 <= r <= spec["repeats"] for r in documents),
               "Invalid result round")
    rows = {}
    for repeat, document in documents.items():
        rt.require(isinstance(document, dict) and set(document) == {"identity_sha256", "rows"} and
                   document["identity_sha256"] == rt.fingerprint(spec), "Foreign result run identity")
        rows[repeat] = document["rows"]
    return rows


def summarize_run(spec, documents, *, first_set=(), second_set=()):
    """Score one bound run. Does not load files, issue requests or write results.

    documents uses integer round keys and the exact results.json envelope, or
    result_documents(store). Bare rows are rejected. Omitting a round/slot is
    allowed but always reported as incomplete. Never merges runs.
    """
    catalog = scoring_catalog(first_set, second_set)
    rt.validate_spec(spec)
    rows = bound_rows(spec, documents)
    identities = validate_inputs(spec, rows, catalog)
    rounds = {}
    for repeat in range(1, spec["repeats"] + 1):
        saved = rows.get(repeat, {})
        rounds[str(repeat)] = {
            **coverage([saved.get(t["key"]) for t in spec["tasks"]]),
            "first_set": first_set_metrics(catalog["first_set"], identities, saved),
            "second_set": claim_metrics(catalog["second_set"], identities, saved)}
    series = defaultdict(list)
    for repeat, block in rounds.items():
        for name, value in metric_series(block).items():
            series[name].append((int(repeat), value))
    summary = {}
    for name, points in sorted(series.items()):
        values = [v for _, v in points if v is not None]
        summary[name] = {"round_values": {str(r): v for r, v in points},
            "available_rounds": len(values), "expected_rounds": spec["repeats"],
            "mean": average(values),
            "std_sample": statistics.stdev(values) if len(values) > 1 else None,
            "range": max(values) - min(values) if values else None}
    return {"schema": "benchmark-metrics",
            "run_identity_sha256": rt.fingerprint(spec), "results_sha256": rt.fingerprint(documents),
            "scoring_catalog_sha256": rt.fingerprint(catalog),
            "scoring_implementation": implementation_hashes(),
            "complete": all(r["complete"] for r in rounds.values()),
            "rounds": rounds, "summary": summary,
            "limitations": ["Incomplete metrics are provisional; technical and unattempted slots excluded",
                "Terminal refusal/parse/truncation failures remain zero-scored in denominators",
                "Round means are unweighted; inspect per-round coverage before comparing",
            "clinical_findings comparisons apply only to Diagnosis",
            "Claim text-only control is not a measure of visual gain",
            "Terminal responses retain raw_output; successful ones record parse_mode; recovered wrappers are auditable"]}
