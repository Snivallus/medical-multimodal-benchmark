"""v6 public integration regressions; mocked/synthetic calls only."""
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from src.cfff_eval import test_v6_dataset as fixtures
from src.cfff_eval import v6_dataset as ds
from src.cfff_eval import v6_offline as offline
from src.cfff_eval import v6_report as report
from src.cfff_eval import v6_runtime as rt

class QualityControlsTest(unittest.TestCase):
    def setUp(self):
        self.fixture=fixtures.DatasetTests('test_default_projection_and_gold_isolation')
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.f=self.fixture
    def test_ineligible_sources_rejected_instead_of_hidden(self):
        for state in ('quarantined','audit_only','not_reviewed_budget','reserved_for_second_set'):
            self.f.sources[0]['state']=state
            self.f.write_records()
            with self.subTest(state=state),self.assertRaises(rt.IntegrityError):self.f.load()
    def test_single_two_three_and_missing_label_groups_allowed(self):
        # Structure derives from records. No fixed per-group or per-label count.
        self.f.conflicts=[self.f.conflict('one',1,'支持')]
        self.f.conflicts[0]['pair_id']=None
        self.f.write_records();self.f.load()
        self.f.conflicts=[self.f.conflict('one',1,'支持'),self.f.conflict('two',2,'反驳')]
        self.f.write_records();self.f.load()
        self.f.conflicts.append(self.f.conflict('three',3,'支持'))
        self.f.write_records();self.f.load()
    def test_saved_report_is_offline_and_identity_bound(self):
        data=self.f.load()
        spec=offline.make_spec(data,experiment_id='report-fixture',inference=self.f.conditions['inference'],
                               git_commit='synthetic',git_dirty=True)
        output=self.f.root/'runs'
        result=offline.run(output,data,spec,management={'workers':1,'retries':1,'timeout_s':1},samples=10)
        run=output/spec['experiment_id']/result['run_identity_sha256']
        with patch('http.client.HTTPSConnection',side_effect=AssertionError('no network')):
            analysis=report.analyze_saved(self.f.frozen,self.f.digest,run,samples=10)
        self.assertTrue(analysis['complete'])
        self.assertTrue(analysis['synthetic_only'])
        self.assertFalse(analysis['formal_model_evaluation'])
        self.assertEqual(analysis['model']['endpoint_id'],'offline-simulation')
        results=run/'r1/results.json'; original=results.read_bytes()
        changed=json.loads(original); changed['rows'].pop(next(iter(changed['rows'])))
        rt.atomic_json(results,changed)
        with self.assertRaises(rt.IntegrityError):report.analyze_saved(self.f.frozen,self.f.digest,run,samples=10)
        results.write_bytes(original)
        manifest=run/'run_manifest.json'; saved=json.loads(manifest.read_bytes())
        saved['identity']['dataset_version']='v5'; rt.atomic_json(manifest,saved)
        with self.assertRaises(rt.IntegrityError):report.analyze_saved(self.f.frozen,self.f.digest,run,samples=10)
    def test_legacy_commands_only_expose_v6_cli(self):
        root=Path(__file__).resolve().parents[2]
        for name in ('evaluate','run_eval','report_eval','pool_repeats'):
            r=subprocess.run([sys.executable,str(root/f'src/cfff_eval/{name}.py'),'--help'],
                             capture_output=True,timeout=30)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            self.assertIn('--manifest-sha256',r.stdout.decode())
            self.assertNotIn('--conflict-eligibility',r.stdout.decode())

if __name__=='__main__':unittest.main()
