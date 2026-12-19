import hashlib
import json
from pathlib import Path
from contextlib import nullcontext
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from crawler import CrawlerError, build_plan, crawl, load_index


ROOT = Path(__file__).resolve().parents[2]
REAL_INDEX = ROOT / "benchmark/sources/index.jsonl"


def public_resolver(host, port):
    return ["93.184.216.34"]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class FakeResponse:
    def __init__(self, status=200, content=b"", url=None, headers=None):
        self.status_code = status
        self.content = content
        self.url = url
        self.headers = headers or {}


class SlowStreamResponse(FakeResponse):
    """Emit small chunks often enough for an idle timeout, but never finish in budget."""

    def __init__(self, status=200, content=b"", url=None, headers=None, *, delay=0.012, chunks=30):
        super().__init__(status, content, url, headers)
        self.delay = delay
        self.chunks = chunks
        self.closed = False

    def iter_content(self, chunk_size=64 * 1024):
        for _ in range(self.chunks):
            time.sleep(self.delay)
            if self.closed:
                return
            yield b"<html>partial"

    def close(self):
        self.closed = True


class CloseAdvancesResponse(FakeResponse):
    def __init__(self, status, content, url, clock, *, advance):
        super().__init__(status, content, url)
        self.clock = clock
        self.advance = advance

    def close(self):
        self.clock[0] += self.advance


class FakeSession:
    def __init__(self, routes, clock=None):
        self.routes = routes
        self.calls = []
        self.clock = clock

    def get(self, url, **kwargs):
        self.calls.append((url, None if self.clock is None else self.clock()))
        route = self.routes.get(url)
        if route is None:
            return FakeResponse(404, b"", url=url)
        if callable(route):
            route = route(url)
        if isinstance(route, list):
            route = route.pop(0)
        if isinstance(route, Exception):
            raise route
        if route.url is None:
            route.url = url
        return route

    def close(self):
        pass


def write_index(root: Path, rows: list[dict]):
    package = root / "benchmark"
    sources = package / "sources"
    sources.mkdir(parents=True)
    path = sources / "index.jsonl"
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    (package / "MANIFEST.json").write_text("{}\n", encoding="utf-8")
    return package, path


