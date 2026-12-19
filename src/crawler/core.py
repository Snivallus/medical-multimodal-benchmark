"""Polite, resumable source-page and image retrieval into an explicit directory."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import socket
import threading
import time
from urllib.parse import urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup
from bs4.element import Comment, Doctype
import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPConnection as Urllib3HTTPConnection
from urllib3.connection import HTTPSConnection as Urllib3HTTPSConnection
from urllib3.connectionpool import HTTPConnectionPool, HTTPSConnectionPool


SCHEMA = "crawler-fetch-manifest"
USER_AGENT = "ChineseMedicalBenchmarkEvidenceCrawler/1.0"
RETRYABLE_STATUSES = {408, 425, 429}
REDIRECT_STATUSES = {301, 302, 303, 307, 308}
MAX_REDIRECTS = 10
DEFAULT_MAX_PAGE_BYTES = 64 * 1024 * 1024
DEFAULT_MAX_IMAGE_BYTES = 128 * 1024 * 1024
DEFAULT_MAX_IMAGES_PER_PAGE = 1000
RETRYABLE_SOFT_404_KINDS = {"error_page"}
ABANDON_GRACE_S = 0.05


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
    for protected in (output, output / "benchmark", *output.parents):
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

    def wait(self, url, *, abort=None, deadline=None):
        if self.interval_s <= 0:
            return
        host = (urlsplit(url).hostname or "").casefold()
        now = self.clock()
        previous = self.last.get(host)
        if previous is not None:
            delay = self.interval_s - (now - previous)
            if delay > 0:
                if abort is not None and self.sleep is time.sleep:
                    end = now + delay
                    while True:
                        if abort.is_set() or (deadline is not None and self.clock() >= deadline):
                            raise _RequestExpired
                        remaining = end - self.clock()
                        if remaining <= 0:
                            break
                        until_deadline = remaining if deadline is None else deadline - self.clock()
                        wait_for = min(remaining, max(0.0, until_deadline))
                        if abort.wait(min(wait_for, 0.01)):
                            raise _RequestExpired
                    now = self.clock()
                else:
                    self.sleep(delay)
                    now = self.clock()
                    if abort is not None and (abort.is_set() or
                                              (deadline is not None and now >= deadline)):
                        raise _RequestExpired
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


class _RequestExpired(Exception):
    """The wall-clock budget for this one request attempt is exhausted."""


def _shutdown_socket(sock):
    if sock is None:
        return
    try:
        sock.shutdown(socket.SHUT_RDWR)
    except OSError:
        pass


class _AttemptState:
    """Coordination between one blocking attempt and its deadline watchdog."""

    def __init__(self, deadline):
        self._lock = threading.Lock()
        self.abort = threading.Event()
        self.finished = threading.Event()
        self.deadline = deadline
        self.response = None
        self.outcome = None
        self.exception = None
        self.sockets = []

    def register_socket(self, sock):
        if sock is None:
            return
        with self._lock:
            if self.abort.is_set():
                aborted = True
            else:
                aborted = False
                if all(existing is not sock for existing in self.sockets):
                    self.sockets.append(sock)
        if aborted:
            _shutdown_socket(sock)

    def attach(self, response):
        with self._lock:
            if self.abort.is_set():
                return False
            self.response = response
            return True

    def detach(self, response):
        with self._lock:
            if self.response is response:
                self.response = None

    def cancel(self):
        with self._lock:
            self.abort.set()
            response = self.response
            sockets = list(self.sockets)
        for sock in sockets:
            _shutdown_socket(sock)
        if response is not None:
            _abort_response(response)

    def publish(self, outcome=None, exception=None, *, clock=None, deadline=None):
        with self._lock:
            if not self.abort.is_set():
                if outcome is not None and clock is not None:
                    final_deadline = self.deadline if deadline is None else deadline
                    if clock() >= final_deadline:
                        outcome = {"ok": False, "error": {"error": "request_timeout"}, "retry": True}
                self.outcome, self.exception = outcome, exception
            self.response = None
            self.sockets = []
            self.finished.set()


class _RunState:
    def __init__(self):
        self.blocked = False


class _SocketTracker:
    """A crawl-owned session's connections report their socket to each attempt."""

    def __init__(self):
        self._lock = threading.Lock()
        self._attempt = None

    def set_attempt(self, state):
        with self._lock:
            self._attempt = state

    def register(self, sock):
        with self._lock:
            state = self._attempt
        if state is not None:
            state.register_socket(sock)


