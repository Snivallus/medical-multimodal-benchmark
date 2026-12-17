"""Apply the owner's first-set size and source-selection decision."""
from collections import Counter
import hashlib
import json

if __package__:
    from .v6_inventory import require, rows_bytes
else:
    from v6_inventory import require, rows_bytes


def settings(work):
    file = work / "scope.json"
    if not file.exists():
        return None
    scope = json.loads(file.read_bytes())
    require(scope["target_cases"] == 256 and scope["active_routes"] == ["priority"]
            and set(scope["withdrawn_routes"]) == {"recheck", "hold"}, "Invalid revised scope")
    triage = work / "screen/triage.jsonl"
    require(hashlib.sha256(triage.read_bytes()).hexdigest() == scope["triage_sha256"],
            "Screening snapshot changed")
    return scope


def allocation(work, done, candidates):
    """Return only first-set work and administrative dispositions for untouched sources."""
    scope = settings(work)
    if scope is None:
        return None
    rows = list(map(json.loads, (work / "screen/triage.jsonl").read_bytes().splitlines()))
    require(len(rows) == len({x["case_idx"] for x in rows}), "Repeated triage ID")
    by_id = {x["case_idx"]: x for x in rows}
    require(set(done) <= by_id.keys(), "Unknown source in review ledger")
    require(candidates <= scope["target_cases"], "First-set target exceeded, review selection")
    pending, dispositions = [], []
    for row in rows:
        idx = row["case_idx"]
        if idx in done:
            continue
        route = row["route"]
        if route in scope["withdrawn_routes"]:
            state = "not_reviewed_budget"
        else:
            require(route in scope["active_routes"], "Unaccounted source")
            if candidates < scope["target_cases"]:
                pending.append(idx)
                continue
            state = "reserved_for_second_set"
        dispositions.append(dict(case_idx=idx, source_url=row["url"], state=state,
                                 medically_reviewed=False, supplementary_qualified=False,
                                 reason="owner_scope_change"))
    return dict(target=scope["target_cases"], remaining=scope["target_cases"]-candidates,
                pending=pending, dispositions=dispositions,
                counts=Counter(x["state"] for x in dispositions))


def write_ledger(work, done, candidates):
    selection = allocation(work, done, candidates)
    if selection is not None:
        output = work / "scope_ledger.jsonl"
        data = rows_bytes(selection["dispositions"])
        if not output.exists() or output.read_bytes() != data:
            tmp = output.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(output)
    return selection
