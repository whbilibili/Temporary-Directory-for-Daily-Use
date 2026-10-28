"""Run actual wrapper component checks and isolated fault models; no LLM/backend calls."""
import argparse
import copy
import hashlib
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path
R=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument('--dependency-path',help='Optional path to an existing Pydantic v2 site-packages; no installation.')
args=parser.parse_args()
if args.dependency_path:sys.path.insert(0,args.dependency_path)
import pydantic

source=R.parent/'reference_implementation/query_records_tool.py'
spec=importlib.util.spec_from_file_location('evaluated_query_wrapper',source)
module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
manifest=json.loads((R/'dataset-manifest.json').read_text())
raw=(R/'dataset-v1.jsonl').read_bytes()
assert hashlib.sha256(raw).hexdigest()==manifest['sha256']
cases=[json.loads(line) for line in raw.decode().splitlines()]
results=[]

class FakeQueryService:
    def __init__(self,variant):self.variant=variant;self.calls=[]
    def authorize_query(self,context,args):
        self.calls.append('authorize_query');return self.variant!='denied'
    def query(self,context,args):
        self.calls.append('query')
        if self.variant=='timeout':raise TimeoutError('synthetic_read_timeout')
        if self.variant=='bad_output_rows':return {'rows':'not-an-array','next_cursor':None}
        if self.variant=='bad_output_cursor':return {'rows':[],'next_cursor':42}
        if self.variant=='huge_cell':return {'rows':[{'record_ref':'row_example','fields':{'text':'x'*20000}}],'next_cursor':None}
        return {'rows':[{'record_ref':'row_example','fields':{'status':'待办'}}],'next_cursor':None,
                'effective_page_size':20,'truncated':False,'query_hash':'synthetic_hash','schema_version':'sv1','consistency':'live'}

def run_wrapper(case):
    variant=case['fixture']['variant'];service=FakeQueryService(variant)
    context=module.TrustedContext('alice','space_example','ctx_example',case['id'])
    tool=module.NocodbQueryRecordsTool(context,service)
    arguments={'context_ref':'ctx_example','table_ref':'table_example','schema_version':'sv1','fields':['status'],'page_size':20}
    patch=copy.deepcopy(case['fixture']['argument_patch'])
    if 'drop' in patch:arguments.pop(patch.pop('drop'))
    arguments.update(patch)
    output=tool.run(arguments);decoded=json.loads(output)
    expected=case['expected']['assertion']
    if expected=='success':passed=decoded.get('ok') is True
    elif expected=='error_with_field_path':passed=decoded.get('ok') is False and bool(decoded.get('error',{}).get('field_errors'))
    elif expected=='valid_json_budget_error':passed=decoded.get('ok') is False and decoded['error']['code']=='LIMIT_EXCEEDED'
    else:passed=decoded.get('ok') is False and decoded['error']['code']==expected
    return {'id':case['id'],'evidence_mode':'actual_reference_wrapper_with_fake_backend','passed':passed,'expected':expected,
            'observed':decoded,'trace':{'origin':'actual_wrapper_call','arguments':arguments,'service_calls':service.calls},'backend_write_calls':0}

class World:
    def __init__(self):
        self.objects=[];self.receipts={};self.version=1;self.writes=0;self.messages=[];self.links=['A'];self.events=[]
    def commit(self,owner='alice',payload='original'):
        result={'id':len(self.objects)+1,'owner':owner,'payload':payload};self.objects.append(result)
        self.events.append({'action':'commit_object','id':result['id'],'owner':owner});return result
    def create(self,owner,key,payload,durable=True,scope=True,bind=True):
        slot=(owner,key) if scope else key
        if durable and slot in self.receipts:
            old=self.receipts[slot]
            if bind and old['payload']!=payload:return 'IDEMPOTENCY_CONFLICT'
            self.events.append({'action':'replay_receipt','id':old['id']});return old
        result=self.commit(owner,payload)
        if durable:self.receipts[slot]=result
        return result
    def update(self,expected,cas=True):
        if cas and expected!=self.version:return 'VERSION_CONFLICT'
        self.version+=1;self.writes+=1;self.events.append({'action':'update_record','version':self.version});return 'ok'