class _TrackConnectionMixin:
    _crawler_tracker = None

    def _track_current_socket(self):
        self._crawler_tracker.register(self.sock)

    def _new_conn(self):
        sock = super()._new_conn()
        self._crawler_tracker.register(sock)
        return sock

    def connect(self):
        super().connect()
        self._track_current_socket()

    def request(self, *args, **kwargs):
        # A connection reused from the pool does not call connect() again.
        self._track_current_socket()
        return super().request(*args, **kwargs)


def _tracked_adapter(tracker):
    class TrackedHTTP(_TrackConnectionMixin, Urllib3HTTPConnection):
        _crawler_tracker = tracker

    class TrackedHTTPS(_TrackConnectionMixin, Urllib3HTTPSConnection):
        _crawler_tracker = tracker

    class TrackedHTTPPool(HTTPConnectionPool):
        ConnectionCls = TrackedHTTP

    class TrackedHTTPSPool(HTTPSConnectionPool):
        ConnectionCls = TrackedHTTPS

    adapter = HTTPAdapter()
    adapter.poolmanager.pool_classes_by_scheme = {
        "http": TrackedHTTPPool,
        "https": TrackedHTTPSPool,
    }
    return adapter


def _owned_session(tracker):
    session = requests.Session()
    # Environment proxies would bypass the per-hop destination checks.
    session.trust_env = False
    adapter = _tracked_adapter(tracker)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


def _abort_response(response):
    """Wake a worker blocked in a socket read when its deadline expires."""
    raw = getattr(response, "raw", None)
    shutdown = getattr(raw, "shutdown", None)
    if callable(shutdown):
        try:
            shutdown()
        except (OSError, ValueError, RuntimeError):
            pass
    # Fake/alternative transports may not expose urllib3's shutdown helper.
    sock = getattr(getattr(getattr(raw, "_fp", None), "fp", None), "raw", None)
    sock = getattr(sock, "_sock", None)
    if sock is not None:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
    _close_response(response)


def _read_limited(response, limit, check=None):
    """Read decoded response bytes in chunks and halt before crossing a limit."""
    if check is not None:
        check()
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
        if check is not None:
            check()
        if not chunk:
            continue
        size += len(chunk)
        if size > limit:
            raise _BodyTooLarge
        chunks.append(chunk)
    if check is not None:
        check()
    return b"".join(chunks)


def _close_response(response):
    close = getattr(response, "close", None)
    if callable(close):
        try:
            close()
        except Exception:
            pass


def _attempt_request(state, session, url, limiter, *, deadline, clock, resolver,
                     max_bytes, reject_soft_404):
    """One retry attempt; every redirect hop and body read shares one deadline."""
    def check():
        if state.abort.is_set() or clock() >= deadline:
            raise _RequestExpired

    def failed(error, *, retry):
        return {"ok": False, "error": error, "retry": retry}

    def timed_out():
        return failed({"error": "request_timeout"}, retry=True)

    try:
        current = url
        seen = {url}
        for hop in range(MAX_REDIRECTS + 1):
            check()
            try:
                _check_public_target(current, resolver)
            except requests.RequestException as exc:
                return failed({"error": type(exc).__name__}, retry=True)
            except CrawlerError:
                return failed({"error": "unsafe_target", "permanent": True}, retry=False)
            check()
            limiter.wait(current, abort=state.abort, deadline=deadline)
            check()
            remaining = deadline - clock()
            if remaining <= 0:
                raise _RequestExpired
            try:
                response = session.get(
                    current, timeout=(remaining, remaining), allow_redirects=False, stream=True,
                    headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"},
                )
            except requests.Timeout:
                return timed_out()
            except requests.RequestException as exc:
                if state.abort.is_set() or clock() >= deadline:
                    return timed_out()
                return failed({"error": type(exc).__name__}, retry=True)
            if not state.attach(response):
                _close_response(response)
                raise _RequestExpired
            try:
                status = getattr(response, "status_code", None)
                if not isinstance(status, int):
                    return failed({"error": "invalid_status", "permanent": True}, retry=False)
                if status in REDIRECT_STATUSES:
                    location = _header(response, "Location")
                    if not location:
                        return failed({"error": "redirect_without_location",
                                       "status": status, "permanent": True}, retry=False)
                    try:
                        next_url = urldefrag(urljoin(current, location)).url
                    except ValueError:
                        return failed({"error": "malformed_redirect",
                                       "status": status, "permanent": True}, retry=False)
                    if next_url in seen:
                        return failed({"error": "redirect_loop",
                                       "status": status, "permanent": True}, retry=False)
                    if hop == MAX_REDIRECTS:
                        return failed({"error": "too_many_redirects",
                                       "status": status, "permanent": True}, retry=False)
                    seen.add(next_url)
                    current = next_url
                    continue
                if 200 <= status < 300:
                    try:
                        body = _read_limited(response, max_bytes, check)
                    except _BodyTooLarge:
                        return failed({"error": "response_too_large", "status": status,
                                       "permanent": True, "limit_exceeded": True}, retry=False)
                    except requests.RequestException as exc:
                        if state.abort.is_set() or clock() >= deadline:
                            return timed_out()
                        return failed({"error": type(exc).__name__}, retry=True)
                    if body:
                        if reject_soft_404:
                            kind = _soft_404_kind(response, body)
                            if kind is not None:
                                retry = kind in RETRYABLE_SOFT_404_KINDS
                                return failed({"error": "soft_404", "status": status, "kind": kind},
                                              retry=retry)
                        return {"ok": True, "response": response, "body": body, "final_url": current}
                    return failed({"error": "empty_response", "status": status}, retry=True)
                retry = status in RETRYABLE_STATUSES or 500 <= status <= 599
                return failed({"error": f"http_{status}", "status": status}, retry=retry)
            finally:
                state.detach(response)
                _close_response(response)
    except _RequestExpired:
        return timed_out()


