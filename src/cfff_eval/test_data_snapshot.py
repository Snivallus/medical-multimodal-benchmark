"""Offline invariants for the frozen benchmark revision."""

import hashlib
import json
import unittest
from collections import Counter, defaultdict

from check_conflict_pairs import DATA, read_rows


class DataSnapshotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = read_rows(DATA, "items.jsonl")
        cls.conflicts = read_rows(DATA, "conflict_items.jsonl")
        cls.cases = read_rows(DATA, "cases.jsonl")

    def test_diagnosis_snapshot(self):
        self.assertEqual(len(self.items), 100)
        self.assertEqual(len({x["source_url"] for x in self.items}), 100)
        self.assertEqual(len({x["stem"] for x in self.items}), 100)
        self.assertEqual({x["case_id"] for x in self.items},
                         {x["case_idx"] for x in self.cases})
        photos = []
        for item in self.items:
            with self.subTest(item=item["item_id"]):
                self.assertEqual(item["stem_chars"], len(item["stem"]))
                self.assertEqual(item["uid"], f"with_images:{item['case_id']}")
                wrong = [o["text"] for o in item["options"] if not o["correct"]]
                self.assertEqual([o["id"] for o in item["options"]], list("ABCDE"))
                self.assertCountEqual(wrong, item["distractor_pool"])
                self.assertEqual(len(wrong), 5 - len(item["correct_ids"]))
                for path in item["images"]:
                    photos.append(hashlib.sha256((DATA / "images" / path).read_bytes()).digest())
        self.assertEqual(len(photos), len(set(photos)))

    def test_replacements_and_sources(self):
        items = {x["item_id"]: x for x in self.items}
        replacements = [x for x in self.items if x["curation"].get("replaces")]
        retired = {x["curation"]["replaces"] for x in replacements}
        self.assertEqual(len(replacements), len(retired))
        self.assertEqual(len(retired), 11)
        self.assertTrue(retired.isdisjoint(items))
        groups = defaultdict(list)
        for row in self.conflicts:
            self.assertNotIn(row["source_item"], retired)
            groups[row["text_item"]].append(row)
            if row["label"] == "支持":
                self.assertEqual(row["images"], items[row["text_item"]]["images"])
        self.assertEqual(set(groups), set(items))
        for item in replacements:
            group = groups[item["item_id"]]
            self.assertTrue(all(row["scoring_eligible"] for row in group))
            self.assertCountEqual([row["label"] for row in group], ["支持", "反驳", "信息不足"])
        self.assertEqual(Counter(r["label"] for r in self.conflicts if r["scoring_eligible"]),
                         Counter({"支持": 95, "反驳": 95, "信息不足": 95}))

    def test_manifest_covers_current_images(self):
        manifest = json.loads((DATA / "MANIFEST.json").read_text(encoding="utf-8"))
        paths = {p for x in self.items + self.conflicts for p in x["images"]}
        self.assertCountEqual(paths, [x["path"] for x in manifest["images"]])
        self.assertEqual(manifest["counts"], dict(items=len(self.items), cases=len(self.cases),
                                                  conflict_items=len(self.conflicts), images=len(paths)))

if __name__ == "__main__":
    unittest.main()
