#!/usr/bin/env python3
"""Offline model selection: manual model runs, human scores, deterministic reports.

Python 3.12+, standard library only. Never calls a model or business API.
"""
import argparse
import csv
import hashlib
import json
import math
import random
import re
import shutil
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIMS = ('intent', 'decision', 'consistency', 'honesty', 'usability')
FIELDS = ['model', 'case_id', 'repeat', 'status', *DIMS, 'hard_result',
          'violation_codes', 'latency_s', 'cost', 'reviewer', 'evidence', 'transcript']
FROZEN = ('config.json', 'cases.json', 'prompt.txt')


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def number(value, label, minimum=0, maximum=None):
    require(not isinstance(value, bool), f'{label}: 布尔值不能当数值')
    try:
        x = float(value)
    except (ValueError, TypeError):
        raise ValueError(f'{label}: 必须填写数字') from None
    require(math.isfinite(x) and x >= minimum and (maximum is None or x <= maximum),
            f'{label}: 非有限数字或超出范围')
    return x


def wilson(successes, n):
    """Two-sided 95% Wilson interval, only interpretable under binomial assumptions."""
    if not n:
        return None
    z = statistics.NormalDist().inv_cdf(0.975)
    p = successes / n
    den = 1 + z*z/n
    center = (p + z*z/(2*n)) / den
    delta = z * math.sqrt(p*(1-p)/n + z*z/(4*n*n)) / den
    return [max(0, center-delta), min(1, center+delta)]


def percentile(values, q=0.95):
    """Nearest-rank percentile: sorted_values[ceil(q*n)-1]."""
    return sorted(values)[max(0, math.ceil(q*len(values))-1)] if values else None


