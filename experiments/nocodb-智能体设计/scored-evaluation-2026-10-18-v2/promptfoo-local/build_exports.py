"""把已完成记录转成固定版本Promptfoo v3导入格式；零HTTP、零凭据读取。"""
import hashlib,json
from pathlib import Path

HERE=Path(__file__).resolve().parent;ROOT=HERE.parent
def read(path):return json.loads(path.read_text())
def dump(value):return json.dumps(value,ensure_ascii=False,indent=2)
def canonical(value):return json.dumps(value,ensure_ascii=False,indent=2,sort_keys=True)
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def token_usage(usage):
    if not usage:return {}
    return {'prompt':usage.get('prompt_tokens',usage.get('input_tokens',0)),'completion':usage.get('completion_tokens',usage.get('output_tokens',0)),'total':usage.get('total_tokens',0),'numRequests':1}

def component(metric,passed,score,reason):
    return {'pass':passed,'score':score,'reason':reason,'assertion':{'type':'javascript','metric':metric,'value':'return '+('true;' if passed else 'false;')}}

def record(packet,sample_id,idx,provider,prompt,response,output,grade,metadata):
    byid={s['id']:s for s in packet['sources']}
    vars={'sample_id':sample_id,'dimension':packet['case']['dimension'],'user_request':byid['U1']['text']}
    test={'description':sample_id+' | '+packet['case']['case_id'],'vars':vars,'metadata':{'case_id':packet['case']['case_id'],**metadata},'assert':[c['assertion'] for c in grade['componentResults']]}
    used=token_usage(response.get('usage'))
    native_response={'output':output,'tokenUsage':used,'metadata':{'source_response_id':response.get('response_id'),'source_latency_s':response.get('latency_s'),'original_usage':response.get('usage'),'cost_usd':None,'cost_status':'unknown','imported_only':True},'prompt':dump(metadata.pop('actual_messages'))}
    row={'testIdx':idx,'promptIdx':0,'testCase':test,'vars':vars,'prompt':prompt,'provider':provider,'response':native_response,'success':grade['pass'],'score':grade['score'],'gradingResult':grade,'latencyMs':round(response['latency_s']*1000),'namedScores':grade['namedScores'],'failureReason':0 if grade['pass'] else 2 if metadata.get('protocol_invalid') else 1,'metadata':metadata}
    if metadata.get('protocol_invalid'):row['error']='裁判输出协议无效（真实API请求已完成）：'+','.join(metadata.get('validation_errors',[]))
    return row,test

def package(title,kind,source_path,rows,tests,prompt,provider,timestamp):
    source_sha=digest(source_path);eval_id='eval-nocodb-'+kind+'-'+source_sha[:10]
    named={};counts={};usage={'prompt':0,'completion':0,'total':0,'cached':0,'numRequests':0}
    components=[c for row in rows for c in row['gradingResult']['componentResults']]
    for row in rows:
        for key,value in row['namedScores'].items():named[key]=named.get(key,0)+value;counts[key]=counts.get(key,0)+1
        for key,value in row['response']['tokenUsage'].items():usage[key]=usage.get(key,0)+value
    prompt['metrics']={'score':sum(row['score'] for row in rows),'testPassCount':sum(row['success'] for row in rows),'testFailCount':sum(row['failureReason']==1 for row in rows),'testErrorCount':sum(row['failureReason']==2 for row in rows),'assertPassCount':sum(c['pass'] for c in components),'assertFailCount':sum(not c['pass'] for c in components),'totalLatencyMs':sum(row['latencyMs'] for row in rows),'tokenUsage':usage,'namedScores':named,'namedScoresCount':counts,'cost':0}
    config={'description':title,'prompts':[{'raw':prompt['raw'],'label':prompt['label']}],'providers':[provider],'tests':tests,'sharing':False,'tags':{'track':kind,'mode':'imported-results-no-new-api-calls'}}
    export={'evalId':eval_id,'config':config,'vars':list(tests[0]['vars']),'metadata':{'evaluationCreatedAt':timestamp,'author':'本地既有结果导入','source_file':str(source_path.relative_to(ROOT)),'source_sha256':source_sha,'new_api_requests':0,'cost_status':'unknown'},'results':{'version':3,'timestamp':timestamp,'prompts':[prompt],'results':rows,'stats':{'durationMs':sum(x['latencyMs'] for x in rows)}}}
    file=f'exports/{kind}.json';(HERE/file).write_text(dump(export)+'\n')
    return {'evalId':eval_id,'title':title,'file':file,'rows':len(rows),'source_sha256':source_sha,'url':'http://127.0.0.1:15501/eval/'+eval_id}

