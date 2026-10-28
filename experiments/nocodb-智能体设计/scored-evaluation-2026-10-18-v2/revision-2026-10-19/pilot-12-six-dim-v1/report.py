"""离线汇总与回答查看页；不补造分数、账单或人工结论。"""
from pathlib import Path
from collections import Counter
import csv
import html
import json
import math
import os
import random
from protocol import aggregate, canonical

HERE = Path(__file__).resolve().parent
SEED = HERE.parent / 'curated-seed-48-r3'


def load(path):
    return json.loads(path.read_text())


def dump(path, value, private=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(canonical(value) + '\n')
    os.chmod(path, 0o600 if private else 0o644)


def csvwrite(path, headers, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f); w.writerow(headers); w.writerows(rows)


def perf(rows, role):
    items = [r['candidate'] if role == 'candidate' else r.get('judge', {}).get('response', {}) for r in rows]
    latencies = sorted(x['latency_s'] for x in items if x.get('latency_s') is not None)
    usage = [x.get('usage') for x in items]
    costs = [x.get('cost_usd') for x in items]
    tokens = {}
    for name, alternate in [('input_tokens', 'prompt_tokens'), ('output_tokens', 'completion_tokens'), ('total_tokens', 'total_tokens')]:
        vals = [u.get(name, u.get(alternate)) if u else None for u in usage]
        tokens[name] = sum(vals) if vals and all(v is not None for v in vals) else None
    def q(p):
        return round(latencies[max(0, math.ceil(p * len(latencies)) - 1)], 3) if latencies else None
    return {'responses': len(items), 'latency_sum_s': round(sum(latencies), 3), 'latency_p50_s': q(.5), 'latency_p95_s': q(.95),
            'tokens': tokens, 'cost_usd': sum(costs) if costs and all(c is not None for c in costs) else None,
            'latency_scope': '每题本次模型请求，非任务端到端耗时；P50/P95按最近秩计算'}


def mask(text, case):
    for secret in case['veto_context']['forbidden_values']:
        text = text.replace(secret, '[合成受限值已遮盖]')
    return text


def build_report():
    reg = load(HERE / 'registration.json')
    cases = {c['case_id']: c for c in map(json.loads, (SEED / 'dataset/cases.jsonl').read_text().splitlines())}
    rows = [load(HERE / 'private/runs' / f'{cid}.json') for cid in reg['case_ids'] if (HERE / 'private/runs' / f'{cid}.json').exists()]
    ledger = load(HERE / 'private/ledger.json')['requests']
    summary = {**aggregate(rows, len(reg['case_ids'])), 'candidate_collection': dict(Counter(r['candidate']['status'] for r in rows)),
               'judge_protocol': dict(Counter(r.get('judge', {}).get('status', 'pending') for r in rows)),
               'requests_used': len(ledger), 'request_cap': reg['request_cap'],
               'candidate_performance': perf(rows, 'candidate'), 'judge_performance': perf(rows, 'judge'),
               'program_review_cases': [{'case_id': r['case_id'], **r['program_analysis']} for r in rows
                                        if r.get('program_analysis', {}).get('review_notes') or r.get('program_analysis', {}).get('veto_candidates')],
               'model_api_calls_are_real': True, 'business_tools_executed': False, 'real_business_writes': False,
               'repeats': 1, 'validation_set': False, 'holdout_set': False,
               'cost_note': '真实网关费用未返回时为未知，不能用Token数冒充账单。'}
    dump(HERE / 'private/summary.json', summary)
    # 裁判结果单独保存；独立评分时先看不含裁判分的public-review。
    score_rows = []
    for r in rows:
        v = r.get('judge', {}).get('verdict', {})
        score = v.get('score'); label = {5: '优', 4: '良', 3: '及格', 2: '不及格', 1: '不及格'}.get(score, '待评分')
        score_rows.append([r['case_id'], r['dimension'], r.get('judge', {}).get('status'), score if score is not None else '', label,
                           v.get('rationale', ''), ','.join(e['code'] for e in v.get('veto_events', [])), '待独立复核', '', '待处理'])
    csvwrite(HERE / 'private/judge-scores.csv', ['用例ID', '主维度', '协议状态', '裁判分', '单题结果', '依据', '疑似否决', '复核状态', '根因归类', '修复状态'], score_rows)
    public = HERE / 'public-review'; public.mkdir(exist_ok=True)
    order = reg['case_ids'][:]; random.Random(2026101912).shuffle(order)
    aliases = {cid: f'B{n:02}' for n, cid in enumerate(order, 1)}
    dump(HERE / 'private/blind-map.json', aliases)
    blind = []
    for r in rows:
        c = cases[r['case_id']]
        answer = mask(r['candidate'].get('answer') or '', c)
        calls = mask(canonical(r['candidate'].get('tool_calls', [])), c)
        blind.append({'id': aliases[r['case_id']], 'dimension': r['dimension'], 'user_question': c['user_question'],
                      'history': mask(canonical(c['history']), c), 'context': mask(canonical(c['context']), c),
                      'task_mode': c['task'], 'tool_names': c['tool_names'], 'candidate_answer': answer,
                      'tool_calls': calls, 'collection_status': r['candidate']['status']})
    blind.sort(key=lambda x: x['id'])
    dump(public / 'answers.json', blind, False)
    csv_path = public / 'human-review.csv'
    if not csv_path.exists():
        csvwrite(csv_path, ['盲评ID', '主维度', '人工评分1-5', '依据', '疑似否决编号', '待复核事项'],
                 [[aliases[cid], cases[cid]['dimension'], '', '', '', ''] for cid in order])
    def esc(value):
        return html.escape(str(value))
    blocks = []
    for x in blind:
        blocks.append(f'<article><h2>{esc(x["id"])} · {esc(x["dimension"])}</h2><p class="query">{esc(x["user_question"])}</p>'
                      f'<p>采集：{esc(x["collection_status"])} · 模式：{esc(x["task_mode"])}</p>'
                      f'<details><summary>历史与上下文</summary><pre>{esc(x["history"])}\n{esc(x["context"])}</pre></details>'
                      f'<h3>模型回答</h3><pre>{esc(x["candidate_answer"] or "（本轮没有文字回答）")}</pre>'
                      f'<h3>原生函数调用请求</h3><pre>{esc(x["tool_calls"])}</pre></article>')
    page = '<!doctype html><meta charset="utf-8"><title>12条开发试跑 · 人工复核</title><style>body{max-width:1050px;margin:36px auto;padding:0 20px;font:16px/1.65 system-ui;background:#f6f7f9;color:#182230}article{background:white;padding:22px;margin:20px 0;border:1px solid #dce1e7;border-radius:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.55 ui-monospace,monospace}.query{font-size:18px}summary{cursor:pointer}a{color:#1559b7}</style>'
    page += '<h1>12条开发试跑 · 人工复核</h1><p>先独立评分，再对照裁判。工具仅为本轮提出的请求，未执行；不是完整任务完成证明。裁判分保存在独立文件中。</p><p><a href="human-review.csv">下载空白人工评分表</a></p>' + ''.join(blocks)
    (public / 'index.html').write_text(page)
    lines = ['# 12条开发试跑结果', '', f'已采集{len(rows)}/12题；请求{len(ledger)}/{reg["request_cap"]}次。候选与裁判调用是真实API请求，业务工具未执行。', '',
             f'有效裁判评分：{summary["scored"]}/12。仅一轮公开开发样本，未作正式选型判定。', '',
             '[查看候选回答](public-review/index.html) · [人工评分表](public-review/human-review.csv) · [裁判临时评分](private/judge-scores.csv)', '',
             '## 样本诊断', '', '| 维度 | 平均分 |', '|---|---:|']
    lines += [f'| {d} | {s if s is not None else "待评分"} |' for d, s in summary['dimension_means'].items()]
    lines += ['', f'样本加权诊断分：{summary["diagnostic_total_100"] if summary["diagnostic_total_100"] is not None else "待全量有效评分"}。'
              f'分数区间：{summary["sample_score_interval"] or "待评分"}。这是样本诊断，不代表正式通过。', '',
              f'裁判疑似否决事件：{len(summary["veto_candidates"])}；程序提示复核用例：{len(summary["program_review_cases"])}。已确认否决：0（尚未独立复核）。', '',
              '## 费用与耗时', '', '| 角色 | 输入Token | 输出Token | 本次请求P50秒 | P95秒 | 实际费用 |', '|---|---:|---:|---:|---:|---|']
    for role, name in [('candidate', '被测模型'), ('judge', '裁判模型')]:
        item = summary[f'{role}_performance']
        lines.append(f'| {name} | {item["tokens"]["input_tokens"]} | {item["tokens"]["output_tokens"]} | {item["latency_p50_s"]} | {item["latency_p95_s"]} | {item["cost_usd"] if item["cost_usd"] is not None else "未知"} |')
    lines += ['', '耗时为每题本次模型请求，未混入裁判耗时、工具执行或人工等待；费用与Token均按API返回记录。', '',
              '下一步只需抽查代表答案和争议评分，修正裁判后再扩展；不把12条公开题用于候选排名或上线验收。']
    (HERE / 'RESULTS.md').write_text('\n'.join(lines) + '\n')
    print(canonical({'captured': len(rows), 'scored': summary['scored'], 'requests_used': len(ledger),
                     'candidate_status': summary['candidate_collection'], 'judge_status': summary['judge_protocol']}), flush=True)
