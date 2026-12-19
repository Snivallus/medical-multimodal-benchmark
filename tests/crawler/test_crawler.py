import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from crawler import CrawlerError, build_plan, crawl, load_index


ROOT = Path(__file__).resolve().parents[2]
REAL_INDEX = ROOT / "data/benchmark/sources/index.jsonl"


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
    package = root / "data" / "benchmark"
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
            package = root / "repo" / "data" / "benchmark"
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


if __name__ == "__main__":
    unittest.main()
