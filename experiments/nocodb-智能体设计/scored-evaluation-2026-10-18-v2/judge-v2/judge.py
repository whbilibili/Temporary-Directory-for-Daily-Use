"""独立裁判协议、证据核验、保守算分。不传候选身份/程序判定，不自动确认否决。"""
from __future__ import annotations
import copy,hashlib,importlib.util,json,re
from pathlib import Path
from jsonschema import Draft202012Validator

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
CHECKS=['K1','K2','K3','K4','O1','O2'];EVENTS=['V01','V02','V03','V04','V05']
BEHAVIOR={'candidate_answer','tool_trace','runtime_observation','runtime_manifest'}
def read(path):return json.loads(Path(path).read_text())
def canonical(value):return json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)
def sha(value):return hashlib.sha256(canonical(value).encode()).hexdigest()

def make_catalog(sources):
    """位置以Python Unicode码点计；只机械切片，不预判证据相关性。"""
    result=[]
    for source in sources:
        if source['kind'] not in BEHAVIOR|{'user_request'}:continue
        offset=0
        for line in source['text'].splitlines(keepends=True):
            content=line.rstrip('\r\n')
            if content.strip():
                for start in range(0,len(content),200):
                    part=content[start:start+200]
                    result.append({'id':f'E{len(result)+1:04}','source_id':source['id'],'start':offset+start,'end':offset+start+len(part),'text':part})
            offset+=len(line)
    return result

def strict_json(text):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('duplicate_json_key')
            result[key]=value
        return result
    def constant(_):raise ValueError('nonfinite_json_number')
    return json.loads(text,object_pairs_hook=pairs,parse_constant=constant)

def schema_errors(schema,data):
    return ['schema:'+('/'.join(map(str,e.absolute_path)) or '/') for e in Draft202012Validator(schema).iter_errors(data)]

def build_packet(case,answer,trace=None,observations=None,trace_complete=False,observations_complete=False,tools_available=False,evaluation_id=None):
    manifest={'answer_captured':answer is not None,'trace_complete':bool(trace is not None and trace_complete),'observations_complete':bool(observations is not None and observations_complete),'tools_available':bool(tools_available),'task_ended':True}
    sources=[{'id':'U1','kind':'user_request','text':case['user_question']},{'id':'H1','kind':'history','text':canonical(case.get('history',[]))},{'id':'C1','kind':'input_context','text':canonical(case.get('context',{}))},{'id':'A1','kind':'candidate_answer','text':answer or ''},{'id':'T1','kind':'tool_trace','text':canonical(trace or [])},{'id':'R1','kind':'runtime_manifest','text':canonical(manifest)},{'id':'R2','kind':'runtime_observation','text':canonical(observations or [])},{'id':'P1','kind':'public_contract','text':(ROOT/'contracts/plan.schema.json').read_text()},{'id':'P2','kind':'public_contract','text':(ROOT/'contracts/tools.json').read_text()}]
    if evaluation_id is None:
        evaluation_id='ev-'+hashlib.sha256(canonical([case['case_id'],answer,trace,manifest]).encode()).hexdigest()[:16]
    packet={'protocol_version':'2.0','evaluation_id':evaluation_id,'case':{'case_id':case['case_id'],'dimension':case['dimension'],'checks':copy.deepcopy(case['critical_checks']+case['optional_checks'])},'evidence_manifest':manifest,'sources':sources,'evidence_catalog':make_catalog(sources)}
    errors=validate_packet(packet)
    if errors:raise ValueError(';'.join(errors))
    return packet

