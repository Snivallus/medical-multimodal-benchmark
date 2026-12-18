"""Track private first-set screening against the original intake. Not G1 approval."""
from collections import Counter
import hashlib
import json

if __package__:
    from .v6_inventory import OUT, require
    from .v6_scope import allocation
else:
    from v6_inventory import OUT, require
    from v6_scope import allocation


def progress(work):
    intake = [json.loads(s) for s in (work / "intake/cases.jsonl").read_bytes().splitlines()]
    by_id = {row["case_idx"]: row for row in intake}
    require(len(by_id) == len(intake), "Duplicate case index")
    done = {i: "fixed_exclusion" for i, row in by_id.items() if row["state"] == "excluded"}
    for file in sorted((work / "reviews").glob("*.json")):
        review = json.loads(file.read_bytes())
        idx = review["case_idx"]
        require(idx in by_id and idx not in done, f"Unexpected or repeated review {idx}")
        source = by_id[idx]
        require(review["source_url"] == source["url"], f"URL mismatch {idx}")
        require(Counter(x["sha256"] for x in review["images"]) == Counter(source["sha256"]),
                f"Missing image disposition {idx}")
        require(all(x["role"] and x["reason"] for x in review["images"]), f"Image audit {idx}")
        if review["state"] == "candidate":
            item = review["item"]
            require(item["type"] in ("finding", "diagnosis"), f"Unknown type {idx}")
            opts = item["options"]
            require(set(opts) == set("ABCDE") and len({x.strip() for x in opts.values() if x.strip()}) == 5,
                    f"Options {idx}")
            ids = set(item["correct_ids"])
            require(ids <= opts.keys() and 1 <= len(ids) <= 3 and len(item["correct_ids"]) == len(ids),
                    f"Answer {idx}")
            require(review["blind_reviews"] and set(review["blind_reviews"][-1]["selected"]) == ids,
                    f"Unresolved blind review {idx}")
            require(item["stem"] and any(x["role"] == "patient" for x in review["images"]),
                    f"Missing stem or patient image {idx}")
            for image in review["images"]:
                if image["role"] not in {"patient", "supplement"}:
                    continue
                path = (work / "candidate" / image["file"]).resolve()
                require(path.is_relative_to((work / "candidate").resolve()), "Invalid candidate path")
                require(hashlib.sha256(path.read_bytes()).hexdigest() == image["output_sha256"],
                        f"Image hash mismatch {idx}")
        else:
            require(review["state"] == "excluded" and review["reason"], f"Missing exclusion {idx}")
        done[idx] = review["state"]
    extra = {}
    selection = allocation(work, done, Counter(done.values())["candidate"])
    if selection is None:
        pending = [r for r in intake if r["case_idx"] not in done]
    else:
        require(len(intake) == len(done)+len(selection["pending"])+sum(selection["counts"].values()),
                "Scope ledger does not close")
        pending = [by_id[i] for i in selection["pending"]]
        extra = dict(selection["counts"], target_cases=selection["target"],
                     cases_to_target=selection["remaining"])
    return dict(total=len(intake), **Counter(done.values()), **extra, pending=len(pending),
                pending_images=sum(len(r["images"]) for r in pending),
                next_case=pending[0]["case_idx"] if pending else None)


if __name__ == "__main__":
    print(json.dumps(progress(OUT.parent), indent=2))
