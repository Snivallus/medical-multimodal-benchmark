"""Offline tests. Run from repository root with python -m unittest src.crawl.test_v6_intake."""
import tempfile
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from src.crawl.spider import v6_text
from src.crawl.v6_inventory import key

MOBILE = """<script>var aid = '12';</script>
<div class="article-details"><h1>测试</h1></div>
<div class="case-container"><h3>病案介绍</h3><div>
<h5>主诉</h5><p>第一段</p><p>第二段</p></div>
<h3>诊治过程</h3><div><h5>诊断结果</h5><p>测试结果</p></div></div>"""


def response(status, text="", **headers):
    return Mock(status_code=status, headers=headers, text=text,
                content=text.encode(), encoding="utf-8")


class IntakeTests(unittest.TestCase):
    def test_normalized_source(self):
        self.assertEqual(key("https://m.iiyi.com/bl/d-12.html?x=1"),
                         key("https://bingli.iiyi.com/show/12-1.html"))
        with self.assertRaises(ValueError):
            key("https://example.org/show/12-1.html")

    @patch.object(v6_text.time, "sleep")
    def test_backoff(self, sleep):
        session = Mock()
        session.get.side_effect = [response(429, **{"Retry-After": "42"}),
                                   response(503), response(404)]
        self.assertIsNone(v6_text.get_page(session, "test"))
        self.assertEqual(len(sleep.call_args_list), 2)
        for call, low in zip(sleep.call_args_list, [60, 20]):
            self.assertTrue(low <= call.args[0] <= low + 1)

    @patch.object(v6_text.time, "sleep")
    def test_stop_on_wall(self, sleep):
        for reply in [response(200, "请先完成图片验证"), response(403), response(302)]:
            session = Mock()
            session.get.return_value = reply
            with self.assertRaises(v6_text.Pause):
                v6_text.get_page(session, "test")
            self.assertEqual(session.get.call_count, 1)
        sleep.assert_not_called()

    @patch.object(v6_text.time, "sleep")
    def test_timeout(self, sleep):
        session = Mock()
        session.get.side_effect = v6_text.requests.Timeout()
        with self.assertRaises(v6_text.Pause):
            v6_text.get_page(session, "test")
        self.assertEqual(session.get.call_count, 6)
        self.assertEqual([int(c.args[0]) for c in sleep.call_args_list], [10, 20, 40, 80, 160])

    @patch.object(v6_text.time, "sleep")
    def test_original_and_cache(self, sleep):
        row = {"case_idx": 9, "url": "https://m.iiyi.com/bl/d-12.html"}
        session = Mock()
        session.get.return_value = response(200, MOBILE)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(v6_text.retrieve(row, session, root), "mobile")
            self.assertEqual(v6_text.retrieve(row, session, root), "cached")
            (root / "case_0009/mobile.html").write_bytes(b"corrupt")
            with self.assertRaises(v6_text.Pause):
                v6_text.retrieve(row, session, root)
            self.assertEqual(session.get.call_count, 1)
            self.assertEqual(session.get.call_args.args[0], row["url"])
            item = json.loads((root/"case_0009/case.json").read_bytes())
            self.assertEqual(item["case"]["内容"]["病案介绍"]["主诉"], "第一段\n第二段")
            self.assertEqual(item["retrieved_url"], row["url"])
            self.assertTrue(20 <= sleep.call_args.args[0] <= 40)

    @patch.object(v6_text.time, "sleep")
    def test_unusable_source_never_cached(self, sleep):
        row = {"case_idx": 9, "url": "https://m.iiyi.com/bl/d-12.html"}
        for html in (MOBILE.replace("'12'", "'13'"), MOBILE.split("<h3>诊治")[0],
                     "请先完成图片验证", "安全验证", "登录"):
            session = Mock()
            session.get.return_value = response(200, html)
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(v6_text.Pause):
                    v6_text.retrieve(row, session, Path(tmp))
                self.assertEqual(session.get.call_count, 1)
                self.assertFalse((Path(tmp)/"case_0009/case.json").exists())

    @patch.object(v6_text.time, "sleep")
    def test_no_template_switch(self, sleep):
        session = Mock()
        session.get.return_value = response(404)
        with tempfile.TemporaryDirectory() as tmp:
            status = v6_text.retrieve({"case_idx": 1, "url": "https://m.iiyi.com/bl/d-12.html"},
                                      session, Path(tmp))
            self.assertEqual(status, "unavailable")
            self.assertEqual(session.get.call_count, 1)
