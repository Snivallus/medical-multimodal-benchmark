"""Synthetic cross-post decisions for the local first-set freeze."""
import unittest

from src.crawl.v6_g1 import check_duplicate_links


class DuplicateLinkTests(unittest.TestCase):
    def setUp(self):
        self.reviews = {
            1: dict(state="candidate"),
            2: dict(state="excluded", reason="duplicate_source", duplicate_of=1,
                    supplementary_qualified=False),
        }
        self.decision = dict(duplicate=2, retained=1, evidence="Same case in two posts")

    def test_link_matches_exclusion(self):
        check_duplicate_links(self.reviews, [self.decision])

    def test_duplicate_cannot_reenter_either_set(self):
        for change in (dict(state="candidate"), dict(supplementary_qualified=True)):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "disposition"):
                check_duplicate_links({**self.reviews, 2: {**self.reviews[2], **change}}, [self.decision])

    def test_missing_or_repeated_decision(self):
        for count in (0, 2):
            with self.subTest(count=count), self.assertRaises(ValueError):
                check_duplicate_links(self.reviews, [self.decision] * count)

    def test_missing_retained_case(self):
        with self.assertRaisesRegex(ValueError, "retained"):
            check_duplicate_links(self.reviews, [dict(self.decision, retained=3)])

    def test_changed_mapping(self):
        self.reviews[2]["duplicate_of"] = 3
        with self.assertRaisesRegex(ValueError, "disposition"):
            check_duplicate_links(self.reviews, [self.decision])
