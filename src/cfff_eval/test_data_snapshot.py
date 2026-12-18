"""Dynamic invariants of the shipped v6 artifact; no historical count quotas."""
import json
import unittest
from collections import defaultdict
from src.cfff_eval import check_v6_public as check
from src.cfff_eval import v6_dataset as ds
from src.cfff_eval import v6_runtime as rt

class DataSnapshotTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result=check.check()
        cls.items=check.read_rows(check.DATA,'items.jsonl')
        cls.conflicts=check.read_rows(check.DATA,'conflict_items.jsonl')
    def test_unique_cases_options_and_type_modes(self):
        self.assertEqual(len(self.items),len({r['source_case_idx'] for r in self.items}))
        for r in self.items:
            self.assertEqual(set(r['options']),set('ABCDE'))
            self.assertEqual(len(set(r['options'].values())),5)
            self.assertIn(len(r['correct_ids']),(1,2,3))
            self.assertEqual(bool(r.get('clinical_findings')),r['type']=='diagnosis')
    def test_variable_groups_and_all_records_count(self):
        groups=defaultdict(list)
        for r in self.conflicts:
            self.assertIn(r['label'],rt.LABELS)
            self.assertEqual(r['answer'],r['label'])
            self.assertNotIn('scoring_eligible',r)
            self.assertNotIn('quarantined',r)
            if r.get('pair_id') is not None:groups[r['pair_id']].append(r)
        for group in groups.values():
            self.assertEqual(len({(r['clinical_text'],r['claim']) for r in group}),1)
            self.assertEqual(len(group),len({tuple(r['images']) for r in group}))
        self.assertEqual(self.result['conflicts'],len(self.conflicts))
    def test_manifest_exact_artifacts_and_g1_proof(self):
        manifest,_=ds.checked_directory(check.DATA,self.result['manifest_sha256'])
        self.assertEqual(set(manifest)|{'MANIFEST.json'},ds.directory_files(check.DATA))
        proof=json.loads((check.DATA/'audits/g1_unchanged.json').read_bytes())
        self.assertFalse(proof['g1_changed'])
        self.assertTrue(all(manifest[n]==h for n,h in proof['files'].items()))
    def test_administrative_and_private_dispositions(self):
        rows=check.read_rows(check.DATA,'audits/dispositions.jsonl')
        for r in rows:
            if r['state'] in ('not_reviewed_budget','reserved_for_second_set') or r.get('reason')=='privacy':
                self.assertNotIn('source_url',r)
                self.assertNotIn('case_idx',r)
                self.assertIn('internal_id',r)
        self.assertEqual(sum(r['state']=='candidate' for r in rows),len(self.items))
        self.assertFalse(self.result['expert_adjudicated'])

if __name__=='__main__':unittest.main()
