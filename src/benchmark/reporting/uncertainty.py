"""Seeded case/group bootstrap and source-reuse sensitivity. Offline analysis only.

Accept the same bound results as the metrics module; never issue model requests. Round
means describe repeat variation. Bootstrap draws independent cases or complete
contrast units, retaining all rounds, rather than resampling individual calls.
"""

from collections import Counter, defaultdict
from pathlib import Path
import random
import sys
import types

from benchmark.reporting import metrics as m
from benchmark.data import prepare as rt


DEFAULT_SAMPLES = 10_000
DEFAULT_SEED = 20261218


def analysis_implementation():
    """Stable structural loaded-code fingerprint, independent of file locations."""
    def value(x):
        if isinstance(x, types.CodeType):
            return {name: value(getattr(x, name)) for name in (
                "co_code", "co_consts", "co_names", "co_varnames", "co_freevars", "co_cellvars",
                "co_flags", "co_argcount", "co_posonlyargcount", "co_kwonlyargcount",
                "co_stacksize", "co_exceptiontable")}
        if isinstance(x, bytes):
            return {"bytes": x.hex()}
        if isinstance(x, tuple):
            return [value(v) for v in x]
        if isinstance(x, frozenset):
            return {"frozenset": sorted((value(v) for v in x), key=rt.canonical)}
        if isinstance(x, slice):
            return {"slice": [value(x.start), value(x.stop), value(x.step)]}
        return x
    definitions = {}
    for name, fn in vars(sys.modules[__name__]).items():
        if isinstance(fn, types.FunctionType) and fn.__module__ == __name__:
            definitions[name] = [value(fn.__code__), fn.__defaults__, fn.__kwdefaults__]
        elif name.isupper():
            definitions[name] = fn
    return {**m.implementation_hashes(),
            "@code/" + Path(__file__).name: rt.sha256(Path(__file__).read_bytes()),
            "@loaded/" + Path(__file__).name: rt.fingerprint(definitions)}


def percentile(sorted_values, probability):
    """Linear interpolation at (n-1)*p (type 7 empirical quantile)."""
    if not sorted_values:
        return None
    position = (len(sorted_values) - 1) * probability
    low = int(position)
    high = min(low + 1, len(sorted_values) - 1)
    return sorted_values[low] + (position - low) * (sorted_values[high] - sorted_values[low])


def interval(point, draws, samples):
    values = sorted(v for v in draws if v is not None)
    return {"estimate": point, "ci95": [percentile(values, .025), percentile(values, .975)],
            "valid_resamples": len(values), "undefined_resamples": samples - len(values)}


def generator(seed, stream):
    # Stable streams avoid dependence on dictionary ordering or missing modes.
    return random.Random(int(rt.fingerprint([seed, stream]), 16))


def case_interval(values, *, samples, seed, stream):
    """One scalar per eligible case; repeats have already been averaged."""
    if not values:
        return interval(None, [], samples)
    rng = generator(seed, stream)
    draws = [sum(values[rng.randrange(len(values))] for _ in values) / len(values)
             for _ in range(samples)]
    return interval(m.average(values), draws, samples)


def first_set_intervals(catalog, identities, rows, repeats, samples, seed):
    output = {}
    for stratum in m.STRATA:
        ids = sorted((k for k, meta in catalog.items() if stratum == "Overall" or
                      meta["type"] == stratum.lower()), key=lambda k: catalog[k]["source"])
        block = {}
        for metric, left, right in (("clinical_image_exact_accuracy", "clinical_image", None),
                                    *m.COMPARISONS):
            applicable = left != "clinical_findings" or stratum == "Diagnosis"
            modes = (left,) if right is None else (left, right)
            scheduled = [k for k in ids if applicable and
                         all(("first_set", k, mode) in identities for mode in modes)]
            cases, counts = [], []
            for key in scheduled:
                values = []
                for repeat in range(1, repeats + 1):
                    group = [m.item_value(catalog[key], rows.get(repeat, {}).get(
                        identities["first_set", key, mode]["key"])) for mode in modes]
                    if all(v is not None for v in group):
                        values.append(group[0]["exact"] if right is None else
                                      100 * (group[0]["exact"] - group[1]["exact"]))
                if values:
                    cases.append(m.average(values))
                    counts.append(len(values))
            block[metric] = {"applicable": applicable,
                "unit": "fraction" if right is None else "percentage_points",
                "scheduled_cases": len(scheduled), "eligible_cases": len(cases),
                "cases_without_usable_rounds": len(scheduled) - len(cases),
                "expected_case_rounds": len(scheduled) * repeats,
                "usable_case_rounds": sum(counts),
                "usable_rounds_per_case_distribution": dict(sorted(Counter(counts).items())),
                **case_interval(cases, samples=samples, seed=seed, stream=["first_set", stratum, metric])}
        output[stratum] = block
    return output


