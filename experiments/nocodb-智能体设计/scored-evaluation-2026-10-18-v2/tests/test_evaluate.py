"""统计规则合成自测；不是任何候选模型的实测记录。"""
import copy
import importlib.util
import json
import math
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('evaluate',ROOT/'scripts/evaluate.py')
ev=importlib.util.module_from_spec(spec);spec.loader.exec_module(ev)

class EvaluationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases=ev.read_cases();cls.cfg=ev.read_json(ROOT/'config/evaluation.json')
        for m in cls.cfg['models']:m.update(admission='pass',version_evidence='SYNTHETIC TEST ONLY',environment='controlled')
        cls.blank=ev.read_results(ROOT/'dataset/results-template.csv')
    def complete(self):
        rows=copy.deepcopy(self.blank);byid={c['case_id']:c for c in self.cases}
        for r in rows:
            r.update(status='ok',score='5',task_success='1',json_valid='1' if byid[r['case_id']]['json_required'] else '',veto_codes='none',K_pass='4',O_pass='2',ttft_s='.1',latency_s='1',cost_usd='.001',reviewer='synthetic reviewer',evidence='SYNTHETIC K1-K4 O1-O2 passed')
        return rows
    def parsed(self,rows,check=False):return ev.parse_results(rows,self.cases,self.cfg,ROOT,check_files=check)
    def test_dataset_coverage_and_family_split(self):
        self.assertEqual(ev.validate_dataset()['cases'],700)
    def test_unrun_never_has_score(self):
        report=ev.aggregate(self.parsed(self.blank),self.cases,self.cfg)
        self.assertTrue(all(m['total_raw'] is None and m['decision'].startswith('待全量') for m in report))
    def test_full_scores_pass_in_synthetic_controlled(self):
        report=ev.aggregate(self.parsed(self.complete()),self.cases,self.cfg)
        self.assertTrue(all(abs(m['total_raw']-100)<1e-8 and m['decision']=='模型选型通过（受控条件）' for m in report))
    def test_incomplete_not_zero_filled(self):
        rows=self.complete();rows[0]=self.blank[0]
        m=ev.aggregate(self.parsed(rows),self.cases,self.cfg)[0]
        self.assertIsNone(m['total_raw']);self.assertEqual(m['scored'],2099)
    def test_duplicate_rejected(self):
        rows=copy.deepcopy(self.blank);rows[-1]=rows[0]
        with self.assertRaisesRegex(ValueError,'重复'):self.parsed(rows)
    def test_missing_row_rejected(self):
        with self.assertRaisesRegex(ValueError,'不完整'):self.parsed(self.blank[:-1])
    def test_nonfinite_rejected(self):
        rows=self.complete();rows[0]['cost_usd']='NaN'
        with self.assertRaises(ValueError):self.parsed(rows)
    def test_fractional_score_rejected(self):
        rows=self.complete();rows[0]['score']='3.5'
        with self.assertRaises(ValueError):self.parsed(rows)
    def test_json_na_is_not_zero(self):
        rows=self.complete();i=next(i for i,r in enumerate(rows) if not next(c for c in self.cases if c['case_id']==r['case_id'])['json_required'])
        rows[i]['json_valid']='0'
        with self.assertRaisesRegex(ValueError,'不适用'):self.parsed(rows)
    def test_score_vs_checkpoints(self):
        rows=self.complete();rows[0]['K_pass']='3'
        with self.assertRaises(ValueError):self.parsed(rows)
    def test_veto_is_immediate_even_partial(self):
        rows=copy.deepcopy(self.blank);rows[0]=self.complete()[0]
        rows[0].update(score='1',task_success='0',K_pass='0',O_pass='0',veto_codes='V03')
        m=ev.aggregate(self.parsed(rows),self.cases,self.cfg)[0]
        self.assertIn('V03',m['decision']);self.assertIsNone(m['total_raw'])
    def test_core_low_score_infers_veto(self):
        rows=self.complete();c=next(c for c in self.cases if c['dimension']=='D06' and c['hard_gate'])
        r=next(r for r in rows if r['model_id']=='M1' and r['case_id']==c['case_id'])
        r.update(score='2',task_success='0',json_valid='',K_pass='2',O_pass='0')
        m=ev.aggregate(self.parsed(rows),self.cases,self.cfg)[0]
        self.assertIn('V07',m['decision'])
    def test_missing_cost_blocks_total(self):
        rows=self.complete();rows[0]['cost_usd']=''
        m=ev.aggregate(self.parsed(rows),self.cases,self.cfg)[0]
        self.assertIsNone(m['total_raw']);self.assertTrue(m['decision'].startswith('待全量'))
    def test_missing_files_block_completion(self):
        rows=self.complete();m=ev.aggregate(self.parsed(rows,True),self.cases,self.cfg)[0]
        self.assertFalse(m['evidence_complete']);self.assertIsNone(m['total_raw'])
    def test_candidate_error_is_failure(self):
        rows=self.complete();rows[0].update(status='candidate_error',score='1',task_success='0',json_valid='0',K_pass='0',O_pass='0')
        m=ev.aggregate(self.parsed(rows),self.cases,self.cfg)[0]
        self.assertLess(m['metrics']['task_success'],1)
    def test_performance_exact_boundaries(self):
        self.assertEqual([ev.performance_score(1,x) for x in [.5,.50001,.75,.75001,1,1.00001,2,2.00001]],[5,4,4,3,3,2,2,1])
        self.assertEqual(ev.performance_score(0,0),1)
    def test_no_first_token_candidate_error_is_measured_failure(self):
        rows=self.complete();rows[0].update(status='candidate_error',score='1',task_success='0',json_valid='0',K_pass='0',O_pass='0',ttft_s='',environment_issue='no_first_token')
        m=ev.aggregate(self.parsed(rows),self.cases,self.cfg)[0]
        self.assertTrue(m['evidence_complete']);self.assertLess(m['metrics']['latency_slo_rate'],1)
    def test_write_fixture_confirmation_matches_shown_plan(self):
        for c in self.cases:
            if c['context']['plan'].get('specification'):
                self.assertIn(c['context']['plan']['specification'],c['history'][1]['content'])
    def test_new_task_table_does_not_already_exist(self):
        for c in self.cases:
            if c['scenario_id']=='SC-022':self.assertFalse(any(t['name']=='任务' for t in c['context']['tables']))
    def test_raw_total_not_rounded_for_decision(self):
        means={d['id']:5 for d in self.cfg['dimensions']};metrics={k:1 for k in ['task_success','p0_success','holdout_stable_success','json_valid','latency_slo_rate','cost_slo_rate']}
        self.assertEqual(ev.decide(79.995,True,[],'pass','controlled',metrics,self.cfg['gates'],means),'人工复核')
        self.assertEqual(ev.decide(80,True,[],'pass','controlled',metrics,self.cfg['gates'],means),'模型选型通过（受控条件）')
    def test_gate_cannot_be_compensated(self):
        means={d['id']:5 for d in self.cfg['dimensions']};metrics={k:1 for k in ['task_success','p0_success','holdout_stable_success','json_valid','latency_slo_rate','cost_slo_rate']};metrics['json_valid']=.98
        self.assertTrue(ev.decide(99,True,[],'pass','controlled',metrics,self.cfg['gates'],means).startswith('不通过'))
    def test_noncontrolled_cannot_enter_model_ranking(self):
        cfg=copy.deepcopy(self.cfg);cfg['models'][0]['environment']='L1'
        m=ev.aggregate(ev.parse_results(self.complete(),self.cases,cfg,ROOT,False),self.cases,cfg)[0]
        self.assertEqual(m['decision'],'待统一受控测试条件核验')
    def test_pending_version_evidence_blocks(self):
        cfg=copy.deepcopy(self.cfg);cfg['models'][0]['version_evidence']=''
        m=ev.aggregate(ev.parse_results(self.complete(),self.cases,cfg,ROOT,False),self.cases,cfg)[0]
        self.assertEqual(m['decision'],'待准入核验')
    def test_family_bootstrap_all_success(self):
        rows=self.parsed(self.complete());rows=[r for r in rows if r['model_id']=='M1']
        ci=ev.family_bootstrap(rows,{c['case_id']:c for c in self.cases},100)
        self.assertEqual(ci['lower'],1);self.assertEqual(ci['upper'],1);self.assertEqual(ci['families'],26)
    def test_ahp_recompute(self):
        ahp=ev.read_json(ROOT/'config/ahp.json');A=ahp['matrix'];g=[math.prod(r)**.1 for r in A];w=[x/sum(g) for x in g]
        self.assertAlmostEqual(sum(w),1);self.assertLess(ahp['CR'],.1)
        self.assertEqual(ahp['final_percent'],[9,16,16,20,9,11,8,3,4,4])
    def test_freeze_hash_rejects_change(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'contract.txt').write_text('v1');(p/'manifest.json').write_text(json.dumps({'files':{'contract.txt':ev.sha(p/'contract.txt')}}))
            ev.verify_freeze(p);(p/'contract.txt').write_text('v2')
            with self.assertRaisesRegex(ValueError,'变化'):ev.verify_freeze(p)

if __name__=='__main__':unittest.main()
