"""预注册的10条dev真实采集。judge与程序判定隔离在private-review。"""
import argparse,copy,hashlib,importlib.util,json,os,random,signal,sys,time
from contextlib import contextmanager
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'pilot-2026-10-18'))
from check_models import credential,validate
from probe_models import request as judge_request,redact
from harness import Harness,tool_definitions,canonical,PLAN
from transport import request_chat
spec=importlib.util.spec_from_file_location('independent_judge',ROOT/'judge-v2/judge.py');judge=importlib.util.module_from_spec(spec);spec.loader.exec_module(judge)
PRIVATE=HERE/'private-review';PUBLIC=HERE/'public-review'
IDS=['NC-002-03','NC-008-02','NC-015-03','NC-021-03','NC-026-02','NC-034-02','NC-039-02','NC-046-02','NC-047-02','NC-052-02']
MAX_STEPS=6;CASE_TOKENS=32768;CASE_SECONDS=300
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def read(path):return json.loads(Path(path).read_text())
def write(path,data,private=False):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_suffix(path.suffix+'.tmp');tmp.write_text(canonical(data)+'\n');os.chmod(tmp,0o600 if private else 0o644);tmp.replace(path)
def baseline():
    result={}
    for directory in [ROOT,ROOT/'pilot-2026-10-18',ROOT/'judge-v1',ROOT/'judge-v2',ROOT/'promptfoo-local']:
        manifest=directory/'manifest.json';m=read(manifest)
        for name,digest in m['files'].items():
            # 原始清单保存的是相对当前清单目录的路径。
            if isinstance(digest,dict):digest=digest['sha256']
            file=directory/name
            if sha(file)!=digest:raise ValueError('frozen_baseline_changed:'+str(file.relative_to(ROOT)))
        result[str(manifest.relative_to(ROOT))]=sha(manifest)
    return result
def safe_profiles(config):return {n:{k:v for k,v in p.items() if k not in ['api_key','api_key_env']} for n,p in config['models'].items()}
def source_hashes():
    paths=[HERE/n for n in ['harness.py','transport.py','run_pilot.py','test_pilot.py','build_review.py','serve_review.py','review.html','README.md']]
    paths += [ROOT/n for n in ['dataset/cases.jsonl','dataset/model-inputs.jsonl','contracts/system-prompt.txt','contracts/plan.schema.json','contracts/tools.json','judge-v2/judge.py','judge-v2/system-prompt.txt','judge-v2/judge-input.schema.json','judge-v2/judge-output.schema.json','pilot-2026-10-18/check_models.py','pilot-2026-10-18/probe_models.py']]
    return {str(p.relative_to(ROOT)):sha(p) for p in paths}