def contrast_units(catalog):
    groups = defaultdict(list)
    for key, meta in sorted(catalog.items()):
        tag = ("group", meta["group_id"]) if meta["group_id"] is not None else ("single", key)
        groups[tag].append(key)
    return [groups[tag] for tag in sorted(groups)]


def group_strata(catalog, members):
    if len(members) == 1:
        return ()
    labels, size = len({catalog[k]["label"] for k in members}), len(members)
    return ("all", f"labels_{labels}", f"size_{size}", f"labels_{labels}_size_{size}")


def claim_vectors(catalog, units, identities, rows, repeats, mode):
    """Precompute round confusion matrices and whole-group denominators per unit."""
    strata = sorted({"all", "labels_2", "labels_3"} |
                    {s for unit in units for s in group_strata(catalog, unit)})
    vectors = []
    for members in units:
        unit = []
        for repeat in range(1, repeats + 1):
            vector = [0] * (12 + 2 * len(strata))
            saved = {k: rows.get(repeat, {}).get(identities["second_set", k, mode]["key"])
                     for k in members}
            for key, row in saved.items():
                if m.terminal(row):
                    gold = rt.LABELS.index(catalog[key]["label"])
                    pred = rt.LABELS.index(row["prediction"]) if row["status"] == "success" else 3
                    vector[gold * 4 + pred] += 1
            if len(members) > 1 and all(m.terminal(row) for row in saved.values()):
                correct = int(all(row["status"] == "success" and row["prediction"] == catalog[k]["label"]
                                  for k, row in saved.items()))
                for name in group_strata(catalog, members):
                    offset = 12 + 2 * strata.index(name)
                    vector[offset:offset + 2] = [1, correct]
            unit.append(vector)
        vectors.append(unit)
    return strata, vectors


def weighted_claim_metrics(vectors, weights, strata, repeats):
    """Average round metrics after retaining multiplicity of every sampled unit."""
    series = defaultdict(list)
    for repeat in range(repeats):
        total = [0] * (12 + 2 * len(strata))
        for unit, weight in zip(vectors, weights):
            if weight:
                total = [a + weight * b for a, b in zip(total, unit[repeat])]
        n = sum(total[:12])
        series["accuracy"].append(m.ratio(sum(total[i * 4 + i] for i in range(3)), n))
        f1 = []
        for i in range(3):
            support = sum(total[i * 4:i * 4 + 4])
            predicted = sum(total[g * 4 + i] for g in range(3))
            if support:
                f1.append(2 * total[i * 4 + i] / (support + predicted))
        series["macro_f1"].append(m.average(f1))
        for i, name in enumerate(strata):
            count, correct = total[12 + 2 * i:14 + 2 * i]
            series["groups/" + name].append(m.ratio(correct, count))
    return {name: m.average([v for v in values if v is not None]) for name, values in series.items()}


def claim_intervals(catalog, identities, rows, repeats, samples, seed):
    output = {}
    for mode in ("clinical_image", "clinical_only"):
        scheduled = {k: meta for k, meta in catalog.items() if ("second_set", k, mode) in identities}
        units = contrast_units(scheduled)
        strata, vectors = claim_vectors(scheduled, units, identities, rows, repeats, mode)
        point = weighted_claim_metrics(vectors, [1] * len(units), strata, repeats)
        distributions = {name: [] for name in point}
        rng = generator(seed, ["second_set", mode])
        if units:
            for _ in range(samples):
                weights = [0] * len(units)
                for _ in units:
                    weights[rng.randrange(len(units))] += 1
                for name, value in weighted_claim_metrics(vectors, weights, strata, repeats).items():
                    distributions[name].append(value)
        output[mode] = {"purpose": "core" if mode == "clinical_image" else "bias_and_leakage_control",
            "resampling_units": len(units), "contrast_groups": sum(len(u) > 1 for u in units),
            "standalone_units": sum(len(u) == 1 for u in units),
            "metrics": {name: interval(value, distributions[name], samples) for name, value in point.items()}}
    return output