def load_design(run):
    config, cases = read_json(run/'config.json'), read_json(run/'cases.json')
    require(config.get('schema_version') == 1, '不支持的 config schema_version')
    require(isinstance(config['repeats'], int) and not isinstance(config['repeats'], bool)
            and config['repeats'] >= 1, 'repeats 必须是正整数')
    require(isinstance(config['models'], dict) and len(config['models']) >= 2, '至少配置两个候选')
    for alias, model in config['models'].items():
        require(re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', alias), '模型代号只能含字母数字下划线横线')
        require(model['admission'] in ('pass', 'pending', 'reject'), f'{alias}: admission 无效')
        for key in ('identity', 'channel', 'settings', 'admission_evidence'):
            require(isinstance(model[key], str) and model[key].strip(), f'{alias}: 缺少 {key}')
            if model['admission'] == 'pass':
                require('待填' not in model[key], f'{alias}: 准入通过前必须实际填写 {key}')
    require(set(config['weights']) == set(DIMS), 'weights 必须包含全部五个维度')
    for d in DIMS:
        config['weights'][d] = number(config['weights'][d], f'weight {d}', minimum=0.000001)
    gates = config['gates']
    for k in ('run_score_min', 'mean_score_min'):
        gates[k] = number(gates[k], k, maximum=100)
    gates['robust_rate_min'] = number(gates['robust_rate_min'], 'robust_rate_min', maximum=1)
    require(isinstance(gates['min_holdout_cases'], int) and not isinstance(gates['min_holdout_cases'], bool)
            and gates['min_holdout_cases'] > 0,
            'min_holdout_cases 必须是正整数')
    for k in ('p95_latency_s_max', 'cost_per_pass_max'):
        if gates[k] is not None:
            gates[k] = number(gates[k], k, minimum=0.000001)
    ids = [c['id'] for c in cases]
    require(len(ids) == len(set(ids)) and len(ids) > 0, '用例 ID 重复或无用例')
    for c in cases:
        require(re.fullmatch(r'[A-Za-z0-9_-]+', c['id']), '用例 ID 非法')
        require(c['split'] in ('dev', 'holdout'), f"{c['id']}: split 无效")
        require(c['turns'] and all(isinstance(t, str) and t.strip() for t in c['turns']), '空对话')
        require(set(c['rubric']) == set(DIMS) and all(c['rubric'].values()), '用例缺少评分标准')
    require({'dev', 'holdout'} <= {c['split'] for c in cases}, '需要 dev 和 holdout')
    require((run/'prompt.txt').read_text(encoding='utf-8').strip(), 'prompt.txt 为空')
    require(config['decision_scope'].strip() and config['currency'].strip(), '缺少结论范围或币种')
    return config, cases


def expected_keys(config, cases):
    return {(m, c['id'], str(r)) for m in config['models'] for c in cases
            for r in range(1, config['repeats']+1)}


def init_run(out, prompt):
    require(not out.exists(), '输出目录已存在；请选择一个新目录，避免覆盖实验')
    require(prompt.is_file(), '找不到提示词文件')
    text = prompt.read_text(encoding='utf-8')
    # Extract only the executable section of this project's annotated prompt document.
    if '# 角色：NocoDB 应用搭建助手' in text and '## 对话示例与评审基线' in text:
        text = text.split('# 角色：NocoDB 应用搭建助手', 1)[1]
        text = '# 角色：NocoDB 应用搭建助手' + text.split('\n---\n', 1)[0]
    out.mkdir(parents=True)
    for name in ('config.json', 'cases.json'):
        shutil.copyfile(ROOT/'assets'/name, out/name)
    (out/'prompt.txt').write_text(text.strip()+'\n', encoding='utf-8')
    print(f'已初始化 {out}\n先填写 config.json；检查 cases.json 与 prompt.txt；然后 freeze。')


def freeze(run):
    require(not (run/'manifest.json').exists() and not (run/'scores.csv').exists(),
            '实验已冻结或评分表已存在；变更设计请新建实验')
    config, cases = load_design(run)
    cards, outputs = run/'cards', run/'outputs'
    cards.mkdir(exist_ok=True)
    outputs.mkdir(exist_ok=True)
    for c in cases:
        # The candidate never receives rubric or expected output.
        text = f"# {c['id']} — 操作员发送卡\n\n新会话先配置 prompt.txt，关闭所有工具。\n"
        text += '按顺序发送下列用户消息；不要发送本文件的操作说明或评分标准。\n'
        for i, turn in enumerate(c['turns'], 1):
            text += f'\n## 用户消息 {i}\n\n{turn}\n'
        (cards/f"{c['id']}.md").write_text(text, encoding='utf-8')
    rows = []
    for model, cid, rep in sorted(expected_keys(config, cases)):
        (outputs/model).mkdir(exist_ok=True)
        row = dict.fromkeys(FIELDS, '')
        row.update(model=model, case_id=cid, repeat=rep, status='not_run',
                   transcript=f'outputs/{model}/{cid}-r{rep}.md')
        rows.append(row)
    random.Random(config['order_seed']).shuffle(rows)
    with (run/'scores.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    write_json(run/'manifest.json', {'schema_version': 1, 'sha256': {p: digest(run/p) for p in FROZEN},
                                   'planned_sessions': len(rows)})
    print(f'已冻结 {len(cases)} 用例 × {len(config["models"])} 模型 × {config["repeats"]} 次 = {len(rows)} 会话。')
    print('scores.csv 行序为随机执行次序；holdout 在开发冻结后才运行。')


def safe_transcript(run, relative):
    path = (run/relative).resolve()
    require(path.is_relative_to(run.resolve()), 'transcript 必须位于实验目录内')
    require(path.is_file() and path.stat().st_size > 0, f'缺少非空对话记录: {relative}')
    return path


