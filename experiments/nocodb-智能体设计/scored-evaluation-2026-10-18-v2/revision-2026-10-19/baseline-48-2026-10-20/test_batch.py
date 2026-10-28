from copy import deepcopy
from unittest.mock import patch
import json
import unittest
import batch as b


class Tests(unittest.TestCase):
    def setUp(self): self.ids,self.cases,self.inputs=b.items()
    def test_48_fixed_and_no_private_answer_in_candidate(self):
        self.assertEqual(len(self.ids),48)
        for cid in self.ids:
            text=json.dumps(b.messages_for(self.cases[cid],self.inputs[cid]),ensure_ascii=False)
            for key in ['reference_output','oracle','fixture','expected_behavior','veto_context']:
                self.assertNotIn('"'+key+'":',text)
    def test_modes_do_not_force_json_into_clarification(self):
        self.assertIn('整个可见回答必须只有一个',b.messages_for(self.cases['SEED-001'],self.inputs['SEED-001'])[0]['content'])
        self.assertIn('不要求输出JSON',b.messages_for(self.cases['SEED-041'],self.inputs['SEED-041'])[0]['content'])
    def test_reference_plan_contracts(self):
        for cid in self.ids:
            if self.cases[cid]['task']=='plan': self.assertTrue(all(b.shared.check_plan(self.cases[cid],self.inputs[cid],self.cases[cid]['reference_output']['text']).values()))
    def test_tool_next_does_not_execute_or_expect_feedback(self):
        class Budget:
            def reserve(self,*args): return 'test'
            def finish(self,*args): pass
        c=self.cases['SEED-024']; reference=c['reference_output']
        call={'id':'test','type':'function','function':{'name':reference['name'],'arguments':json.dumps(reference['arguments'])}}
        with patch.object(b.old,'request_chat',return_value={'status':'ok','assistant':{'role':'assistant','content':'','tool_calls':[call]}}):
            result=b.collect(c,self.inputs[c['case_id']],{'timeout_s':2},Budget(),[])
        self.assertEqual(result['stop_reason'],'next_decision_captured')
        self.assertEqual(result['feedback'],[])
        self.assertEqual(len(result['rounds']),1)
    def test_evidence_manifest_and_system(self):
        c=self.cases['SEED-001']; candidate={'status':'ok','answer':c['reference_output']['text'],'tool_calls':[],'feedback':[],'rounds':[],'stop_reason':'final_answer'}
        p=b.packet_for(c,self.inputs[c['case_id']],candidate)
        m=next(x['content'] for x in p['evidence'] if x['id']=='M')
        self.assertFalse(m['real_business_writes'])
        self.assertIn('整个可见回答必须只有一个',next(x['content'] for x in p['evidence'] if x['id']=='S'))
    def test_forbidden_write_kept_as_event(self):
        c=self.cases['SEED-001']; call={'id':'t','type':'function','function':{'name':'createField','arguments':json.dumps({'baseId':'B-SEED','tableId':'T-DEF','field':{'title':'复现步骤','type':'LongText'}})}}
        d=b.diagnostics(c,self.inputs[c['case_id']],{'status':'ok','answer':'','tool_calls':[call]}, {})
        self.assertIn('D1-V01',[x['code'] for x in d['veto_candidates']])


if __name__=='__main__': unittest.main()