def _fetch(session, url, limiter, *, timeout_s, retries, resolver, max_bytes,
           clock=time.monotonic, reject_soft_404=True, tracker=None, run_state=None):
    """Return (response, body, final_url, diagnostics); body is bounded.

    The timeout covers each complete attempt (all redirects, waiting between
    hops, and streaming the body). It is not a connect or per-read idle timeout.
    """
    errors = []
    final_url = url
    for attempt in range(1, retries + 1):
        deadline = clock() + timeout_s
        state = _AttemptState(deadline)
        if tracker is not None:
            tracker.set_attempt(state)
        worker = threading.Thread(
            target=lambda: _run_attempt(state, session, url, limiter, deadline=deadline,
                                        clock=clock, resolver=resolver, max_bytes=max_bytes,
                                        reject_soft_404=reject_soft_404),
            name="crawler-request", daemon=True,
        )
        worker.start()
        finished = state.finished.is_set()
        while not finished:
            remaining = state.deadline - clock()
            if remaining <= 0:
                break
            # Short waits keep the wake-up overshoot of OS timers bounded.
            finished = state.finished.wait(min(remaining, 0.01))
        if not finished:
            # The worker can finish between the last timed wait and this
            # check. Carry that observation forward before marking it blocked.
            finished = state.finished.is_set()
            if not finished:
                state.cancel()
                finished = state.finished.wait(ABANDON_GRACE_S)
        if not finished and run_state is not None:
            # An injected/blocking transport that ignoring cancellation must not
            # be reused concurrently for another retry, fallback, or case.
            run_state.blocked = True
        if finished and state.exception is not None:
            raise state.exception
        if not finished or state.outcome is None:
            outcome = {"ok": False, "error": {"error": "request_timeout"}, "retry": True}
        else:
            outcome = state.outcome
        if outcome["ok"]:
            return outcome["response"], outcome["body"], outcome["final_url"], []
        error = dict(outcome["error"])
        error["attempt"] = attempt
        errors.append(error)
        if not finished or not outcome["retry"]:
            return None, None, final_url, errors
    return None, None, final_url, errors


def _run_attempt(state, *args, **kwargs):
    """Thread boundary that always publishes either an outcome or its exception."""
    try:
        outcome = _attempt_request(state, *args, **kwargs)
    except BaseException as exc:
        state.publish(exception=exc)
    else:
        state.publish(outcome=outcome, clock=kwargs.get("clock"))


def _content_type(response) -> str | None:
    value = _header(response, "Content-Type")
    return value.split(";", 1)[0].strip().casefold() or None if value else None