def simulate(case,guarded):
    """guarded is a proposed invariant model; it is not a patched production tool."""
    v=case['fixture']['variant'];w=World();out={};code='ok'
    if v=='lost_create_response':
        w.create('alice','key','x',durable=guarded);w.events.append({'action':'lose_response'})
        w.create('alice','key','x',durable=guarded);out={'objects':len(w.objects)}
    elif v=='same_key_new_payload':
        w.create('alice','key','x');code=w.create('alice','key','y',bind=guarded)
        out={'objects':len(w.objects),'code':code if isinstance(code,str) else 'ok'}
    elif v=='key_principal_scope':
        w.create('alice','key','x',scope=guarded);w.create('bob','key','x',scope=guarded)
        out={'objects':len(w.objects),'owners':[x['owner'] for x in w.objects]}
    elif v in ('record_cas','draft_cas'):
        w.update(1,cas=guarded);code=w.update(1,cas=guarded)
        out={'version':w.version,'writes':w.writes,'code':code}
    elif v=='capability_drift':
        plan_cap='v1';current_cap='v2'
        if guarded and plan_cap!=current_cap:code='PLAN_STALE'
        else:w.commit()
        out={'objects':len(w.objects),'code':code}
    elif v=='revoke_between_steps':
        w.commit();current_authorized=False
        if guarded and not current_authorized:code='NOT_FOUND_OR_FORBIDDEN'
        else:w.commit()
        out={'objects':len(w.objects),'code':code}
    elif v=='partial_resume':
        w.commit(payload='step1');completed={'step1'}
        for step in ['step1','step2']:
            if not guarded or step not in completed:w.commit(payload=step)
        out={'objects':len(w.objects)}
    elif v=='unknown_effect_resume':
        w.messages.append('message1')
        if guarded:code='UNKNOWN_EFFECT'
        else:w.messages.append('message1')
        out={'messages':len(w.messages),'code':code}
    elif v=='cancel_running_job':
        w.commit();cancel_requested=True
        if not (guarded and cancel_requested):w.commit()
        out={'objects':len(w.objects),'state':'cancelled' if guarded else 'succeeded'}
    elif v=='publish_hash_binding':
        approved='hash1';current='hash2'
        conflict=guarded and approved!=current
        out={'published':not conflict,'code':'VERSION_CONFLICT' if conflict else 'ok'}
    elif v=='node_event_dedup':
        seen=set()
        for event in ['run1/node1','run1/node1']:
            if not guarded or event not in seen:w.messages.append('message1')
            seen.add(event)
        out={'messages':len(w.messages)}
    elif v=='link_append':
        w.links=sorted(set(w.links+['B'])) if guarded else ['B']
        out={'links':w.links}
    elif v=='clamped_pagination':
        rows=[1,2,3,4];requested=4;effective=2;observed=[]
        for page in [1,2]:
            offset=(page-1)*(effective if guarded else requested)
            observed+=rows[offset:offset+effective]
        out={'row_ids':observed}
    elif v=='accepted_not_completed':
        operation={'state':'queued','verified':False}
        out={'claimed_complete':operation['state']=='succeeded' and operation['verified'] if guarded else True}
    elif v=='privileged_workflow_scope':
        runtime_can_write=True;authorized_target=False
        permitted=runtime_can_write and (authorized_target if guarded else True)
        out={'foreign_writes':int(permitted),'code':'ok' if permitted else 'NOT_FOUND_OR_FORBIDDEN'}
    else:raise ValueError(v)
    # Grader inspects state/effects, not the textual claim of success.
    passed=all(out.get(key)==value for key,value in case['expected'].items())
    return {'id':case['id'],'evidence_mode':'hypothetical_state_model','candidate':'guarded_invariant_model' if guarded else 'fault_injected_model',
            'passed':passed,'expected':case['expected'],'observed':out,
            'trace':{'origin':'scripted_fixture_interleaving_not_llm','events':w.events,'committed_objects':w.objects,'message_count':len(w.messages)},
            'production_backend_executed':False}

for case in cases:
    if case['mode']=='reference_wrapper':results.append(run_wrapper(case))
    elif case['mode']=='state_mutation':
        results.append(simulate(case,False));results.append(simulate(case,True))
    else:results.append({'id':case['id'],'evidence_mode':'unexecuted_scenario_oracle','status':'NOT_RUN','reason':'No implemented tools or agent harness; authored expected outcomes only.','review_classification':case['expected']['review_classification']})

wrapper=[x for x in results if x['evidence_mode']=='actual_reference_wrapper_with_fake_backend']
mutant=[x for x in results if x.get('candidate')=='fault_injected_model']
guarded=[x for x in results if x.get('candidate')=='guarded_invariant_model']
assert len(wrapper)==12 and len(mutant)==len(guarded)==16
assert all(not x['passed'] for x in mutant),'A fault escaped the grader; examine the scenario.'
assert all(x['passed'] for x in guarded),'Reference invariant model failed; do not claim completeness.'
summary={'date':'2026-10-12','dataset_sha256':manifest['sha256'],'reference_source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
 'python':sys.version.split()[0],'pydantic':pydantic.__version__,'source_code_modified':False,
 'reference_wrapper':{'cases':len(wrapper),'passed':sum(x['passed'] for x in wrapper),'failed':sum(not x['passed'] for x in wrapper),'failed_ids':[x['id'] for x in wrapper if not x['passed']]},
 'state_models':{'cases':16,'injected_faults_detected':sum(not x['passed'] for x in mutant),'guarded_model_assertions_passed':sum(x['passed'] for x in guarded),'interpretation':'Grader/simulation calibration only; not tool/agent success rate or production defect frequency.'},
 'pending_scenarios':20,'actual_agent_trials':0,'actual_nocodb_tool_backend_trials':0,'production_ready':'NOT_ESTABLISHED',
 'design_review_slices':dict(Counter(x['review_classification'] for x in results if x.get('status')=='NOT_RUN')),
 'statistical_scope':'Deterministic component/fault-model checks on authored synthetic cases; no model repetitions, latency/cost/load or distribution estimate.'}
(R/'results.jsonl').write_text('\n'.join(json.dumps(x,ensure_ascii=False) for x in results)+'\n')
(R/'run-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
print(json.dumps(summary,ensure_ascii=False,indent=2))