def reuse_report(catalog, identities, rows, repeats):
    """Role counts and cross-role links; remove entire affected units for sensitivity."""
    units = contrast_units(catalog)
    counts = {role: Counter(meta[field] for meta in catalog.values()) for role, field in
              (("text", "text_source"), ("image", "image_source"))}
    counts["combined"] = counts["text"] + counts["image"]
    links = defaultdict(set)
    for index, members in enumerate(units):
        for key in members:
            for field in ("text_source", "image_source"):
                links[catalog[key][field]].add(index)
    parents = list(range(len(units)))
    def root(i):
        while parents[i] != i:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i
    for indices in links.values():
        ordered = sorted(indices)
        for i in ordered[1:]:
            parents[root(i)] = root(ordered[0])
    role_stats = {role: {"counts_by_source": dict(sorted(values.items())),
        "used_sources": len(values), "max_uses": max(values.values(), default=0),
        "uses_distribution": dict(sorted(Counter(values.values()).items()))} for role, values in counts.items()}
    scenarios = {}
    for role, values in counts.items():
        maximum = max(values.values(), default=0)
        selected = sorted(k for k, count in values.items() if count == maximum) if maximum > 1 else []
        removed = set().union(*(links[k] for k in selected)) if selected else set()
        remaining = {k: catalog[k] for i, unit in enumerate(units) if i not in removed for k in unit}
        modes = {}
        if selected:
            for mode in ("clinical_image", "clinical_only"):
                if not any(("second_set", k, mode) in identities for k in catalog):
                    continue
                strata, vectors = claim_vectors(catalog, units, identities, rows, repeats, mode)
                before = weighted_claim_metrics(vectors, [1] * len(units), strata, repeats)
                after = weighted_claim_metrics(vectors, [int(i not in removed) for i in range(len(units))],
                                                  strata, repeats)
                modes[mode] = {"before": before, "after": after,
                    "delta": {k: after[k] - before[k] if after[k] is not None and before[k] is not None else None
                              for k in before}}
        scenarios["remove_all_tied_max_" + role] = {
            "status": "computed" if selected and remaining else
                      "no_remaining_units" if selected else "not_applicable_no_repeated_source",
            "removed_sources": selected, "removed_units": len(removed),
            "remaining_units": len(units) - len(removed), "remaining_records": len(remaining),
            "remaining_contrast_groups": sum(len(unit) > 1 for i, unit in enumerate(units) if i not in removed),
            "remaining_labels": dict(Counter(meta["label"] for meta in remaining.values())), "metrics": modes}
    return {"source_union_denominator": len(links), "analysis_units": len(units),
        "role_reuse": role_stats,
        "cross_unit_shared_sources": {k: sorted(indices) for k, indices in sorted(links.items()) if len(indices) > 1},
        "component_unit_sizes": sorted(Counter(root(i) for i in range(len(units))).values(), reverse=True),
        "sensitivity": scenarios,
        "policy": "Predeclared tied-maximum removal by role; delete whole units touched in either role. "
                  "No effect-size CI or model-based source selection. Counts describe the scoring catalog, not upstream coverage."}


def analyze_run(spec, documents, *, first_set=(), second_set=(), samples=DEFAULT_SAMPLES, seed=DEFAULT_SEED):
    """Return 95% percentile intervals and structural reuse sensitivity for a bound run.

    Undefined draws (e.g. only standalone groups sampled) are counted explicitly.
    Intervals with missing calls remain provisional; no result is imputed.
    """
    rt.require(type(samples) is int and samples > 0, "samples must be a positive integer")
    rt.require(type(seed) is int and seed >= 0, "seed must be a nonnegative integer")
    first_set, second_set = list(first_set), list(second_set)
    base = m.summarize_run(spec, documents, first_set=first_set, second_set=second_set)
    catalog = m.scoring_catalog(first_set, second_set)
    rows = m.bound_rows(spec, documents)
    identities = m.validate_inputs(spec, rows, catalog)
    settings = {"samples": samples, "seed": seed, "confidence": .95, "quantile": "linear_type_7",
                "rng": "python.random.Random/MT19937", "python_version": sys.version.split()[0],
                "case_estimand": "equal-case mean of available round scores / same-round paired differences",
                "claim_estimand": "equal-round mean of record metrics and equal-group accuracy",
                "missing_policy": "no imputation; exclude missing calls, whole incomplete groups per round"}
    implementation = analysis_implementation()
    return {"schema": "benchmark-uncertainty", "settings": settings,
        "analysis_identity_sha256": rt.fingerprint([base["run_identity_sha256"], base["results_sha256"],
                                                    settings, implementation]),
        "run_identity_sha256": base["run_identity_sha256"], "results_sha256": base["results_sha256"],
        "implementation": implementation, "complete": base["complete"], "point_report": base,
        "first_set": first_set_intervals(catalog["first_set"], identities, rows, spec["repeats"], samples, seed),
        "second_set": claim_intervals(catalog["second_set"], identities, rows, spec["repeats"], samples, seed),
        "source_reuse": reuse_report(catalog["second_set"], identities, rows, spec["repeats"]),
        "limitations": ["Incomplete results and conditional intervals are provisional, not a complete evaluation",
            "First-set case means may differ from equal-round point summaries under unequal coverage",
            "All rounds remain attached to each sampled case or group; repeats are not independent cases",
            "Missing true classes in a draw are N/A and excluded from its Macro-F1",
            "Undefined draws are omitted from percentile limits; inspect their count, especially for small samples",
            "Shared sources across groups can narrow group-bootstrap intervals; group draws do not resolve this",
            "Reuse sensitivity deletes whole affected units, changes case mix and is descriptive, not causal",
            "Tracked source keys cannot establish independence of institution, device or publication style"]}
