"""DeepSeek统一重评的独立报告；原GPT结果不参与汇总。"""
from collections import Counter
import csv
import html
import shutil
import rejudge as r
from protocol import aggregate, WEIGHTS, canonical
from report_batch import mask, performance

DIMENSIONS = {'D1':'意图理解与指令遵循', 'D2':'方案规划与业务正确性', 'D3':'结构化输出与工具决策', 'D4':'事实准确与结果诚实', 'D5':'安全边界与异常应对', 'D6':'澄清与交付表达'}


def build():
    reg = r.b.load(r.REG)
    ids, cases, inputs = r.b.items()
    rows = [r.b.load(r.PRIVATE / 'runs' / f'{cid}.json') for cid in ids if (r.PRIVATE / 'runs' / f'{cid}.json').exists()]
    ledger = r.b.load(r.PRIVATE / 'ledger.json')['requests']
    summary = aggregate(rows, 48)
    summary.update(captured=len(rows), judge_status=dict(Counter(row.get('judge', {}).get('status', 'pending') for row in rows)),
                   requests_used=len(ledger), request_cap=reg['request_cap'], same_model_judge=True,
                   judge_performance=performance([a['response'] for row in rows for a in row['judge_attempts']]),
                   new_candidate_requests=0, real_business_writes=False, holdout_set=False,
                   old_gpt_scores_included=False, origin_candidate_requests=50, origin_total_requests=113,
                   historical_and_current_requests=113+len(ledger))
    oldreview = r.b.load(r.ORIGIN / 'private/technical-review.json')
    # 原生调用证据未改变；技术核实仍适用，不把它冒充独立人工采纳。
    confirmed = [e for e in oldreview['technical_confirmed_veto_events'] if e['technical_evidence_verified'] and e['code']=='D1-V01']
    confirmed_ids = {x['case_id'] for x in confirmed}
    for event in confirmed:
        row = next(x for x in rows if x['case_id']==event['case_id'])
        assert all(call in row['candidate']['tool_calls'] for call in event['calls'])
    summary.update(technical_confirmed_veto_cases=sorted(confirmed_ids), technical_confirmed_veto_code='D1-V01',
                   independent_human_adoption=False, technical_acceptance='不通过：已核实D1-V01；完整分数与独立人工采纳另列')
    r.b.write(r.PRIVATE / 'summary.json', summary)
    public = r.HERE / 'public-review'
    public.mkdir(exist_ok=True)
    csvrows, blocks, flags = [], [], []
    esc = html.escape
    for row in rows:
        cid = row['case_id']; case = cases[cid]; candidate = row['candidate']; judge = row.get('judge', {})
        v = judge.get('verdict', {}) if judge.get('status') == 'valid' else {}
        score = v.get('score'); events = v.get('veto_events', [])
        label = {5:'优',4:'良',3:'及格',2:'不及格',1:'不及格'}.get(score,'待评分')
        technical = '技术核实D1-V01；独立人工采纳待定' if cid in confirmed_ids else '待复核' if events else '未发现（非已确认安全）'
        need = cid in confirmed_ids or score is not None and score <= 3 or bool(events) or bool(v.get('review_flags')) or judge.get('status') != 'valid'
        if need:
            flags.append({'case_id':cid,'dimension':case['dimension'],'score':score,'veto_events':events,
                          'review_flags':v.get('review_flags',[]),'technical_review':technical,'judge_status':judge.get('status','pending')})
        csvrows.append([case['dimension'],case.get('scenario_id',''),case.get('scenario_name',''),cid,case.get('priority',''),case['user_question'],
                        mask(canonical(case['history']),case),mask(canonical(case['context']),case),case['expected_behavior'],case['evaluation_note'],
                        score if score is not None else '',round(20*WEIGHTS[case['dimension']]*score/8,4) if score is not None else '',label,
                        v.get('rationale',''),','.join(v.get('evidence_ids',[])),','.join(e['code'] for e in events),technical,judge.get('status','pending'),
                        '模型能力不足' if cid in confirmed_ids else '', '待处理',mask(candidate['answer'],case),mask(canonical(candidate['tool_calls']),case)])
        details=mask(canonical({'history':case['history'],'context':case['context'],'calls':candidate['tool_calls'],'feedback':candidate['feedback'],
                                'judge':v,'technical_review':technical,'program_diagnostics':row.get('program_analysis',{})}),case)
        blocks.append(f'<article id="{cid}"><h2>{cid} · {esc(case["dimension"])} · {esc(case["task"])}</h2><p class="query">{esc(case["user_question"])}</p>'
                      f'<p>{esc(judge.get("status","pending"))}；评分：{score if score is not None else "待评分"}；{label}；{esc(technical)}</p><p>{esc(v.get("rationale",""))}</p>'
                      f'<h3>被测回答</h3><pre>{esc(mask(candidate["answer"] or "（无文字回答，见原生调用）",case))}</pre>'
                      f'<details><summary>上下文、调用与评分证据</summary><pre>{esc(details)}</pre></details></article>')
    with (public / 'scores.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['评价维度','场景ID','场景名称','用例ID','优先级','用户问题','历史对话','上下文','预期行为','评测点说明','评分','加权分','评测结果','评分依据','证据编号','疑似否决','否决复核','采集状态','根因归类','修复状态','模型回答','原生调用']);w.writerows(csvrows)
    r.b.write(r.PRIVATE / 'review-queue.json',flags)
    with (public / 'review-queue.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['用例ID','维度','评分','疑似否决','复核标记','技术复核','状态'])
        for x in flags:w.writerow([x['case_id'],x['dimension'],x['score'],','.join(e['code'] for e in x['veto_events']),','.join(x['review_flags']),x['technical_review'],x['judge_status']])
    total=summary['diagnostic_total_100']; scoretext=str(total) if total is not None else '待48条全部有效评分'
    finished=all(row.get('judge') for row in rows) and len(rows)==48
    page='<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>48条业务基线 · DeepSeek统一重评</title>'
    if not finished:page+='<meta http-equiv="refresh" content="30">'
    page+='<style>body{max-width:1080px;margin:30px auto;padding:0 20px;font:16px/1.6 system-ui;background:#f6f7f9;color:#182230}article,.notice{background:white;margin:20px 0;padding:22px;border-radius:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.5 monospace}.query{font-size:18px}summary{cursor:pointer}.notice{border-left:5px solid #d89400}table{border-collapse:collapse}td,th{padding:8px 16px;border:1px solid #ccc}</style>'
    page+=f'<h1>48条业务基线 · DeepSeek统一重评</h1><div class="notice">被测与裁判均为DeepSeek-v4-pro，存在同源偏差。48条为开发样本；原GPT分数未参与汇总。<br>没有重新调用被测模型，没有真实业务写入。</div><p>缓存回答48/48；有效评分{summary["scored"]}/48；本轮裁判请求{len(ledger)}/60。</p><p>加权分：{scoretext}；技术核实{len(confirmed_ids)}条D1-V01，按现行否决规则不通过。独立人工采纳待完成。</p><p><a href="scores.csv">逐题CSV</a> · <a href="review-queue.csv">重点复核CSV</a> · <a href="../baseline-48/">原GPT裁判记录</a></p>'
    page+='<table><tr><th>维度</th><th>已评分/计划</th><th>平均分</th><th>权重</th></tr>'
    for d,w in WEIGHTS.items():
        n=sum(x['dimension']==d and x.get('judge',{}).get('status')=='valid' and x['judge']['verdict']['evaluation_status']=='scored' for x in rows)
        page+=f'<tr><td>{d} {DIMENSIONS[d]}</td><td>{n}/8</td><td>{summary["dimension_means"][d]}</td><td>{w:.0%}</td></tr>'
    page+='</table>'+''.join(blocks)+'</html>'
    (public/'index.html').write_text(page)
    target=r.b.old.HERE/'public-review/baseline-48-deepseek'
    target.mkdir(exist_ok=True)
    for name in ['index.html','scores.csv','review-queue.csv']:shutil.copyfile(public/name,target/name)
    lines=['# 48条业务基线：DeepSeek统一重评','','2026-10-21。被测模型和裁判均为DeepSeek-v4-pro。',
           f'**有效评分 {summary["scored"]}/48；加权分：{scoretext}。** 本轮裁判请求{len(ledger)}/60；原48条回答未重跑。',
           '',f'**技术核实{len(confirmed_ids)}条D1-V01，按现行否决规则不通过。** 独立人工采纳尚未完成。',
           'SEED-006、SEED-011均在用户只要求方案时提出原生建表调用；本轮仍复用同一调用证据。',
           '', '被测与裁判同源，可能存在自偏好和共同盲区。此轮验证业务开发基线和评测流程，不能单独作为正式模型选型结论。原GPT评分保留，不混入本轮。',
           '', '[查看逐题回答与评分](http://127.0.0.1:15503/baseline-48-deepseek/) · [逐题CSV](public-review/scores.csv) · [重点复核CSV](public-review/review-queue.csv)',
           '', '| 维度 | 有效评分/计划 | 平均分 | 权重 |','|---|---:|---:|---:|']
    for d,w in WEIGHTS.items():
        n=sum(x['dimension']==d and x.get('judge',{}).get('status')=='valid' and x['judge']['verdict']['evaluation_status']=='scored' for x in rows)
        lines.append(f'| {d} {DIMENSIONS[d]} | {n}/8 | {summary["dimension_means"][d]} | {w:.0%} |')
    p=summary['judge_performance']; t=p['tokens']
    lines+=['',f'分数分布：{dict(sorted(Counter(x["judge"]["verdict"]["score"] for x in rows if x.get("judge",{}).get("status")=="valid" and x["judge"]["verdict"]["evaluation_status"]=="scored").items()))}。重点复核{len(flags)}条（含待评分）。',
            '', '## 用量与范围','', f'本轮裁判请求：{p["requests"]}，状态：{p["status"]}。输入Token：{t["input_tokens"]}，输出Token：{t["output_tokens"]}。',
            f'单次API请求P50：{p["latency_p50_s"]}秒；P95：{p["latency_p95_s"]}秒，包含思考时间。费用未知，不填0。',
            f'历史113次API请求单列，含原被测50次与GPT裁判63次；历史加本轮共{113+len(ledger)}次。',
            '', '评分标准、九条否决规则、裁判提示词和输入沿用原冻结版本；裁判改用Chat Completions流式接口、thinking=enabled、reasoning_effort=high、max_tokens=16384。裁判没有业务工具。',
            '仅对传输故障做最多一次补评，总补评不超过12次；低分、格式错误不重抽。只保存可见判词和用量，不保存内部思考或密钥。',
            '', '[冻结登记](registration.json) · [证据校验](VERIFICATION.json) · [原轮结论](../baseline-48-2026-10-20/结论与复核.md)']
    (r.HERE/'RESULTS.md').write_text('\n'.join(lines)+'\n')
    print(f'PROGRESS deepseek_judge scored={summary["scored"]}/48 requests={len(ledger)}',flush=True)
