"""Local-only visual triage. The review grids are never used as benchmark images."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations

from PIL import Image, ImageDraw, ImageOps

if __package__:
    from .v6_inventory import CACHE, OUT, ROOT, require, rows_bytes
else:
    from v6_inventory import CACHE, OUT, ROOT, require, rows_bytes

SCREEN = OUT.parent / "screen"
SOURCE = CACHE / "iiyi_dataset-main/iiyi_dataset/results/images"


def pending():
    for line in (OUT / "cases.jsonl").read_bytes().splitlines():
        row = json.loads(line)
        if row["state"] == "excluded" or row["case_idx"] == 1886:
            continue
        for name, sha in zip(row["images"], row["sha256"], strict=True):
            yield dict(case_idx=row["case_idx"], path=name, sha256=sha,
                       shared=sha in row["shared_hashes"])


def grid(entries, path, side, cols):
    # A contact sheet is a viewing aid only. Never overwrite the source.
    canvas = Image.new("RGB", (cols*side, ((len(entries)+cols-1)//cols)*(side+14)), "#252733")
    draw = ImageDraw.Draw(canvas)
    for pos, entry in enumerate(entries):
        x, y = pos % cols * side, pos // cols * (side+14)
        src = SOURCE / entry["path"]
        require(hashlib.sha256(src.read_bytes()).hexdigest() == entry["sha256"], str(src))
        with Image.open(src) as im:
            thumb = ImageOps.contain(im.convert("RGB"), (side-2, side-2))
            canvas.paste(thumb, (x+(side-thumb.width)//2, y+(side-thumb.height)//2))
        draw.text((x+2, y+side), f"{pos:02d}    {entry['case_idx']}" + (" *" if entry["shared"] else ""),
                  fill="white")
    canvas.save(path, quality=93)


def make_grids():
    SCREEN.mkdir(parents=True, exist_ok=True)
    queue = list(pending())
    (SCREEN / "queue.jsonl").write_bytes(rows_bytes(queue))
    for start in range(0, len(queue), 100):
        grid(queue[start:start+100], SCREEN / f"grid{start//100:02d}.jpg", 128, 10)
        print(start//100, flush=True)


def signature(im):
    # Gradients in both directions tolerate small compression and scale changes.
    small = im.convert("L").resize((17, 17), Image.Resampling.LANCZOS)
    px = small.tobytes()
    bits = 0
    for y in range(16):
        for x in range(16):
            i = 17*y + x
            bits = bits*4 + 2*(px[i] < px[i+1]) + (px[i] < px[i+17])
    return bits, small.resize((12, 12)).tobytes()


def comparison_queue():
    entries = list(pending())
    # Include the pilot itself so it cannot slip past the duplicate search.
    pilot = next(r for r in map(json.loads, (OUT / "cases.jsonl").read_bytes().splitlines())
                 if r["case_idx"] == 1886)
    entries.extend(dict(case_idx=1886, path=name, sha256=h, shared=h in pilot["shared_hashes"])
                   for name, h in zip(pilot["images"], pilot["sha256"], strict=True))
    return entries


def similar():
    entries = comparison_queue()
    # Also check against legacy exclusions and within posts.
    for r in map(json.loads, (OUT / "cases.jsonl").read_bytes().splitlines()):
        if r["state"] == "excluded":
            entries.extend(dict(case_idx=r["case_idx"], path=name, sha256=h, shared=False)
                           for name, h in zip(r["images"], r["sha256"], strict=True))
    features, pairs = [], []
    for i, row in enumerate(entries):
        path = SOURCE / row["path"]
        require(hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"], str(path))
        with Image.open(path) as im:
            sig, low = signature(im)
            rgb = im.convert("RGB")
            pixels = (rgb.size, hashlib.sha256(rgb.tobytes()).digest())
        for j, (other, thumb, decoded) in enumerate(features):
            distance = (sig ^ other).bit_count()
            if distance > 64:
                continue
            error = sum(abs(a-b) for a,b in zip(low, thumb)) / len(low)
            if error <= 10:
                kind = ("file" if entries[j]["sha256"] == row["sha256"] else
                        "pixels" if decoded == pixels else "near")
                pairs.append(dict(left=entries[j]["path"], right=row["path"],
                                  a=entries[j]["case_idx"], b=row["case_idx"],
                                  kind=kind, bits=distance, mae=round(error, 2)))
        features.append((sig, low, pixels))
    (SCREEN / "matches.jsonl").write_bytes(rows_bytes(pairs))
    print(Counter((p["kind"], p["a"] == p["b"]) for p in pairs))


def histories():
    # Rewritten text can suggest additional pairs, never establish patient identity.
    cases = json.loads((SOURCE.parent / "case_with_images.json").read_bytes())["cases"]
    index, sizes, overlap = defaultdict(list), {}, Counter()
    for case in cases:
        s = "".join(c for c in (case["现病史"] or "") if c.isalnum())
        grams = {s[i:i+4] for i in range(len(s)-3)}
        if len(grams) < 30:
            continue
        sizes[case["case_idx"]] = len(grams)
        for gram in grams:
            index[gram].append(case["case_idx"])
    for owners in index.values():
        overlap.update(combinations(owners, 2))
    for (a, b), n in sorted(overlap.items()):
        score = 2*n/(sizes[a]+sizes[b])
        if score >= 0.65:
            yield dict(a=a, b=b, dice=round(score, 4))


def summarize():
    queue = list(pending())
    require(rows_bytes(queue) == (SCREEN / "queue.jsonl").read_bytes() and
            hashlib.sha256(rows_bytes(queue)).hexdigest() ==
            "73b8e9dc4ffcb35cd57e455ed3677f7a77c79426c57f8a1d93a4f5c1b12f6536",
            "Unexpected sheet order")
    lines = (SCREEN / "ratings.txt").read_text("ascii").splitlines()
    require(len(lines) == (len(queue)+99)//100, "Missing sheets")
    for n, line in enumerate(lines):
        codes = "".join(line.split())
        require(len(codes) == len(queue[n*100:n*100+100]) and set(codes) <= set("HPERMLUQSWTG"),
                f"Invalid ratings for sheet {n}")
        for pos, code in enumerate(codes):
            queue[100*n+pos].update(code=code, sheet=n, cell=pos)

    match_data = (SCREEN / "matches.jsonl").read_bytes()
    require(hashlib.sha256(match_data).hexdigest() ==
            "a8a1ffbf6bb5b27cbf3bf19b3b63974952991843a1da22b622534b4145bb1608",
            "Match set changed, recheck before using the review")
    matches = list(map(json.loads, match_data.splitlines()))
    leads = list(histories())
    (SCREEN / "history_pairs.jsonl").write_bytes(rows_bytes(leads))
    flags, by_case = defaultdict(set), defaultdict(list)
    # Manual second pass. These are local notes, never a release decision.
    notes = {}
    for note in map(json.loads, (SCREEN / "checks.jsonl").read_bytes().splitlines()):
        idx = note["case_idx"]
        require(idx not in notes and note["reason"], "Invalid second pass")
        notes[idx] = note
        if note["flag"]:
            flags[idx].add(note["flag"])
    dimensions = {r["path"].split("/images/", 1)[1]: (r["width"], r["height"])
                  for r in map(json.loads, (OUT / "files.jsonl").read_bytes().splitlines())
                  if "/images/" in r["path"] and "width" in r}
    for pair in matches + leads:
        for idx in (pair["a"], pair["b"]):
            prefix = "within_" if pair["a"] == pair["b"] else "cross_"
            flags[idx].add(prefix + pair.get("kind", "history"))
    for entry in queue:
        idx = entry["case_idx"]
        by_case[idx].append(entry)
        entry["size"] = dimensions[entry["path"]]
        if entry["code"] in "HP" and min(entry["size"]) < 256:
            flags[idx].add("small_review")
        if entry["code"] in "LW":
            flags[idx].add("caption_or_overlay")
        if entry["code"] == "S":
            flags[idx].add("sensitive")
        if entry["shared"]:
            require("cross_file" in flags[idx], "Missing shared file")
    audit = ROOT / "handoff/v6/audits/screen_exclusions.jsonl"
    exclusions = {}
    for record in map(json.loads, audit.read_bytes().splitlines()):
        idx = record["case_idx"]
        require(idx not in exclusions and record["state"] == "excluded"
                and record["supplementary"] is False, "Invalid exclusion audit")
        exclusions[idx] = record
    cases, priority = [], []
    for row in map(json.loads, (OUT / "cases.jsonl").read_bytes().splitlines()):
        idx = row["case_idx"]
        images = by_case[idx]
        picks = [e for e in images if e["code"] in "HP"]
        if row["state"] == "excluded":
            route = "legacy_excluded"
        elif idx == 1886:
            require(not flags[idx], "Reopen pilot review")
            route = "pilot"
        elif idx in exclusions:
            review = exclusions.pop(idx)
            require(row["url"] == review["source_url"] and
                    row["sha256"] == [x["sha256"] for x in review["images"]],
                    f"Exclusion mismatch {idx}")
            route = review["reason"]
        elif flags[idx]:
            route = "hold"
        elif picks:
            route = "priority"
            priority.extend(picks)
        else:
            route = "recheck"
        cases.append(dict(case_idx=idx, url=row["url"], route=route, check=notes.get(idx),
                          flags=sorted(flags[idx]), images=images))
    require(not exclusions and len(cases) == len({r["case_idx"] for r in cases}) == 2395 and
            len(by_case) == len(cases) and notes.keys() <= by_case.keys(), "Case mismatch")
    for name, records in (("triage", cases), ("priority", priority)):
        (SCREEN / f"{name}.jsonl").write_bytes(rows_bytes(records))
    print(Counter(r["route"] for r in cases), len(priority), "priority images")
    print(Counter(f for r in cases for f in r["flags"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", choices=["grids", "similar", "summarize"])
    args = parser.parse_args()
    SCREEN.mkdir(parents=True, exist_ok=True)
    {"grids": make_grids, "similar": similar, "summarize": summarize}[args.task]()
