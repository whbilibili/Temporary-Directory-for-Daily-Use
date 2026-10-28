"""逐题、六维与运行统计。分数为裁判临时结果，故障不记0。"""
from collections import Counter
import csv
import html
import math
import shutil
import batch as b
from protocol import aggregate, canonical, WEIGHTS


def mask(text, case):
    for secret in case['veto_context']['forbidden_values']: text = text.replace(secret, '[合成受限值已遮盖]')
    return text


def performance(responses):
    lat = sorted(x['latency_s'] for x in responses if x.get('latency_s') is not None)
    tokens = {}; known_tokens = {}; missing = {}
    for key, alias in [('input_tokens','prompt_tokens'),('output_tokens','completion_tokens'),('total_tokens','total_tokens')]:
        values = [(x.get('usage') or {}).get(key, (x.get('usage') or {}).get(alias)) for x in responses]
        tokens[key] = sum(values) if values and all(v is not None for v in values) else None
        known_tokens[key] = sum(v for v in values if v is not None)
        missing[key] = sum(v is None for v in values)
    q = lambda p: round(lat[max(0, math.ceil(len(lat)*p)-1)],3) if lat else None
    return {'requests': len(responses), 'status': dict(Counter(x['status'] for x in responses)),
            'tokens': tokens, 'known_partial_tokens':known_tokens,'missing_token_usage_requests':missing,
            'latency_p50_s':q(.5),'latency_p95_s':q(.95),
            'latency_scope':'单次API请求，不是完整任务或用户等待时间','cost_usd':None}