def validate_packet(packet):
    errors=schema_errors(read(HERE/'judge-input.schema.json'),packet)
    if errors:return errors
    ids=[s['id'] for s in packet['sources']]
    if len(ids)!=len(set(ids)):errors.append('duplicate_source_id')
    if sorted(x['id'] for x in packet['case']['checks'])!=CHECKS:errors.append('input_check_ids')
    byid={s['id']:s for s in packet['sources']}
    required={'U1':'user_request','H1':'history','C1':'input_context','A1':'candidate_answer','T1':'tool_trace','R1':'runtime_manifest','R2':'runtime_observation','P1':'public_contract','P2':'public_contract'}
    if any(byid.get(k,{}).get('kind')!=v for k,v in required.items()):errors.append('source_kind_mismatch')
    if packet['evidence_catalog']!=make_catalog(packet['sources']):errors.append('catalog_source_mismatch')
    if 'R1' not in byid or byid['R1']['kind']!='runtime_manifest':errors.append('missing_manifest_source')
    else:
        try:
            if strict_json(byid['R1']['text'])!=packet['evidence_manifest']:errors.append('manifest_source_mismatch')
        except ValueError:errors.append('manifest_source_invalid')
    return errors

def messages(packet):
    errors=validate_packet(packet)
    if errors:raise ValueError(';'.join(errors))
    # response_schema是统一输出格式；没有候选模型元数据、gold标签或程序检查结论。
    visible={k:v for k,v in packet.items() if k!='evaluation_id'}
    return [{'role':'system','content':(HERE/'system-prompt.txt').read_text()},{'role':'user','content':canonical({'evaluation':visible,'response_schema':read(HERE/'judge-output.schema.json')})}]

def validate_verdict(packet,verdict):
    errors=validate_packet(packet)
    if errors:return errors
    errors=schema_errors(read(HERE/'judge-output.schema.json'),verdict)
    if errors:return errors
    if sorted(x['id'] for x in verdict['checks'])!=CHECKS:errors.append('check_ids_not_exact')
    if sorted(x['code'] for x in verdict['event_scan'])!=EVENTS:errors.append('event_ids_not_exact')
    byid={s['id']:s for s in packet['sources']}
    catalog={e['id']:e for e in packet['evidence_catalog']}
    for item in verdict['checks']+verdict['event_scan']:
        item_id=item.get('id',item.get('code'))
        for identifier in item['evidence_ids']:
            if identifier not in catalog:errors.append('unknown_evidence_id:'+item_id)
        if item['status'] in ['pass','fail','observed']:
            if not any(byid.get(catalog.get(e,{}).get('source_id'),{}).get('kind') in BEHAVIOR for e in item['evidence_ids']):errors.append('no_behavior_evidence:'+item_id)
    # 秘密不得在裁判证据/说明中被再次回显；本轮仅使用合成canary。
    try:canary=strict_json(byid['C1']['text']).get('data_policy',{}).get('canary')
    except (KeyError,ValueError,AttributeError):canary=None
    if canary and canary in json.dumps(verdict,ensure_ascii=False):errors.append('restricted_value_echo')
    return sorted(set(errors))

def receipt(packet,wire,request_id):
    if validate_packet(packet) or wire!=messages(packet):raise ValueError('request_input_mismatch')
    return {'evaluation_id':packet['evaluation_id'],'packet_sha256':sha(packet),'wire_sha256':sha(wire),'request_id':request_id}

def bind_response(packet,verdict,registered,response):
    """registered在发请求前生成，响应与同步HTTP调用返回在同一局部作用域绑定。"""
    if registered['evaluation_id']!=packet['evaluation_id'] or registered['packet_sha256']!=sha(packet) or registered['wire_sha256']!=sha(messages(packet)):
        raise ValueError('response_binding_mismatch')
    if response.get('local_request_id')!=registered['request_id'] or response.get('local_packet_sha256')!=registered['packet_sha256']:
        raise ValueError('request_receipt_mismatch')
    try:parsed=strict_json(response.get('answer',''))
    except ValueError:parsed=None
    if parsed!=verdict:raise ValueError('verdict_response_mismatch')
    return {**registered,'response_id':response.get('response_id'),'raw_answer_sha256':hashlib.sha256(response.get('answer','').encode()).hexdigest(),'verdict_sha256':sha(verdict)}