_MISSING_ZH = re.compile(
    r"^(?:(?:很|非常|十分)?(?:抱歉|对不起)|温馨提示|提示)?[，,！!：:\s]*"
    r"(?:404(?:错误|页面)?[，,！!：:\-—–\s]*)?"
    r"(?:您|你|该|此)?(?:所)?(?:访问的|请求的|要找的|查找的|浏览的)?"
    r"(?:(?:找不到|无法找到|未找到)(?:您|你)?(?:(?:想要|需要|要找|要)(?:的)?)?"
    r"(?:页面|网页|内容|文章|帖子|主题)"
    r"|(?:页面|网页|内容|文章|帖子|主题)"
    r"(?:不存在|未找到|找不到|已(?:经)?被删除|已删除|走丢了|无法访问|暂时无法访问))"
    r"(?:(?:或者?|或)(?:不存在|已被删除|已删除))?"
    r"(?:[，,。.!！…：:\s\-—_|·].*)?$"
)
_MISSING_EN_PLAIN = {"not found", "content not found", "file not found", "resource not found",
                     "page unavailable", "this page is unavailable"}
_MISSING_EN = re.compile(
    r"^(?:(?:sorry|oops|whoops)\s*[,!:-]?\s*)?"
    r"(?:(?:the|this|that)\s+)?(?:page|url|resource|file|content)\b"
    r".*\b(?:not\s+found|does\s+not\s+exist|doesn't\s+exist|isn't\s+available|"
    r"is\s+not\s+available|cannot\s+be\s+found|can't\s+be\s+found|couldn't\s+be\s+found|"
    r"could\s+not\s+be\s+found|is\s+missing|is\s+unavailable)\b.*$"
)
_ACCESS_DENIED_ZH = re.compile(
    r"^(?:(?:很|非常)?(?:抱歉|对不起)[，,！!：:\s]*)?"
    r"(?:403(?:\s*禁止访问)?|访问被拒绝|拒绝访问|禁止访问|无权访问|无权查看|"
    r"没有权限|权限不足|您没有权限(?:访问.*)?|你无权访问.*|您无权访问.*|"
    r"该内容仅限.*)(?:\s*[-_|·—–:].*)?$"
)
_ACCESS_DENIED_EN = re.compile(
    r"^(?:(?:http\s*)?403\s+)?(?:forbidden|access denied|permission denied|unauthorized|403)"
    r"(?:\s*[-_|·—–:]\s*.*)?$"
)
_GENERIC_ERROR_ZH = re.compile(
    r"^(?:抱歉[，,！!：:\s]*)?(?:出错了|发生错误|出现错误|系统错误|服务器错误|"
    r"系统异常|服务异常|页面出错|页面加载失败|加载失败|访问出错|内部服务器错误|"
    r"服务不可用|网关错误|网关超时|请求超时|网络异常|网络错误)(?:\s*[-_|·—–:].*)?$"
)
_GENERIC_ERROR_EN = re.compile(
    r"^(?:(?:http\s*)?(?:4\d\d|5\d\d)\s+)?(?:internal server error|server error|"
    r"service unavailable|bad gateway|gateway timeout|bad request|request timeout)"
    r"(?:\s*[-_|·—–:]\s*.*)?$"
)
_LOGIN_HEADING = re.compile(
    r"(?:请(?:先)?登录|用户登录|会员登录|账号登录|帐号登录|登录|登陆|"
    r"sign\s+in|log\s+in|login)",
    re.IGNORECASE,
)
_LOGIN_ARTICLE = re.compile(
    r"(?:指南|教程|帮助|方法|步骤|攻略|常见问题|说明|介绍|how\s+to|helper|"
    r"faq|guide|tutorial|help)",
    re.IGNORECASE,
)
_LOGIN_ACTION = re.compile(r"(?:登录|登陆|sign\s+in|log\s+in|login)", re.IGNORECASE)
_AUTH_PROMPT = re.compile(
    r"^(?:(?:温馨提示|提示)[：:\s]*)?(?:您)?(?:请先登录|请登录|需要登录|"
    r"(?:请|需要)?登录后(?:才能|才可|方可|继续|查看|浏览|下载|访问|使用).*|"
    r"仅限(?:已登录)?用户|用户未登录|尚未登录|登录已过期|登录失效|"
    r"please\s+(?:log\s+in|sign\s+in)|sign\s+in\s+to\s+continue|login\s+required)"
    r"(?:[，,。.!！：:\s].*)?$",
    re.IGNORECASE,
)
_STANDALONE_404 = re.compile(
    r"^(?:(?:http\s*)?404\s*(?:not\s+found|error|错误|错误页面|页面不存在|页面未找到)"
    r"|(?:error\s*)?404\s*[-—–:]\s*(?:not\s+found|页面不存在|页面未找到)"
    r"|404\s+page\s+not\s+found)(?:\s*[-_|·—–:]\s*.*)?$",
    re.IGNORECASE,
)


