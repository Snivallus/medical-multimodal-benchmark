"""Byte-level checks for a complete frozen data directory."""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
import re

from benchmark._core import IntegrityError, canonical, require, sha256, strict_json


MANIFEST = "MANIFEST.json"
RECORD_FILES = (
    "first_set/items.json",
    "second_set/items.json",
    "sources/index.jsonl",
    "sources/reviewed_excerpts.jsonl",
)


def portable_path(name):
    """Accept only canonical portable relative names, never aliases."""
    require(
        isinstance(name, str)
        and name
        and not name.startswith(("/", "@"))
        and not any(c in name for c in '\\:<>"|?*')
        and all(
            part not in ("", ".", "..")
            and part == part.rstrip(" .")
            and not any(ord(c) < 32 for c in part)
            and part.split(".")[0].upper()
            not in ("CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10)))
            for part in name.split("/")
        ),
        "Invalid portable dataset path",
    )
    return name


def directory_files(root):
    """Reject links/junctions, hard links and case-folded path aliases."""
    result = {}
    for path in Path(root).rglob("*"):
        require(not path.is_symlink() and not path.is_junction(), "Linked dataset artifact")
        if path.is_file():
            require(path.stat().st_nlink == 1, "Hard-linked dataset artifact")
            name = portable_path(path.relative_to(root).as_posix())
            require(name.casefold() not in result, "Dataset path alias")
            result[name.casefold()] = name
        else:
            require(path.is_dir(), "Unsupported dataset artifact")
    return set(result.values())


def contained_file(root, relative):
    """Resolve a portable relative artifact and require it to stay within root."""
    root = Path(root)
    require(
        isinstance(relative, str)
        and relative
        and "\\" not in relative
        and ":" not in relative
        and not relative.startswith("/")
        and all(part not in ("", ".", "..") for part in relative.split("/")),
        "Invalid frozen artifact path",
    )
    path = (root / relative).resolve()
    require(path.is_relative_to(root.resolve()) and path.is_file(), "Missing or out-of-root frozen artifact")
    return path


def checked_directory(root, expected_manifest_sha256):
    """Hash every shipped file, not only files selected for model input."""
    require(
        isinstance(expected_manifest_sha256, str) and re.fullmatch(r"[a-f0-9]{64}", expected_manifest_sha256),
        "Trusted manifest digest required",
    )
    raw = contained_file(root, MANIFEST).read_bytes()
    require(sha256(raw) == expected_manifest_sha256, "Frozen manifest changed")
    try:
        manifest = strict_json(raw)
    except (ValueError, TypeError, RecursionError) as exc:
        raise IntegrityError("Unreadable dataset manifest") from exc
    require(isinstance(manifest, dict) and manifest, "Invalid dataset manifest")
    for name, digest in manifest.items():
        portable_path(name)
        require(
            name.casefold() != MANIFEST.casefold()
            and isinstance(digest, str)
            and re.fullmatch(r"[a-f0-9]{64}", digest),
            "Invalid dataset digest entry",
        )
    require(len({name.casefold() for name in manifest}) == len(manifest), "Manifest path alias")
    require(set(RECORD_FILES) <= set(manifest), "Missing dataset record file")
    require(directory_files(root) == set(manifest) | {MANIFEST}, "Dataset directory differs from manifest")
    data = {}
    for name, digest in manifest.items():
        raw_file = contained_file(root, name).read_bytes()
        require(sha256(raw_file) == digest, "Frozen dataset artifact changed")
        # Retain the exact checked record-file bytes; never re-read records for scoring.
        if name in RECORD_FILES:
            data[name] = raw_file
    return manifest, data


def records(raw):
    """Parse a JSON Lines file into record dictionaries."""
    try:
        result = [strict_json(line) for line in raw.splitlines() if line.strip()]
    except (ValueError, TypeError, RecursionError) as exc:
        raise IntegrityError("Unreadable dataset JSONL") from exc
    require(all(isinstance(record, dict) for record in result), "Dataset record must be an object")
    return result


def json_records(raw):
    """Parse a JSON array of record dictionaries."""
    try:
        result = strict_json(raw)
    except (ValueError, TypeError, RecursionError) as exc:
        raise IntegrityError("Unreadable JSON record array") from exc
    require(isinstance(result, list) and result and all(isinstance(record, dict) for record in result),
            "JSON records must be a non-empty array of objects")
    return result


@dataclass(frozen=True)
class FrozenInputs:
    """Prepared safe tasks plus the complete hash map used for run identity."""

    tasks: tuple
    _files_json: str

    @property
    def files(self):
        return json.loads(self._files_json)


def freeze_inputs(tasks, files):
    return FrozenInputs(tuple(tasks), canonical(files))