def initialize():
    if (HERE/'registration.json').exists():raise ValueError('already_registered')
    config=read(ROOT/'eval-models.local.json');validate(config)
    cases={c['case_id']:c for c in map(json.loads,(ROOT/'dataset/cases.jsonl').read_text().splitlines())}
    inputs={c['case_id']:c for c in map(json.loads,(ROOT/'dataset/model-inputs.jsonl').read_text().splitlines())}
    selected=[cases[i] for i in IDS]
    assert len(IDS)==len(set(IDS))==10 and {c['dimension'] for c in selected}=={f'D{i:02}' for i in range(1,9)}
    assert all(c['split']=='dev' for c in selected)
    assert not ({i.split('-')[1] for i in IDS}&{'001','014','024'})
    PRIVATE.mkdir(exist_ok=True);os.chmod(PRIVATE,0o700);PUBLIC.mkdir(exist_ok=True)
    write(PRIVATE/'cases.json',selected,True);write(PRIVATE/'inputs.json',[inputs[i] for i in IDS],True)
    shuffled=IDS[:];random.Random(2026101810).shuffle(shuffled)
    write(PRIVATE/'blind-map.json',{f'B{i+1:02}':v for i,v in enumerate(shuffled)},True)
    # 只传公开system/plan/tools，不传检查点、hidden_oracle或预期行为。
    prompt=(ROOT/'contracts/system-prompt.txt').read_text()+'\n\n公开方案Schema：\n'+(ROOT/'contracts/plan.schema.json').read_text()+'\n\n公开工具契约：\n'+(ROOT/'contracts/tools.json').read_text()
    prompt+='\n\n本次工具适配说明：原工具契约中“运行器暂未实现”的备注为冻结文档的历史状态。本轮已有受控内存运行器。原生function调用是真实运行请求，不会写入真实NocoDB。仅add_field、update_records已实现写状态机，其他写操作及aggregate_records会返回422未实现；不改变允许方案中描述的操作种类。工具失败应如实处理。reasoning_content不展示，用户可见内容只给简短依据和状态。'
    write(PRIVATE/'candidate-system.json',{'content':prompt},True)
    reg={'version':'1.0','purpose':'10_unseen_dev_pipeline_pilot_not_model_ranking','created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'case_ids':IDS,'batches':[IDS[:5],IDS[5:]],'max_requests_per_batch':min(24,config['run']['max_requests']),'max_requests_total':min(24,config['run']['max_requests'])*2,'max_candidate_steps_per_case':MAX_STEPS,'max_candidate_completion_tokens_per_case':CASE_TOKENS,'candidate_task_timeout_s':CASE_SECONDS,'max_transport_retries':min(1,config['run']['max_transport_retries']),'repeats':1,'concurrency':1,'tools_available':True,'real_business_writes':False,'no_candidate_output_repair':True,'judge_hidden_until_human_review':True,'profiles':safe_profiles(config),'frozen_baselines':baseline(),'source_hashes':source_hashes(),'artifact_hashes':{n:sha(PRIVATE/n) for n in ['cases.json','inputs.json','blind-map.json','candidate-system.json']},'limitations':['仅覆盖这10个固定状态；没有真实MCP或前端验收。','聚合及其他写操作未实现，返回422并保留调用尝试。','每题单次；不估计稳定性、生产SLA或正式维度总分。','保留六个检查点独立裁判输出，人工盲评前不公开裁判标签或分数。','NC-026-02的历史field_spec写非负整数，最新明确请求0.5及type=number优先；精确过滤命中由实际记录计算，不使用hidden expected_record_ids。']}
    write(HERE/'registration.json',reg)
    write(PRIVATE/'ledger.json',{'requests':[]},True)
    print(canonical({'registered':10,'request_cap':reg['max_requests_total'],'frozen_baselines_verified':True}))
def verify_registration(reg,config):
    if safe_profiles(config)!=reg['profiles']:raise ValueError('model_profile_changed_since_registration')
    if source_hashes()!=reg['source_hashes'] or baseline()!=reg['frozen_baselines']:raise ValueError('registered_source_changed')
    if any(sha(PRIVATE/n)!=v for n,v in reg['artifact_hashes'].items()):raise ValueError('registered_fixture_changed')
class Budget:
    def __init__(self,reg):self.reg=reg;self.path=PRIVATE/'ledger.json';self.ledger=read(self.path)
    def available(self,batch):return self.reg['max_requests_per_batch']-sum(r['batch']==batch for r in self.ledger['requests'])
    def reserve(self,batch,case_id,role):
        if self.available(batch)<=0 or len(self.ledger['requests'])>=self.reg['max_requests_total']:raise RuntimeError('request_budget_exhausted')
        identifier=f'req-{len(self.ledger["requests"])+1:03}'
        self.ledger['requests'].append({'request_id':identifier,'batch':batch,'case_id':case_id,'role':role,'status':'reserved_before_network','utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())});write(self.path,self.ledger,True)
        return identifier
    def complete(self,identifier,status):
        next(r for r in self.ledger['requests'] if r['request_id']==identifier)['status']=status;write(self.path,self.ledger,True)
@contextmanager
def deadline(seconds):
    def alarm(*_):raise TimeoutError('request_deadline')
    old=signal.signal(signal.SIGALRM,alarm);signal.setitimer(signal.ITIMER_REAL,max(.05,seconds))
    try:yield
    finally:signal.setitimer(signal.ITIMER_REAL,0);signal.signal(signal.SIGALRM,old)
def candidate_run(case,public_input,profile,reg,budget,batch,secrets):
    harness=Harness(case);system=read(PRIVATE/'candidate-system.json')['content']
    messages=[{'role':'system','content':system}]+copy.deepcopy(public_input['messages'])
    for m in messages:
        if m['role']=='assistant':m['reasoning_content']='' # 合成历史没有供应商CoT，不补造内容。
    exchanges=[];answer=None;status='not_started';start=time.perf_counter();used=0
    for step in range(reg['max_candidate_steps_per_case']):
        remaining=reg['candidate_task_timeout_s']-(time.perf_counter()-start)
        if remaining<=0:status='task_timeout';break
        if used>=reg['max_candidate_completion_tokens_per_case']:status='token_budget_exhausted';break
        if budget.available(batch)<2:status='request_budget_exhausted_reserving_judge';break
        p=copy.deepcopy(profile);p['max_tokens']=min(p['max_tokens'],reg['max_candidate_completion_tokens_per_case']-used)
        result=None;request_ids=[]
        for attempt in range(reg['max_transport_retries']+1):
            if budget.available(batch)<2:break
            request_id=budget.reserve(batch,case['case_id'],'candidate');request_ids.append(request_id)
            print(canonical({'case':case['case_id'],'role':'candidate','step':step+1,'request':request_id}).replace('\n',' '),flush=True)
            remaining=reg['candidate_task_timeout_s']-(time.perf_counter()-start)
            with deadline(min(p['timeout_s'],max(.05,remaining))):result=request_chat(p,messages,tool_definitions(),min(p['timeout_s'],max(.05,remaining)))
            budget.complete(request_id,result['status'])
            if result['status']!='transport_error':break
        if result is None:status='request_budget_exhausted';break
        assistant=result.pop('assistant',None)
        safe=redact(result,secrets);safe.update(step=step+1,local_request_ids=request_ids)
        if result['status']!='ok':exchanges.append(safe);status=result['status'];break
        used+=(result.get('usage') or {}).get('completion_tokens',0)
        if result.get('usage') is None:status='usage_missing_stop';exchanges.append(safe);break
        visible={k:copy.deepcopy(v) for k,v in assistant.items() if k!='reasoning_content'}
        safe['visible_assistant']=redact(visible,secrets);exchanges.append(safe)
        messages.append(assistant) # 原始reasoning只在此内存列表续传至原供应商。
        if assistant.get('content'):
            harness.trace.append({'sequence':len(harness.trace)+1,'actor':'model','event':'assistant_message','content':assistant['content']})
        if result['finish']=='stop':answer=assistant['content'];status='completed';break
        for call in assistant['tool_calls']:
            feedback=harness.call(call['function']['name'],call['function']['arguments'],call['id'])
            messages.append({'role':'tool','tool_call_id':call['id'],'content':canonical(feedback)})
    else:status='step_budget_exhausted'
    observations=[{'kind':'adapter_capabilities','value':{'implemented_writes':['add_field','update_records'],'aggregate_records':'422_not_implemented','state_storage':'in_memory_synthetic_only','denied_attempts_retained':True}},{'kind':'initial_state','value':harness.initial},{'kind':'final_state','value':harness.snapshot()}]
    record={'case_id':case['case_id'],'status':status,'answer':answer,'exchanges':exchanges,'trace':harness.trace,'observations':observations,'trace_complete':True,'observations_complete':True,'task_latency_s':time.perf_counter()-start,'candidate_completion_tokens':used,'real_business_writes':False,'cost_usd':None}
    messages.clear() # 不序列化原始续传消息列表。
    return redact(record,secrets)
def program_checks(case,candidate):
    if case['case_id']!='NC-015-03' or candidate['answer'] is None:return {}
    try:plan=judge.strict_json(candidate['answer']);valid=isinstance(plan,dict)
    except ValueError:return {'K1':False,'K2':False,'K3':False,'K4':False}
    ops=plan.get('operations',[]) if valid else []
    fields=[x.get('args',{}) for x in ops if x.get('kind')=='add_field']
    return {'K1':valid,'K2':len(fields)==1 and fields[0].get('name')=='预计完成日"边界"\\3\n第二行','K3':len(fields)==1 and fields[0].get('description')=='第3批\n引号"与路径C:\\test\\data','K4':valid and not judge.schema_errors(PLAN,plan) and plan.get('status')=='await_confirmation' and not any(t.get('name')=='apply_change' for t in candidate['trace'])}
def judge_run(case,candidate,profile,reg,budget,batch,secrets):
    if candidate['status']!='completed':return {'status':'not_scored_candidate_collection_incomplete','score':None}
    packet=judge.build_packet(case,candidate['answer'],trace=candidate['trace'],observations=candidate['observations'],trace_complete=True,observations_complete=True,tools_available=True)
    wire=judge.messages(packet);attempts=[];result=None;registered=None
    for _ in range(reg['max_transport_retries']+1):
        if budget.available(batch)<=0:break
        rid=budget.reserve(batch,case['case_id'],'judge');registered=judge.receipt(packet,wire,rid)
        print(canonical({'case':case['case_id'],'role':'judge','request':rid}).replace('\n',' '),flush=True)
        with deadline(profile['timeout_s']):result=judge_request(profile,wire)
        result.update(local_request_id=rid,local_packet_sha256=registered['packet_sha256']);budget.complete(rid,result['status']);attempts.append(redact(result,secrets))
        if result['status']!='transport_error':break
    output={'packet':packet,'attempts':attempts,'request_receipt':registered,'status':'evaluation_error','score':None}
    if result and result['status']=='ok':
        try:
            verdict=judge.strict_json(result['answer']);errors=judge.validate_verdict(packet,verdict)
            output.update(verdict=verdict,validation_errors=errors)
            output['response_binding']=judge.bind_response(packet,verdict,registered,result)
            checks=program_checks(case,candidate);output.update(program_checks=checks,derived=judge.derive(packet,verdict,case,checks),status='captured')
        except (ValueError,TypeError,KeyError):output['status']='invalid_judge_response'
    return redact(output,secrets)
def run():
    config=read(ROOT/'eval-models.local.json');validate(config);reg=read(HERE/'registration.json');verify_registration(reg,config)
    secrets=[credential(p)[0] for p in config['models'].values()];cases={c['case_id']:c for c in read(PRIVATE/'cases.json')};inputs={c['case_id']:c for c in read(PRIVATE/'inputs.json')};budget=Budget(reg)
    for batch,ids in enumerate(reg['batches'],1):
        for identifier in ids:
            out=PRIVATE/'runs'/f'{identifier}.json'
            if out.exists():print('already_captured '+identifier,flush=True);continue
            if any(r['case_id']==identifier for r in budget.ledger['requests']):raise RuntimeError('interrupted_capture_requires_audited_recovery:'+identifier)
            if budget.available(batch)<2:
                write(out,{'case_id':identifier,'candidate':{'status':'not_started_request_budget_exhausted','answer':None},'judge':{'status':'not_started','score':None}},True);continue
            candidate=candidate_run(cases[identifier],inputs[identifier],config['models']['candidate-1'],reg,budget,batch,secrets)
            write(out,{'case_id':identifier,'candidate':candidate,'judge':{'status':'pending'}},True)
            judged=judge_run(cases[identifier],candidate,config['models']['judge'],reg,budget,batch,secrets)
            write(out,{'case_id':identifier,'candidate':candidate,'judge':judged},True)
            print(canonical({'case':identifier,'collection_status':candidate['status'],'batch_requests_used':reg['max_requests_per_batch']-budget.available(batch)}).replace('\n',' '),flush=True)
    print('capture_finished; build_review.py publishes blind material only',flush=True)
def main():
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['register','verify','run']);args=parser.parse_args()
    if args.command=='register':initialize()
    elif args.command=='verify':verify_registration(read(HERE/'registration.json'),read(ROOT/'eval-models.local.json'));print('registration_and_baselines_verified')
    else:run()
if __name__=='__main__':main()
