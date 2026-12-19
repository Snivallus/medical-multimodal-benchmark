"""Lossless full-coverage viewing tiles for images exceeding display limits.

The formal image is never modified. Every pixel is retained in disjoint pure
crops; verification compares each tile to its exact source rectangle and
checks complete coverage. There is no resizing, masking or generated content.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path

from PIL import Image

MAX_TILE_BYTES = 1_450_000


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def create_preview(source):
    source = Path(source).resolve()
    blinded = source.parent.parent
    if source.parent.name != "images":
        raise ValueError("Expected a blinded source image")
    source_sha = digest(source.read_bytes())
    target = blinded / "previews" / source_sha
    manifest_path = target / "preview_manifest.json"
    if manifest_path.exists():
        return verify_preview(blinded, source, manifest_path)
    target.mkdir(parents=True)
    with Image.open(source) as opened:
        image = opened.convert("RGB")
    width, height = image.size
    tiles = []

    def save_box(box, name):
        tile = image.crop(box)
        stream = io.BytesIO()
        tile.save(stream, format="PNG", compress_level=6)
        raw = stream.getvalue()
        if len(raw) > MAX_TILE_BYTES:
            axis = 0 if box[2] - box[0] >= box[3] - box[1] else 1
            middle = (box[axis] + box[axis + 2]) // 2
            if middle == box[axis]:
                raise ValueError("Cannot fit even a one-pixel crop in the display budget")
            first, second = list(box), list(box)
            first[axis + 2], second[axis] = middle, middle
            save_box(first, name + "a")
            save_box(second, name + "b")
            return
        path = target / (name + ".png")
        path.write_bytes(raw)
        tiles.append({"file": path.relative_to(blinded).as_posix(), "box": box,
                      "sha256": digest(raw), "bytes": len(raw)})

    for y in range(4):
        for x in range(3):
            box = [x * width // 3, y * height // 4, (x + 1) * width // 3, (y + 1) * height // 4]
            if box[0] == box[2] or box[1] == box[3]:
                continue
            save_box(box, f"tile-{y + 1}-{x + 1}")
    value = {"source_file": source.relative_to(blinded).as_posix(), "source_sha256": source_sha,
             "source_size": [width, height], "source_rgb_sha256": digest(image.tobytes()),
             "method": "lossless_full_coverage_crop_tiles_no_resizing", "tiles": tiles}
    manifest_path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return verify_preview(blinded, source, manifest_path)


def verify_preview(blinded, source, manifest_path):
    blinded, source, manifest_path = map(lambda p: Path(p).resolve(), (blinded, source, manifest_path))
    value = json.loads(manifest_path.read_bytes())
    if (value["source_sha256"] != digest(source.read_bytes()) or
            value["source_file"] != source.relative_to(blinded).as_posix() or
            value.get("method") != "lossless_full_coverage_crop_tiles_no_resizing"):
        raise ValueError("Preview/source byte binding changed")
    with Image.open(source) as opened:
        image = opened.convert("RGB")
    width, height = image.size
    if value["source_size"] != [width, height] or value["source_rgb_sha256"] != digest(image.tobytes()):
        raise ValueError("Preview source pixels changed")
    boxes, area, files, pixel_hashes = [], 0, [], []
    for tile in value["tiles"]:
        box = tile["box"]
        if (len(box) != 4 or any(type(v) is not int for v in box) or
                not (0 <= box[0] < box[2] <= width and 0 <= box[1] < box[3] <= height)):
            raise ValueError("Invalid display crop coordinates")
        if any(max(box[0], other[0]) < min(box[2], other[2]) and
               max(box[1], other[1]) < min(box[3], other[3]) for other in boxes):
            raise ValueError("Display crops overlap")
        boxes.append(box)
        area += (box[2] - box[0]) * (box[3] - box[1])
        path = (blinded / tile["file"]).resolve()
        if not path.is_relative_to(blinded / "previews" / value["source_sha256"]):
            raise ValueError("Display crop escaped its source directory")
        if digest(path.read_bytes()) != tile["sha256"]:
            raise ValueError("Display crop bytes changed")
        with Image.open(path) as opened:
            rendered = opened.convert("RGB")
        expected = image.crop(box)
        if rendered.size != expected.size or rendered.tobytes() != expected.tobytes():
            raise ValueError("Display crop pixels differ from original")
        files.append(path)
        pixel_hashes.append(digest(rendered.tobytes()))
    if not boxes or area != width * height or len(set(files)) != len(files):
        raise ValueError("Display crops do not cover every source pixel exactly once")
    return {"manifest": value, "manifest_sha256": digest(manifest_path.read_bytes()),
            "manifest_file": manifest_path.relative_to(blinded).as_posix(),
            "tile_files": [p.relative_to(blinded).as_posix() for p in files], "tile_rgb_sha256": pixel_hashes}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    print(json.dumps(create_preview(args.source), ensure_ascii=False))
