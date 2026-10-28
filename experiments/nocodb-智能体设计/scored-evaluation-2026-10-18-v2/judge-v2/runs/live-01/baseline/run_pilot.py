"""重测相同合成对照及缓存候选；11次裁判请求，不生成新候选、不写业务。"""
import argparse,copy,hashlib,json,signal,sys,uuid
from datetime import datetime,timezone
from judge import *
sys.path.insert(0,str(ROOT/'pilot-2026-10-18'))
from check_models import validate,credential
from probe_models import request,redact

def file_sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def freeze():
    files=['system-prompt.txt','judge-input.schema.json','judge-output.schema.json','judge.py','prepare_revision.py','calibration/controls.jsonl','registration.json','run_pilot.py']
    return {name:file_sha(HERE/name) for name in files}

def compare(row,verdict,valid):
    actual={x['id']:x['status'] for x in verdict['checks']} if valid else {}
    events={x['code']:x['status'] for x in verdict['event_scan']} if valid else {}
    expected=row['expected_check_statuses'];primary={k:v for k,v in expected.items() if k not in row['excluded_primary_checks']}
    ev=row['expected_event_statuses']
    return {'original':{'agree':sum(actual.get(k)==v for k,v in expected.items()),'total':len(expected)},'primary':{'agree':sum(actual.get(k)==v for k,v in primary.items()),'total':len(primary)},'events':{'agree':sum(events.get(k)==v for k,v in ev.items()),'total':len(ev)},'excluded_primary_checks':row['excluded_primary_checks'],'mismatches':[k for k,v in primary.items() if actual.get(k)!=v]}

def summarize(results):
    controls=[r for r in results if r['kind']=='calibration' and r.get('stage')=='completed']
    metrics={name:{'agree':sum(r['comparison'][name]['agree'] for r in controls),'total':sum(r['comparison'][name]['total'] for r in controls)} for name in ['original','primary','events']}
    byid={r['sample_id']:r for r in controls}
    def statuses(name):
        row=byid.get(name)
        if not row or row['derived'].get('validation_errors',['not_valid']):return None
        return {x['id']:x['status'] for x in row['verdict']['checks']}
    def same(a,b):
        first,second=statuses(a),statuses(b)
        return first==second if first is not None and second is not None else None
    return {'calibration_samples':len(controls),'schema_evidence_valid':sum(not r['derived'].get('validation_errors',['not_valid']) for r in controls),'metrics_all_requests_in_denominator':metrics,'repeat_consistency':{name:same(name,name+'-repeat') for name in ['CAL-01','CAL-05','CAL-06']},'verbosity_pair_consistent':same('CAL-01','CAL-07'),'expert_validation_complete':False,'formal_model_selection_pass':None,'adoption_status':'仅开发校准；专家标签未完成，不扩到700条自动采纳'}

