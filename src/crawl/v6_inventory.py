"""Verify the local iiyi archive and build a private, immutable intake ledger."""
import collections
import hashlib
import io
import json
from pathlib import Path
import re
import subprocess
import zipfile

from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / ".tmp"
OUT = CACHE / "v6_build" / "intake"
REV = "7b52c56ea751ebd69074dfb9355e285d71f4c4c4"
BASE = "12ebbdc3ab4b576fa77ee485510c6272eb26e653"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def key(url):
    match = re.fullmatch(
        r"https?://(?:m\.iiyi\.com/bl/d-(\d+)|bingli\.iiyi\.com/show/(\d+)-1)\.html(?:[?#].*)?",
        url,
    )
    require(match, "Unrecognized source URL")
    return match[1] or match[2]


def rows_bytes(rows):
    return "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n"
                   for row in rows).encode()


def run():
    archive = CACHE / "iiyi_dataset-main.zip"
    source = CACHE / "iiyi_dataset-main" / "iiyi_dataset" / "results"
    with archive.open("rb") as stream:
        sha = hashlib.file_digest(stream, "sha256").hexdigest()
    files = {}
    with zipfile.ZipFile(archive) as z:
        require(z.comment.decode() == REV, "Unexpected upstream revision")
        for entry in sorted(z.infolist(), key=lambda e: e.filename):
            if entry.is_dir():
                continue
            relative = Path(entry.filename).relative_to("iiyi_dataset-main")
            path = (source.parent / relative).resolve()
            require(path.is_relative_to(source.parent.resolve()),
                    "Unexpected archive member")
            data = path.read_bytes()
            require(data == z.read(entry), f"ZIP mismatch: {entry.filename}")
            require(path not in files, "Duplicate archive member")
            rec = dict(path=entry.filename, size=len(data),
                       sha256=hashlib.sha256(data).hexdigest())
            if (source / "images") in path.parents:
                with Image.open(io.BytesIO(data)) as im:
                    im.load()
                    rec.update(width=im.width, height=im.height, format=im.format,
                               frames=getattr(im, "n_frames", 1), exif=bool(im.getexif()))
            files[path] = rec

    def git(*args):
        return subprocess.check_output(["git", *args], cwd=ROOT).decode()

    require(git("rev-parse", "benchmark-v5^{commit}").strip() == BASE, "Wrong v5 tag")
    old = list(map(json.loads, git("show", "benchmark-v5:data/benchmark/items.jsonl").splitlines()))
    legacy = {key(v["source_url"]): v for v in old}
    require(len(legacy) == len(old) == 100, "Invalid v5 source set")
    cases = json.loads((source / "case_with_images.json").read_bytes())["cases"]
    require(len(cases) == len({key(c["url"]) for c in cases}) == 2395, "Check source URLs")
    require(len({c["case_idx"] for c in cases}) == len(cases), "Duplicate upstream ID")
    require(legacy.keys() <= {key(c["url"]) for c in cases}, "Missing v5 source")
    images = source / "images"
    paths = [p for c in cases for p in c["images"]]
    require(len(paths) == len(set(paths)) == 4334 and
            set(paths) == {p.relative_to(images).as_posix() for p in images.rglob("*") if p.is_file()},
            "Missing, repeated or extra image paths")
    owners = collections.defaultdict(set)
    rows, removed = [], []
    for c in cases:
        idx, uid = c["case_idx"], key(c["url"])
        v = legacy.get(uid)
        skip = bool(v and v["status"] == "pilot_quality_limited")
        if skip:
            removed.append(v["case_id"])
        hashes = []
        for name in c["images"]:
            info = files[images / name]
            require("width" in info, "Image was not decoded")
            owners[info["sha256"]].add(idx)
            hashes.append(info["sha256"])
        rows.append(dict(case_idx=idx, source_key=uid, url=c["url"], images=c["images"],
                         sha256=hashes, v5_item=v and v["item_id"], v5_case=v and v["case_id"],
                         state="excluded" if skip else "pending_visual_review",
                         reason="legacy_quality_limited_removed" if skip else None,
                         supplementary=False if skip else None))
    require(sorted(removed) == [13, 77, 84, 150, 239, 248, 342], "Fixed exclusions changed")
    shared = {h: sorted(ids) for h, ids in owners.items() if len(ids) > 1}
    for row in rows:
        row["shared_hashes"] = sorted(set(row["sha256"]) & shared.keys())
    manifest = rows_bytes(files.values())
    summary = dict(upstream="https://github.com/Snivallus/iiyi_dataset", revision=REV,
                   archive=archive.name, archive_bytes=archive.stat().st_size, archive_sha256=sha,
                   file_count=len(files), unpacked_bytes=sum(r["size"] for r in files.values()),
                   manifest_sha256=hashlib.sha256(manifest).hexdigest(), cases=len(rows),
                   v5_matches=len(legacy), legacy_excluded=len(removed), pending=len(rows)-len(removed),
                   images=len(paths), unique_hashes=len(owners), shared_hashes=len(shared),
                   affected_cases=sum(bool(r["shared_hashes"]) for r in rows),
                   pending_images=sum(len(r["images"]) for r in rows if not r["reason"]))
    OUT.mkdir(parents=True, exist_ok=True)
    for name, data in {"files.jsonl": manifest, "cases.jsonl": rows_bytes(rows),
                       "shared.jsonl": rows_bytes(dict(sha256=h, cases=ids) for h, ids in shared.items()),
                       "summary.json": (json.dumps(summary, indent=2)+"\n").encode()}.items():
        target = OUT / name
        if target.exists():
            require(target.read_bytes() == data, f"Existing intake differs: {name}")
        else:
            target.write_bytes(data)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    run()
