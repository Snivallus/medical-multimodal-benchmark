"""Offline tests. Run from repository root with python -m unittest src.crawl.test_v6_intake."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from src.crawl.spider import v6_text
from src.crawl.v6_inventory import key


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
        for call, low in zip(sleep.call_args_list, [42, 20]):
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
    def test_cache_and_fallback(self, sleep):
        row = {"case_idx": 9, "url": "https://m.iiyi.com/bl/d-12.html"}
        session = Mock()
        session.get.side_effect = [response(404), response(200, "test")]
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
                v6_text.spider.TEMPLATE_PARSERS,
                {"mobile": lambda *args: {"标题": "测试", "内容": {"字段": "测试"}}}):
            root = Path(tmp)
            self.assertEqual(v6_text.retrieve(row, session, root), "mobile")
            self.assertEqual(v6_text.retrieve(row, session, root), "cached")
            (root / "case_0009/mobile.html").write_bytes(b"corrupt")
            with self.assertRaises(v6_text.Pause):
                v6_text.retrieve(row, session, root)
            self.assertEqual(session.get.call_count, 2)
