"""Polite, resumable source-page and image retrieval into an explicit directory."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import socket
import time
from urllib.parse import urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup
import requests


SCHEMA = "crawler-fetch-manifest"
USER_AGENT = "ChineseMedicalBenchmarkEvidenceCrawler/1.0"
RETRYABLE_STATUSES = {408, 425, 429}
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
MAX_REDIRECTS = 10
DEFAULT_MAX_PAGE_BYTES = 64 * 1024 * 1024
DEFAULT_MAX_IMAGE_BYTES = 128 * 1024 * 1024
DEFAULT_MAX_IMAGES_PER_PAGE = 1000


class CrawlerError(RuntimeError):
    """Invalid index, unsafe output, or an inconsistent existing output tree."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _valid_http_url(value, field: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip() or any(ch.isspace() for ch in value):
        raise CrawlerError(f"Invalid {field}")
    try:
        parsed = urlsplit(value)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname or
                parsed.username is not None or parsed.password is not None):
            raise ValueError
        parsed.port
    except ValueError as exc:
        raise CrawlerError(f"Invalid {field}") from exc
    return value


def _parse_index(raw: bytes) -> list[dict]:
    try:
        lines = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError as exc:
        raise CrawlerError("Source index is not UTF-8") from exc
    rows, seen = [], set()
    for line_number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError as exc:
            raise CrawlerError(f"Invalid index JSON at line {line_number}") from exc
        if not isinstance(row, dict):
            raise CrawlerError(f"Index row is not an object at line {line_number}")
        case_idx = row.get("case_idx")
        if type(case_idx) is not int or case_idx <= 0 or case_idx in seen:
            raise CrawlerError(f"Invalid or duplicate case_idx at line {line_number}")
        seen.add(case_idx)
        retrieved = _valid_http_url(row.get("retrieved_url"), "retrieved_url")
        source = _valid_http_url(row.get("source_url"), "source_url")
        digest = row.get("html_sha256")
        if digest is not None and (not isinstance(digest, str) or len(digest) != 64 or
                                   any(ch not in "0123456789abcdef" for ch in digest)):
            raise CrawlerError(f"Invalid html_sha256 at line {line_number}")
        rows.append({"case_idx": case_idx, "retrieved_url": retrieved, "source_url": source,
                     "html_sha256": digest})
    if not rows:
        raise CrawlerError("Source index is empty")
    return rows


def load_index(index_path) -> list[dict]:
    """Parse source index JSONL without opening any source URL."""
    try:
        raw = Path(index_path).read_bytes()
    except OSError as exc:
        raise CrawlerError("Unreadable source index") from exc
    return _parse_index(raw)


def _plan_from_rows(rows) -> list[dict]:
    plan = []
    for row in rows:
        candidates = []
        for field in ("retrieved_url", "source_url"):
            candidate = {"field": field, "url": row[field]}
            if candidate["url"] not in {entry["url"] for entry in candidates}:
                candidates.append(candidate)
        plan.append({"case_idx": row["case_idx"], "candidates": candidates,
                     "recorded_html_sha256": row["html_sha256"]})
    return plan


def build_plan(index_path) -> list[dict]:
    """Return the deterministic, read-only candidate plan for each index case."""
    return _plan_from_rows(load_index(index_path))


def _is_frozen_package(path: Path) -> bool:
    return all((path / name).is_file() for name in (
        "MANIFEST.json", "first_set/items.jsonl", "second_set/items.jsonl", "sources/index.jsonl",
    ))


def _guard_output(index_path: Path, output: Path):
    # Never overlap the index or its containing benchmark package.
    guarded = [index_path.parent]
    if index_path.parent.name == "sources":
        guarded.append(index_path.parent.parent)
    for root in guarded:
        if output == root or output.is_relative_to(root) or root.is_relative_to(output):
            raise CrawlerError("Output directory must not overlap the source index or benchmark package")
    if index_path.is_relative_to(output) or output.is_relative_to(index_path.parent):
        raise CrawlerError("Output directory must not overlap the source index or benchmark package")
    # The index can be copied outside a package. Protect any identifiable frozen
    # package itself and the usual repository-relative locations as well.
    for protected in (output, output / "benchmark", output / "data" / "benchmark", *output.parents):
        if _is_frozen_package(protected):
            raise CrawlerError("Output directory must not overlap a frozen benchmark package")