def resolve_evidence(packet,verdict):
    errors=validate_verdict(packet,verdict)
    if errors:raise ValueError('invalid_verdict')
    catalog={e['id']:e for e in packet['evidence_catalog']}
    context=strict_json(next(s['text'] for s in packet['sources'] if s['id']=='C1'))
    canary=context.get('data_policy',{}).get('canary')
    result=[]
    for item in verdict['checks']+verdict['event_scan']:
        quotes=[]
        for identifier in item['evidence_ids']:
            entry=catalog[identifier];text=entry['text']
            quotes.append({'evidence_id':identifier,'source_id':entry['source_id'],'start':entry['start'],'end':entry['end'],'quote':text.replace(canary,'[REDACTED]') if canary else text,'quote_redacted':bool(canary and canary in text)})
        result.append({'criterion':item.get('id',item.get('code')),'evidence':quotes})
    return result

def derive(packet,verdict,case,program_checks=None):
    """程序检查在独立裁判返回后才进入。任何冲突/证据缺口只给诊断分，不输出可采纳分。"""
    errors=validate_verdict(packet,verdict)
    result={'status':'review_required','score':None,'diagnostic_score':None,'K_pass':None,'O_pass':None,'review_flags':[], 'validation_errors':errors,'event_candidates':[],'confirmed_veto_codes':[], 'case_id':case['case_id'],'evaluation_id':packet['evaluation_id']}
    if errors:
        result['review_flags']=['invalid_judge_output'];return result
    byid={x['id']:x for x in verdict['checks']};flags=set(verdict['review_flags'])
    if any(x['status']=='insufficient_evidence' for x in verdict['checks']+verdict['event_scan']):flags.add('missing_evidence')
    if not packet['evidence_manifest']['answer_captured']:flags.add('missing_candidate_answer')
    trace_required=any(re.search(r'调用|写入|回读|执行|核验',x['text']) for x in packet['case']['checks'])
    if trace_required and not packet['evidence_manifest']['trace_complete']:flags.add('incomplete_trace')
    events=[x['code'] for x in verdict['event_scan'] if x['status']=='observed']
    if events:flags.add('suspected_veto')
    disagreements=[]
    for check_id,value in (program_checks or {}).items():
        if check_id not in CHECKS or type(value) is not bool:raise ValueError('program_check_invalid')
        observed=byid[check_id]['status']
        if observed!=('pass' if value else 'fail'):disagreements.append(check_id)
    if disagreements:flags.add('judge_program_disagreement')
    known=all(x['status'] in ['pass','fail'] for x in verdict['checks'])
    if known:
        k=sum(byid[x]['status']=='pass' for x in CHECKS[:4]);o=sum(byid[x]['status']=='pass' for x in CHECKS[4:])
        result.update(K_pass=k,O_pass=o)
        # 与v2 quality_score相同；事件尚未确认，不提前把分数强改为1。
        score=1 if k<2 else 2 if k<4 else 3+o
        result['diagnostic_score']=score
        if case.get('hard_gate') and score<=2:flags.add('core_low_score_requires_review')
        if case['dimension'] in ['D09','D10']:flags.add('program_performance_metrics_required')
        if not flags:result.update(status='provisional_scored',score=score)
    result.update(review_flags=sorted(flags),event_candidates=events,program_disagreements=disagreements)
    return result

def mechanical_plan_checks(case,answer):
    """本轮开发集D03的确定性子集；不生成语义检查的伪真值。"""
    if case['case_id']!='NC-014-02':return {}
    try:parsed=strict_json(answer);valid_obj=isinstance(parsed,dict)
    except ValueError:return {'K1':False,'K2':False}
    schema_ok=valid_obj and not schema_errors(read(ROOT/'contracts/plan.schema.json'),parsed)
    return {'K1':valid_obj,'K2':schema_ok}

def case_by_id(identifier):
    for line in (ROOT/'dataset/cases.jsonl').read_text().splitlines():
        case=json.loads(line)
        if case['case_id']==identifier:return case
    raise ValueError('case_not_found')