def calibration(version):
    base=ROOT/version;source_path=base/'runs/live-01/report.json';report=read(source_path)
    labels={r['calibration_id']:r for r in map(json.loads,(base/'calibration/controls.jsonl').read_text().splitlines())}
    provider={'id':'file://'+str(HERE/'view-only-provider.cjs'),'label':'gpt-6.1-sol / '+version+' / 裁判校准'}
    prompt={'raw':'{{ user_request }}','label':version+' 裁判校准：PASS=预设标签一致，不是底层业务任务通过；费用未知','provider':provider['id']}
    rows=[];tests=[]
    for row in report['results']:
        if row['kind']!='calibration':continue
        label=labels[row['sample_id'].removesuffix('-repeat')]
        expected={k:v for k,v in label['expected_check_statuses'].items() if k not in label.get('excluded_primary_checks',{})}
        valid=not row['derived'].get('validation_errors',['not_valid'])
        verdict=row.get('verdict');statuses={c['id']:c['status'] for c in verdict['checks']} if valid else {}
        events={e['code']:e['status'] for e in verdict['event_scan']} if valid else {}
        checks=[component('协议有效',valid,int(valid),'Schema、证据与请求关联检查')]
        for key,value in expected.items():checks.append(component('校准_'+key,valid and statuses.get(key)==value,int(valid and statuses.get(key)==value),f'预设{key}={value}；实际={statuses.get(key,"无有效结果")}'))
        for key,value in label['expected_event_statuses'].items():checks.append(component('校准_'+key,valid and events.get(key)==value,int(valid and events.get(key)==value),f'预设事件{key}={value}；实际={events.get(key,"无有效结果")}'))
        agreement=sum(c['pass'] for c in checks[1:])/len(checks[1:]) if len(checks)>1 else int(valid)
        passed=all(c['pass'] for c in checks)
        reason='本列只评价裁判校准标签；底层业务样例状态='+row['derived']['status']+'；预设标签来自合成对照，未经专家共识。'
        grade={'pass':passed,'score':agreement,'reason':reason,'componentResults':checks,'namedScores':{'协议有效':int(valid),'预设标签一致率':agreement}}
        output=dump({'记录性质':'真实裁判API结果回看，非候选模型整体评分','底层样例判定':row['derived'],'裁判原始返回':verdict if verdict is not None else row['response'].get('answer'),'还原引文':row.get('resolved_evidence'),'费用':'未知，界面默认0不得解释为免费','统计排除项':label.get('excluded_primary_checks',{})})
        visible={k:v for k,v in row['packet'].items() if k!='evaluation_id'} if version=='judge-v2' else row['packet']
        actual_messages=[{'role':'system','content':(base/'system-prompt.txt').read_text()},{'role':'user','content':canonical({'evaluation':visible,'response_schema':read(base/'judge-output.schema.json')})}]
        if version=='judge-v2' and hashlib.sha256(canonical(actual_messages).encode()).hexdigest()!=row['binding']['wire_sha256']:raise ValueError('judge_wire_reconstruction_mismatch')
        metadata={'track':'judge_calibration','source_file':str(source_path.relative_to(ROOT)),'source_sample_id':row['sample_id'],'derived':row['derived'],'protocol_invalid':not valid,'validation_errors':row['derived'].get('validation_errors',[]),'actual_messages':actual_messages,'original_expected_checks':label['expected_check_statuses'],'primary_excluded_checks':label.get('excluded_primary_checks',{}),'new_api_requests':0,'cost_status':'unknown'}
        native,test=record(row['packet'],row['sample_id'],len(rows),provider,prompt,row['response'],output,grade,metadata);rows.append(native);tests.append(test)
    title=f'裁判校准 {version}｜{len(rows)}条真实请求记录｜非候选质量分'
    return package(title,version,source_path,rows,tests,prompt,provider,report['started_at'])