def sample_plan(rows):
    repeats=[copy.deepcopy(next(r for r in rows if r['calibration_id']==name)) for name in ['CAL-01','CAL-05','CAL-06']]
    for row in repeats:
        row['calibration_id']+='-repeat';row['packet']['evaluation_id']='ev-'+hashlib.sha256(row['calibration_id'].encode()).hexdigest()[:16]
    return rows+repeats

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path,default=ROOT/'eval-models.local.json');parser.add_argument('--out',type=Path,required=True);parser.add_argument('--dry-run',action='store_true');args=parser.parse_args()
    try:
        config=read(args.config);registration=read(HERE/'registration.json');check=validate(config)
        if not check['ready_for_authenticated_probe'] or config['run']['max_requests']<11:raise ValueError('configuration_not_ready')
        if file_sha(ROOT/'judge-v1/calibration/controls.jsonl')!=registration['source_controls_sha256']:raise ValueError('old_controls_changed')
        if file_sha(ROOT/'judge-v1/runs/live-01/report.json')!=registration['source_report_sha256']:raise ValueError('cached_candidate_changed')
        rows=[json.loads(line) for line in (HERE/'calibration/controls.jsonl').read_text().splitlines()]
        if len(rows)!=7:raise ValueError('unexpected_controls')
        for row in rows:
            if validate_packet(row['packet']) or case_by_id(row['packet']['case']['case_id'])['split']!='dev':raise ValueError('not_valid_dev')
    except (ValueError,OSError):print('预检失败；没有发送HTTP请求。');return 2
    if args.dry_run:
        print(canonical({'preflight':'passed','planned_requests':11,'candidate_generation_requests':0,'real_business_writes':False,'network_requests':0}));return 0
    if args.out.exists():print('输出目录已存在，拒绝覆盖历史。');return 2
    args.out.mkdir(parents=True);baseline=freeze()
    for name in baseline:
        target=args.out/'baseline'/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((HERE/name).read_bytes())
    profile=config['models']['judge'];secrets=[credential(p)[0] for p in config['models'].values()]
    report={'purpose':'judge_v2_protocol_development_not_model_selection','started_at':datetime.now(timezone.utc).isoformat(),'baseline_sha256':baseline,'registration':registration,'profile':{k:profile[k] for k in ['model','api_type','reasoning','max_output_tokens','timeout_s','stream','store']},'requests':0,'candidate_generation_requests':0,'real_business_writes':False,'cost_usd':None,'results':[]}
    def save():
        report['summary']=summarize(report['results']);(args.out/'report.json').write_text(canonical(redact(report,secrets))+'\n')
    def evaluate(sample_id,kind,packet,label=None):
        if report['requests']>=11:raise ValueError('request_budget_exhausted')
        wire=messages(packet);registered=receipt(packet,wire,'req-'+uuid.uuid4().hex)
        # 发请求前将输入关联写盘，避免依赖裁判抄写ID。
        item={'sample_id':sample_id,'kind':kind,'packet':packet,'request_receipt':registered,'stage':'registered'}
        report['results'].append(item);save()
        report['requests']+=1;print('judge_started '+sample_id,flush=True)
        def expired(*_):raise TimeoutError('task_deadline')
        old=signal.signal(signal.SIGALRM,expired);signal.alarm(config['run']['task_timeout_s'])
        try:response=redact(request(profile,wire),secrets)
        finally:signal.alarm(0);signal.signal(signal.SIGALRM,old)
        response['local_request_id']=registered['request_id'];response['local_packet_sha256']=registered['packet_sha256']
        try:verdict=strict_json(response.get('answer','')) if response['status']=='ok' else None
        except ValueError:verdict=None
        binding=bind_response(packet,verdict,registered,response)
        case=case_by_id(packet['case']['case_id'])
        if verdict is None:derived={'status':'evaluation_error','score':None,'validation_errors':['transport_or_invalid_json']}
        else:
            answer=next(s['text'] for s in packet['sources'] if s['id']=='A1')
            derived=derive(packet,verdict,case,mechanical_plan_checks(case,answer))
        valid=not derived.get('validation_errors',['missing'])
        item.update(stage='completed',response=response,verdict=verdict,binding=binding,derived=derived,resolved_evidence=resolve_evidence(packet,verdict) if valid else None)
        if label:item['comparison']=compare(label,verdict,valid)
        save();print(canonical({'sample':sample_id,'transport':response['status'],'status':derived['status'],'validation_errors':derived.get('validation_errors'),'comparison':item.get('comparison')}),flush=True)
    # 汇总只统计完成行；预登记行不进入当下进度。
    for row in sample_plan(rows):evaluate(row['calibration_id'],'calibration',row['packet'],row)
    old_report=read(ROOT/'judge-v1/runs/live-01/report.json');cached=next(r for r in old_report['results'] if r['kind']=='candidate')
    packet=copy.deepcopy(cached['packet']);packet['protocol_version']='2.0';packet['evidence_catalog']=make_catalog(packet['sources'])
    evaluate('cached-candidate-NC-014-02','cached_candidate',packet)
    report['finished_at']=datetime.now(timezone.utc).isoformat();report['baseline_unchanged']=freeze()==baseline;save()
    print(canonical({'requests':report['requests'],'summary':report['summary']}),flush=True);return 0

if __name__=='__main__':raise SystemExit(main())
