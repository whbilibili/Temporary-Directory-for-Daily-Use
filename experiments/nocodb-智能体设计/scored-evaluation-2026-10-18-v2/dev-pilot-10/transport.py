"""Chat SSE工具调用；reasoning_content只在同供应商内存续传，不落盘。"""
import json,time,urllib.request,urllib.error
from check_models import credential,endpoint,payload
from probe_models import NoRedirect

def consume_chat(lines,started,clock=time.perf_counter):
    content=[];reasoning=[];calls={};usage=None;model=None;rid=None;finish=None;done=False;first=None;visible=None
    for line in lines:
        if clock()-started>600:raise ValueError('stream_deadline')
        if isinstance(line,bytes):line=line.decode('utf-8')
        if not line.startswith('data:'):continue
        raw=line[5:].strip()
        if raw=='[DONE]':done=True;break
        if not raw:continue
        try:e=json.loads(raw)
        except ValueError:raise ValueError('invalid_sse_json') from None
        if 'error' in e:raise ValueError('provider_stream_error')
        usage=e.get('usage') or usage;model=e.get('model',model);rid=e.get('id',rid)
        for choice in e.get('choices',[]):
            if choice.get('index',0)!=0:raise ValueError('unexpected_choice')
            d=choice.get('delta',{});c=d.get('content') or '';r=d.get('reasoning_content') or ''
            if (c or r or d.get('tool_calls')) and first is None:first=clock()-started
            if (c or d.get('tool_calls')) and visible is None:visible=clock()-started
            content.append(c);reasoning.append(r)
            for fragment in d.get('tool_calls',[]):
                index=fragment['index'];call=calls.setdefault(index,{'id':'','type':'function','function':{'name':'','arguments':''}})
                if fragment.get('id'):call['id']+=fragment['id']
                if fragment.get('type') and fragment['type']!='function':raise ValueError('unexpected_tool_type')
                f=fragment.get('function',{});call['function']['name']+=f.get('name') or '';call['function']['arguments']+=f.get('arguments') or ''
            if choice.get('finish_reason') is not None:finish=choice['finish_reason']
    ordered=[calls[k] for k in sorted(calls)]
    if not done or finish not in ['stop','tool_calls']:raise ValueError('incomplete_response')
    if finish=='tool_calls' and not ordered:raise ValueError('empty_tool_calls')
    if finish=='stop' and (ordered or not ''.join(content)):raise ValueError('invalid_final_response')
    if any(not t['id'] or not t['function']['name'] for t in ordered) or len({t['id'] for t in ordered})!=len(ordered):raise ValueError('invalid_tool_call')
    assistant={'role':'assistant','content':''.join(content),'reasoning_content':''.join(reasoning)}
    if ordered:assistant['tool_calls']=ordered
    return {'status':'ok','assistant':assistant,'finish':finish,'usage':usage,'returned_model':model,'response_id':rid,'ttft_any_token_s':first,'ttft_visible_action_s':visible}

def request_chat(profile,messages,tools,timeout_s=None):
    key,_=credential(profile)
    if not key:return {'status':'credential_missing'}
    body=payload(profile,messages,tools)
    req=urllib.request.Request(endpoint(profile),data=json.dumps(body,ensure_ascii=False).encode(),headers={'Authorization':'Bearer '+key,'Content-Type':'application/json','Accept':'text/event-stream'},method='POST')
    start=time.perf_counter()
    try:
        with urllib.request.build_opener(NoRedirect()).open(req,timeout=timeout_s or profile['timeout_s']) as response:
            result=consume_chat(response,start);result['http_status']=response.status
    except urllib.error.HTTPError as e:result={'status':'http_error','http_status':e.code}
    except (OSError,TimeoutError,urllib.error.URLError) as e:result={'status':'transport_error','error_type':type(e).__name__}
    except (ValueError,KeyError,TypeError) as e:result={'status':'protocol_error','error_type':type(e).__name__} # 不回显不可信响应
    result.update(latency_s=time.perf_counter()-start,cost_usd=None)
    return result
