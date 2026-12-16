"""Retrieve original text for explicitly screened cases. No image downloads."""
import argparse
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import hashlib
import json
from pathlib import Path
import random
import time

from bs4 import BeautifulSoup
import requests

if __package__:
    from . import crawl_cases as spider
else:
    import crawl_cases as spider

WORK = Path(__file__).resolve().parents[3] / ".tmp/v6_build"
AGENT = "MedicalBenchmarkResearch/1.0"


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
        if attempt == 5:
            raise Pause("Retries exhausted. Preserve queue for a later run.")
        time.sleep(max(wait, 10 * 2**attempt) + random.uniform(0, 1))


def save(path, content):
    tmp = path.with_suffix(path.suffix + ".part")
    tmp.write_bytes(content)
    tmp.replace(path)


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
    for url, site in spider.candidate_pages(row["url"], "desktop"):
        time.sleep(random.uniform(3, 6))
        page = get_page(session, url)
        if page is None:
            continue
        raw, soup = page
        case = spider.TEMPLATE_PARSERS[site](soup, url, idx)
        if not case.get("标题") or not case.get("内容"):
            continue
        record = dict(case_idx=idx, url=row["url"], retrieved_url=url, site=site,
                      fetched_at=datetime.now(timezone.utc).isoformat(),
                      html_sha256=hashlib.sha256(raw).hexdigest(), case=case)
        save(directory / (site + ".html"), raw)
        save(output, json.dumps(record, ensure_ascii=False, indent=2).encode())
        return site
    return "unavailable_or_parse_failure"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", nargs="+", type=int, help="Upstream IDs after visual triage")
    args = parser.parse_args()
    rows = {r["case_idx"]: r for r in map(json.loads, (WORK / "intake/cases.jsonl").read_bytes().splitlines())}
    queue = list(dict.fromkeys(args.ids))
    if any(i not in rows or rows[i]["state"] == "excluded" for i in queue):
        parser.error("Unknown or excluded case")
    with requests.Session() as session:
        for idx in queue:
            try:
                status = retrieve(rows[idx], session, WORK / "raw")
            except Pause as exc:
                raise SystemExit(f"Paused at case {idx}: {exc}") from exc
            print(idx, status, flush=True)


if __name__ == "__main__":
    main()
