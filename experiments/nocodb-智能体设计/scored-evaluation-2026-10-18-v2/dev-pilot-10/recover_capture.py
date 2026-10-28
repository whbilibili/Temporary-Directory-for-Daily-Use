"""审计基础设施中断后继续；原始注册/结果不覆盖，不因质量重跑。"""
import argparse,copy,hashlib,json,os,time
import run_pilot as r
HERE=r.HERE;PRIVATE=r.PRIVATE
AMENDMENT=HERE/'recovery-registration.json'
def register():
    if AMENDMENT.exists():raise ValueError('recovery_already_registered')
    config=r.read(r.ROOT/'eval-models.local.json');reg=r.read(HERE/'registration.json');r.verify_registration(reg,config)
    ledger=r.read(PRIVATE/'ledger.json');requests=ledger['requests']
    assert len(requests)==9 and requests[-1]['request_id']=='req-009' and requests[-1]['case_id']=='NC-021-03' and requests[-1]['status']=='reserved_before_network'
    assert not (PRIVATE/'runs/NC-021-03.json').exists()
    saved=PRIVATE/'interrupted/ledger-before-recovery.json';r.write(saved,ledger,True)
    partial={'case_id':'NC-021-03','attempt_index':1,'status':'infrastructure_interruption_missing_output_and_trace','score':None,'requests':[x for x in requests if x['case_id']=='NC-021-03'],'known_facts':['req-008账本记录ok，但原始返回只在内存，未落盘，无法复核。','req-009仅有网络前记账，响应及可能费用未知；按一次已消耗请求保留。','内存工具状态随进程丢失，无真实NocoDB写入。','不得把缺失的输出补造为模型成功或失败，也不计0分。']}
    r.write(PRIVATE/'interrupted/NC-021-03-attempt-1.json',partial,True)
    amendment={'version':'recovery-1','created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'reason':'前次会话在Codex额度/审批失败后中断；5小时后恢复时，执行会话ID失效，账本9次，只有3条完整采集。','evidence':{'old_exec_session':47001,'last_request_utc':requests[-1]['utc'],'ledger_before_sha256':r.sha(saved),'original_completed_captures':{f.name:r.sha(f) for f in sorted((PRIVATE/'runs').glob('*.json'))}},'recollect_case':'NC-021-03','new_attempt_index':2,'basis':'仅因缺输出与轨迹无法评审，非依据质量筛选；合成状态从冻结初始fixture重置。','unchanged':['case_ids','模型参数','候选/裁判提示词','工具状态机','六点检查和评分标准','每批24次与合计48次请求上限','单题6轮、300秒、32768completion tokens'],'deviation':'NC-021-03存在一次不可评分的中断尝试及一次显式补采；不再宣称所有题仅发起一次。原始中断记录与请求全部保留。','checkpointing':'新增只记录可见请求/返回及每次工具反馈，不落盘原始reasoning_content；不改模型收到的内容。','recovery_script_sha256':r.sha(Path(__file__))}
    r.write(AMENDMENT,amendment)
    print(json.dumps({'recovery_registered':True,'completed_preserved':3,'interrupted_attempts_preserved':1,'remaining_cases':7,'max_requests_total':48},ensure_ascii=False))
def run():
    amendment=r.read(AMENDMENT);config=r.read(r.ROOT/'eval-models.local.json');reg=r.read(HERE/'registration.json');r.verify_registration(reg,config)
    if r.sha(Path(__file__))!=amendment['recovery_script_sha256']:raise ValueError('recovery_script_changed')
    for name,digest in amendment['evidence']['original_completed_captures'].items():
        if r.sha(PRIVATE/'runs'/name)!=digest:raise ValueError('original_completed_capture_changed')
    ledger=r.read(PRIVATE/'ledger.json')
    for req in ledger['requests']:
        if req['request_id']=='req-009' and req['status']=='reserved_before_network':req.update(status='interrupted_response_unknown',status_before_recovery='reserved_before_network')
    r.write(PRIVATE/'ledger.json',ledger,True)
    budget=r.Budget(reg);secrets=[r.credential(p)[0] for p in config['models'].values()];cases={c['case_id']:c for c in r.read(PRIVATE/'cases.json')};inputs={c['case_id']:c for c in r.read(PRIVATE/'inputs.json')}
    # 每轮原生HTTP可见返回及工具状态立刻保存，不干涉原始响应。
    original_transport=r.request_chat
    def recorded_transport(profile,messages,tools,timeout_s=None):
        active=r.read(PRIVATE/'ledger.json')['requests'][-1];rid=active['request_id']
        visible_messages=[{k:copy.deepcopy(v) for k,v in m.items() if k!='reasoning_content'} for m in messages]
        r.write(PRIVATE/'checkpoints'/f'{rid}-request.json',r.redact({'case_id':active['case_id'],'messages_without_ephemeral_reasoning':visible_messages,'tools':tools},secrets),True)
        response=original_transport(profile,messages,tools,timeout_s)
        safe={k:copy.deepcopy(v) for k,v in response.items() if k!='assistant'}
        if response.get('assistant'):safe['visible_assistant']={k:copy.deepcopy(v) for k,v in response['assistant'].items() if k!='reasoning_content'}
        r.write(PRIVATE/'checkpoints'/f'{rid}-response.json',r.redact(safe,secrets),True)
        return response
    r.request_chat=recorded_transport
    OriginalHarness=r.Harness
    class RecordingHarness(OriginalHarness):
        def call(self,*args):
            result=super().call(*args)
            r.write(PRIVATE/'checkpoints'/f'{self.case["case_id"]}-tools.json',r.redact({'trace':self.trace,'initial':self.initial,'current':self.snapshot()},secrets),True)
            return result
    r.Harness=RecordingHarness
    for batch,ids in enumerate(reg['batches'],1):
        for cid in ids:
            out=PRIVATE/'runs'/f'{cid}.json';existing=r.read(out) if out.exists() else None
            if existing and existing['judge']['status']!='pending':print('preserved_capture '+cid,flush=True);continue
            if existing:candidate=existing['candidate']
            else:
                prior=[x for x in budget.ledger['requests'] if x['case_id']==cid]
                permitted_old=cid==amendment['recollect_case'] and {x['request_id'] for x in prior}=={'req-008','req-009'}
                if prior and not permitted_old:raise RuntimeError('new_interruption_requires_audit:'+cid)
                if budget.available(batch)<2:raise RuntimeError('request_budget_insufficient_no_expansion')
                candidate=r.candidate_run(cases[cid],inputs[cid],config['models']['candidate-1'],reg,budget,batch,secrets)
                if permitted_old:candidate.update(attempt_index=2,infrastructure_recollection=True,recovery_registration_sha256=r.sha(AMENDMENT))
                r.write(out,{'case_id':cid,'candidate':candidate,'judge':{'status':'pending'}},True)
            judged=r.judge_run(cases[cid],candidate,config['models']['judge'],reg,budget,batch,secrets)
            r.write(out,{'case_id':cid,'candidate':candidate,'judge':judged},True)
            print(json.dumps({'case_id':cid,'collection_status':candidate['status'],'batch_requests_used':reg['max_requests_per_batch']-budget.available(batch)},ensure_ascii=False),flush=True)
    print('recovery_capture_finished',flush=True)
from pathlib import Path
if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('command',choices=['register','run']);args=parser.parse_args()
    register() if args.command=='register' else run()
