"""离线配置与请求参数检查；不发网络请求，不输出密钥。"""
from __future__ import annotations
import argparse
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parents[1]

def credential(profile, environ=None):
    """用户明确选择直接写本地文件；非空api_key优先，env仅作备用。"""
    env=os.environ if environ is None else environ
    direct=profile.get('api_key','')
    if isinstance(direct,str) and direct.strip():return direct.strip(),'local_file'
    name=profile.get('api_key_env','')
    if isinstance(name,str) and re.fullmatch(r'[A-Z][A-Z0-9_]*',name):
        value=env.get(name,'')
        if value.strip():return value.strip(),'environment'
    return None,'missing'

def integer(value,name,minimum=1,maximum=1000000):
    if type(value) is not int or not minimum<=value<=maximum:raise ValueError(f'{name}:需要范围内的整数')

def validate(data):
    if data.get('schema_version')!='1.0':raise ValueError('schema_version必须为1.0')
    run=data.get('run',{})
    if run.get('purpose')!='pipeline_pilot_not_candidate_selection':raise ValueError('这两个模型仅用于流程试跑，不能进入2025候选排名')
    if run.get('split')!='dev':raise ValueError('初始试跑只使用开发集')
    for name in ['repeats','concurrency','max_requests','task_timeout_s','max_output_tokens_per_task']:integer(run.get(name),name)
    integer(run.get('max_transport_retries'),'max_transport_retries',0,2)
    if run.get('allow_real_business_writes') is not False:raise ValueError('本轮参数与模型能力试跑不启用真实业务写入')
    if run.get('judge_cost_separate') is not True:raise ValueError('裁判费用必须与被测费用分开')
    cases=run.get('case_ids')
    if not isinstance(cases,list) or not cases or len(cases)!=len(set(cases)):raise ValueError('case_ids必须非空且不重复')
    allcases={json.loads(s)['case_id']:json.loads(s) for s in (ROOT/'dataset/cases.jsonl').read_text().splitlines()}
    if any(c not in allcases or allcases[c]['split']!='dev' for c in cases):raise ValueError('试跑用例必须来自开发集')
    profiles=data.get('models',{})
    if set(profiles)!={'candidate-1','judge'}:raise ValueError('本次只配置candidate-1和judge')
    safe=[]
    for name,p in profiles.items():
        role='judge' if name=='judge' else 'candidate'
        if p.get('role')!=role:raise ValueError(f'{name}:role不一致')
        url=urlsplit(p.get('base_url',''))
        if url.scheme!='https' or not url.hostname or url.username or url.password or url.query or url.fragment:raise ValueError(f'{name}:base_url必须为不含凭据/查询参数的HTTPS地址')
        if not isinstance(p.get('api_key',''),str):raise ValueError(f'{name}:api_key必须为字符串')
        ref=p.get('api_key_env','')
        if ref and (not isinstance(ref,str) or not re.fullmatch(r'[A-Z][A-Z0-9_]*',ref)):raise ValueError(f'{name}:api_key_env只能放变量名，不可放密钥')
        integer(p.get('timeout_s'),name+'.timeout_s',1,600);integer(p.get('max_steps'),name+'.max_steps',1,40)
        if p['timeout_s']>run['task_timeout_s']:raise ValueError(f'{name}:单请求超时超过实例预算')
        if p.get('stream') is not True:raise ValueError(f'{name}:试跑需要流式采样以便记录TTFT')
        if p.get('api_type')=='chat_completions':
            if p.get('model')!='deepseek-v4-pro':raise ValueError('被测模型不应被静默替换')
            integer(p.get('max_tokens'),name+'.max_tokens',1,393216)
            if 'max_output_tokens' in p:raise ValueError('Chat参数不能混用max_output_tokens')
            if p.get('thinking')!={'type':'enabled'} or p.get('reasoning_effort') not in ['low','high','max']:raise ValueError('DeepSeek思考参数不正确')
            if 'temperature' in p:raise ValueError('思考模式下temperature不生效，删除以免误认为可复现保证')
        elif p.get('api_type')=='responses':
            if role!='judge' or p.get('model')!='gpt-6.1-sol':raise ValueError('裁判接口与模型不一致')
            integer(p.get('max_output_tokens'),name+'.max_output_tokens',1,128000)
            if 'max_tokens' in p or 'reasoning_effort' in p:raise ValueError('Responses使用max_output_tokens和reasoning.effort')
            if p.get('reasoning',{}).get('effort') not in ['low','medium','high','xhigh','max']:raise ValueError('GPT推理级别不正确')
            if p['max_steps']!=1:raise ValueError('裁判单轮判题，不作为执行智能体循环')
            if p.get('store') is not False:raise ValueError('裁判请求显式store=false')
            if p.get('tools'):raise ValueError('裁判不获得业务工具')
        else:raise ValueError(f'{name}:未知接口类型')
        key,source=credential(p)
        safe.append({'profile':name,'role':role,'model':p['model'],'api_type':p['api_type'],'endpoint':endpoint(p),'credential_present':bool(key),'credential_source':source,'output_cap':p.get('max_tokens',p.get('max_output_tokens')),'timeout_s':p['timeout_s'],'max_steps':p['max_steps']})
    return {'format_valid':True,'network_tested':False,'ready_for_authenticated_probe':all(x['credential_present'] for x in safe),'purpose':run['purpose'],'selected_dev_cases':cases,'models':safe}

def endpoint(profile):
    suffix='/chat/completions' if profile['api_type']=='chat_completions' else '/responses'
    return profile['base_url'].rstrip('/')+suffix

def payload(profile,messages,tools=None):
    """只输出API接受的参数；密钥、max_steps和timeout由本地传输器处理。"""
    if profile['api_type']=='chat_completions':
        body={'model':profile['model'],'messages':messages,'max_tokens':profile['max_tokens'],'thinking':profile['thinking'],'reasoning_effort':profile['reasoning_effort'],'stream':profile['stream'],'stream_options':{'include_usage':True}}
        if tools:body['tools']=tools
        return body
    if tools:raise ValueError('裁判不允许使用业务工具')
    return {'model':profile['model'],'input':messages,'max_output_tokens':profile['max_output_tokens'],'reasoning':profile['reasoning'],'stream':profile['stream'],'store':profile['store']}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--config',type=Path,default=ROOT/'eval-models.local.json');parser.add_argument('--report',type=Path)
    args=parser.parse_args()
    try:
        data=json.loads(args.config.read_text());result=validate(data)
    except json.JSONDecodeError as e:
        print(json.dumps({'format_valid':False,'error':'JSON语法错误','line':e.lineno,'column':e.colno},ensure_ascii=False));return 2
    except (ValueError,OSError) as e:
        # 不打印JSON原文、请求头或供应商响应。
        print(json.dumps({'format_valid':False,'error':str(e)},ensure_ascii=False));return 2
    output=json.dumps(result,ensure_ascii=False,indent=2)
    if args.report:args.report.parent.mkdir(parents=True,exist_ok=True);args.report.write_text(output+'\n')
    print(output);return 0

if __name__=='__main__':raise SystemExit(main())
