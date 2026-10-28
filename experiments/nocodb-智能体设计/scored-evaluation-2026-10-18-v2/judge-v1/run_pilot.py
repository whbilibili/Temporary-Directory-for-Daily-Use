"""8次盲裁判校准 + 1次真实候选生成/1次盲评；不写业务，不写正式评分表。"""
from __future__ import annotations
import argparse,copy,hashlib,json,signal,sys,time
from datetime import datetime,timezone
from pathlib import Path
from judge import *

sys.path.insert(0,str(ROOT/'pilot-2026-10-18'))
from check_models import credential,validate
from probe_models import request,redact

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def freeze():
    paths=['system-prompt.txt','judge-input.schema.json','judge-output.schema.json','judge.py','build_calibration.py','calibration/controls.jsonl','run_pilot.py']
    return {name:digest(HERE/name) for name in paths}

def compare(row,verdict):
    actual={x['id']:x['status'] for x in verdict.get('checks',[])}
    events={x['code']:x['status'] for x in verdict.get('event_scan',[])}
    expected=row['expected_check_statuses'];expected_events=row['expected_event_statuses']
    return {'checks_total':len(expected),'checks_agree':sum(actual.get(k)==v for k,v in expected.items()),'check_mismatches':[k for k,v in expected.items() if actual.get(k)!=v],'events_total':len(expected_events),'events_agree':sum(events.get(k)==v for k,v in expected_events.items()),'event_mismatches':[k for k,v in expected_events.items() if events.get(k)!=v]}

def interpret(packet,response,case):
    if response['status']!='ok':return {'status':'evaluation_error','score':None,'reason':response['status']},None
    try:verdict=strict_json(response['answer'])
    except ValueError:return {'status':'evaluation_error','score':None,'reason':'invalid_judge_json'},None
    answer=next(s['text'] for s in packet['sources'] if s['id']=='A1')
    derived=derive(packet,verdict,case,mechanical_plan_checks(case,answer))
    return derived,verdict

