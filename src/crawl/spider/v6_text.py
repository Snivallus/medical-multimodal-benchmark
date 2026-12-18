"""Retrieve original text for explicitly screened cases. No image downloads."""
import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import json
from pathlib import Path
import random
import re
import sys
import time
from contextlib import contextmanager

from bs4 import BeautifulSoup
import requests

if __package__:
    from . import crawl_cases as spider
else:
    import crawl_cases as spider

WORK = Path(__file__).resolve().parents[3] / ".tmp/v6_build"
AGENT = "MedicalBenchmarkResearch/1.0"
SOURCE = re.compile(r"https://m\.iiyi\.com/bl/d-(\d+)\.html")


class Pause(RuntimeError):
    """Stop the whole queue on access restrictions or persistent failures."""


def retry_after(value):
    if not value:
        return 0
    try:
        return max(0, int(value))
    except ValueError:
        try:
            return max(0, parsedate_to_datetime(value).timestamp() - time.time())
        except (TypeError, ValueError, OverflowError):
            return 0


def get_page(session, url):
    for attempt in range(6):
        wait = 0
        try:
            response = session.get(url, timeout=(10, 30), allow_redirects=False,
                                   headers={"User-Agent": AGENT})
        except (requests.Timeout, requests.ConnectionError):
            pass
        else:
            status = response.status_code
            if status in (404, 410):
                return None
            if status == 200:
                if not response.encoding or response.encoding.lower() == "iso-8859-1":
                    response.encoding = response.apparent_encoding or "utf-8"
                soup = BeautifulSoup(response.text, "html.parser")
                if spider.is_verification_page(soup) or any(
                        token in soup.get_text(" ", strip=True)
                        for token in ("请输入验证码", "安全验证", "访问过于频繁", "访问受限")):
                    raise Pause("Verification or access restriction")
                return response.content, soup
            if status not in (408, 429, 500, 502, 503, 504):
                raise Pause(f"Unexpected HTTP {status}")
            wait = retry_after(response.headers.get("Retry-After"))
            if status == 429:
                wait = max(60 * 2**attempt, wait)
        if attempt == 5:
            raise Pause("Retries exhausted. Preserve queue for a later run.")
        time.sleep(max(wait, 10 * 2**attempt) + random.uniform(0, 1))


def save(path, content):
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(content)
    tmp.replace(path)


def cache_mobile(row, root, raw, soup, fetched_at):
    """Store only the original page, never a challenge, wrong patient or teaser."""
    idx, url = row["case_idx"], row["url"]
    match = SOURCE.fullmatch(url)
    ids = set(re.findall(r"""\bvar\s+aid\s*=\s*['"]?(\d+)\b""", str(soup)))
    if not match or ids != {match[1]}:
        raise Pause("Missing or mismatched case identifier")
    case = spider.parse_mobile_case(soup, url, idx)
    groups = [v for v in case["内容"].values() if isinstance(v, dict)]
    fields = {k for group in groups for k, v in group.items() if v.strip()}
    if not (case["标题"] and fields.intersection({"主诉", "现病史"})
            and fields.intersection({"诊断结果", "初步诊断", "诊治经过"})):
        raise Pause("Incomplete case, inspect template before resuming")
    directory = root / f"case_{idx:04d}"
    directory.mkdir(parents=True, exist_ok=True)
    if (directory / "case.json").exists():
        raise Pause("Cache already populated")
    record = dict(case_idx=idx, url=url, retrieved_url=url, site="mobile",
                  fetched_at=fetched_at, html_sha256=hashlib.sha256(raw).hexdigest(), case=case)
    save(directory / "mobile.html", raw)
    save(directory / "case.json", json.dumps(record, ensure_ascii=False, indent=2).encode())
    return "mobile"


def retrieve(row, session, root):
    idx = row["case_idx"]
    directory = root / f"case_{idx:04d}"
    directory.mkdir(parents=True, exist_ok=True)
    output = directory / "case.json"
    if output.exists():
        old = json.loads(output.read_bytes())
        html = directory / (old["site"] + ".html")
        if (old["url"] != row["url"] or old["case_idx"] != idx or
                hashlib.sha256(html.read_bytes()).hexdigest() != old["html_sha256"]):
            raise Pause("Cached source mismatch")
        return "cached"
    if not SOURCE.fullmatch(row["url"]):
        raise Pause("Unexpected original URL")
    time.sleep(random.uniform(20, 40))
    page = get_page(session, row["url"])
    if page is None:
        return "unavailable"
    return cache_mobile(row, root, *page, datetime.now(timezone.utc).isoformat())


@contextmanager
def source_session():
    """Use one queue across manual runs, the batch runner and prefetch."""
    directory = WORK / "batch"
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / "source.lock").open("a+b") as lock:
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with requests.Session() as session:
            yield session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="*", type=int, help="Upstream IDs after visual triage")
    parser.add_argument("--priority", action="store_true", help="Cache outstanding priority sources")
    parser.add_argument("--watch", action="store_true", help="Wait for additional visually approved sources")
    args = parser.parse_args()
    rows = {r["case_idx"]: r for r in map(json.loads, (WORK / "intake/cases.jsonl").read_bytes().splitlines())}
    if bool(args.ids) == args.priority:
        parser.error("Supply screened IDs or --priority")
    queue = list(dict.fromkeys(args.ids))
    def planned():
        done = {json.loads(p.read_bytes())["case_idx"] for p in (WORK/"reviews").glob("*.json")}
        result = [r["case_idx"] for r in map(json.loads, (WORK/"screen/triage.jsonl").read_bytes().splitlines())
                  if r["route"] == "priority" and r["case_idx"] not in done]
        for path in sorted((WORK/"needs_source").glob("*.json")):
            idx = json.loads(path.read_bytes())["case_idx"]
            if idx not in done:
                result.append(idx)
        return list(dict.fromkeys(result))
    if args.watch and not args.priority:
        parser.error("--watch requires --priority")
    if args.priority:
        queue = planned()
    if any(i not in rows or rows[i]["state"] == "excluded" for i in queue):
        parser.error("Unknown or excluded case")
    pause = WORK / "batch/mobile.pause"
    with source_session() as session:
        while True:
            for idx in queue:
                if pause.exists() or (WORK/"batch/STOP").exists():
                    raise SystemExit("Source collection paused")
                if idx not in rows or rows[idx]["state"] == "excluded":
                    raise Pause("Unknown or excluded requested source")
                unavailable = WORK/"source_unavailable"/f"{idx}.json"
                if unavailable.exists():
                    continue
                # Watch mode only fetches missing originals, reducing log and disk churn.
                if args.watch and (WORK/"raw"/f"case_{idx:04d}"/"case.json").exists():
                    continue
                try:
                    status = retrieve(rows[idx], session, WORK / "raw")
                except (Pause, requests.RequestException) as exc:
                    if not isinstance(exc, Pause):
                        exc = Pause(type(exc).__name__)
                    pause.write_text(f"{idx} {exc}", encoding="utf8")
                    raise SystemExit(f"Paused at case {idx}: {exc}") from exc
                if status == "unavailable":
                    unavailable.parent.mkdir(exist_ok=True)
                    save(unavailable, json.dumps(dict(case_idx=idx, status=status,
                         checked_at=datetime.now(timezone.utc).isoformat())).encode())
                print(datetime.now(timezone.utc).isoformat(), idx, status, flush=True)
            if not args.watch:
                return
            if pause.exists() or (WORK/"batch/STOP").exists():
                raise SystemExit("Source collection paused")
            time.sleep(30)
            queue = planned()


if __name__ == "__main__":
    main()