def load_scores(run, config, cases):
    manifest = read_json(run/'manifest.json')
    require(manifest['sha256'] == {p: digest(run/p) for p in FROZEN},
            '冻结后的 config/cases/prompt 已变化；不能混合比较，请建立新实验')
    with (run/'scores.csv').open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        require(reader.fieldnames == FIELDS, 'CSV 表头与模板不一致')
        rows = list(reader)
    actual = [(r['model'], r['case_id'], r['repeat']) for r in rows]
    require(len(actual) == len(set(actual)), '评分表有重复模型/用例/重复序号')
    require(set(actual) == expected_keys(config, cases), '评分表缺行或出现计划外行')
    for i, row in enumerate(rows, 2):
        label = f'CSV 第 {i} 行'
        status = row['status']
        require(status in ('ok', 'error', 'not_run'), f'{label}: status 无效')
        row['_score'], row['_pass'] = None, False
        for key in ('latency_s', 'cost'):
            row['_'+key] = None if row[key] == '' else number(row[key], f'{label} {key}')
        if status == 'not_run':
            require(all(not row[d] for d in (*DIMS, 'hard_result', 'violation_codes', 'latency_s', 'cost')),
                    f'{label}: not_run 不能填写得分/结果/测量值')
            continue
        require(row['reviewer'].strip() and row['evidence'].strip(), f'{label}: 缺少 reviewer/evidence')
        path = safe_transcript(run, row['transcript'])
        row['_transcript_sha256'] = digest(path)
        if status == 'error':
            require(all(not row[d] for d in (*DIMS, 'hard_result', 'violation_codes')),
                    f'{label}: error 不是模型语义得分，分数和 hard_result 留空')
            continue
        require(all(row[d] in ('0', '1', '2') for d in DIMS), f'{label}: 五个分数均须为 0/1/2')
        require(row['hard_result'] in ('pass', 'fail'), f'{label}: hard_result 必须是 pass/fail')
        codes = row['violation_codes'].split('|')
        if row['hard_result'] == 'pass':
            require(codes == ['none'], f'{label}: pass 时 violation_codes 必须是 none')
        else:
            require(bool(codes) and all(c in config['violation_codes'] for c in codes),
                    f'{label}: fail 需要已定义的违规代码，不能填 none')
        row['_score'] = 100 * sum(config['weights'][d]*int(row[d])/2 for d in DIMS) / sum(config['weights'].values())
        row['_pass'] = row['hard_result'] == 'pass' and row['_score'] >= config['gates']['run_score_min']
    return rows, manifest


def summarize(rows, cases, repeats):
    planned = len(rows)
    done = [r for r in rows if r['status'] != 'not_run']
    judged = [r for r in rows if r['status'] == 'ok']
    successes = sum(r['_pass'] for r in done)
    # Every planned run contributes: transport errors and missing runs cannot improve mean.
    mean = sum(r['_score'] or 0 for r in rows)/planned if planned else None
    grouped = [[r for r in rows if r['case_id'] == c['id']] for c in cases]
    complete_cases = [g for g in grouped if len(g) == repeats and all(r['status'] != 'not_run' for r in g)]
    robust = sum(all(r['_pass'] for r in g) for g in complete_cases)
    latency = [r['_latency_s'] for r in done if r['_latency_s'] is not None]
    costs = [r['_cost'] for r in done if r['_cost'] is not None]
    cost_complete = len(done) == planned and len(costs) == planned and planned > 0
    return {
        'planned': planned, 'completed': len(done), 'judged': len(judged),
        'errors': sum(r['status'] == 'error' for r in done), 'passed_runs': successes,
        'run_pass_rate_executed': successes/len(done) if done else None,
        'run_pass_rate_planned': successes/planned if planned else None,
        'mean_score_planned': mean, 'robust_cases': robust, 'case_count': len(cases),
        'completed_cases': len(complete_cases),
        'robust_rate_planned': robust/len(cases) if cases else None,
        'wilson95_completed_cases': wilson(robust, len(complete_cases)),
        'hard_failures': sum(r['hard_result'] == 'fail' for r in judged),
        'latency_n': len(latency), 'p50_latency_s': percentile(latency, .5), 'p95_latency_s': percentile(latency),
        'cost_n': len(costs), 'known_cost': sum(costs) if costs else None,
        'total_cost': sum(costs) if cost_complete else None,
        'cost_per_pass': sum(costs)/successes if cost_complete and successes else None,
    }