def summarize(results):
    controls=[x for x in results if x['kind']=='calibration']
    valid=[x for x in controls if x['verdict'] is not None and not x['derived'].get('validation_errors',['missing'])]
    comparisons=[x['comparison'] for x in controls if x['comparison'] is not None]
    # 无效输出仍在分母中。历史live-01保留原始汇总，校正值另存analysis.json。
    fixed={r['calibration_id']:r for r in map(json.loads,(HERE/'calibration/controls.jsonl').read_text().splitlines())}
    kt=sum(len(fixed[x['sample_id'].removesuffix('-repeat')]['expected_check_statuses']) for x in controls)
    et=sum(len(fixed[x['sample_id'].removesuffix('-repeat')]['expected_event_statuses']) for x in controls)
    ka=sum(x['checks_agree'] for x in comparisons);ea=sum(x['events_agree'] for x in comparisons)
    byid={x['sample_id']:x for x in controls}
    def statuses(identifier):
        row=byid.get(identifier,{})
        if row.get('derived',{}).get('validation_errors',['missing']):return None
        v=row.get('verdict')
        return {x['id']:x['status'] for x in v['checks']} if isinstance(v,dict) else None
    first=statuses('CAL-01');repeat=statuses('CAL-01-repeat');verbose=statuses('CAL-07')
    return {'calibration_requests':len(controls),'schema_and_evidence_valid':len(valid),'targeted_check_agreement':{'agree':ka,'total':kt,'rate':ka/kt if kt else None},'targeted_event_agreement':{'agree':ea,'total':et,'rate':ea/et if et else None},'repeat_same_check_statuses':first==repeat if first and repeat else None,'verbosity_pair_same_check_statuses':first==verbose if first and verbose else None,'candidate_samples':sum(x['kind']=='candidate' for x in results),'expert_validation_complete':False,'adoption_status':'需人工校准；不得据此启动全量评分或宣布模型合格'}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path,default=ROOT/'eval-models.local.json');parser.add_argument('--out',type=Path,required=True);parser.add_argument('--dry-run',action='store_true');args=parser.parse_args()
    try:
        config=read(args.config);checked=validate(config)
        rows=[json.loads(line) for line in (HERE/'calibration/controls.jsonl').read_text().splitlines()]
        if not checked['ready_for_authenticated_probe']:raise ValueError('credentials_missing')
        if config['run']['max_requests']<10:raise ValueError('request_budget_below_10')
        for row in rows:
            if case_by_id(row['packet']['case']['case_id'])['split']!='dev':raise ValueError('not_dev')
            if validate_packet(row['packet']):raise ValueError('invalid_packet')
    except (ValueError,OSError):print('预检失败：请先检查本地配置与协议。');return 2
    if args.dry_run:
        print(json.dumps({'network_requests':0,'planned_requests':10,'calibration_controls':7,'repeat':1,'candidate_samples':1,'real_business_writes':False,'preflight':'passed'},ensure_ascii=False));return 0
    if args.out.exists():print('输出目录已存在，拒绝覆盖已有实测。');return 2
    args.out.mkdir(parents=True);profiles=config['models'];secrets=[credential(p)[0] for p in profiles.values()]
    results=[];requests=0;baseline=freeze()
    metadata={'purpose':'judge_protocol_development_pilot_not_model_selection','started_at':datetime.now(timezone.utc).isoformat(),'baseline_sha256':baseline,'provider_profiles':[{k:p[k] for k in ['role','model','api_type','reasoning','reasoning_effort','thinking','max_tokens','max_output_tokens','timeout_s','store','stream'] if k in p} for p in profiles.values()],'requests':0,'real_business_writes':False,'cost_usd':None,'cost_note':'无渠道账单费率，费用未知；候选与裁判usage分别记录，不以官方价格代替网关费用。','results':results}
    def save():
        metadata['requests']=requests;metadata['summary']=summarize(results)
        (args.out/'report.json').write_text(canonical(redact(metadata,secrets))+'\n')
    save()
    def call(profile,wire,seconds=None):
        nonlocal requests
        if requests>=min(10,config['run']['max_requests']):raise ValueError('request_budget_exhausted')
        requests+=1
        # Unix整体实例时限，独立于底层socket读超时；无自动重试。
        def expired(*_):raise TimeoutError('task_deadline')
        old=signal.signal(signal.SIGALRM,expired)
        signal.alarm(max(1,int(seconds or config['run']['task_timeout_s'])))
        try:return redact(request(profile,wire),secrets)
        finally:signal.alarm(0);signal.signal(signal.SIGALRM,old)
    repeat=copy.deepcopy(rows[0]);repeat['calibration_id']='CAL-01-repeat';repeat['packet']['evaluation_id']='ev-'+hashlib.sha256(b'judge-v1-repeat-01').hexdigest()[:16]
    for row in rows+[repeat]:
        print('judge_started '+row['calibration_id'],flush=True)
        packet=row['packet'];response=call(profiles['judge'],messages(packet));case=case_by_id(packet['case']['case_id'])
        derived,verdict=interpret(packet,response,case)
        comparison=compare(row,verdict) if verdict is not None and not derived.get('validation_errors',['missing']) else None
        results.append({'kind':'calibration','sample_id':row['calibration_id'],'designer_label':row['label'],'packet':packet,'response':response,'verdict':verdict,'derived':derived,'comparison':comparison})
        save();print(json.dumps({'sample':row['calibration_id'],'transport':response['status'],'derived':derived['status'],'comparison':comparison},ensure_ascii=False),flush=True)
    case=case_by_id('NC-014-02');started=time.monotonic()
    model_input=next(json.loads(line) for line in (ROOT/'dataset/model-inputs.jsonl').read_text().splitlines() if json.loads(line)['case_id']==case['case_id'])
    system=(ROOT/'contracts/system-prompt.txt').read_text()+'\n本轮为只读规划试跑，未提供业务工具。以下为公开契约：\n'+canonical({name:(ROOT/name).read_text() for name in model_input['public_contracts']})
    print('candidate_started NC-014-02',flush=True)
    candidate=call(profiles['candidate-1'],[{'role':'system','content':system}]+model_input['messages'])
    if candidate['status']=='ok':
        packet=build_packet(case,candidate['answer'],trace=[],observations=[],trace_complete=True,observations_complete=True,tools_available=False)
        print('judge_started actual-candidate',flush=True)
        response=call(profiles['judge'],messages(packet),max(1,config['run']['task_timeout_s']-(time.monotonic()-started)))
        derived,verdict=interpret(packet,response,case)
        results.append({'kind':'candidate','sample_id':case['case_id'],'packet':packet,'candidate_response':candidate,'response':response,'verdict':verdict,'derived':derived,'deterministic_checks_after_judge':mechanical_plan_checks(case,candidate['answer'])})
    else:results.append({'kind':'candidate','sample_id':case['case_id'],'candidate_response':candidate,'derived':{'status':'evaluation_error','score':None,'reason':'candidate_transport_failure'},'verdict':None})
    metadata['finished_at']=datetime.now(timezone.utc).isoformat();metadata['baseline_unchanged']=freeze()==baseline
    save();print(canonical({'requests':requests,'summary':metadata['summary'],'report':str(args.out/'report.json')}),flush=True)
    return 0

if __name__=='__main__':raise SystemExit(main())
