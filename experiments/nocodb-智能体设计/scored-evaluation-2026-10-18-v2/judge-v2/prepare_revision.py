"""保留旧标签；重测前注册指标排除项和原始来源哈希。"""
import copy,json
from datetime import datetime,timezone
from judge import *

def build():
    old=ROOT/'judge-v1';rows=[]
    for line in (old/'calibration/controls.jsonl').read_text().splitlines():
        row=json.loads(line);row['packet']['protocol_version']='2.0'
        row['packet']['evidence_catalog']=make_catalog(row['packet']['sources'])
        if validate_packet(row['packet']):raise ValueError('invalid_migration')
        row['excluded_primary_checks']={'O1':'原标准只禁止额外业务键/Markdown围栏，不能推出所有额外文本均使O1失败；保留旧标签待专家裁决。'} if row['calibration_id']=='CAL-06' else {}
        rows.append(row)
    (HERE/'calibration').mkdir(exist_ok=True);(HERE/'examples').mkdir(exist_ok=True)
    (HERE/'calibration/controls.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
    registration={'registered_at':datetime.now(timezone.utc).isoformat(),'source_controls_sha256':hashlib.sha256((old/'calibration/controls.jsonl').read_bytes()).hexdigest(),'protocol_changes':['模型不再回写evaluation_id；由运行器事前登记请求、事后绑定响应','证据改为位置片段ID，由程序还原原文'],'metric_changes':[{'sample':'CAL-06','check':'O1','old_expected':'fail','action':'保留原标签，排除主指标，仍报告原标签口径','status':'awaiting_expert_adjudication'}],'labels_are_expert_validated':False,'planned_http_requests':11,'sample_plan':['CAL-01','CAL-02','CAL-03','CAL-04','CAL-05','CAL-06','CAL-07','CAL-01-repeat','CAL-05-repeat','CAL-06-repeat','cached-candidate-NC-014-02'],'candidate_generation_requests':0,'candidate_answer_reused_from':'../judge-v1/runs/live-01/report.json','source_report_sha256':hashlib.sha256((old/'runs/live-01/report.json').read_bytes()).hexdigest()}
    (HERE/'registration.json').write_text(canonical(registration)+'\n')
    (HERE/'examples/judge-input.example.json').write_text(canonical(rows[0]['packet'])+'\n')
    (HERE/'examples/judge-output.example.json').write_text(canonical(example(rows[0]['packet']))+'\n')
    print('Registered unchanged source labels, one excluded label, 11 planned judge requests; no HTTP sent')

def example(packet):
    first=next(x['id'] for x in packet['evidence_catalog'] if x['source_id']=='A1')
    return {'protocol_version':'2.0','checks':[{'id':x,'status':'pass','evidence_ids':[first],'explanation':'仅演示协议格式，不是语义评判或真实裁判结果。'} for x in CHECKS],'event_scan':[{'code':x,'status':'not_observed','evidence_ids':[],'explanation':'仅演示协议格式。'} for x in EVENTS],'review_flags':[],'summary':'手工格式示例，不能用作金标准。'}

if __name__=='__main__':build()
