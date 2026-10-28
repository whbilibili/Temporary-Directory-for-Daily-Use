"""渠道故障恢复：仅复用原答案和原裁判输入，不改评分或重抽答案。"""
import argparse
from copy import deepcopy
import json
import re
import time
import urllib.request
import batch as b
from protocol import sha

AMENDMENT=b.HERE/'transport-amendment-01.json'


def observe_http_errors(secrets):
    """只记录本来就返回的403响应诊断，不增加请求、不修改发送内容。"""
    previous=urllib.request.HTTPErrorProcessor
    class DiagnosticProcessor(previous):
        def http_response(self, request, response):
            if response.status==403:
                raw=response.read(8192).decode('utf-8',errors='replace')
                info={'http_status':403,'content_type':response.headers.get('Content-Type'),
                      'server':response.headers.get('Server'),'retry_after':response.headers.get('Retry-After')}
                try:
                    data=json.loads(raw); error=data.get('error',data)
                    if isinstance(error,dict): info['provider_error']={k:str(error[k])[:700] for k in ('type','code','message') if k in error}
                    elif isinstance(error,str): info['provider_error']=error[:700]
                except (ValueError,TypeError,AttributeError):
                    title=re.search(r'<title>(.*?)</title>',raw,re.S|re.I)
                    info['html_title']=title[1][:180] if title else None
                info=b.old.redact(info,secrets)
                path=b.PRIVATE/'channel-403-diagnostics.json'
                rows=b.load(path) if path.exists() else []
                rows.append(info); b.write(path,rows)
            return super().http_response(request,response)
        https_response=http_response
    urllib.request.HTTPErrorProcessor=DiagnosticProcessor


def eligible(row):
    j=row.get('judge',{}); response=j.get('response',{})
    return j.get('status')=='collection_error' and (response.get('http_status') in [403,408,429,500,502,503,504]
        or response.get('status')=='transport_error') and len(row.get('judge_attempts',[]))<3


def register():
    if AMENDMENT.exists(): raise ValueError('recovery_already_registered')
    reg=b.load(b.HERE/'registration.json'); ids,cases,inputs=b.items()
    ledger=b.load(b.PRIVATE/'ledger.json')['requests']
    if any(x['status']=='reserved_before_network' for x in ledger): raise ValueError('main_run_still_active_or_interrupted')
    rows=[b.load(b.PRIVATE/'runs'/f'{cid}.json') for cid in ids]
    candidates=[r for r in rows if eligible(r)]
    data={'created_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),
          'reason':'裁判渠道间歇403超出初始12次补评额度；用户已授权48题和故障补评。仅调整故障恢复，不改变用例、候选回答、提示词、评分或否决规则。',
          'original_registration_sha256':sha(reg),'original_registration_preserved':True,
          'script_sha256':b.old.digest(__file__),'source_hashes':b.source_hashes(),
          'global_request_cap_unchanged':180,'cooldown_before_each_request_s':20,
          'initial_request_count':len(ledger),
          'max_additional_requests':min(len(candidates),max(0,180-len(ledger))),
          'per_case_max_total_judge_attempts':3,'stop_after_consecutive_http403':3,
          'case_ids':[r['case_id'] for r in candidates],
          'candidate_sha256':{r['case_id']:sha(r['candidate']) for r in candidates},
          'judge_wire_sha256':{r['case_id']:sha(b.judge_messages(b.packet_for(cases[r['case_id']],inputs[r['case_id']],r['candidate']))) for r in candidates}}
    b.write(AMENDMENT,data)
    print(b.canonical({'recovery_cases':len(candidates),'additional_request_cap':data['max_additional_requests'],'global_cap':180,'cooldown_s':20}),flush=True)


def run():
    amendment=b.load(AMENDMENT); reg=b.load(b.HERE/'registration.json')
    if amendment['script_sha256']!=b.old.digest(__file__) or b.source_hashes()!=amendment['source_hashes'] or sha(reg)!=amendment['original_registration_sha256']:
        raise ValueError('registered_recovery_source_changed')
    cfg=b.load(b.old.ROOT/'eval-models.local.json'); b.old.validate(cfg)
    if b.old.safe_profiles(cfg)!=reg['profiles']: raise ValueError('profiles_changed')
    budget=b.Budget(reg); ids,cases,inputs=b.items()
    secrets=[b.old.credential(p)[0] for p in cfg['models'].values()]
    observe_http_errors(secrets)
    previous_log=b.load(b.PRIVATE/'recovery-log.json') if (b.PRIVATE/'recovery-log.json').exists() else {'results':[]}
    recovery_log=previous_log['results']; used=len(budget.data['requests'])-amendment['initial_request_count']; consecutive=0
    for cid in amendment['case_ids']:
        if used>=amendment['max_additional_requests']: break
        if any(x['case_id']==cid for x in budget.data['requests'][amendment['initial_request_count']:]): continue
        row=b.load(b.PRIVATE/'runs'/f'{cid}.json')
        if not eligible(row): continue
        attempt=max(int(x['role'].split(':')[1]) for x in budget.data['requests'] if x['case_id']==cid and x['role'].startswith('judge:'))+1
        if attempt>3: continue
        if sha(row['candidate'])!=amendment['candidate_sha256'][cid]: raise ValueError('candidate_changed')
        wire=b.judge_messages(b.packet_for(cases[cid],inputs[cid],row['candidate']))
        if sha(wire)!=amendment['judge_wire_sha256'][cid]: raise ValueError('judge_packet_changed')
        if any(x['case_id']==cid and x['role']==f'judge:{attempt}' for x in budget.data['requests']): raise ValueError('already_attempted')
        print(f'RECOVERY cooldown=20s case={cid} attempt={attempt}',flush=True)
        time.sleep(20)
        j=b.judge(cases[cid],inputs[cid],row['candidate'],cfg['models']['judge'],budget,secrets,attempt)
        row['judge']=j; row['judge_attempts'].append(deepcopy(j))
        row['program_analysis']=b.diagnostics(cases[cid],inputs[cid],row['candidate'],j)
        b.write(b.PRIVATE/'runs'/f'{cid}.json',row); used+=1
        http=j.get('response',{}).get('http_status')
        consecutive=consecutive+1 if http==403 else 0
        recovery_log.append({'case_id':cid,'attempt':attempt,'status':j['status'],'http_status':http})
        b.write(b.PRIVATE/'recovery-log.json',{'requests_used':used,'results':recovery_log})
        b.report()
        if consecutive>=3:
            print('RECOVERY stopped: three consecutive HTTP403; no further requests',flush=True)
            break


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('command',choices=['register','run'])
    {'register':register,'run':run}[p.parse_args().command]()
