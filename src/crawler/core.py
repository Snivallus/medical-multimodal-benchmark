"""Polite, resumable source-page and image retrieval into an explicit directory."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import os
from pathlib import Path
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


def load_index(index_path) -> list[dict]:
    """Parse source index JSONL without opening any source URL."""
    path = Path(index_path)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise CrawlerError("Unreadable source index") from exc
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


def build_plan(index_path) -> list[dict]:
    """Return the deterministic, read-only candidate plan for each index case."""
    plan = []
    for row in load_index(index_path):
        candidates = []
        for field in ("retrieved_url", "source_url"):
            candidate = {"field": field, "url": row[field]}
            if candidate["url"] not in {entry["url"] for entry in candidates}:
                candidates.append(candidate)
        plan.append({"case_idx": row["case_idx"], "candidates": candidates,
                     "recorded_html_sha256": row["html_sha256"]})
    return plan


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
                not isinstance(document.get("cases"), dict)):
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


def _fetch(session, url, limiter, *, timeout_s, retries, resolver):
    """Return (response, final_url, None) or (None, final_url, diagnostics)."""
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
                return None, current, errors
            limiter.wait(current)
            try:
                response = session.get(current, timeout=timeout_s, allow_redirects=False,
                                       headers={"User-Agent": USER_AGENT})
            except requests.RequestException as exc:
                errors.append({"attempt": attempt, "error": type(exc).__name__})
                break
            status = getattr(response, "status_code", None)
            if not isinstance(status, int):
                errors.append({"attempt": attempt, "error": "invalid_status", "permanent": True})
                break
            if status in REDIRECT_STATUSES:
                location = _header(response, "Location")
                if not location:
                    errors.append({"attempt": attempt, "error": "redirect_without_location",
                                   "status": status, "permanent": True})
                    break
                try:
                    current = urldefrag(urljoin(current, location)).url
                except ValueError:
                    errors.append({"attempt": attempt, "error": "malformed_redirect",
                                   "status": status, "permanent": True})
                    break
                if current in seen:
                    errors.append({"attempt": attempt, "error": "redirect_loop",
                                   "status": status, "permanent": True})
                    break
                seen.add(current)
                if _hop == MAX_REDIRECTS:
                    errors.append({"attempt": attempt, "error": "too_many_redirects",
                                   "status": status, "permanent": True})
                    break
                continue
            if 200 <= status < 300:
                content = getattr(response, "content", b"")
                if isinstance(content, (bytes, bytearray)) and content:
                    return response, current, []
                errors.append({"attempt": attempt, "error": "empty_response", "status": status})
            else:
                errors.append({"attempt": attempt, "error": f"http_{status}", "status": status})
            if not (status in RETRYABLE_STATUSES or 500 <= status <= 599):
                return None, current, errors
            break
    return None, current, errors


def _content_type(response) -> str | None:
    value = _header(response, "Content-Type")
    return value.split(";", 1)[0].strip().casefold() or None if value else None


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
                for candidate in value.split(","):
                    first = candidate.strip().split()
                    if first:
                        candidates.append(first[0])
    for tag in soup.find_all("source"):
        if tag.find_parent("picture") is None:
            continue
        for attribute in ("src", "srcset", "data-src", "data-srcset"):
            value = tag.get(attribute)
            if not isinstance(value, str):
                continue
            if attribute.endswith("srcset"):
                for candidate in value.split(","):
                    first = candidate.strip().split()
                    if first:
                        candidates.append(first[0])
            elif value.strip():
                candidates.append(value.strip())
    for tag in soup.find_all("meta"):
        if str(tag.get("property", "")).casefold() in ("og:image", "og:image:url"):
            value = tag.get("content")
            if isinstance(value, str) and value.strip():
                candidates.append(value.strip())
    result, seen, skipped = [], set(), []
    for candidate in candidates:
        if candidate.startswith(("data:", "javascript:", "mailto:")):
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


def _crawl_case(output, case, limiter, session, timeout_s, retries, resolver):
    errors = []
    page = None
    chosen = None
    for candidate in case["candidates"]:
        response, final_url, diagnostics = _fetch(session, candidate["url"], limiter,
                                                   timeout_s=timeout_s, retries=retries, resolver=resolver)
        if response is not None:
            page, chosen = response, candidate
            break
        errors.append({"field": candidate["field"], "url": candidate["url"], "attempts": diagnostics})
    if page is None:
        return {"case_idx": case["case_idx"], "status": "failed", "page": None,
                "images": [], "image_errors": [], "page_errors": errors, "attempted_at": _utc_now()}
    raw = bytes(page.content)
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
    for image_url in image_urls:
        response, image_final_url, diagnostics = _fetch(session, image_url, limiter,
                                                         timeout_s=timeout_s, retries=retries,
                                                         resolver=resolver)
        if response is None:
            permanent = bool(diagnostics) and all(item.get("permanent") for item in diagnostics)
            entry["image_errors"].append({"url": image_url if not permanent else "<redacted>",
                                          "attempts": diagnostics, "permanent": permanent})
            continue
        image_raw = bytes(response.content)
        image_digest = _sha256(image_raw)
        entry["images"].append({
            "url": image_url, "final_url": image_final_url,
            "path": _save_content(output, "images", image_digest, image_raw, ".bin"),
            "sha256": image_digest, "bytes": len(image_raw),
            "content_type": _content_type(response),
        })
    if any(not item.get("permanent") for item in entry["image_errors"]):
        entry["status"] = "partial"
    return entry


def crawl(index_path, output, *, session=None, timeout_s=20.0, retries=3, min_interval_s=1.0,
          refresh=False, sleep=time.sleep, clock=time.monotonic, resolver=_default_resolver) -> dict:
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
    index_path = Path(index_path).resolve()
    output = Path(output).resolve()
    _guard_output(index_path, output)
    if output.exists() and not output.is_dir():
        raise CrawlerError("Output path is not a directory")
    raw_index = index_path.read_bytes()
    index_digest = _sha256(raw_index)
    cases = build_plan(index_path)
    output.mkdir(parents=True, exist_ok=True)
    manifest = _load_manifest(output, index_digest)
    manifest["settings"] = {"timeout_s": timeout_s, "retries": retries,
                            "min_interval_s": min_interval_s}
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
                result["skipped"] += 1
                continue
            result["attempted"] += 1
            entry = _crawl_case(output, case, limiter, session, timeout_s, retries, resolver)
            result["attempted_" + ("ok" if entry["status"] == "ok" else
                                   "partial" if entry["status"] == "partial" else "failed")] += 1
            if entry["status"] == "failed" and previous and previous.get("status") == "ok" and refresh:
                # A failed refresh must not destroy the previously verified evidence.
                kept = dict(previous)
                kept["last_refresh_error"] = entry["page_errors"]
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
    fetch.add_argument("--refresh", action="store_true", help="revisit completed cases")
    args = parser.parse_args(argv)
    try:
        result = crawl(args.index, args.output, timeout_s=args.timeout_s, retries=args.retries,
                       min_interval_s=args.min_interval_s, refresh=args.refresh)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        return 0 if result["status"] == "complete" else 2
    except (CrawlerError, OSError):
        import sys
        print(json.dumps({"status": "invalid_index_or_output"}, sort_keys=True), file=sys.stderr)
        return 1