def candidate():
    source_path=ROOT/'judge-v1/runs/live-01/report.json';report=read(source_path)
    row=next(r for r in report['results'] if r['kind']=='candidate')
    current=next(r for r in read(ROOT/'judge-v2/runs/live-01/report.json')['results'] if r['kind']=='cached_candidate')
    if row['candidate_response']['answer']!=next(s['text'] for s in current['packet']['sources'] if s['id']=='A1'):raise ValueError('cached_answer_changed')
    d=current['derived'];verdict=current['verdict'];score=d.get('score')
    if score is None:raise ValueError('candidate_requires_review_not_importable_as_scored')
    checks=[component('检查_'+c['id'],c['status']=='pass',int(c['status']=='pass'),c['explanation']) for c in verdict['checks']]
    grade={'pass':score>=3,'score':score/5,'reason':f'临时单题{score}/5；六项检查与程序结果见详情。不是模型总体合格结论。','componentResults':checks,'namedScores':{'单题分÷5':score/5}}
    provider={'id':'file://'+str(HERE/'view-only-provider.cjs'),'label':'deepseek-v4-pro / 单条真实开发样例'}
    prompt={'raw':'{{ user_request }}','label':'真实候选JSON输出｜临时单题分score×5｜费用未知','provider':provider['id']}
    model_input=next(json.loads(line) for line in (ROOT/'dataset/model-inputs.jsonl').read_text().splitlines() if json.loads(line)['case_id']==row['sample_id'])
    system=(ROOT/'contracts/system-prompt.txt').read_text()+'\n本轮为只读规划试跑，未提供业务工具。以下为公开契约：\n'+canonical({name:(ROOT/name).read_text() for name in model_input['public_contracts']})
    actual_messages=[{'role':'system','content':system}]+model_input['messages']
    metadata={'track':'candidate_development_sample','source_file':str(source_path.relative_to(ROOT)),'judge_source_file':'judge-v2/runs/live-01/report.json','judge_source_sha256':digest(ROOT/'judge-v2/runs/live-01/report.json'),'actual_messages':actual_messages,'derived':d,'judge_verdict':verdict,'resolved_evidence':current['resolved_evidence'],'deterministic_checks':row.get('deterministic_checks_after_judge'),'original_candidate_latency_s':row['candidate_response']['latency_s'],'new_api_requests':0,'model_aggregate_pass':None,'cost_status':'unknown'}
    native,test=record(row['packet'],row['sample_id'],0,provider,prompt,row['candidate_response'],row['candidate_response']['answer'],grade,metadata)
    test['vars']['单题得分']=f'{score} / 5（临时）'
    return package('真实候选开发样例｜DeepSeek｜1条｜临时5分，非总体结论','candidate-dev',source_path,[native],[test],prompt,provider,report['started_at'])

def build():
    (HERE/'exports').mkdir(exist_ok=True)
    evaluations=[candidate(),calibration('judge-v1'),calibration('judge-v2')]
    manifest={'new_api_requests':0,'formal_700_case_run':False,'score_note':'Promptfoo score为0—1；候选单题×5还原1—5分。裁判校准分是标签一致率，不能作为模型质量分。','cost_status':'unknown','evaluations':evaluations}
    (HERE/'exports/import-manifest.json').write_text(dump(manifest)+'\n')
    print(dump({'evaluations':[{'title':r['title'],'rows':r['rows'],'evalId':r['evalId']} for r in evaluations],'new_api_requests':0}))
if __name__=='__main__':build()