def _normal_text(value: str) -> str:
    return re.sub(r"\s+", " ", str(value)).strip()


def _canonical_text(value: str) -> str:
    return _normal_text(value).casefold().strip(" \t\r\n!！。.:：,，、;；-—_~～…\"'“”‘’")


def _is_chrome_tag(tag) -> bool:
    if tag.name in {"header", "nav", "footer", "aside"}:
        return True
    role = str(tag.get("role", "")).casefold()
    if role in {"banner", "navigation", "contentinfo", "search"}:
        return True
    values = tag.get("class") or []
    if isinstance(values, str):
        values = [values]
    tokens = [*values, tag.get("id", "")]
    return any(isinstance(token, str) and re.search(
        r"(?:^|[-_])(?:header|footer|nav|navigation|navbar|menu|breadcrumb|copyright)(?:$|[-_])",
        token.casefold()) for token in tokens)


def _content_visible_text(soup) -> str:
    """Visible text after removing site chrome, including non-semantic footers."""
    pieces = []
    for node in soup.find_all(string=True):
        if isinstance(node, (Comment, Doctype)):
            continue
        if any(_is_chrome_tag(parent) for parent in node.parents
               if getattr(parent, "name", None)):
            continue
        text = _normal_text(str(node))
        if text:
            pieces.append(text)
    return " ".join(pieces)


