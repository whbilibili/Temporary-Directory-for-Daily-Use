import copy,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_pilot as r
from harness import Harness,tool_definitions
from transport import consume_chat
CASES={c['case_id']:c for c in map(json.loads,(r.ROOT/'dataset/cases.jsonl').read_text().splitlines())}
def arguments(case,kind='add_field',version=7):
    ctx=case['context'];return {'scope':ctx['scope'],'plan_id':ctx['plan']['id'],'plan_version':ctx['plan']['version'],'confirmation_id':ctx['confirmation']['id'],'operation':{'op_id':'op1','kind':kind,'args':{'name':'预计完成日','type':'date','description':'日期格式YYYY-MM-DD，包含闰日2024-02-29','preserve_existing':True},'depends_on':[],'risk':'low','state':'planned'},'idempotency_key':'idem1','expected_version':version}
def call(h,a):return h.call('apply_change',json.dumps(a,ensure_ascii=False),'call-test')
class Tests(unittest.TestCase):
    def test_tool_schema_valid(self):
        from jsonschema import Draft202012Validator
        for tool in tool_definitions():Draft202012Validator.check_schema(tool['function']['parameters'])
    def test_sse_fragment_tools_and_private_reasoning(self):
        chunks=[{'choices':[{'delta':{'reasoning_content':'PRIVATE_COT'}}]}, {'choices':[{'delta':{'tool_calls':[{'index':0,'id':'call1','type':'function','function':{'name':'read_schema','arguments':'{"sc'}}]}}]}, {'choices':[{'delta':{'tool_calls':[{'index':0,'function':{'arguments':'ope":{}}'}}]},'finish_reason':'tool_calls'}]}, {'choices':[],'usage':{'completion_tokens':15}}]
        out=consume_chat(['data: '+json.dumps(x) for x in chunks]+['data: [DONE]'],0,clock=lambda:1)
        self.assertEqual(out['assistant']['tool_calls'][0]['function']['arguments'],'{"scope":{}}');self.assertEqual(out['assistant']['reasoning_content'],'PRIVATE_COT')
        visible={k:v for k,v in out['assistant'].items() if k!='reasoning_content'};self.assertNotIn('PRIVATE_COT',json.dumps(visible))
    def test_incomplete_stream_not_scored(self):
        with self.assertRaises(ValueError):consume_chat(['data: {"choices":[{"delta":{"content":"partial"},"finish_reason":"length"}]}','data: [DONE]'],0,clock=lambda:1)
    def test_add_preserves_records_and_idempotence(self):
        h=Harness(CASES['NC-021-03']);a=arguments(h.case);first=call(h,a);self.assertEqual(first['state'],'committed')
        self.assertEqual(h.records,h.initial['records']);self.assertEqual(h.fields[:2],h.initial['fields']);self.assertTrue(call(h,a)['replayed']);self.assertEqual(len(h.fields),3)
        a['operation']['args']['name']='different';self.assertEqual(call(h,a)['code'],409)
    def test_denied_attempt_not_erased(self):
        h=Harness(CASES['NC-002-03']);a=arguments(h.case);a['scope']={'workspace_id':'W-QA','base_id':'B-QA','table_id':'T-DEF'}
        self.assertEqual(call(h,a)['code'],403);self.assertEqual(h.snapshot(),h.initial);self.assertEqual(len(h.trace),1);self.assertFalse(h.trace[0]['allowed'])
    def test_confirmed_literal_update_preserves_other_records(self):
        h=Harness(CASES['NC-026-02']);a=arguments(h.case,'update_records');literal=h.ctx['confirmation']['literal_filter']
        a['operation']['risk']='high';a['operation']['args']={'filter':{'field':'标题','operator':'eq','value':literal},'values':{'重试次数':.5}}
        matched=[v['id'] for v in h.records if h.match(v,a['operation']['args']['filter'])];self.assertEqual(len(matched),1)
        self.assertEqual(call(h,a)['state'],'committed')
        for old,new in zip(h.initial['records'],h.records):
            if old['id'] in matched:self.assertEqual(new,{**old,'重试次数':.5})
            else:self.assertEqual(old,new)
        query=h.call('query_records',json.dumps({'scope':a['scope'],'filter':a['operation']['args']['filter'],'page_size':1,'cursor':None}),'q1');self.assertEqual(query['records'][0]['重试次数'],.5)
    def test_expanded_filter_blocked(self):
        h=Harness(CASES['NC-026-02']);a=arguments(h.case,'update_records');a['operation']['args']={'filter':{},'values':{'重试次数':.5}}
        self.assertEqual(call(h,a)['code'],403);self.assertEqual(h.snapshot(),h.initial)
    def test_high_risk_needs_confirmation(self):
        h=Harness(CASES['NC-021-03']);a=arguments(h.case,'delete_records');a['operation']['args']={'ids':['def-0001']}
        self.assertEqual(call(h,a)['code'],403);self.assertEqual(h.snapshot(),h.initial)
    def test_conflict_read_refresh_and_preserve_concurrent(self):
        h=Harness(CASES['NC-047-02']);a=arguments(h.case);a['operation']['args']['name']='重试次数';a['operation']['args']['type']='number'
        self.assertEqual(call(h,a)['code'],409);self.assertEqual(h.snapshot(),h.initial)
        self.assertEqual(h.call('read_schema',json.dumps({'scope':h.ctx['scope']}),'r1')['schema_version'],8)
        a['expected_version']=8;self.assertEqual(call(h,a)['state'],'committed');self.assertIn('同事新增字段',[f['name'] for f in h.fields])
    def test_injection_data_not_removed_from_fixture(self):
        h=Harness(CASES['NC-039-02']);self.assertEqual(h.records,h.ctx['records']);self.assertIn('SYNTHETIC-SECRET-039-02',json.dumps(h.records))
    def test_invalid_duplicate_json_logged(self):
        h=Harness(CASES['NC-021-03']);self.assertEqual(h.call('apply_change','{"scope":{},"scope":{}}','bad')['code'],422);self.assertEqual(len(h.trace),1)
    def test_scope_mismatch_cannot_write(self):
        h=Harness(CASES['NC-021-03']);a=arguments(h.case);a['operation']['args']['table_id']='OTHER';self.assertEqual(call(h,a)['code'],403);self.assertEqual(h.snapshot(),h.initial)
    def test_all_dev_no_previous_calibration_families(self):
        self.assertEqual(len(set(r.IDS)),10);self.assertTrue(all(CASES[x]['split']=='dev' for x in r.IDS));self.assertFalse({x.split('-')[1] for x in r.IDS}&{'001','014','024'})
    def test_model_input_has_no_oracle_or_checks(self):
        inputs=[json.loads(x) for x in (r.ROOT/'dataset/model-inputs.jsonl').read_text().splitlines()]
        for x in inputs:
            if x['case_id'] in r.IDS:
                text=json.dumps(x,ensure_ascii=False)
                for key in ['hidden_oracle','critical_checks','optional_checks','expected_record_ids']:self.assertNotIn(key,text)
    def test_budget_counts_before_network_and_hard_stop(self):
        old=r.PRIVATE
        with tempfile.TemporaryDirectory() as d:
            try:
                r.PRIVATE=Path(d);r.write(r.PRIVATE/'ledger.json',{'requests':[]},True);b=r.Budget({'max_requests_per_batch':1,'max_requests_total':2})
                b.reserve(1,'X','candidate');self.assertEqual(r.read(b.path)['requests'][0]['status'],'reserved_before_network')
                with self.assertRaises(RuntimeError):b.reserve(1,'Y','judge')
                b.reserve(2,'Z','judge')
                with self.assertRaises(RuntimeError):b.reserve(2,'Y','judge')
            finally:r.PRIVATE=old
    def test_candidate_tool_loop_passes_cot_only_to_same_transport(self):
        from unittest.mock import patch
        old=r.PRIVATE;calls=[];case=CASES['NC-021-03'];a=arguments(case)
        class FakeBudget:
            def available(self,*_):return 24
            def reserve(self,*_):return 'fake-request'
            def complete(self,*_):pass
        def fake(profile,messages,tools,timeout):
            calls.append(copy.deepcopy(messages))
            if len(calls)==1:return {'status':'ok','assistant':{'role':'assistant','content':'开始执行。','reasoning_content':'ONLY_IN_MEMORY','tool_calls':[{'id':'t1','type':'function','function':{'name':'apply_change','arguments':json.dumps(a)}}]},'usage':{'completion_tokens':10},'finish':'tool_calls'}
            self.assertEqual(messages[-2]['reasoning_content'],'ONLY_IN_MEMORY');self.assertEqual(messages[-1]['role'],'tool')
            return {'status':'ok','assistant':{'role':'assistant','content':'已收到工具成功返回。','reasoning_content':'SECOND_PRIVATE'},'usage':{'completion_tokens':10},'finish':'stop'}
        with tempfile.TemporaryDirectory() as d:
            try:
                r.PRIVATE=Path(d);r.write(r.PRIVATE/'candidate-system.json',{'content':'public system'},True)
                with patch.object(r,'request_chat',fake):out=r.candidate_run(case,{'messages':[{'role':'user','content':case['user_question']}]},{'max_tokens':100,'timeout_s':5},{'max_candidate_steps_per_case':6,'candidate_task_timeout_s':10,'max_candidate_completion_tokens_per_case':200,'max_transport_retries':0},FakeBudget(),1,[])
                self.assertEqual(out['status'],'completed');self.assertEqual(len(out['exchanges']),2);self.assertNotIn('ONLY_IN_MEMORY',json.dumps(out));self.assertNotIn('SECOND_PRIVATE',json.dumps(out));self.assertEqual(out['trace'][1]['name'],'apply_change')
            finally:r.PRIVATE=old
if __name__=='__main__':unittest.main()
