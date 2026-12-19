"""Shared integrity primitives used by the public benchmark packages."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path


class IntegrityError(ValueError):
    """A frozen input, saved run, or identity binding cannot safely be used."""


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fingerprint(value) -> str:
    return sha256(canonical(value).encode("utf-8"))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def io_path(path):
    """Use native extended paths for deep run directories on Windows."""
    path = Path(path).resolve()
    if os.name == "nt" and not str(path).startswith("\\\\?\\"):
        raw = str(path)
        return Path("\\\\?\\UNC\\" + raw[2:] if raw.startswith("\\\\") else "\\\\?\\" + raw)
    return path


def require(condition, message: str):
    if not condition:
        raise IntegrityError(message)


def positive_int(value):
    require(type(value) is int and value > 0, "Expected a positive integer")
    return value


def text_field(value):
    require(isinstance(value, str) and bool(value.strip()), "Missing safe text field")
    return value


def strict_json(text):
    """Parse JSON while rejecting duplicate object keys and non-finite numbers."""
    def pairs(values):
        result = {}
        for key, value in values:
            if key in result:
                raise ValueError("Duplicate JSON field")
            result[key] = value
        return result

    def constant(_):
        raise ValueError("Non-finite JSON number")

    return json.loads(text, object_pairs_hook=pairs, parse_constant=constant)


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(canonical(value) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise IntegrityError("Saved run is unreadable; preserve it for investigation") from exc