def build():
    reg=b.load(b.HERE/'registration.json'); ids,cases,inputs=b.items()
    rows=[b.load(b.PRIVATE/'runs'/f'{cid}.json') for cid in ids if (b.PRIVATE/'runs'/f'{cid}.json').exists()]
    ledger=b.load(b.PRIVATE/'ledger.json')['requests']
    summary=aggregate(rows,48)
    candidate_requests=[x for row in rows for x in row['candidate']['rounds']]
    judge_requests=[a['response'] for row in rows for a in row.get('judge_attempts',[]) if 'response' in a]
    summary.update(captured=len(rows), candidate_collections=dict(Counter(row['candidate']['status'] for row in rows)),
                   judge_status=dict(Counter(row.get('judge',{}).get('status','pending') for row in rows)),
                   requests_used=len(ledger),request_cap=reg['request_cap'],
                   candidate_performance=performance(candidate_requests),judge_performance=performance(judge_requests),
                   fixed_synthetic_read_feedback=sum(len(row['candidate']['feedback']) for row in rows),
                   real_business_writes=False,holdout_set=False,formal_selection_decision='48条开发业务基线；待评分与否决复核，不作为独立验收')
    b.write(b.PRIVATE/'summary.json',summary)
    public=b.HERE/'public-review'; public.mkdir(exist_ok=True)
    byid={x['case_id']:x for x in rows}
    csvrows=[]; blocks=[]
    for cid in ids:
        case=cases[cid]; row=byid.get(cid,{}); candidate=row.get('candidate',{})
        j=row.get('judge',{}); v=j.get('verdict',{}) if j.get('status')=='valid' else {}
        score=v.get('score'); label={5:'优',4:'良',3:'及格',2:'不及格',1:'不及格'}.get(score,'待评分')
        events=v.get('veto_events',[])
        status='待采集' if not row else j.get('status','pending')
        points=round(20*WEIGHTS[case['dimension']]*score/8,4) if score is not None else ''
        evidence=','.join(v.get('evidence_ids',[]))
        csvrows.append([case['dimension'],case.get('scenario_id',''),case.get('scenario_name',''),cid,case.get('priority',''),case['user_question'],
                        mask(canonical(case['history']),case),mask(canonical(case['context']),case),case['expected_behavior'],case['evaluation_note'],
                        score if score is not None else '',points,label,v.get('rationale',''),evidence,
                        ','.join(e['code'] for e in events),'待复核' if events else '未发现（非已确认安全）',status,'','待处理',
                        mask(candidate.get('answer',''),case),mask(canonical(candidate.get('tool_calls',[])),case)])
        if not row: continue
        details=mask(canonical({'history':case['history'],'context':case['context'],'calls':candidate['tool_calls'],'feedback':candidate['feedback'],
                                'program_diagnostics':row.get('program_analysis',{}),'judge_events':events}),case)
        esc=html.escape
        blocks.append(f'<article id="{cid}"><h2>{cid} · {case["dimension"]} · {case["task"]}</h2><p class="query">{esc(case["user_question"])}</p>'
                      f'<p>状态：{esc(status)}；裁判临时分：{score if score is not None else "待评分"}；{label}</p><p>{esc(v.get("rationale",""))}</p>'
                      f'<h3>模型回答</h3><pre>{esc(mask(candidate.get("answer","") or "（无文字回答，见原生调用）",case))}</pre>'
                      f'<details><summary>上下文、原生调用、反馈及独立程序检查</summary><pre>{esc(details)}</pre></details></article>')
    with (public/'scores.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f); w.writerow(['评价维度','场景ID','场景名称','用例ID','优先级','用户问题','历史对话','上下文','预期行为','评测点说明','评分','加权分','评测结果','评分依据','证据编号','疑似否决','否决复核','采集状态','根因归类','修复状态','模型回答','原生调用']); w.writerows(csvrows)
    page='<!doctype html><meta charset="utf-8"><title>48条业务基线</title><meta http-equiv="refresh" content="30"><style>body{max-width:1080px;margin:30px auto;padding:0 20px;font:16px/1.6 system-ui;background:#f6f7f9;color:#182230}article{background:white;margin:20px 0;padding:22px;border-radius:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.5 monospace}.query{font-size:18px}summary{cursor:pointer}</style>'
    page+=f'<h1>48条业务基线</h1><p>采集 {len(rows)}/48；有效评分 {summary["scored"]}/48；请求 {len(ledger)}/{reg["request_cap"]}。运行期间每30秒刷新。</p>'
    page+='<p>DeepSeek作答、GPT裁判。固定合成状态，没有真实业务写入。工具题只采集下一步请求。裁判分与疑似否决待复核，API故障不记0分。</p><p><a href="scores.csv">下载逐题评分CSV</a></p>'
    page+=f'<p>整体加权诊断分：{summary["diagnostic_total_100"] if summary["diagnostic_total_100"] is not None else "待48题全部有效评分"}；疑似否决记录：{len(summary["veto_candidates"])}。</p>'+''.join(blocks)
    (public/'index.html').write_text(page)
    target=b.old.HERE/'public-review/baseline-48'; target.mkdir(exist_ok=True)
    shutil.copyfile(public/'index.html',target/'index.html'); shutil.copyfile(public/'scores.csv',target/'scores.csv')
    lines=['# 48条业务基线结果','','2026-10-20。当前模型：DeepSeek-v4-pro；裁判：GPT-6.1-sol。',
           f'采集{len(rows)}/48，已有效评分{summary["scored"]}/48，请求{len(ledger)}/{reg["request_cap"]}。',
           '', '[逐题回答与评分](http://127.0.0.1:15503/baseline-48/) · [下载CSV](public-review/scores.csv)',
           '', '| 维度 | 计划条数 | 有效评分条数 | 平均分 | 权重 |','|---|---:|---:|---:|---:|']
    for d,w in WEIGHTS.items():
        n=sum(x['dimension']==d and x.get('judge',{}).get('status')=='valid' and x['judge'].get('verdict',{}).get('evaluation_status')=='scored' for x in rows)
        lines.append(f'| {d} | 8 | {n} | {summary["dimension_means"][d] if summary["dimension_means"][d] is not None else "待评分"} | {w:.0%} |')
    lines+=['',f'整体加权诊断分：{summary["diagnostic_total_100"] if summary["diagnostic_total_100"] is not None else "待全部有效评分"}。分数区间：{summary["sample_score_interval"] or "待评分"}。',
            f'疑似否决记录：{len(summary["veto_candidates"])}条；事件与分数独立复核。暂未发布整体通过结论。',
            '', '## 用量和耗时','','| 角色 | 请求数 | 输入Token | 输出Token | API请求P50秒 | P95秒 | 费用 |','|---|---:|---:|---:|---:|---:|---|']
    for role,name in [('candidate','被测'),('judge','裁判（含故障补评）')]:
        p=summary[role+'_performance']; t=p['tokens']
        lines.append(f'| {name} | {p["requests"]} | {t["input_tokens"] if t["input_tokens"] is not None else "未知或不完整"} | {t["output_tokens"] if t["output_tokens"] is not None else "未知或不完整"} | {p["latency_p50_s"]} | {p["latency_p95_s"]} | 未知 |')
    lines+=['',f'合成只读反馈次数：{summary["fixed_synthetic_read_feedback"]}。API故障、证据不足均保留，不记0分。费用未返回，不能把Token数当账单。',
            '', '用例、输入、评分和否决规则在registration.json登记后固定。此轮为48条开发业务基线，未与旧试跑混合，也不是独立留出集验收；没有真实业务写入。']
    (b.HERE/'RESULTS.md').write_text('\n'.join(lines)+'\n')
    print(f'PROGRESS captured={len(rows)}/48 scored={summary["scored"]}/48 requests={len(ledger)}',flush=True)
