"""Regression checks for quarantined labels and image-quality reporting."""

import contextlib
import copy
import hashlib
import io
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

import check_conflict_pairs
import evaluate
import report_eval


class QualityControlsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = evaluate.read_jsonl(evaluate.CONFLICTS)
        cls.items = evaluate.read_jsonl(evaluate.ITEMS)

    def test_filter_quarantine_before_limit_and_in_text_control(self):
        held = next(row for row in self.rows if row['scoring_eligible'] is False)
        active = next(row for row in self.rows if row['scoring_eligible'])
        for text_only in (False, True):
            with self.subTest(text_only=text_only), tempfile.TemporaryDirectory() as temp:
                source, output = Path(temp)/'source.jsonl', Path(temp)/'out.jsonl'
                evaluate.write_jsonl(source, [held, active])
                args = Namespace(conflicts=str(source), output=str(output), limit=1,
                                 model='test-stub', max_tokens=16, retries=1, resume=False,
                                 workers=1, timeout=60, conflict_text_only=text_only)
                def fake_call(row, *args, **kwargs):
                    self.assertEqual(row['conflict_id'], active['conflict_id'])
                    self.assertEqual(kwargs['text_only'], text_only)
                    return {'conflict_id':row['conflict_id'], 'excluded':False, 'predicted':'A'}
                with patch.object(evaluate, 'evaluate_conflict', side_effect=fake_call) as call, \
                     patch.object(evaluate, 'summarise_conflicts'), contextlib.redirect_stdout(io.StringIO()):
                    evaluate.run_conflicts(args)
                self.assertEqual(call.call_count, 1)
                result=evaluate.read_jsonl(output)
                self.assertEqual([row['conflict_id'] for row in result], [active['conflict_id']])
                self.assertEqual(result[0]['input_mode'], 'text_only' if text_only else 'photo')

    def test_report_rejects_a_quarantined_gold(self):
        gold = next(row for row in self.rows if row['scoring_eligible'] is False)
        digest = hashlib.sha256(evaluate.CONFLICTS.read_bytes()).hexdigest()
        result = {'conflict_id':gold['conflict_id'], 'dataset_version':'v5',
                  'dataset_sha256':digest, 'input_mode':'photo'}
        with self.assertRaisesRegex(ValueError, 'quarantined'):
            report_eval.check_conflict_results([result], {gold['conflict_id']:gold},
                                               'v5', digest, False, 'test')

    def test_quarantined_audit_is_written_but_not_scored(self):
        held = next(row for row in self.rows if row['scoring_eligible'] is False)
        active = next(row for row in self.rows if row['scoring_eligible'])
        with tempfile.TemporaryDirectory() as temp:
            source, output = Path(temp)/'source.jsonl', Path(temp)/'out.jsonl'
            evaluate.write_jsonl(source, [active, held])
            args = Namespace(conflicts=str(source), output=str(output), limit=None,
                             model='test-stub', max_tokens=16, retries=1, resume=False,
                             workers=1, timeout=60, conflict_text_only=False,
                             conflict_eligibility='quarantined')

            def fake_call(row, *args, **kwargs):
                self.assertEqual(row['conflict_id'], held['conflict_id'])
                return {'conflict_id': row['conflict_id'], 'excluded': False, 'predicted': 'A'}

            with patch.object(evaluate, 'evaluate_conflict', side_effect=fake_call) as call, \
                 patch.object(evaluate, 'summarise_conflicts') as summarise, \
                 contextlib.redirect_stdout(io.StringIO()):
                evaluate.run_conflicts(args)

            self.assertEqual(call.call_count, 1)
            summarise.assert_not_called()
            result = evaluate.read_jsonl(output)
            self.assertEqual([row['conflict_id'] for row in result], [held['conflict_id']])
            self.assertTrue(result[0]['audit_only'])
            self.assertEqual(result[0]['dataset_sha256'],
                             hashlib.sha256(source.read_bytes()).hexdigest())

    def test_canonical_dataset_identity_is_v5(self):
        identity = evaluate.dataset_identity(evaluate.CONFLICTS, evaluate.CONFLICTS)
        self.assertEqual(identity['dataset_version'], 'v5')

    def test_partial_group_and_invisible_refutation_are_rejected(self):
        active = next(row for row in self.rows if row['scoring_eligible'] and row['label']=='反驳')
        for mutation in ('partial', 'coverage'):
            with self.subTest(mutation=mutation):
                changed=copy.deepcopy(self.rows)
                row=next(row for row in changed if row['conflict_id']==active['conflict_id'])
                if mutation=='partial':
                    row.update(scoring_eligible=False, status='quarantined')
                    row['screening']['decision']='quarantine_group'
                else:
                    row['screening']['target_coverage']='not_shown'
                original=check_conflict_pairs.read_rows
                def read_rows(data, name):
                    return changed if name=='conflict_items.jsonl' else original(data, name)
                with patch.object(check_conflict_pairs, 'read_rows', side_effect=read_rows):
                    with self.assertRaisesRegex(ValueError, 'complete matched groups|visible target'):
                        check_conflict_pairs.check_pairs(evaluate.CONFLICTS.parent)

    def test_risk_pair_is_removed_from_sensitivity_denominator(self):
        risk = next(item for item in self.items if item.get('image_quality'))
        safe = next(item for item in self.items if not item.get('image_quality'))
        records=[]
        for item, scores in ((risk, (0.0,1.0)), (safe, (1.0,1.0))):
            for variant, score in zip(('photo','text_b'), scores):
                records.append({'item_id':item['item_id'], 'variant':variant,
                                'score':score, 'main_hit':bool(score)})
        risks={item['item_id'] for item in self.items if item.get('image_quality')}
        all_metrics=report_eval.summarise_items(records, {})
        screened=report_eval.summarise_items([r for r in records if r['item_id'] not in risks], {})
        self.assertEqual(all_metrics['delta'], -0.5)
        self.assertEqual(screened['delta'], 0.0)
        self.assertEqual(len(screened['pairs']), 1)


if __name__ == '__main__':
    unittest.main()