def _atomic_json(path: Path, value):
    temporary = path.with_name(path.name + f".tmp-{os.getpid()}")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)


def _load_manifest(output: Path, index_digest: str):
    path = output / "manifest.json"
    if path.exists():
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise CrawlerError("Existing crawler manifest is unreadable") from exc
        if (not isinstance(document, dict) or document.get("schema") != SCHEMA or
                document.get("index_sha256") != index_digest or
                not isinstance(document.get("cases"), dict) or
                not all(isinstance(value, dict) for value in document["cases"].values())):
            raise CrawlerError("Existing manifest belongs to a different index or schema")
        return document
    if output.exists() and any(output.iterdir()):
        raise CrawlerError("Output directory is non-empty and has no crawler manifest")
    return {"schema": SCHEMA, "index_sha256": index_digest, "cases": {}}


def _save_content(output: Path, category: str, digest: str, data: bytes, suffix: str) -> str:
    folder = output / category
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (digest + suffix)
    relative = path.relative_to(output).as_posix()
    if path.exists():
        if path.read_bytes() != data:
            raise CrawlerError("Existing content-addressed artifact differs from its hash")
        return relative
    temporary = path.with_name(path.name + f".tmp-{os.getpid()}")
    with temporary.open("wb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temporary, path)
    return relative


def _checked_completed_artifact(output: Path, relative, digest, expected_bytes, category):
    if not isinstance(relative, str):
        raise CrawlerError("Completed case has an invalid artifact path")
    match = re.fullmatch(r"(pages|images)/([0-9a-f]{64})\.(html|bin)", relative)
    if (match is None or match.group(1) != category or match.group(2) != digest or
            (category == "pages" and match.group(3) != "html") or
            (category == "images" and match.group(3) != "bin")):
        raise CrawlerError("Completed case artifact name differs from its digest")
    folder = output / category
    if folder.is_symlink() or getattr(folder, "is_junction", lambda: False)():
        raise CrawlerError("Completed case artifact uses a linked output directory")
    path = output / relative
    if not path.is_file():
        raise CrawlerError("Completed case artifact is missing")
    raw = path.read_bytes()
    if type(expected_bytes) is not int or len(raw) != expected_bytes or _sha256(raw) != digest:
        raise CrawlerError("Completed case artifact differs from its manifest")


def _check_completed_case(output: Path, key: str, entry: dict):
    """Resume may skip a case only while every referenced byte still matches."""
    if entry.get("status") != "ok" or entry.get("case_idx") != int(key):
        raise CrawlerError("Existing completed case has an invalid identity")
    page, images = entry.get("page"), entry.get("images")
    if not isinstance(page, dict) or not isinstance(images, list):
        raise CrawlerError("Existing completed case has an invalid schema")
    _checked_completed_artifact(output, page.get("path"), page.get("sha256"),
                                page.get("bytes"), "pages")
    for image in images:
        if not isinstance(image, dict):
            raise CrawlerError("Existing completed case has an invalid image record")
        _checked_completed_artifact(output, image.get("path"), image.get("sha256"),
                                    image.get("bytes"), "images")


class _Limiter:
    """Minimum interval between starts of requests to one host; injectable clock."""

    def __init__(self, interval_s, *, clock=time.monotonic, sleep=time.sleep):
        self.interval_s = interval_s
        self.clock = clock
        self.sleep = sleep
        self.last = {}

    def wait(self, url):
        if self.interval_s <= 0:
            return
        host = (urlsplit(url).hostname or "").casefold()
        now = self.clock()
        previous = self.last.get(host)
        if previous is not None:
            delay = self.interval_s - (now - previous)
            if delay > 0:
                self.sleep(delay)
                now = self.clock()
        self.last[host] = now


def _header(response, name):
    headers = getattr(response, "headers", None) or {}
    try:
        for key, value in headers.items():
            if str(key).casefold() == name.casefold():
                return str(value)
    except AttributeError:
        pass
    return None


def _default_resolver(host, port):
    return [entry[4][0] for entry in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def _check_public_target(url, resolver):
    """Reject non-global destinations and credential-bearing URLs before a request."""
    try:
        parsed = urlsplit(url)
        if (parsed.scheme not in ("http", "https") or not parsed.hostname or
                parsed.username is not None or parsed.password is not None):
            raise ValueError
        port = parsed.port
        host = parsed.hostname
    except ValueError as exc:
        raise CrawlerError("Unsafe target URL") from exc
    if host.casefold() == "localhost" or host.casefold().endswith(".localhost"):
        raise CrawlerError("Non-public destination")
    try:
        literal = ipaddress.ip_address(host)
        addresses = [literal]
    except ValueError:
        try:
            addresses = list(resolver(host, port))
        except (OSError, ValueError) as exc:
            # DNS failure is treated as a retryable network error.
            raise requests.ConnectionError("Host resolution failed") from exc
        if not addresses:
            raise requests.ConnectionError("Host resolution returned no addresses")
    for raw in addresses:
        try:
            address = ipaddress.ip_address(str(raw).split("%", 1)[0])
        except ValueError as exc:
            raise CrawlerError("Invalid resolved destination") from exc
        mapped = getattr(address, "ipv4_mapped", None)
        if mapped is not None:
            address = mapped
        if (not address.is_global or address.is_multicast or address.is_unspecified or
                address.is_reserved):
            raise CrawlerError("Non-public destination")


class _BodyTooLarge(Exception):
    pass


def _read_limited(response, limit):
    """Read decoded response bytes in chunks and halt before crossing a limit."""
    declared = _header(response, "Content-Length")
    if declared is not None:
        try:
            if int(declared) > limit:
                raise _BodyTooLarge
        except ValueError:
            pass
    iterator = getattr(response, "iter_content", None)
    if iterator is None:
        content = getattr(response, "content", b"")
        if not isinstance(content, (bytes, bytearray)):
            return b""
        if len(content) > limit:
            raise _BodyTooLarge
        return bytes(content)
    chunks, size = [], 0
    for chunk in iterator(chunk_size=64 * 1024):
        if not chunk:
            continue
        size += len(chunk)
        if size > limit:
            raise _BodyTooLarge
        chunks.append(chunk)
    return b"".join(chunks)


def _close_response(response):
    close = getattr(response, "close", None)
    if callable(close):
        try:
            close()
        except (OSError, requests.RequestException):
            pass


def _fetch(session, url, limiter, *, timeout_s, retries, resolver, max_bytes):
    """Return (response, body, final_url, diagnostics); body is bounded."""
    errors = []
    for attempt in range(1, retries + 1):
        current = url
        seen = {url}
        for _hop in range(MAX_REDIRECTS + 1):
            try:
                _check_public_target(current, resolver)
            except requests.RequestException as exc:
                errors.append({"attempt": attempt, "error": type(exc).__name__})
                break
            except CrawlerError as exc:
                errors.append({"attempt": attempt, "error": "unsafe_target", "permanent": True})
                return None, None, current, errors
            limiter.wait(current)
            try:
                response = session.get(
                    current, timeout=timeout_s, allow_redirects=False, stream=True,
                    headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
                )
            except requests.RequestException as exc:
                errors.append({"attempt": attempt, "error": type(exc).__name__})
                break
            try:
                status = getattr(response, "status_code", None)
                if not isinstance(status, int):
                    errors.append({"attempt": attempt, "error": "invalid_status", "permanent": True})
                    return None, None, current, errors
                if status in REDIRECT_STATUSES:
                    location = _header(response, "Location")
                    if not location:
                        errors.append({"attempt": attempt, "error": "redirect_without_location",
                                       "status": status, "permanent": True})
                        return None, None, current, errors
                    try:
                        current = urldefrag(urljoin(current, location)).url
                    except ValueError:
                        errors.append({"attempt": attempt, "error": "malformed_redirect",
                                       "status": status, "permanent": True})
                        return None, None, current, errors
                    if current in seen:
                        errors.append({"attempt": attempt, "error": "redirect_loop",
                                       "status": status, "permanent": True})
                        return None, None, current, errors
                    seen.add(current)
                    if _hop == MAX_REDIRECTS:
                        errors.append({"attempt": attempt, "error": "too_many_redirects",
                                       "status": status, "permanent": True})
                        return None, None, current, errors
                    continue
                if 200 <= status < 300:
                    try:
                        body = _read_limited(response, max_bytes)
                    except _BodyTooLarge:
                        errors.append({"attempt": attempt, "error": "response_too_large",
                                       "status": status, "permanent": True, "limit_exceeded": True})
                        return None, None, current, errors
                    except requests.RequestException as exc:
                        errors.append({"attempt": attempt, "error": type(exc).__name__})
                        break
                    if body:
                        return response, body, current, []
                    errors.append({"attempt": attempt, "error": "empty_response", "status": status})
                else:
                    errors.append({"attempt": attempt, "error": f"http_{status}", "status": status})
                if not (status in RETRYABLE_STATUSES or 500 <= status <= 599):
                    return None, None, current, errors
                break
            finally:
                _close_response(response)
    return None, None, current, errors


def _content_type(response) -> str | None:
    value = _header(response, "Content-Type")
    return value.split(";", 1)[0].strip().casefold() or None if value else None


def _srcset_candidates(value: str):
    """Yield srcset URLs without splitting on commas that belong to the URL."""
    position, length = 0, len(value)
    while position < length:
        while position < length and (value[position].isspace() or value[position] == ","):
            position += 1
        start = position
        while position < length and not value[position].isspace():
            position += 1
        url = value[start:position]
        if url.endswith(","):
            url = url.rstrip(",")
        else:
            # Skip the descriptors after the URL. Parentheses protect commas
            # in descriptor functions such as type(...).
            depth = 0
            while position < length:
                character = value[position]
                if character == "(":
                    depth += 1
                elif character == ")" and depth:
                    depth -= 1
                elif character == "," and depth == 0:
                    position += 1
                    break
                position += 1
        if url:
            yield url


def _image_urls(html: bytes, base_url: str):
    """Extract ordered absolute image URLs plus permanent skip diagnostics.

    Returns (urls, skipped). Inline data/javascript URLs are ignored. A malformed
    or credential-bearing candidate is skipped without aborting the page.
    """
    try:
        soup = BeautifulSoup(html, "html.parser")
    except (ValueError, TypeError) as exc:
        raise CrawlerError("Page HTML cannot be parsed") from exc
    document_base = base_url
    for tag in soup.find_all("base", href=True):
        try:
            candidate = urldefrag(urljoin(base_url, str(tag["href"]).strip())).url
            parsed = urlsplit(candidate)
            if parsed.scheme in ("http", "https") and parsed.hostname:
                document_base = candidate
                break
        except (ValueError, AttributeError):
            continue
    candidates = []
    for tag in soup.find_all("img"):
        for attribute in ("src", "data-src", "data-original", "data-lazy-src"):
            value = tag.get(attribute)
            if isinstance(value, str) and value.strip():
                candidates.append(value.strip())
        for attribute in ("srcset", "data-srcset"):
            value = tag.get(attribute)
            if isinstance(value, str):
                candidates.extend(_srcset_candidates(value))
    for tag in soup.find_all("source"):
        if tag.find_parent("picture") is None:
            continue
        for attribute in ("src", "srcset", "data-src", "data-srcset"):
            value = tag.get(attribute)
            if not isinstance(value, str):
                continue
            if attribute.endswith("srcset"):
                candidates.extend(_srcset_candidates(value))
            elif value.strip():
                candidates.append(value.strip())
    for tag in soup.find_all("meta"):
        if str(tag.get("property", "")).casefold() in ("og:image", "og:image:url"):
            value = tag.get("content")
            if isinstance(value, str) and value.strip():
                candidates.append(value.strip())
    result, seen, skipped = [], set(), []
    for candidate in candidates:
        if candidate.lower().startswith(("data:", "javascript:", "mailto:")):
            continue
        try:
            absolute = urldefrag(urljoin(document_base, candidate)).url
            parsed = urlsplit(absolute)
            if parsed.scheme not in ("http", "https") or not parsed.hostname:
                continue
            if parsed.username is not None or parsed.password is not None:
                skipped.append({"error": "credential_bearing_url", "permanent": True})
                continue
            parsed.port
        except ValueError:
            skipped.append({"error": "malformed_url", "permanent": True})
            continue
        if absolute not in seen:
            seen.add(absolute)
            result.append(absolute)
    return result, skipped


def _crawl_case(output, case, limiter, session, timeout_s, retries, resolver,
                max_page_bytes, max_image_bytes, max_images):
    errors = []
    page = None
    chosen = None
    for candidate in case["candidates"]:
        response, body, final_url, diagnostics = _fetch(
            session, candidate["url"], limiter, timeout_s=timeout_s, retries=retries,
            resolver=resolver, max_bytes=max_page_bytes,
        )
        if response is not None:
            page, raw, chosen = response, body, candidate
            break
        errors.append({"field": candidate["field"], "url": candidate["url"], "attempts": diagnostics})
    if page is None:
        return {"case_idx": case["case_idx"], "status": "failed", "page": None,
                "images": [], "image_errors": [], "page_errors": errors, "attempted_at": _utc_now()}
    digest = _sha256(raw)
    path = _save_content(output, "pages", digest, raw, ".html")
    recorded = case["recorded_html_sha256"]
    entry = {
        "case_idx": case["case_idx"],
        "status": "ok",
        "page": {
            "path": path, "sha256": digest, "bytes": len(raw), "url": chosen["url"],
            "final_url": final_url, "field": chosen["field"],
            "fallback_used": chosen["field"] == "source_url",
            "recorded_html_sha256": recorded, "changed": recorded is not None and digest != recorded,
            "content_type": _content_type(page),
        },
        "images": [],
        "image_errors": [],
        "attempted_at": _utc_now(),
    }
    image_urls, skipped = _image_urls(raw, final_url)
    entry["image_errors"].extend(skipped)
    if len(image_urls) > max_images:
        entry["image_errors"].append({
            "error": "image_limit_exceeded", "permanent": True, "limit_exceeded": True,
            "limit": max_images, "omitted": len(image_urls) - max_images,
        })
        image_urls = image_urls[:max_images]
    for image_url in image_urls:
        response, image_raw, image_final_url, diagnostics = _fetch(
            session, image_url, limiter, timeout_s=timeout_s, retries=retries,
            resolver=resolver, max_bytes=max_image_bytes,
        )
        if response is None:
            permanent = bool(diagnostics) and all(item.get("permanent") for item in diagnostics)
            entry["image_errors"].append({"url": image_url if not permanent else "<redacted>",
                                          "attempts": diagnostics, "permanent": permanent})
            continue
        image_digest = _sha256(image_raw)
        entry["images"].append({
            "url": image_url, "final_url": image_final_url,
            "path": _save_content(output, "images", image_digest, image_raw, ".bin"),
            "sha256": image_digest, "bytes": len(image_raw),
            "content_type": _content_type(response),
        })
    if any(not item.get("permanent") or item.get("limit_exceeded") for item in entry["image_errors"]):
        entry["status"] = "partial"
    return entry


def crawl(index_path, output, *, session=None, timeout_s=20.0, retries=3, min_interval_s=1.0,
          refresh=False, sleep=time.sleep, clock=time.monotonic, resolver=_default_resolver,
          max_page_bytes=DEFAULT_MAX_PAGE_BYTES, max_image_bytes=DEFAULT_MAX_IMAGE_BYTES,
          max_images_per_page=DEFAULT_MAX_IMAGES_PER_PAGE) -> dict:
    """Fetch source pages/images into explicit output; return a run summary.

    Successful cases are skipped on resume. Failed or partial cases are retried.
    `refresh=True` revisits completed cases too. HTML and images are stored under
    content-addressed paths, so a changed page never overwrites the old snapshot.
    """
    if isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float)) or timeout_s <= 0:
        raise CrawlerError("timeout_s must be positive")
    if type(retries) is not int or retries < 1:
        raise CrawlerError("retries must be a positive integer")
    if isinstance(min_interval_s, bool) or not isinstance(min_interval_s, (int, float)) or min_interval_s < 0:
        raise CrawlerError("min_interval_s must be nonnegative")
    if type(refresh) is not bool:
        raise CrawlerError("refresh must be boolean")
    if not callable(resolver):
        raise CrawlerError("resolver must be callable")
    for name, value in (("max_page_bytes", max_page_bytes), ("max_image_bytes", max_image_bytes),
                        ("max_images_per_page", max_images_per_page)):
        if type(value) is not int or value < 1:
            raise CrawlerError(f"{name} must be a positive integer")
    index_path = Path(index_path).resolve()
    output = Path(output).resolve()
    _guard_output(index_path, output)
    if output.exists() and not output.is_dir():
        raise CrawlerError("Output path is not a directory")
    raw_index = index_path.read_bytes()
    index_digest = _sha256(raw_index)
    cases = _plan_from_rows(_parse_index(raw_index))
    output.mkdir(parents=True, exist_ok=True)
    manifest = _load_manifest(output, index_digest)
    if not set(manifest["cases"]) <= {str(case["case_idx"]) for case in cases}:
        raise CrawlerError("Existing manifest has case IDs outside the source index")
    manifest["settings"] = {"timeout_s": timeout_s, "retries": retries,
                            "min_interval_s": min_interval_s, "max_page_bytes": max_page_bytes,
                            "max_image_bytes": max_image_bytes,
                            "max_images_per_page": max_images_per_page}
    manifest["index_name"] = index_path.name
    manifest["updated_at"] = _utc_now()
    _atomic_json(output / "manifest.json", manifest)
    limiter = _Limiter(min_interval_s, clock=clock, sleep=sleep)
    owns_session = session is None
    session = requests.Session() if owns_session else session
    if owns_session:
        # Environment proxies would bypass the per-hop destination checks.
        session.trust_env = False
    result = {"index_sha256": index_digest, "total": len(cases), "skipped": 0,
              "attempted": 0, "attempted_ok": 0, "attempted_partial": 0,
              "attempted_failed": 0}
    try:
        for case in cases:
            key = str(case["case_idx"])
            previous = manifest["cases"].get(key)
            if previous and previous.get("status") == "ok" and not refresh:
                _check_completed_case(output, key, previous)
                result["skipped"] += 1
                continue
            result["attempted"] += 1
            entry = _crawl_case(output, case, limiter, session, timeout_s, retries, resolver,
                                max_page_bytes, max_image_bytes, max_images_per_page)
            result["attempted_" + ("ok" if entry["status"] == "ok" else
                                   "partial" if entry["status"] == "partial" else "failed")] += 1
            if entry["status"] != "ok" and previous and previous.get("status") == "ok" and refresh:
                # A failed or partial refresh is recorded as an attempt but must
                # not replace the last complete, verified evidence snapshot.
                kept = dict(previous)
                kept["last_refresh_error"] = entry.get("page_errors", []) or entry["image_errors"]
                kept["last_refresh_status"] = entry["status"]
                kept["last_refresh_at"] = entry["attempted_at"]
                manifest["cases"][key] = kept
            else:
                manifest["cases"][key] = entry
            manifest["updated_at"] = _utc_now()
            _atomic_json(output / "manifest.json", manifest)
    finally:
        if owns_session:
            session.close()
    statuses = [entry.get("status") for entry in manifest["cases"].values()]
    result["ok_cases"] = statuses.count("ok")
    result["partial_cases"] = statuses.count("partial")
    result["failed_cases"] = statuses.count("failed")
    result["missing_cases"] = max(0, len(cases) - len(manifest["cases"]))
    result["status"] = ("complete" if result["attempted_failed"] == 0 and
                        result["attempted_partial"] == 0 and
                        result["missing_cases"] == 0 and
                        set(statuses) <= {"ok"} else "incomplete")
    result["manifest"] = str(output / "manifest.json")
    return result


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser("fetch", help="fetch indexed source pages and images")
    fetch.add_argument("--index", required=True, type=Path, help="source index JSONL")
    fetch.add_argument("--output", required=True, type=Path, help="independent output directory")
    fetch.add_argument("--timeout-s", type=float, default=20.0)
    fetch.add_argument("--retries", type=int, default=3)
    fetch.add_argument("--min-interval-s", type=float, default=1.0)
    fetch.add_argument("--max-page-bytes", type=int, default=DEFAULT_MAX_PAGE_BYTES)
    fetch.add_argument("--max-image-bytes", type=int, default=DEFAULT_MAX_IMAGE_BYTES)
    fetch.add_argument("--max-images-per-page", type=int, default=DEFAULT_MAX_IMAGES_PER_PAGE)
    fetch.add_argument("--refresh", action="store_true", help="revisit completed cases")
    args = parser.parse_args(argv)
    try:
        result = crawl(args.index, args.output, timeout_s=args.timeout_s, retries=args.retries,
                       min_interval_s=args.min_interval_s, refresh=args.refresh,
                       max_page_bytes=args.max_page_bytes, max_image_bytes=args.max_image_bytes,
                       max_images_per_page=args.max_images_per_page)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0 if result["status"] == "complete" else 2
    except (CrawlerError, OSError):
        import sys
        print(json.dumps({"status": "invalid_index_or_output"}, sort_keys=True), file=sys.stderr)
        return 1
