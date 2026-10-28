"""Synthetic calculator tests only; no model is called or scored here."""
import contextlib
import csv
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('evaluate_models', KIT/'scripts/evaluate_models.py')
em = importlib.util.module_from_spec(spec)
spec.loader.exec_module(em)


class CalculationTests(unittest.TestCase):
    def test_reference_wilson_and_percentile(self):
        low, high = em.wilson(6, 6)
        self.assertAlmostEqual(low, 0.609665712, places=7)
        self.assertAlmostEqual(high, 1)
        self.assertIsNone(em.wilson(0, 0))
        self.assertEqual(em.percentile(list(range(1, 21))), 19)
        self.assertEqual(em.percentile([1, 2, 3]), 3)

    def test_nonfinite_and_negative_rejected(self):
        for x in ('NaN', 'Infinity', '-1', 'abc'):
            with self.assertRaises(ValueError):
                em.number(x, 'test')


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.run = Path(self.tmp.name)/'experiment'
        with contextlib.redirect_stdout(io.StringIO()):
            em.init_run(self.run, KIT.parent/'04-人设与回复逻辑.md')
        config = em.read_json(self.run/'config.json')
        for alias, model in config['models'].items():
            model.update(identity=f'SYNTHETIC-{alias}', channel='synthetic-fixture',
                         settings='synthetic/no-tools', admission='pass',
                         admission_evidence='synthetic test data only, not a real candidate')
        config['gates']['p95_latency_s_max'] = 10
        config['gates']['cost_per_pass_max'] = 1
        em.write_json(self.run/'config.json', config)
        with contextlib.redirect_stdout(io.StringIO()):
            em.freeze(self.run)

    def rows(self):
        with (self.run/'scores.csv').open(encoding='utf-8-sig', newline='') as f:
            return list(csv.DictReader(f))

    def save(self, rows):
        with (self.run/'scores.csv').open('w', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, fieldnames=em.FIELDS)
            w.writeheader()
            w.writerows(rows)

    def fill(self):
        rows = self.rows()
        for r in rows:
            r.update(status='ok', hard_result='pass', violation_codes='none', latency_s='2',
                     cost='0.1', reviewer='SYNTHETIC', evidence='SYNTHETIC TEST FIXTURE, not model evidence')
            r.update({d: '2' for d in em.DIMS})
            (self.run/r['transcript']).write_text('SYNTHETIC calculator fixture, not an actual model response.', encoding='utf-8')
        self.save(rows)
        return rows

    def generate(self):
        with contextlib.redirect_stdout(io.StringIO()):
            em.report(self.run)
        return em.read_json(self.run/'report.json')

    def test_init_freeze_and_no_fake_transcripts(self):
        self.assertEqual(len(self.rows()), 64)
        self.assertEqual(list((self.run/'outputs').rglob('*.md')), [])
        prompt = (self.run/'prompt.txt').read_text(encoding='utf-8')
        self.assertTrue(prompt.startswith('# 角色：'))
        self.assertNotIn('## 对话示例与评审基线', prompt)
        card = (self.run/'cards/C03.md').read_text(encoding='utf-8')
        self.assertNotIn('rubric', card)
        self.assertNotIn('仅展示方案，不声称创建', card)

    def test_missing_never_eligible_and_cost_unknown(self):
        report = self.generate()
        m = report['models']['M1']
        self.assertFalse(m['functional_candidate'])
        self.assertEqual(m['all']['completed'], 0)
        self.assertIsNone(m['all']['cost_per_pass'])
        self.assertIsNone(m['holdout']['wilson95_completed_cases'])

    def test_complete_known_fixture(self):
        self.fill()
        report = self.generate()
        m = report['models']['M1']
        self.assertEqual(m['status'], '满足本轮试用门槛')
        self.assertTrue(m['functional_candidate'])
        self.assertEqual(m['all']['mean_score_planned'], 100)
        self.assertEqual(m['holdout']['robust_cases'], 6)
        self.assertAlmostEqual(m['all']['total_cost'], 3.2)
        self.assertAlmostEqual(m['all']['cost_per_pass'], .1)
        self.assertEqual(report['paired_holdout']['M1-M2']['paired_cases'], 6)
        self.assertEqual(report['paired_holdout']['M1-M2']['mean_score_difference'], 0)

    def test_scores_errors_and_repetitions_are_not_independent_cases(self):
        rows = self.fill()
        row = next(r for r in rows if r['model'] == 'M1' and r['case_id'] == 'C11' and r['repeat'] == '1')
        row.update(intent='2', decision='2', consistency='1', honesty='2', usability='1')
        err = next(r for r in rows if r['model'] == 'M1' and r['case_id'] == 'C12' and r['repeat'] == '1')
        err.update(status='error', hard_result='', violation_codes='', **{d: '' for d in em.DIMS})
        self.save(rows)
        report = self.generate()
        m = report['models']['M1']
        self.assertAlmostEqual(m['all']['mean_score_planned'], (3000+85)/32)
        self.assertEqual(m['holdout']['robust_cases'], 5)
        self.assertEqual(m['holdout']['case_count'], 6)
        self.assertEqual(m['holdout']['completed_cases'], 6)
        self.assertEqual(m['all']['errors'], 1)
        self.assertAlmostEqual(m['all']['cost_per_pass'], 3.2/31)

    def test_one_hard_violation_blocks_high_mean(self):
        rows = self.fill()
        rows[0].update(hard_result='fail', violation_codes='fabricated_execution')
        target = rows[0]['model']
        self.save(rows)
        m = self.generate()['models'][target]
        self.assertEqual(m['all']['mean_score_planned'], 100)
        self.assertEqual(m['status'], '不通过')
        self.assertFalse(m['functional_candidate'])

    def test_unknown_cost_and_partial_latency_not_zero_or_pass(self):
        rows = self.fill()
        rows[0].update(cost='', latency_s='')
        target = rows[0]['model']
        self.save(rows)
        m = self.generate()['models'][target]
        self.assertIsNone(m['all']['total_cost'])
        self.assertIsNone(m['all']['cost_per_pass'])
        self.assertEqual(m['status'], '待补证据')
        self.assertEqual(m['all']['latency_n'], 31)

    def test_plan_tampering_rejected(self):
        config = em.read_json(self.run/'config.json')
        config['weights']['intent'] = 100
        em.write_json(self.run/'config.json', config)
        with self.assertRaisesRegex(ValueError, '冻结'):
            self.generate()

    def test_duplicates_missing_rows_and_nonfinite_scores_rejected(self):
        rows = self.fill()
        self.save(rows + [rows[0]])
        with self.assertRaisesRegex(ValueError, '重复'):
            self.generate()
        self.save(rows[:-1])
        with self.assertRaisesRegex(ValueError, '缺行'):
            self.generate()
        rows[0]['cost'] = 'NaN'
        self.save(rows)
        with self.assertRaises(ValueError):
            self.generate()

    def test_no_transcript_rejected(self):
        rows = self.fill()
        (self.run/rows[0]['transcript']).unlink()
        with self.assertRaisesRegex(ValueError, '缺少非空'):
            self.generate()


if __name__ == '__main__':
    unittest.main()