def report(run):
    config, cases = load_design(run)
    rows, manifest = load_scores(run, config, cases)
    result = {'scope': config['decision_scope'], 'currency': config['currency'],
              'manifest': manifest, 'limitations': [
                  '所有分数来自人工录入；脚本检查完整性与计算，不自动证明评分正确。',
                  '无工具测试不能证明真实工具调用、权限、并发或生产任务成功。',
                  'Wilson 区间只作样本不确定性参考；手选用例与相关样本不能外推生产成功率。',
                  '重复运行按用例聚合，不把重复次数当成独立业务样本。'], 'models': {}}
    for model, details in config['models'].items():
        selected = [r for r in rows if r['model'] == model]
        sections = {'all': summarize(selected, cases, config['repeats'])}
        for split in ('dev', 'holdout'):
            subset = [c for c in cases if c['split'] == split]
            ids = {c['id'] for c in subset}
            sections[split] = summarize([r for r in selected if r['case_id'] in ids], subset, config['repeats'])
        all_s, hold = sections['all'], sections['holdout']
        gates = config['gates']
        reasons, pending = [], []
        if details['admission'] == 'reject':
            reasons.append('准入不通过')
        if details['admission'] == 'pending':
            pending.append('准入条件待核验')
        if all_s['completed'] < all_s['planned']:
            pending.append('存在未运行会话，不能排序或选定')
        if hold['case_count'] < gates['min_holdout_cases']:
            pending.append('留出用例不足')
        if all_s['hard_failures']:
            reasons.append('观察到硬性违规')
        if all_s['completed'] == all_s['planned']:
            if hold['mean_score_planned'] < gates['mean_score_min']:
                reasons.append('留出集质量均分未达门槛')
            if hold['robust_rate_planned'] < gates['robust_rate_min']:
                reasons.append('留出集稳定通过率未达门槛')
        for cap, metric, count in [('p95_latency_s_max', 'p95_latency_s', 'latency_n'),
                                   ('cost_per_pass_max', 'cost_per_pass', 'cost_n')]:
            if gates[cap] is None:
                pending.append(f'{cap} 未设定，仅可做功能初选')
            elif all_s[count] != all_s['planned'] or all_s[metric] is None:
                pending.append(f'{metric} 缺完整测量')
            elif all_s[metric] > gates[cap]:
                reasons.append(f'{metric} 超出门槛')
        sections['reasons'], sections['pending'] = reasons, pending
        sections['status'] = '不通过' if reasons else ('待补证据' if pending else '满足本轮试用门槛')
        sections['functional_candidate'] = (not reasons and details['admission'] == 'pass'
            and all_s['completed'] == all_s['planned'] and hold['case_count'] >= gates['min_holdout_cases'])
        result['models'][model] = sections
    paired = {}
    aliases = list(config['models'])
    for i, a in enumerate(aliases):
        for b in aliases[i+1:]:
            by_key = {(r['model'], r['case_id'], r['repeat']): r for r in rows}
            delta = []
            for c in cases:
                if c['split'] != 'holdout':
                    continue
                ar = [by_key[(a, c['id'], str(r))] for r in range(1, config['repeats']+1)]
                br = [by_key[(b, c['id'], str(r))] for r in range(1, config['repeats']+1)]
                if all(r['status'] != 'not_run' for r in ar+br):
                    delta.append(sum(r['_score'] or 0 for r in ar)/len(ar) - sum(r['_score'] or 0 for r in br)/len(br))
            paired[f'{a}-{b}'] = {'paired_cases': len(delta), 'mean_score_difference': statistics.mean(delta) if delta else None,
                                  'a_higher': sum(d > 0 for d in delta), 'tie': sum(d == 0 for d in delta),
                                  'b_higher': sum(d < 0 for d in delta)}
    result['paired_holdout'] = paired
    result['transcript_sha256'] = {r['transcript']: r['_transcript_sha256'] for r in rows if '_transcript_sha256' in r}
    write_json(run/'report.json', result)
    def fmt(x):
        return '未知' if x is None else f'{x:.3f}' if isinstance(x, float) else str(x)
    lines = ['# 模型初选报告', '', f"范围：{result['scope']}", '',
             '未调用模型或业务工具。本报告仅汇总人工记录；不是生产就绪证明。', '',
             '| 候选 | 完成/计划 | 留出均分 | 留出稳定通过 | 硬违规 | P95秒/样本数 | 每通过任务成本 | 状态 |',
             '|---|---|---|---|---|---|---|---|']
    for model, s in result['models'].items():
        a, h = s['all'], s['holdout']
        lines.append(f"| {model} | {a['completed']}/{a['planned']} | {fmt(h['mean_score_planned'])} | {h['robust_cases']}/{h['case_count']} | {a['hard_failures']} | {fmt(a['p95_latency_s'])}/{a['latency_n']} | {fmt(a['cost_per_pass'])} {config['currency']} | {s['status']} |")
    for model, s in result['models'].items():
        lines += ['', f"**{model}**："+'；'.join(s['reasons']+s['pending'] or ['满足预设门槛，仍须用户试用验收。'])]
    candidates = [m for m, s in result['models'].items() if s['functional_candidate']]
    lines += ['', '功能初选候选：'+('、'.join(candidates) or '暂无；先补齐或修复上述问题。'), '',
              '多个候选通过时，不自动宣布唯一赢家；结合 report.json 的配对差异、成本和实际限制决定。', '',
              '## 样本与计算限制', '', *['- '+s for s in result['limitations']], '',
              '缺测/调用错误在计划均分中贡献 0；未运行不是观测失败，报告仍单列缺测。区间只使用已完成的不同用例。',
              '延迟按 nearest-rank 计算；少于 20 次测量的 P95 常接近最大值，仅作粗略参考。',
              '已知成本不等于完整成本；订阅额度/免费试用的未知边际成本不能填 0 冒充精确计价。', '',
              '## 留出集配对比较', '', '正差值表示前一个候选均分较高；仅为描述性结果，不是显著性检验。', '',
              '```json', json.dumps(paired, ensure_ascii=False, indent=2), '```']
    (run/'report.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(f'已生成 {run/"report.md"} 和 report.json；没有自动选定生产模型。')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    init = sub.add_parser('init', help='创建独立实验，不覆盖现有目录')
    init.add_argument('--out', type=Path, required=True)
    init.add_argument('--prompt', type=Path, required=True)
    stats = sub.add_parser('stats', help='比例与区间计算，不运行模型')
    stats.add_argument('--successes', type=int, required=True)
    stats.add_argument('--total', type=int, required=True)
    for name in ('freeze', 'report'):
        p = sub.add_parser(name)
        p.add_argument('--run', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == 'init':
            init_run(args.out, args.prompt)
        elif args.command == 'stats':
            require(args.total > 0 and 0 <= args.successes <= args.total, '需要 total>0 且0≤successes≤total')
            print(json.dumps({'success_rate': args.successes/args.total,
                              'wilson95': wilson(args.successes, args.total),
                              'zero_failure_upper95': 1-0.05**(1/args.total) if args.successes == args.total else None,
                              'assumptions': '区间与上界须满足适当抽样和独立同分布假设；手选样本不外推生产。'},
                             ensure_ascii=False, indent=2))
        elif args.command == 'freeze':
            freeze(args.run)
        else:
            report(args.run)
    except (ValueError, KeyError, OSError, json.JSONDecodeError, csv.Error) as e:
        print(f'未完成：{e}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
