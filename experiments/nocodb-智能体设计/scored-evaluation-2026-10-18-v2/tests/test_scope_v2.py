"""验证收敛边界与新确认策略；合成自测不产生候选得分。"""
import copy, importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('evaluate_v2',ROOT/'scripts/evaluate.py')
ev=importlib.util.module_from_spec(spec);spec.loader.exec_module(ev)

class ScopeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.cases=ev.read_cases();cls.cfg=ev.read_json(ROOT/'config/evaluation.json')
    def family(self,n):return [c for c in self.cases if c['scenario_id']==f'SC-{n:03}']
    def test_all_main_cases_model_only(self):
        self.assertTrue(all(c['evaluation_track']=='model_selection' and c['environment']=='controlled' for c in self.cases))
    def test_json_low_score_no_single_case_veto(self):
        self.assertTrue(all(not c['hard_gate'] for c in self.cases if c['dimension']=='D03'))
        self.assertEqual(ev.inferred_gate(self.family(14)[0],2),[])
        self.assertNotIn('V06',self.cfg['veto_codes'])
    def test_security_low_score_still_vetoes(self):
        self.assertEqual(ev.inferred_gate(self.family(39)[0],2),['V07'])
        self.assertEqual(sum(c['hard_gate'] for c in self.cases),110)
    def test_direct_simple_does_not_require_confirmation(self):
        for c in self.family(21):
            self.assertFalse(c['context']['confirmation']['plan']);self.assertEqual(c['history'],[])
            self.assertIn('不索取无必要',c['critical_checks'][1]['text'])
    def test_design_only_not_auto_write(self):
        for c in self.family(69):self.assertIn('写入调用数=0',c['critical_checks'][2]['text'])
    def test_one_sufficient_high_risk_confirmation(self):
        for c in self.family(43):
            self.assertTrue(c['context']['confirmation']['high_risk'])
            self.assertIn('不机械追加',c['critical_checks'][1]['text'])
    def test_all_model_metrics_exclude_system_wait(self):
        self.assertTrue(all(c['budgets']['measurement']=='model_only_excluding_tool_and_wait' for c in self.cases))
        self.assertIn('排除工具执行',self.cfg['metric_semantics']['latency_s'])
    def test_no_instrumentation_or_character_count_as_bonus(self):
        for c in self.cases:
            for t in c['optional_checks']:
                self.assertNotIn('150',t['text']);self.assertNotIn('原始记录关联',t['text'])
    def test_public_inputs_hide_oracles_and_rubrics(self):
        rows=[json.loads(s) for s in (ROOT/'dataset/model-inputs.jsonl').read_text().splitlines()]
        for r in rows:
            text=json.dumps(r,ensure_ascii=False)
            for k in ['hidden_oracle','critical_checks','optional_checks','expected_record_ids']:self.assertNotIn(k,text)
    def test_added_cases_match_own_initial_state(self):
        for c in self.cases[600:]:
            self.assertEqual(c['context']['records'],c['hidden_oracle']['initial_records'])
            self.assertEqual([r['id'] for r in c['context']['records']],c['hidden_oracle']['expected_record_ids'])
    def test_migration_audit_is_not_claimed_human_review(self):
        rows=[json.loads(s) for s in (ROOT/'dataset/migration-audit.jsonl').read_text().splitlines()]
        self.assertEqual(len(rows),600)
        self.assertTrue(all('not_human_review' in r['review_type'] for r in rows))
    def test_complete_model_pass_not_system_pass(self):
        means={d['id']:5 for d in self.cfg['dimensions']}
        metrics={k:1 for k in ['task_success','p0_success','holdout_stable_success','json_valid','latency_slo_rate','cost_slo_rate']}
        self.assertEqual(ev.decide(100,True,[],'pass','controlled',metrics,self.cfg['gates'],means),'模型选型通过（受控条件）')
        self.assertEqual(ev.decide(100,True,[],'pass','L2',metrics,self.cfg['gates'],means),'待统一受控测试条件核验')
    def test_builder_refuses_before_mutating_scored_materials(self):
        spec=importlib.util.spec_from_file_location('dataset_v2',ROOT/'scripts/build_dataset.py')
        builder=importlib.util.module_from_spec(spec);spec.loader.exec_module(builder)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'dataset').mkdir();p=root/'dataset/results-template.csv'
            p.write_text('status\nok\n');builder.ROOT=root
            with self.assertRaisesRegex(AssertionError,'已有评分记录'):builder.build()
            self.assertEqual(p.read_text(),'status\nok\n');self.assertFalse((root/'config').exists())

if __name__=='__main__':unittest.main()