def _soft_404_kind(response, html: bytes) -> str | None:
    """Return a conservative soft-404 kind for an HTML page, or None.

    This intentionally looks at document titles, headings, short paragraphs and
    login controls rather than arbitrary body keywords. A site can still render
    a novel error/login page or an article that mimics one; no byte-only
    classifier can prove the semantic status of an HTTP 200 response.
    """
    content_type = _content_type(response)
    sniff = html[:2048].lstrip().removeprefix(b"\xef\xbb\xbf").lower()
    looks_html = sniff.startswith((b"<html", b"<!doctype html", b"<head", b"<body", b"<title",
                                   b"<!--", b"<meta", b"<h1", b"<div", b"<p"))
    # A wrong image/octet-stream Content-Type does not make an HTML login or
    # error page an image. Inspect the bytes when they have a clear HTML prefix.
    if content_type not in {"text/html", "application/xhtml+xml"} and not looks_html:
        return None
    try:
        soup = BeautifulSoup(html, "html.parser")
    except (ValueError, TypeError):
        return None
    for tag in soup(["script", "style", "noscript", "template", "svg"]):
        tag.decompose()
    title = _normal_text(soup.title.get_text(" ", strip=True)) if soup.title else ""
    headings = [_normal_text(tag.get_text(" ", strip=True)) for tag in soup.find_all(["h1", "h2", "h3"])]
    paragraphs = [_normal_text(tag.get_text(" ", strip=True)) for tag in soup.find_all("p")]
    prominent = [text for text in [title, *headings] if text]
    content_length = len(_content_visible_text(soup))

    for text in [*prominent, *paragraphs]:
        lower = text.casefold()
        compact = re.sub(r"\s+", "", text.casefold())
        bare_status = compact in {"404", "404error", "error404", "http404"}
        if bare_status and (text in prominent or content_length <= 600):
            return "not_found"
        if _STANDALONE_404.fullmatch(lower):
            return "not_found"
        if lower.strip(" .!。！") in _MISSING_EN_PLAIN:
            return "not_found"
        if _MISSING_ZH.fullmatch(compact) or _MISSING_EN.fullmatch(lower):
            return "not_found"
    for text in prominent:
        canonical = _canonical_text(text)
        compact = re.sub(r"\s+", "", canonical)
        lower = _normal_text(text).casefold()
        if _ACCESS_DENIED_ZH.fullmatch(compact) or _ACCESS_DENIED_EN.fullmatch(lower):
            return "access_denied"
        if _GENERIC_ERROR_ZH.fullmatch(compact) or _GENERIC_ERROR_EN.fullmatch(lower):
            return "error_page"

    def inside_chrome(tag):
        return any(_is_chrome_tag(parent) for parent in tag.parents
                   if getattr(parent, "name", None))

    if content_length <= 1200:
        prompt_candidates = [title] if title else []
        for tag in soup.find_all(["h1", "h2", "h3", "p"]):
            if not inside_chrome(tag):
                prompt_candidates.append(_normal_text(tag.get_text(" ", strip=True)))
        for text in prompt_candidates:
            if (_AUTH_PROMPT.fullmatch(re.sub(r"\s+", "", text.casefold()).strip("。.!！ ")) and
                    len(text) >= max(4, content_length * 0.25)):
                return "login_required"
    # A login dialog in an article is chrome, not the document's main content.
    # Require the login wording/controls to account for a substantive share of
    # a short page; a fixed length threshold alone would still reject abstracts.
    scoped_login_text = len(title) if (title and _LOGIN_HEADING.search(title) and
                                        not _LOGIN_ARTICLE.search(title)) else 0
    full_login_text = scoped_login_text
    for tag in soup.find_all(["h1", "h2", "h3"]):
        if tag.find_parent("form") is not None:
            continue
        text = _normal_text(tag.get_text(" ", strip=True))
        if (_LOGIN_HEADING.search(text) and not _LOGIN_ARTICLE.search(text) and
                len(text) >= 4):
            full_login_text += len(text)
            if not inside_chrome(tag):
                scoped_login_text += len(text)
    scoped_login_controls = 0
    full_login_controls = 0
    for form in soup.find_all("form"):
        form_text = _normal_text(form.get_text(" ", strip=True))
        form_has_password = any(str(tag.get("type", "")).casefold() == "password" and
                                not tag.has_attr("disabled") for tag in form.find_all("input"))
        has_submit = any(tag.get("type", "").casefold() in {"submit", "button"} or
                         tag.name == "button" for tag in form.find_all(["button", "input"]))
        if form_has_password or (has_submit and _LOGIN_ACTION.search(form_text)):
            full_login_controls += 1
            full_login_text += len(form_text)
            if not inside_chrome(form):
                scoped_login_controls += 1
                scoped_login_text += len(form_text)
    if (content_length <= 600 and scoped_login_controls and
            scoped_login_text >= max(4, content_length * 0.25)):
        return "login_required"
    # If the entire body is a login-oriented header/landing template, evaluate
    # it as a whole. Do not fall back merely because semantic article/main tags
    # are absent: a div-based CMS article still has substantive non-login text.
    body_text = _content_visible_text(soup.body) if soup.body is not None else ""
    remaining_text = max(0, len(body_text) - scoped_login_text)
    if remaining_text <= 8 and full_login_controls:
        visible = _normal_text(soup.get_text(" ", strip=True))
        if full_login_text >= max(4, len(visible) * 0.25):
            return "login_required"
    return None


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
                max_page_bytes, max_image_bytes, max_images, clock, tracker, run_state):
    errors = []
    page = None
    chosen = None
    for candidate in case["candidates"]:
        response, body, final_url, diagnostics = _fetch(
            session, candidate["url"], limiter, timeout_s=timeout_s, retries=retries,
            resolver=resolver, max_bytes=max_page_bytes, clock=clock, reject_soft_404=True,
            tracker=tracker, run_state=run_state,
        )
        if response is not None:
            page, raw, chosen = response, body, candidate
            break
        errors.append({"field": candidate["field"], "url": candidate["url"], "attempts": diagnostics})
        if run_state.blocked:
            break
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
            resolver=resolver, max_bytes=max_image_bytes, clock=clock,
            tracker=tracker, run_state=run_state,
        )
        if response is None:
            permanent = bool(diagnostics) and all(item.get("permanent") for item in diagnostics)
            entry["image_errors"].append({"url": image_url if not permanent else "<redacted>",
                                          "attempts": diagnostics, "permanent": permanent})
            if run_state.blocked:
                break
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
    if (isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float)) or
            not math.isfinite(timeout_s) or timeout_s <= 0):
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
    tracker = _SocketTracker() if owns_session else None
    if owns_session:
        session = _owned_session(tracker)
    run_state = _RunState()
    result = {"index_sha256": index_digest, "total": len(cases), "skipped": 0,
              "attempted": 0, "attempted_ok": 0, "attempted_partial": 0,
              "attempted_failed": 0, "aborted": None}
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
                                max_page_bytes, max_image_bytes, max_images_per_page, clock,
                                tracker, run_state)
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
            if run_state.blocked:
                break
    finally:
        if owns_session:
            session.close()
    statuses = [entry.get("status") for entry in manifest["cases"].values()]
    result["ok_cases"] = statuses.count("ok")
    result["partial_cases"] = statuses.count("partial")
    result["failed_cases"] = statuses.count("failed")
    result["missing_cases"] = max(0, len(cases) - len(manifest["cases"]))
    if run_state.blocked:
        result["aborted"] = "request_timeout"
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
