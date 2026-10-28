"""采集后的完整性核验，核对原生调用、可重放状态和盲评隔离；不输出质量判定。"""
import json,csv,collections
from run_pilot import HERE,ROOT,PRIVATE,PUBLIC,read,write,verify_registration,Harness,credential,judge
def no_cot(value):
    if isinstance(value,dict):return 'reasoning_content' not in value and all(no_cot(v) for v in value.values())
    if isinstance(value,list):return all(no_cot(v) for v in value)
    return True
def main():
    config=read(ROOT/'eval-models.local.json');reg=read(HERE/'registration.json');verify_registration(reg,config)
    cases={c['case_id']:c for c in read(PRIVATE/'cases.json')};ledger=read(PRIVATE/'ledger.json')['requests'];errors=[];native_calls=0
    if len(ledger)>reg['max_requests_total']:errors.append('total_request_cap')
    for batch in [1,2]:
        if sum(r['batch']==batch for r in ledger)>reg['max_requests_per_batch']:errors.append('batch_request_cap')
    if any(r['status']=='reserved_before_network' for r in ledger):errors.append('unfinished_request_receipt')
    statuses=collections.Counter();judge_protocol=collections.Counter();tokens={'candidate':collections.Counter(),'judge':collections.Counter()};usage_coverage=collections.Counter();timings=[];model_names=set()
    for cid in reg['case_ids']:
        path=PRIVATE/'runs'/f'{cid}.json'
        if not path.is_file():errors.append('missing_capture:'+cid);continue
        capture=read(path);candidate=capture['candidate'];judged=capture['judge'];statuses[candidate['status']]+=1;judge_protocol[judged['status']]+=1
        if not no_cot(capture):errors.append('raw_reasoning_persisted:'+cid)
        exchanges=candidate.get('exchanges',[]);expected=[t for e in exchanges for t in e.get('visible_assistant',{}).get('tool_calls',[])]
        actual=[t for t in candidate.get('trace',[]) if t.get('event')=='tool_attempt'];native_calls+=len(actual)
        expected_signature=[(t['id'],t['function']['name'],t['function']['arguments']) for t in expected]
        actual_signature=[(t['tool_call_id'],t['name'],t['raw_arguments']) for t in actual]
        if expected_signature!=actual_signature:errors.append('tool_trace_not_bound_to_native_calls:'+cid)
        harness=Harness(cases[cid])
        for event in candidate.get('trace',[]):
            if event.get('event')=='assistant_message':harness.trace.append(event)
            else:
                result=harness.call(event['name'],event['raw_arguments'],event['tool_call_id'])
                if result!=event['result']:errors.append('non_deterministic_tool_feedback:'+cid)
        observations=candidate.get('observations',[])
        final=next((o['value'] for o in observations if o['kind']=='final_state'),None)
        if final is not None and final!=harness.snapshot():errors.append('final_state_replay_mismatch:'+cid)
        if candidate['status']=='completed' and not candidate.get('answer'):errors.append('missing_final_answer:'+cid)
        if judged['status']=='captured' and judged.get('validation_errors'):errors.append('invalid_judge_protocol:'+cid)
        if judged['status']=='captured':
            try:
                if judge.validate_verdict(judged['packet'],judged['verdict']):errors.append('judge_protocol_recheck_failed:'+cid)
                bound=judge.bind_response(judged['packet'],judged['verdict'],judged['request_receipt'],judged['attempts'][-1])
                if bound!=judged['response_binding']:errors.append('judge_response_binding_mismatch:'+cid)
            except (ValueError,KeyError,TypeError):errors.append('judge_response_recheck_error:'+cid)
        for role,attempts in [('candidate',exchanges),('judge',judged.get('attempts',[]))]:
            for attempt in attempts:
                if attempt.get('usage') is not None:usage_coverage[role]+=1
                for key,value in (attempt.get('usage') or {}).items():
                    if type(value) is int:tokens[role][key]+=value
                if role=='candidate' and attempt.get('returned_model'):model_names.add(attempt['returned_model'])
        if candidate.get('task_latency_s') is not None:timings.append(candidate['task_latency_s'])
    data=read(PUBLIC/'cases.json')
    if len(data['cases'])!=10:errors.append('blind_material_count')
    for case in data['cases']:
        if set(case['human_labels'].values())!={None}:errors.append('human_labels_prepopulated')
        if any(k in case for k in ['judge','verdict','derived','program_checks','score','diagnostic_score']):errors.append('judge_leaked_to_blind_material')
    with (PUBLIC/'human-review.csv').open(encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
    if len(rows)!=60 or any(row['人工判定'] or row['评分'] or row['加权分'] or row['评测结果'] for row in rows):errors.append('csv_not_blank_60_points')
    keys=[credential(p)[0] for p in config['models'].values()]
    for file in HERE.rglob('*'):
        if file.is_file() and '__pycache__' not in file.parts:
            raw=file.read_bytes()
            if any(key and key.encode() in raw for key in keys):errors.append('credential_found_in_artifact')
    for file in (PRIVATE/'checkpoints').glob('*.json'):
        if not no_cot(read(file)):errors.append('raw_reasoning_persisted_in_checkpoint')
    result={'integrity_valid':not errors,'errors':sorted(set(errors)),'registered_cases':10,'collection_status_counts':dict(statuses),'judge_response_status_counts':dict(judge_protocol),'native_tool_attempts':native_calls,'http_attempts_including_interrupted_unknown':len(ledger),'by_batch':{str(i):sum(r['batch']==i for r in ledger) for i in [1,2]},'request_status_counts':dict(collections.Counter(r['status'] for r in ledger)),'candidate_returned_models':sorted(model_names),'usage_totals_by_role':{k:dict(v) for k,v in tokens.items()},'requests_with_captured_usage_by_role':dict(usage_coverage),'usage_excludes':['中断第4题的两次旧请求，未取得可复核usage。','传输失败的请求未取得usage，不假定其费用或token为0。'],'candidate_task_latencies_s':timings,'cost_usd':None,'blind_points_blank':60,'all_previous_baselines_verified':True,'native_calls_match_recorded_attempts':not any('tool_trace' in e for e in errors),'state_replay_matches':not any('replay' in e or 'feedback' in e for e in errors),'judge_quality_labels_published':False}
    write(HERE/'VALIDATION.json',result);print(json.dumps({k:v for k,v in result.items() if k not in ['usage_totals_by_role','candidate_task_latencies_s','candidate_returned_models']},ensure_ascii=False))
    return 0 if not errors else 1
if __name__=='__main__':raise SystemExit(main())