class RealIndexPlanTest(unittest.TestCase):
    def test_all_256_real_rows_parse_and_plan_primary_fallback_without_network(self):
        rows = load_index(REAL_INDEX)
        plan = build_plan(REAL_INDEX)
        self.assertEqual(len(rows), len(plan), 256)
        self.assertEqual(len({row["case_idx"] for row in rows}), 256)
        self.assertTrue(all(type(row["case_idx"]) is int and row["case_idx"] > 0 for row in rows))
        two_candidate = 0
        for row, entry in zip(rows, plan):
            self.assertEqual(entry["case_idx"], row["case_idx"])
            self.assertEqual(entry["candidates"][0], {"field": "retrieved_url", "url": row["retrieved_url"]})
            urls = [candidate["url"] for candidate in entry["candidates"]]
            self.assertTrue(all(url.startswith("https://") for url in urls))
            if row["source_url"] != row["retrieved_url"]:
                two_candidate += 1
                self.assertEqual(entry["candidates"][1], {"field": "source_url", "url": row["source_url"]})
            else:
                self.assertEqual(len(entry["candidates"]), 1)
        self.assertEqual(two_candidate, 38)

    def test_invalid_index_is_rejected_before_any_network_use(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "index.jsonl"
            path.write_text('{"case_idx": 1, "retrieved_url": "ftp://x", "source_url": "https://x"}\n',
                            encoding="utf-8")
            with self.assertRaises(CrawlerError):
                load_index(path)


class CrawlBehaviorTest(unittest.TestCase):
    def test_fallback_downloads_raw_html_and_images_and_deduplicates_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            html_one = (b'<html><body><img src="/img/a.png" data-src="//cdn.test/b.jpg">'
                        b'<img src="/img/a.png"><img src="data:image/png;base64,AAAA"></body></html>')
            html_two = b'<html><img src="https://fallback.test/img/a.png"></html>'
            image_one = b"\x89PNG\r\n\x1a\nraw-image-one-bytes"
            image_two = b"raw-jpeg-two-bytes"
            rows = [
                {"case_idx": 1, "retrieved_url": "https://primary.test/one",
                 "source_url": "https://fallback.test/one", "html_sha256": "0" * 64},
                {"case_idx": 2, "retrieved_url": "https://primary.test/two",
                 "source_url": "https://primary.test/two", "html_sha256": sha(html_two)},
            ]
            package, index = write_index(root, rows)
            session = FakeSession({
                "https://primary.test/one": FakeResponse(404),
                "https://fallback.test/one": FakeResponse(200, html_one, headers={"Content-Type": "text/html; charset=utf-8"}),
                "https://primary.test/two": FakeResponse(200, html_two),
                "https://fallback.test/img/a.png": FakeResponse(200, image_one, headers={"content-type": "image/png"}),
                "https://cdn.test/b.jpg": FakeResponse(200, image_two, headers={"content-type": "image/jpeg"}),
            })
            output = root / "crawl-output"
            result = crawl(index, output, session=session, min_interval_s=0, resolver=public_resolver)
            self.assertEqual(result["status"], "complete")
            self.assertEqual((result["attempted"], result["attempted_ok"], result["failed_cases"]), (2, 2, 0))
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["schema"], "crawler-fetch-manifest")
            self.assertEqual(manifest["index_sha256"], sha(index.read_bytes()))
            self.assertEqual(len(manifest["cases"]), 2)
            one, two = manifest["cases"]["1"], manifest["cases"]["2"]
            self.assertTrue(one["page"]["fallback_used"])
            self.assertEqual(one["page"]["url"], "https://fallback.test/one")
            self.assertTrue(one["page"]["changed"])
            self.assertEqual(one["page"]["sha256"], sha(html_one))
            self.assertEqual((output / one["page"]["path"]).read_bytes(), html_one)
            self.assertEqual([image["url"] for image in one["images"]],
                             ["https://fallback.test/img/a.png", "https://cdn.test/b.jpg"])
            self.assertEqual(len(two["images"]), 1)
            # Same raw bytes from two pages are stored once at one content-addressed path.
            self.assertEqual(one["images"][0]["path"], two["images"][0]["path"])
            self.assertEqual(one["images"][0]["sha256"], sha(image_one))
            self.assertEqual((output / one["images"][0]["path"]).read_bytes(), image_one)
            self.assertEqual((output / one["images"][1]["path"]).read_bytes(), image_two)
            self.assertFalse(two["page"]["changed"])
            self.assertFalse(two["page"]["fallback_used"])
            self.assertEqual(session.calls[0][0], "https://primary.test/one")
            self.assertEqual(session.calls[1][0], "https://fallback.test/one")
            before = {path.relative_to(package).as_posix(): sha(path.read_bytes())
                      for path in package.rglob("*") if path.is_file()}
            for forbidden in (package, package / "out", package.parent):
                with self.subTest(forbidden=forbidden), self.assertRaises(CrawlerError):
                    crawl(index, forbidden, session=FakeSession({}), min_interval_s=0,
                          resolver=public_resolver)
            after = {path.relative_to(package).as_posix(): sha(path.read_bytes())
                     for path in package.rglob("*") if path.is_file()}
            self.assertEqual(before, after)

    def test_retry_and_rate_limit_wait_between_attempts_start_times(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            html = b"<html>retry fixture</html>"
            rows = [{"case_idx": 1, "retrieved_url": "https://retry.test/page",
                     "source_url": "https://retry.test/page", "html_sha256": sha(html)}]
            _, index = write_index(root, rows)
            now = [0.0]
            sleeps = []

            def clock():
                return now[0]

            def sleep(seconds):
                sleeps.append(seconds)
                now[0] += seconds

            session = FakeSession({"https://retry.test/page": [
                FakeResponse(503), FakeResponse(503), FakeResponse(200, html),
            ]}, clock=clock)
            result = crawl(index, root / "out", session=session, retries=3, min_interval_s=2,
                           clock=clock, sleep=sleep, resolver=public_resolver)
            self.assertEqual(result["status"], "complete")
            self.assertEqual([time for url, time in session.calls if url.endswith("/page")], [0, 2, 4])
            self.assertEqual(sleeps, [2, 2])

    def test_resume_skips_completed_retries_failed_and_refresh_preserves_old_html(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            old_html = b'<html><img src="/i.png"></html>'
            new_html = b'<html>changed<body><img src="/i.png"></body></html>'
            second_html = b"<html>second case</html>"
            image = b"raw image bytes"
            rows = [
                {"case_idx": 1, "retrieved_url": "https://a.test/one",
                 "source_url": "https://a.test/one", "html_sha256": sha(old_html)},
                {"case_idx": 2, "retrieved_url": "https://b.test/two",
                 "source_url": "https://b.test/two", "html_sha256": sha(second_html)},
            ]
            _, index = write_index(root, rows)
            output = root / "out"
            first_session = FakeSession({
                "https://a.test/one": FakeResponse(200, old_html),
                "https://a.test/i.png": FakeResponse(200, image),
                "https://b.test/two": FakeResponse(500),
            })
            first = crawl(index, output, session=first_session, retries=1, min_interval_s=0,
                          resolver=public_resolver)
            self.assertEqual(first["status"], "incomplete")
            self.assertEqual((first["ok_cases"], first["failed_cases"]), (1, 1))
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            old_page_path = manifest["cases"]["1"]["page"]["path"]
            self.assertFalse(manifest["cases"]["1"]["page"]["changed"])
            self.assertEqual(manifest["cases"]["2"]["status"], "failed")

            second_session = FakeSession({
                "https://b.test/two": FakeResponse(200, second_html),
            })
            second = crawl(index, output, session=second_session, retries=1, min_interval_s=0,
                           resolver=public_resolver)
            self.assertEqual((second["status"], second["skipped"], second["attempted"]), ("complete", 1, 1))
            self.assertFalse(any(url.startswith("https://a.test") for url, _ in second_session.calls))
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["cases"]["2"]["status"], "ok")
            self.assertFalse(manifest["cases"]["2"]["page"]["changed"])
            self.assertEqual((output / old_page_path).read_bytes(), old_html)

            refresh_session = FakeSession({
                "https://a.test/one": FakeResponse(200, new_html),
                "https://a.test/i.png": FakeResponse(200, image),
                "https://b.test/two": FakeResponse(200, second_html),
            })
            third = crawl(index, output, session=refresh_session, retries=1, min_interval_s=0,
                          refresh=True, resolver=public_resolver)
            self.assertEqual((third["status"], third["skipped"], third["attempted"]), ("complete", 0, 2))
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            changed = manifest["cases"]["1"]["page"]
            self.assertTrue(changed["changed"])
            self.assertEqual(changed["sha256"], sha(new_html))
            self.assertEqual(changed["recorded_html_sha256"], sha(old_html))
            self.assertNotEqual(changed["path"], old_page_path)
            self.assertEqual((output / old_page_path).read_bytes(), old_html)
            self.assertEqual((output / changed["path"]).read_bytes(), new_html)
            self.assertFalse(manifest["cases"]["2"]["page"]["changed"])

    def test_malformed_and_unsafe_image_candidates_are_recorded_and_never_fetched(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            html = (b'<html><head><base href="https://cdn.test/assets/"></head><body>'
                    b'<img src="a.png"><img src="http://[::1"><img src="https://user:secret@cdn.test/x.png">'
                    b'<img src="http://127.0.0.1/admin">'
                    b'<video><source src="https://media.test/movie.mp4" type="video/mp4"></video>'
                    b'<picture><source srcset="https://cdn.test/next.png 2x"></picture></body></html>')
            rows = [{"case_idx": 1, "retrieved_url": "https://page.test/show",
                     "source_url": "https://page.test/show", "html_sha256": sha(html)}]
            _, index = write_index(root, rows)
            session = FakeSession({
                "https://page.test/show": FakeResponse(200, html),
                "https://cdn.test/assets/a.png": FakeResponse(200, b"main-a"),
                "https://cdn.test/next.png": FakeResponse(200, b"next-picture"),
                "https://media.test/movie.mp4": FakeResponse(200, b"must-not-select-video"),
            })
            output = root / "out"
            result = crawl(index, output, session=session, retries=1, min_interval_s=0,
                           resolver=public_resolver)
            self.assertEqual(result["status"], "complete")
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            entry = manifest["cases"]["1"]
            self.assertEqual(entry["status"], "ok")
            self.assertEqual([item["url"] for item in entry["images"]],
                             ["https://cdn.test/assets/a.png", "https://cdn.test/next.png"])
            reasons = {item["error"] for item in entry["image_errors"] if "error" in item}
            reasons |= {attempt["error"] for item in entry["image_errors"]
                        for attempt in item.get("attempts", [])}
            self.assertEqual(reasons, {"malformed_url", "credential_bearing_url", "unsafe_target"})
            requested = [url for url, _ in session.calls]
            self.assertNotIn("https://media.test/movie.mp4", requested)
            self.assertFalse(any("127.0.0.1" in url or "secret" in url or "[::1" in url for url in requested))
            self.assertNotIn("secret", (output / "manifest.json").read_text(encoding="utf-8"))

    def test_private_dns_and_redirect_target_are_never_requested(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            html = (b'<html><img src="https://internal.test/private.png">'
                    b'<img src="https://redir.test/hop"></html>')
            rows = [{"case_idx": 1, "retrieved_url": "https://page.test/x",
                     "source_url": "https://page.test/x", "html_sha256": sha(html)}]
            _, index = write_index(root, rows)
            session = FakeSession({
                "https://page.test/x": FakeResponse(200, html),
                "https://redir.test/hop": FakeResponse(302, b"", headers={"Location": "https://127.0.0.1/admin"}),
                "https://127.0.0.1/admin": FakeResponse(200, b"must-not-request"),
                "https://internal.test/private.png": FakeResponse(200, b"must-not-request"),
            })

            def resolver(host, port):
                return ["127.0.0.1"] if host == "internal.test" else ["93.184.216.34"]

            result = crawl(index, root / "out", session=session, retries=1, min_interval_s=0,
                           resolver=resolver)
            self.assertEqual(result["status"], "complete")
            requested = [url for url, _ in session.calls]
            self.assertEqual(requested, ["https://page.test/x", "https://redir.test/hop"])
            manifest = json.loads((root / "out/manifest.json").read_text(encoding="utf-8"))
            entry = manifest["cases"]["1"]
            self.assertEqual(entry["status"], "ok")
            self.assertEqual(len(entry["image_errors"]), 2)
            self.assertTrue(all(item["permanent"] for item in entry["image_errors"]))
            self.assertNotIn("127.0.0.1", (root / "out/manifest.json").read_text(encoding="utf-8"))

    def test_redirect_hops_are_manual_and_rate_limited(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            html = b"<html>redirect final</html>"
            rows = [{"case_idx": 1, "retrieved_url": "https://same.test/start",
                     "source_url": "https://same.test/start", "html_sha256": sha(html)}]
            _, index = write_index(root, rows)
            now = [0.0]
            sleeps = []

            def clock():
                return now[0]

            def sleep(seconds):
                sleeps.append(seconds)
                now[0] += seconds

            session = FakeSession({
                "https://same.test/start": FakeResponse(302, b"",
                                                         headers={"Location": "https://same.test/next"}),
                "https://same.test/next": FakeResponse(200, html),
            }, clock=clock)
            result = crawl(index, root / "out", session=session, retries=1, min_interval_s=2,
                           clock=clock, sleep=sleep, resolver=public_resolver)
            self.assertEqual(result["status"], "complete")
            self.assertEqual(session.calls, [("https://same.test/start", 0), ("https://same.test/next", 2)])
            self.assertEqual(sleeps, [2])
            manifest = json.loads((root / "out/manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["cases"]["1"]["page"]["final_url"], "https://same.test/next")

    def test_resume_refuses_missing_or_changed_completed_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            html = b"<html><img src='/i.png'></html>"
            rows = [{"case_idx": 1, "retrieved_url": "https://a.test/one",
                     "source_url": "https://a.test/one", "html_sha256": sha(html)}]
            _, index = write_index(root, rows)
            output = root / "out"
            first = crawl(index, output, session=FakeSession({
                "https://a.test/one": FakeResponse(200, html),
                "https://a.test/i.png": FakeResponse(200, b"image"),
            }), retries=1, min_interval_s=0, resolver=public_resolver)
            self.assertEqual(first["status"], "complete")
            page = output / "pages" / (sha(html) + ".html")
            original = page.read_bytes()
            for damaged in (None, b"TAMPERED"):
                if damaged is None:
                    page.unlink()
                else:
                    page.write_bytes(damaged)
                session = FakeSession({})
                with self.assertRaises(CrawlerError):
                    crawl(index, output, session=session, retries=1, min_interval_s=0,
                          resolver=public_resolver)
                self.assertEqual(session.calls, [])
                page.write_bytes(original)
            self.assertEqual(page.read_bytes(), original)

    def test_copied_index_cannot_place_output_inside_frozen_package(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            package = root / "repo" / "benchmark"
            (package / "first_set").mkdir(parents=True)
            (package / "second_set").mkdir()
            (package / "sources").mkdir()
            (package / "MANIFEST.json").write_text("{}\n", encoding="utf-8")
            for name in ("first_set/items.jsonl", "second_set/items.jsonl", "sources/index.jsonl"):
                (package / name).write_text("", encoding="utf-8")
            index = root / "outside" / "index.jsonl"
            index.parent.mkdir()
            index.write_text(json.dumps({"case_idx": 1, "retrieved_url": "https://a.test/one",
                                         "source_url": "https://a.test/one"}) + "\n", encoding="utf-8")
            output = package / "crawler-out"
            with self.assertRaises(CrawlerError):
                crawl(index, output, session=FakeSession({}), retries=1, min_interval_s=0,
                      resolver=public_resolver)
            self.assertFalse(output.exists())

    def test_srcset_urls_may_contain_commas(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first_url = "https://cdn.test/w_300,h_200/a.png"
            second_url = "https://cdn.test/w_600,h_400/b.png"
            html = ("<html><img srcset='" + first_url + " 1x, " + second_url + " 2x'></html>").encode()
            rows = [{"case_idx": 1, "retrieved_url": "https://page.test/show",
                     "source_url": "https://page.test/show", "html_sha256": sha(html)}]
            _, index = write_index(root, rows)
            session = FakeSession({
                "https://page.test/show": FakeResponse(200, html),
                first_url: FakeResponse(200, b"first"),
                second_url: FakeResponse(200, b"second"),
            })
            result = crawl(index, root / "out", session=session, retries=1,
                           min_interval_s=0, resolver=public_resolver)
            self.assertEqual(result["status"], "complete")
            manifest = json.loads((root / "out/manifest.json").read_text(encoding="utf-8"))
            self.assertEqual([image["url"] for image in manifest["cases"]["1"]["images"]],
                             [first_url, second_url])
            self.assertEqual({image["sha256"] for image in manifest["cases"]["1"]["images"]},
                             {sha(b"first"), sha(b"second")})
            self.assertEqual([url for url, _ in session.calls][1:], [first_url, second_url])

    def test_permanent_redirect_failure_is_not_retried(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rows = [{"case_idx": 1, "retrieved_url": "https://loop.test/a",
                     "source_url": "https://loop.test/a"}]
            _, index = write_index(root, rows)
            calls = []

            def loop(url):
                calls.append(url)
                return FakeResponse(302, b"", headers={"Location": url})

            result = crawl(index, root / "out", session=FakeSession({"https://loop.test/a": loop}),
                           retries=3, min_interval_s=0, resolver=public_resolver)
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual(calls, ["https://loop.test/a"])

    def test_response_limits_and_partial_refresh_preserve_last_complete_snapshot(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            html = b"<html><img src='/i.png'></html>"
            rows = [{"case_idx": 1, "retrieved_url": "https://limit.test/page",
                     "source_url": "https://limit.test/page", "html_sha256": sha(html)}]
            _, index = write_index(root, rows)
            output = root / "out"
            session = FakeSession({
                "https://limit.test/page": FakeResponse(200, html),
                "https://limit.test/i.png": FakeResponse(200, b"image"),
            })
            crawl(index, output, session=session, retries=1, min_interval_s=0,
                  resolver=public_resolver)
            before = json.loads((output / "manifest.json").read_text(encoding="utf-8"))["cases"]["1"]
            too_large = FakeSession({"https://limit.test/page": FakeResponse(200, html)})
            limited = crawl(index, output, session=too_large, retries=1, min_interval_s=0,
                            resolver=public_resolver, refresh=True, max_page_bytes=5)
            self.assertEqual((limited["status"], limited["attempted_failed"]), ("incomplete", 1))
            after = json.loads((output / "manifest.json").read_text(encoding="utf-8"))["cases"]["1"]
            self.assertEqual(after["page"], before["page"])
            self.assertEqual(after["images"], before["images"])
            self.assertEqual(after["last_refresh_status"], "failed")
            self.assertEqual(after["last_refresh_error"][0]["attempts"][0]["error"],
                             "response_too_large")

            new_html = b"<html><img src='/new.png'></html>"
            partial = crawl(index, output, session=FakeSession({
                "https://limit.test/page": FakeResponse(200, new_html),
                "https://limit.test/new.png": FakeResponse(500),
            }), retries=1, min_interval_s=0, resolver=public_resolver, refresh=True)
            self.assertEqual((partial["status"], partial["attempted_partial"]), ("incomplete", 1))
            after = json.loads((output / "manifest.json").read_text(encoding="utf-8"))["cases"]["1"]
            self.assertEqual(after["page"], before["page"])
            self.assertEqual(after["images"], before["images"])
            self.assertEqual(after["last_refresh_status"], "partial")

    def test_soft_404_falls_back_to_other_candidate_without_retrying_missing_page(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            missing = b"<html><head><title>404 Not Found</title></head><body><h1>404</h1></body></html>"
            article = b"<html><title>Case report</title><body><p>A clinical report.</p><img src='/i.png'></body></html>"
            rows = [{"case_idx": 1, "retrieved_url": "https://soft.test/missing",
                     "source_url": "https://soft.test/article", "html_sha256": sha(missing)}]
            _, index = write_index(root, rows)
            session = FakeSession({
                "https://soft.test/missing": FakeResponse(200, missing, headers={"Content-Type": "text/html"}),
                "https://soft.test/article": FakeResponse(200, article),
                "https://soft.test/i.png": FakeResponse(200, b"image"),
            })
            output = root / "out"
            result = crawl(index, output, session=session, retries=3, min_interval_s=0,
                           resolver=public_resolver)
            self.assertEqual(result["status"], "complete")
            self.assertEqual([url for url, _ in session.calls],
                             ["https://soft.test/missing", "https://soft.test/article", "https://soft.test/i.png"])
            entry = json.loads((output / "manifest.json").read_text(encoding="utf-8"))["cases"]["1"]
            self.assertTrue(entry["page"]["fallback_used"])
            self.assertEqual(entry["page"]["url"], "https://soft.test/article")
            self.assertEqual((output / entry["page"]["path"]).read_bytes(), article)
            self.assertNotIn("404 Not Found", (output / "manifest.json").read_text(encoding="utf-8"))

    def test_short_articles_with_login_modals_or_semantic_header_forms_are_not_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            article = ("<html><head><title>临床摘要</title></head><body><article><h1>临床摘要</h1>"
                       "<p>患者男，56 岁，因胸痛入院；心电图显示 ST 段抬高，接受急诊血运重建后恢复良好。</p>"
                       "<p>随访三个月，未发生主要不良心血管事件。</p></article>"
                       "<div class='login-modal'><h3>请先登录</h3><form><input name='user'>"
                       "<input type='password'><button>登录</button></form></div></body></html>").encode()
            semantic_header = ("<html><head><title>临床摘要</title></head><body><header><h3>用户登录</h3>"
                               "<form>用户名、密码、登录、忘记密码、注册<input type='password'></form></header>"
                               "<main><article><h1>临床摘要</h1><p>患者男，56岁，胸痛入院，接受急诊血运重建后"
                               "恢复良好，随访三个月无主要不良心血管事件。</p></article></main>"
                               "</body></html>").encode()
            div_article = ("<html><head><title>临床摘要</title></head><body><header><h3>用户登录</h3>"
                           "<form>用户名、密码、登录、忘记密码、注册<input type='password'></form></header>"
                           "<div class='article-content'><h1>临床摘要</h1><p>患者男，56岁，胸痛入院，"
                           "接受急诊血运重建后恢复良好，随访三个月无主要不良心血管事件。</p></div>"
                           "</body></html>").encode()
            rows = [{"case_idx": 1, "retrieved_url": "https://abstract.test/short",
                     "source_url": "https://abstract.test/short", "html_sha256": sha(article)},
                    {"case_idx": 2, "retrieved_url": "https://abstract.test/header",
                     "source_url": "https://abstract.test/header", "html_sha256": sha(semantic_header)},
                    {"case_idx": 3, "retrieved_url": "https://abstract.test/div",
                     "source_url": "https://abstract.test/div", "html_sha256": sha(div_article)}]
            _, index = write_index(root, rows)
            output = root / "out"
            result = crawl(index, output, session=FakeSession({
                "https://abstract.test/short": FakeResponse(200, article),
                "https://abstract.test/header": FakeResponse(200, semantic_header),
                "https://abstract.test/div": FakeResponse(200, div_article),
            }), retries=1, min_interval_s=0, resolver=public_resolver)
            self.assertEqual(result["status"], "complete")
            cases = json.loads((output / "manifest.json").read_text(encoding="utf-8"))["cases"]
            self.assertEqual((cases["1"]["status"], cases["1"]["page"]["sha256"]), ("ok", sha(article)))
            self.assertEqual((cases["2"]["status"], cases["2"]["page"]["sha256"]),
                             ("ok", sha(semantic_header)))
            self.assertEqual((cases["3"]["status"], cases["3"]["page"]["sha256"]),
                             ("ok", sha(div_article)))

    def test_login_page_with_long_navigation_and_footer_is_still_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            footer = "<div class='site-footer'>" + "版权所有，保留一切权利。" * 80 + "</div>"
            navigation = "<header><nav>" + "<a>首页</a>" * 40 + "</nav></header>"
            form = ("<form><label>用户名<input name='user'></label><label>密码"
                    "<input type='password'></label><button>登录</button></form>")
            login = ("<html><head><title>用户登录 - 医学期刊</title></head><body>" + navigation +
                     "<main><h1>用户登录</h1>" + form + "</main>" + footer + "</body></html>").encode()
            rows = [{"case_idx": 1, "retrieved_url": "https://login.test/account",
                     "source_url": "https://login.test/account"}]
            _, index = write_index(root, rows)
            output = root / "out"
            result = crawl(index, output, session=FakeSession({
                "https://login.test/account": FakeResponse(200, login),
            }), retries=1, min_interval_s=0, resolver=public_resolver)
            self.assertEqual((result["status"], result["attempted_failed"]), ("incomplete", 1))
            entry = json.loads((output / "manifest.json").read_text(encoding="utf-8"))["cases"]["1"]
            self.assertEqual(entry["page_errors"][0]["attempts"],
                             [{"attempt": 1, "error": "soft_404", "status": 200, "kind": "login_required"}])
            self.assertFalse((output / "pages").exists())

    def test_200_login_and_error_pages_are_rejected_but_article_text_is_not_a_keyword_match(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            login = ("<html><head><title>用户登录</title></head><body><h1>账号登录</h1>"
                     "<form><input name='user'><input type='password'><button>登录</button></form></body></html>").encode()
            denied = b"<html><head><title>403 Forbidden</title></head><body><h1>Access denied</h1></body></html>"
            server_error = b"<html><head><title>\xe7\xb3\xbb\xe7\xbb\x9f\xe9\x94\x99\xe8\xaf\xaf</title></head><body></body></html>"
            plain_not_found = b"<html><head><title>Not Found</title></head><body><h1>Not Found</h1></body></html>"
            reversed_missing = "<html><body><h1>抱歉，找不到您要的页面</h1></body></html>".encode()
            benign = ("<html><head><title>临床研究：404 例患者分析</title></head><body>"
                      "<header><h3>用户登录</h3><form><input name='user'><input type='password'>"
                      "<button>登录</button></form></header><main><article>"
                      "<h1>临床研究：404 例患者分析</h1>"
                      "<p>研究共纳入 404 例患者，登录数据库后进行统计分析。</p><p>404</p>"
                      + "<p>患者中 120 例完成了随访，研究期间无严重不良事件。</p>" * 30
                      + "<img src='/figure.png'></article></main></body></html>").encode()
            rejected_image_page = b"<html><body><p>Valid report.</p><img src='/login.png'></body></html>"
            rows = [
                {"case_idx": 1, "retrieved_url": "https://soft.test/login",
                 "source_url": "https://soft.test/login"},
                {"case_idx": 2, "retrieved_url": "https://soft.test/forbidden",
                 "source_url": "https://soft.test/forbidden"},
                {"case_idx": 3, "retrieved_url": "https://soft.test/error",
                 "source_url": "https://soft.test/error"},
                {"case_idx": 4, "retrieved_url": "https://soft.test/article",
                 "source_url": "https://soft.test/article"},
                {"case_idx": 5, "retrieved_url": "https://soft.test/image-page",
                 "source_url": "https://soft.test/image-page"},
                {"case_idx": 6, "retrieved_url": "https://soft.test/plain",
                 "source_url": "https://soft.test/plain"},
                {"case_idx": 7, "retrieved_url": "https://soft.test/chinese",
                 "source_url": "https://soft.test/chinese"},
            ]
            _, index = write_index(root, rows)
            session = FakeSession({
                "https://soft.test/login": FakeResponse(200, login),
                "https://soft.test/forbidden": FakeResponse(200, denied),
                "https://soft.test/error": FakeResponse(200, server_error),
                "https://soft.test/article": FakeResponse(200, benign),
                "https://soft.test/figure.png": FakeResponse(200, b"figure"),
                "https://soft.test/image-page": FakeResponse(200, rejected_image_page),
                "https://soft.test/login.png": FakeResponse(200, login),
                "https://soft.test/plain": FakeResponse(200, plain_not_found),
                "https://soft.test/chinese": FakeResponse(200, reversed_missing),
            })
            output = root / "out"
            result = crawl(index, output, session=session, retries=3, min_interval_s=0,
                           resolver=public_resolver)
            self.assertEqual((result["status"], result["attempted_ok"], result["attempted_partial"],
                              result["attempted_failed"]), ("incomplete", 1, 1, 5))
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            cases = manifest["cases"]
            self.assertEqual(cases["1"]["status"], "failed")
            self.assertEqual(cases["1"]["page_errors"][0]["attempts"],
                             [{"attempt": 1, "error": "soft_404", "status": 200, "kind": "login_required"}])
            self.assertEqual(cases["2"]["page_errors"][0]["attempts"],
                             [{"attempt": 1, "error": "soft_404", "status": 200, "kind": "access_denied"}])
            self.assertEqual(cases["3"]["page_errors"][0]["attempts"],
                             [{"attempt": attempt, "error": "soft_404", "status": 200, "kind": "error_page"}
                              for attempt in (1, 2, 3)])
            for case, kind in (("6", "not_found"), ("7", "not_found")):
                self.assertEqual(cases[case]["page_errors"][0]["attempts"],
                                 [{"attempt": 1, "error": "soft_404", "status": 200, "kind": kind}])
            self.assertEqual(cases["4"]["status"], "ok")
            self.assertEqual(cases["4"]["page"]["sha256"], sha(benign))
            self.assertEqual(cases["5"]["status"], "partial")
            self.assertEqual(cases["5"]["images"], [])
            self.assertEqual(cases["5"]["image_errors"][0]["attempts"],
                             [{"attempt": 1, "error": "soft_404", "status": 200, "kind": "login_required"}])
            self.assertFalse(cases["5"]["image_errors"][0]["permanent"])
            called = [url for url, _ in session.calls]
            self.assertEqual(called.count("https://soft.test/login"), 1)
            self.assertEqual(called.count("https://soft.test/forbidden"), 1)
            self.assertEqual(called.count("https://soft.test/error"), 3)
            self.assertEqual(called.count("https://soft.test/login.png"), 1)
            self.assertFalse((output / "pages" / (sha(login) + ".html")).exists())
            self.assertEqual(len(list((output / "pages").glob("*.html"))), 2)
            self.assertEqual(len(list((output / "images").glob("*.bin"))), 1)

    def test_timeout_bounds_retries_with_slow_headers_not_just_each_socket_read(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rows = [{"case_idx": 1, "retrieved_url": "https://slow.test/page",
                     "source_url": "https://slow.test/page"}]
            _, index = write_index(root, rows)

            def slow(url):
                time.sleep(0.08)
                return FakeResponse(200, b"<html>too late</html>")

            session = FakeSession({"https://slow.test/page": slow})
            started = time.monotonic()
            result = crawl(index, root / "out", session=session, timeout_s=0.04, retries=2,
                           min_interval_s=0, resolver=public_resolver)
            elapsed = time.monotonic() - started
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual(len(session.calls), 2)
            self.assertLess(elapsed, 0.4)
            manifest = json.loads((root / "out/manifest.json").read_text(encoding="utf-8"))
            attempts = manifest["cases"]["1"]["page_errors"][0]["attempts"]
            self.assertEqual(attempts, [{"attempt": 1, "error": "request_timeout"},
                                        {"attempt": 2, "error": "request_timeout"}])
            self.assertFalse((root / "out/pages").exists())

    def test_timeout_interrupts_streaming_chunks_whose_each_delay_fits_an_idle_timeout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rows = [{"case_idx": 1, "retrieved_url": "https://trickle.test/page",
                     "source_url": "https://trickle.test/page"}]
            _, index = write_index(root, rows)
            response = SlowStreamResponse(200)
            started = time.monotonic()
            result = crawl(index, root / "out", session=FakeSession({"https://trickle.test/page": response}),
                           timeout_s=0.06, retries=1, min_interval_s=0, resolver=public_resolver)
            elapsed = time.monotonic() - started
            self.assertEqual(result["status"], "incomplete")
            self.assertLess(elapsed, 0.3)
            self.assertTrue(response.closed)
            manifest = json.loads((root / "out/manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["cases"]["1"]["page_errors"][0]["attempts"],
                             [{"attempt": 1, "error": "request_timeout"}])

    def test_politeness_wait_is_cancellable_at_the_total_deadline_without_aborting_later_cases(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rows, routes = [], {}
            for number in (1, 2, 3):
                url = f"https://polite.test/{number}"
                rows.append({"case_idx": number, "retrieved_url": url, "source_url": url})
                routes[url] = FakeResponse(200, f"<html><p>Report {number}.</p></html>".encode())
            _, index = write_index(root, rows)
            result = crawl(index, root / "out", session=FakeSession(routes), timeout_s=0.03,
                           retries=1, min_interval_s=0.12, resolver=public_resolver)
            self.assertEqual((result["status"], result["attempted"], result["aborted"]),
                             ("incomplete", 3, None))
            self.assertEqual((result["ok_cases"], result["failed_cases"], result["missing_cases"]),
                             (1, 2, 0))
            manifest = json.loads((root / "out/manifest.json").read_text(encoding="utf-8"))
            for number in (2, 3):
                self.assertEqual(manifest["cases"][str(number)]["page_errors"][0]["attempts"],
                                 [{"attempt": 1, "error": "request_timeout"}])

    def test_worker_completed_at_deadline_does_not_block_later_cases(self):
        import crawler.core as core

        state = core._AttemptState(0.1)
        state.finished = Mock()
        # The timed wait expires; the worker publishes before the next check.
        state.finished.is_set.side_effect = [False, True]
        state.outcome = {"ok": False, "error": {"error": "request_timeout"}, "retry": True}
        run_state = core._RunState()
        with patch.object(core, "_AttemptState", return_value=state), \
                patch.object(core.threading, "Thread") as thread:
            result = core._fetch(FakeSession({}), "https://deadline.test/page", None,
                                 timeout_s=0.1, retries=1, resolver=public_resolver,
                                 max_bytes=1024, clock=Mock(side_effect=[0.0, 0.2]),
                                 run_state=run_state)
        self.assertEqual(result[-1], [{"error": "request_timeout", "attempt": 1}])
        self.assertFalse(run_state.blocked)
        self.assertFalse(state.abort.is_set())
        state.finished.wait.assert_not_called()
        thread.return_value.start.assert_called_once()

    def test_resolver_crossing_deadline_does_not_enter_limiter_wait_or_abort_the_crawl(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rows, routes = [], {}
            for number in (1, 2, 3):
                url = f"https://resolve-polite.test/{number}"
                rows.append({"case_idx": number, "retrieved_url": url, "source_url": url})
                routes[url] = FakeResponse(200, f"<html><p>Report {number}.</p></html>".encode())
            _, index = write_index(root, rows)
            calls = []

            def slow_second_resolution(host, port):
                calls.append(host)
                if len(calls) == 2:
                    time.sleep(0.07)
                return ["93.184.216.34"]

            result = crawl(index, root / "out", session=FakeSession(routes), timeout_s=0.04,
                           retries=1, min_interval_s=0.12, resolver=slow_second_resolution)
            self.assertEqual((result["status"], result["attempted"], result["aborted"]),
                             ("incomplete", 3, None))
            self.assertEqual(result["missing_cases"], 0)
            self.assertIn(result["failed_cases"], (1, 2))
            manifest = json.loads((root / "out/manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["cases"]["2"]["page_errors"][0]["attempts"],
                             [{"attempt": 1, "error": "request_timeout"}])

    def test_uncooperative_transport_stops_the_run_without_overlapping_retries_or_cases(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rows = [{"case_idx": 1, "retrieved_url": "https://blocked.test/a",
                     "source_url": "https://blocked.test/a"},
                    {"case_idx": 2, "retrieved_url": "https://blocked.test/b",
                     "source_url": "https://blocked.test/b"}]
            _, index = write_index(root, rows)
            release = threading.Event()
            self.addCleanup(release.set)

            def block(url):
                release.wait(1)
                return FakeResponse(200, b"<html>released much later</html>")

            session = FakeSession({"https://blocked.test/a": block, "https://blocked.test/b": block})
            started = time.monotonic()
            result = crawl(index, root / "out", session=session, timeout_s=0.03, retries=3,
                           min_interval_s=0, resolver=public_resolver)
            elapsed = time.monotonic() - started
            self.assertEqual((result["status"], result["aborted"], result["attempted"],
                              result["missing_cases"]), ("incomplete", "request_timeout", 1, 1))
            self.assertEqual(len(session.calls), 1)
            self.assertLess(elapsed, 0.3)
            manifest = json.loads((root / "out/manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(set(manifest["cases"]), {"1"})
            self.assertEqual(manifest["cases"]["1"]["page_errors"][0]["attempts"],
                             [{"attempt": 1, "error": "request_timeout"}])

    def test_results_published_after_the_deadline_are_normalized_to_timeout(self):
        for phase in ("http-status", "close", "classification"):
            with self.subTest(phase=phase), tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                rows = [{"case_idx": 1, "retrieved_url": "https://late.test/page",
                         "source_url": "https://late.test/page"}]
                _, index = write_index(root, rows)
                now = [0.0]
                session = FakeSession({})
                if phase == "http-status":
                    session.routes["https://late.test/page"] = lambda url: (
                        now.__setitem__(0, now[0] + 0.2) or FakeResponse(404))
                elif phase == "close":
                    session.routes["https://late.test/page"] = CloseAdvancesResponse(
                        200, b"<html>valid before cleanup</html>", None, now, advance=0.2)
                else:
                    session.routes["https://late.test/page"] = FakeResponse(200, b"<html>valid body</html>")
                context = (patch("crawler.core._soft_404_kind",
                                 side_effect=lambda response, body: now.__setitem__(0, now[0] + 0.2))
                           if phase == "classification" else nullcontext())
                with context:
                    result = crawl(index, root / "out", session=session, timeout_s=0.05, retries=1,
                                   min_interval_s=0, clock=lambda: now[0], resolver=public_resolver)
                self.assertEqual(result["status"], "incomplete")
                manifest = json.loads((root / "out/manifest.json").read_text(encoding="utf-8"))
                self.assertEqual(manifest["cases"]["1"]["page_errors"][0]["attempts"],
                                 [{"attempt": 1, "error": "request_timeout"}])
                self.assertIsNone(manifest["cases"]["1"]["page"])
                self.assertFalse((root / "out/pages").exists())

    def test_html_login_pages_are_rejected_at_image_urls_even_with_non_html_content_types(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            login = (b"<html><head><title>Sign in</title></head><body><h1>Sign in</h1>"
                     b"<form><input type='password'><button>Sign in</button></form></body></html>")
            image_urls = [
                ("https://mime.test/a.png", {"Content-Type": "image/png"}),
                ("https://mime.test/b.bin", {"Content-Type": "application/octet-stream"}),
                ("https://mime.test/c.txt", {"Content-Type": "text/plain"}),
                ("https://mime.test/d", {}),
            ]
            html = ("<html><body><p>Accepted report.</p>" +
                    "".join("<img src='" + url + "'>" for url, _ in image_urls) + "</body></html>").encode()
            rows = [{"case_idx": 1, "retrieved_url": "https://mime.test/page",
                     "source_url": "https://mime.test/page", "html_sha256": sha(html)}]
            _, index = write_index(root, rows)
            routes = {"https://mime.test/page": FakeResponse(200, html)}
            routes.update({url: FakeResponse(200, login, headers=headers) for url, headers in image_urls})
            output = root / "out"
            result = crawl(index, output, session=FakeSession(routes), retries=3,
                           min_interval_s=0, resolver=public_resolver)
            self.assertEqual((result["status"], result["attempted_partial"]), ("incomplete", 1))
            entry = json.loads((output / "manifest.json").read_text(encoding="utf-8"))["cases"]["1"]
            self.assertEqual(entry["status"], "partial")
            self.assertEqual(entry["images"], [])
            self.assertEqual(len(entry["image_errors"]), 4)
            for error in entry["image_errors"]:
                self.assertEqual(error["attempts"],
                                 [{"attempt": 1, "error": "soft_404", "status": 200, "kind": "login_required"}])
            self.assertFalse((output / "images").exists())

    def test_status_prefixed_and_site_suffixed_error_titles_are_classified(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            titles = [("502 Bad Gateway - Example", "error_page"),
                      ("500 Internal Server Error", "error_page"),
                      ("404 Not Found - Example Site", "not_found"),
                      ("403 Forbidden - Example Site", "access_denied")]
            rows, routes = [], {}
            for number, (title, _) in enumerate(titles, 1):
                url = f"https://title.test/{number}"
                rows.append({"case_idx": number, "retrieved_url": url, "source_url": url})
                routes[url] = FakeResponse(200, f"<html><title>{title}</title></html>".encode())
            _, index = write_index(root, rows)
            result = crawl(index, root / "out", session=FakeSession(routes), retries=1,
                           min_interval_s=0, resolver=public_resolver)
            self.assertEqual((result["status"], result["attempted_failed"]), ("incomplete", 4))
            manifest = json.loads((root / "out/manifest.json").read_text(encoding="utf-8"))
            for number, (_, kind) in enumerate(titles, 1):
                self.assertEqual(manifest["cases"][str(number)]["page_errors"][0]["attempts"][0],
                                 {"error": "soft_404", "status": 200, "kind": kind, "attempt": 1})

    def test_redirect_hops_share_the_wall_clock_budget(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rows = [{"case_idx": 1, "retrieved_url": "https://redirect.test/a",
                     "source_url": "https://redirect.test/a"}]
            _, index = write_index(root, rows)
            now = [0.0]

            def clock():
                return now[0]

            def first(url):
                now[0] += 0.04
                return FakeResponse(302, b"", headers={"Location": "/b"})

            def second(url):
                now[0] += 0.04
                return FakeResponse(200, b"<html>too late</html>")

            session = FakeSession({"https://redirect.test/a": first, "https://redirect.test/b": second})
            result = crawl(index, root / "out", session=session, timeout_s=0.05, retries=1,
                           min_interval_s=0, clock=clock, resolver=public_resolver)
            self.assertEqual(result["status"], "incomplete")
            self.assertEqual([url for url, _ in session.calls],
                             ["https://redirect.test/a", "https://redirect.test/b"])
            manifest = json.loads((root / "out/manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["cases"]["1"]["page_errors"][0]["attempts"],
                             [{"attempt": 1, "error": "request_timeout"}])
            self.assertFalse((root / "out/pages").exists())


if __name__ == "__main__":
    unittest.main()
