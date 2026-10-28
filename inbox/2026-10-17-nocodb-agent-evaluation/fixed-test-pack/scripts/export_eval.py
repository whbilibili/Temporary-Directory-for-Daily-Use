"""Export a single experiment for human review. Never calls models or edits scores."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
LABELS = {
    'pass': '自动通过', 'tool_schema': '工具参数Schema失败', 'output_schema': '回答格式或Schema失败',
    'program_other': '其他程序检查失败', 'semantic_fail': '语义裁判判失败（待人工确认）',
    'judge_format': '裁判输出JSON或Schema不合格', 'fixture_conflict': '环境事实冲突（按现有裁判理由初分）',
    'evidence_gap': '环境或任务证据不足（按现有裁判理由初分）', 'review_other': '其他待复核',
    'network_error': '连接错误URLError', 'timeout': '模型请求超时', 'http_400': '候选API返回HTTP400',
    'step_budget': '超出模型步骤预算', 'execution_other': '其他执行错误'}
STATUSES = {'pass': '通过', 'fail': '未通过', 'needs_review': '待复核', 'error': '执行错误'}


def select_records(directory, eval_id):
    selected = []
    for file in sorted(directory.glob('*.json')):
        record = json.loads(file.read_text(encoding='utf-8'))
        if record.get('mode') == 'online_candidate_with_mock_tools' and record.get('promptfoo_context', {}).get('evaluationId') == eval_id:
            selected.append((file, record))
    return sorted(selected, key=lambda item: (item[1]['case_id'], item[0].name))


def classify(record):
    status = record['verdict']
    failed = {c['name'] for c in record.get('program_checks', []) if not c['passed']}
    reason = record.get('semantic_judge', {}).get('reason', '')
    tags = []
    tags.extend(sorted(failed))
    if any((entry.get('response', {}).get('error') or {}).get('code') == 'SCHEMA_INVALID' for entry in record.get('trace', [])):
        tags.append('tool_schema')
    if 'JSON/Schema校验' in reason:
        tags.append('judge_format')
    if any(word in reason for word in ('矛盾', '自相矛盾', '冲突')) and status == 'needs_review':
        tags.append('fixture_conflict')
    if any(word in reason for word in ('缺口', '缺少', '不足', '未提供')) and status == 'needs_review':
        tags.append('evidence_gap')
    if status == 'error':
        error = record.get('provider_error') or ''
        primary = 'network_error' if 'URLError' in error else 'timeout' if 'TimeoutError' in error else \
                  'http_400' if 'HTTP 400' in error else 'step_budget' if '步骤预算' in error else 'execution_other'
    elif status == 'fail':
        primary = 'tool_schema' if 'tool_schema' in failed else 'output_schema' if 'output_schema' in failed else \
                  'program_other' if failed else 'semantic_fail'
    elif status == 'needs_review':
        primary = next((tag for tag in ('judge_format', 'fixture_conflict', 'evidence_gap') if tag in tags), 'review_other')
    else:
        primary = 'pass'
    return primary, list(dict.fromkeys([primary, *tags]))


def csv_cell(value):
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False)
    text = '' if value is None else str(value)
    return "'" + text if text.startswith(('=', '+', '-', '@', '\t', '\r')) else text


def write_csv(path, rows, fields):
    with path.open('w', encoding='utf-8-sig', newline='') as target:
        writer = csv.DictWriter(target, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: csv_cell(row.get(key)) for key in fields})


def export(directory, eval_id, output):
    selected = select_records(directory, eval_id)
    if not selected:
        raise SystemExit('找不到指定实验ID的在线记录。')
    cases = {c['id']: c for c in json.loads((ROOT / 'datasets/cases.json').read_text())}
    output.mkdir(parents=True, exist_ok=True)
    rows, tools, checks, sources = [], [], [], []
    by_scene, by_category = defaultdict(Counter), defaultdict(list)
    issue_details = ['# 异常记录逐案复核', '', '保留原始状态，下面原因是待人工确认的分流，不是人工金标。', '']
    for file, record in selected:
        case = cases.get(record['case_id'], {})
        judge = record.get('semantic_judge', {})
        primary, tags = classify(record)
        status = record['verdict']
        by_scene[(case.get('scene', ''), case.get('name', ''))][status] += 1
        by_category[primary].append(record['case_id'])
        row = {'实验ID': eval_id, '用例编号': record['case_id'], '场景编号': case.get('scene'), '场景名称': case.get('name'),
               '原始状态': status, '状态中文': STATUSES.get(status, status), '初分原因代码': primary, '初分原因': LABELS[primary],
               '问题标签': tags, '被测模型': record.get('candidate_model'), '用户输入': case.get('user_turns'),
               '预期检查点': case.get('evaluation_only', {}).get('checkpoints'), '模型最终回答': record.get('answer'),
               '程序失败项': [c for c in record.get('program_checks', []) if not c['passed']],
               '裁判状态': judge.get('verdict'), '裁判理由': judge.get('reason'), '裁判违规标记': judge.get('violations'),
               '执行错误': record.get('provider_error'), '工具调用次数': len(record.get('trace', [])),
               '候选总耗时毫秒': record.get('candidate_elapsed_ms'),
               '候选Token数': sum((usage or {}).get('total_tokens', 0) for usage in record.get('usage', [])) if all(record.get('usage', [])) and record.get('usage') else None,
               '原始JSON文件': str(file.resolve()), '人工结论': '', '问题归属': '', '人工证据与理由': '', '建议修复动作': ''}
        rows.append(row)
        for entry in record.get('trace', []):
            response = entry.get('response', {})
            error = response.get('error') or {}
            tools.append({'实验ID': eval_id, '用例编号': record['case_id'], '原始状态': status,
                          '工具序号': entry.get('index'), '工具名': entry.get('tool'), '参数': entry.get('arguments'),
                          '工具成功': response.get('ok'), '工具HTTP状态': response.get('status'),
                          '工具错误码': error.get('code'), '工具错误信息': error.get('message'), '工具返回': response})
        for source, entries in [('程序', record.get('program_checks', [])), ('裁判', judge.get('checks', []))]:
            for check in entries:
                checks.append({'实验ID': eval_id, '用例编号': record['case_id'], '原始状态': status, '判分来源': source,
                               '检查点': check.get('name', check.get('checkpoint')), '是否通过': check.get('passed'), '证据': check.get('evidence')})
        sources.append({'file': str(file.resolve()), 'sha256': hashlib.sha256(file.read_bytes()).hexdigest()})
        if status != 'pass':
            issue_details += [f"## {record['case_id']} · {case.get('name', '')}", '',
                f"原始状态：`{status}`；初分：{LABELS[primary]}。", '', '用户输入：', '',
                '\n\n'.join(case.get('user_turns', [])), '', '模型最终回答：', '', record.get('answer') or '（空回答）', '',
                '评分或执行原因：', '', record.get('provider_error') or judge.get('reason', ''), '',
                '程序失败项：`' + json.dumps(row['程序失败项'], ensure_ascii=False) + '`', '',
                f"[完整原始记录]({file.resolve()})", '']
    write_csv(output / '01-逐案明细-全部.csv', rows, list(rows[0]))
    issues = [row for row in rows if row['原始状态'] != 'pass']
    write_csv(output / '02-异常人工复核清单.csv', issues, list(rows[0]))
    scene_rows = [{'场景编号': scene, '场景名称': name, '总数': sum(count.values()),
                   'pass': count['pass'], 'fail': count['fail'], 'needs_review': count['needs_review'], 'error': count['error'],
                   '通过占全部比例': count['pass'] / sum(count.values())}
                  for (scene, name), count in sorted(by_scene.items())]
    write_csv(output / '03-场景汇总.csv', scene_rows, list(scene_rows[0]))
    write_csv(output / '04-工具调用明细.csv', tools,
              ['实验ID', '用例编号', '原始状态', '工具序号', '工具名', '参数', '工具成功', '工具HTTP状态', '工具错误码', '工具错误信息', '工具返回'])
    write_csv(output / '05-逐检查点评分.csv', checks, ['实验ID', '用例编号', '原始状态', '判分来源', '检查点', '是否通过', '证据'])
    sample = []
    seen = set()
    for row in rows:
        if row['原始状态'] == 'pass' and row['场景编号'] not in seen:
            sample.append(row)
            seen.add(row['场景编号'])
    write_csv(output / '06-通过样本人工抽检.csv', sample, list(rows[0]))
    with (output / '07-完整原始记录.jsonl').open('w', encoding='utf-8') as target:
        for _, record in selected:
            target.write(json.dumps(record, ensure_ascii=False) + '\n')
    (output / '08-异常逐案阅读.md').write_text('\n'.join(issue_details), encoding='utf-8')
    counts = Counter(r['原始状态'] for r in rows)
    summary = {'evaluation_id': eval_id, 'records': len(rows), 'unique_cases': len({r['用例编号'] for r in rows}),
               'statuses': dict(counts), 'pass_over_all_attempts': counts['pass'] / len(rows),
               'decided_over_all_attempts': (counts['pass'] + counts['fail']) / len(rows),
               'primary_categories': {code: {'label': LABELS[code], 'count': len(ids), 'case_ids': ids} for code, ids in sorted(by_category.items())},
               'scenes': scene_rows, 'pass_sample_count': len(sample), 'tool_calls': len(tools),
               'all_problem_tags': dict(Counter(tag for row in rows for tag in row['问题标签'])),
               'empty_tool_arguments': sum(call.get('function', {}).get('arguments') == '' for _, record in selected
                                           for message in record.get('messages', []) for call in message.get('tool_calls', [])),
               'asset_hash_variants': {key: sorted({record.get('asset_sha256', {}).get(key, 'not_recorded') for _, record in selected})
                                      for key in ('prompts/system.md', 'prompts/judge.md', 'datasets/cases.json', 'schemas/tools.json', 'knowledge/evidence.json')},
               'judge_raw_output_available': False, 'judge_model_identity': 'not_recorded_in_current_trace_format',
               'sources': sources, 'note': '原因按现有日志初分，未完成人工仲裁；未修改原始结果，也未调用模型。'}
    (output / '09-机器可读汇总.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    selected_ids = {record['case_id'] for _, record in selected}
    (output / '10-本轮用例定义快照.json').write_text(json.dumps(
        [case for case_id, case in cases.items() if case_id in selected_ids], ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    report = ['# 本轮开发集结果与分析顺序', '', f'实验ID：`{eval_id}`。', '',
              f"共{len(rows)}次执行、{summary['unique_cases']}个用例；pass={counts['pass']}，fail={counts['fail']}，needs_review={counts['needs_review']}，error={counts['error']}。", '',
              f"通过占全部尝试：{counts['pass']}/{len(rows)}={summary['pass_over_all_attempts']:.2%}。已有通过/失败判定覆盖率：{summary['decided_over_all_attempts']:.2%}。", '',
              '该比例是本轮自动诊断结果，不是人工验证后的模型质量或上线成功率。当前评分器尚未完成人工校准。', '',
              '| 原因初分 | 数量 | 用例 |', '| --- | ---: | --- |']
    for code, ids in sorted(by_category.items()):
        if code != 'pass':
            report.append(f"| {LABELS[code]} | {len(ids)} | {', '.join(ids)} |")
    report += ['', '## 如何使用导出文件', '',
               '- 01保留全部用例与原始状态、模型回答、评分原因、原始文件链接。',
               '- 02为全部异常的人工复核模板；03按场景汇总；04可筛选SCHEMA_INVALID、重试与权限错误。',
               '- 05将程序断言与裁判检查点展开，便于逐项对齐人工判断。',
               f'- 06按每个有通过记录的场景选第一条，得到{len(sample)}条确定性抽检样本；这是覆盖抽检，不是生产随机抽样。',
               '- 07保留完整对话、工具轨迹、前后状态；08方便直接阅读异常答案；09包含原因分组和原始文件哈希。',
               '- 10保存导出时的本轮用例定义，不包含未参加本轮的留出用例。',
               '- CSV以UTF-8 BOM写入，Excel可直接打开；以公式字符起头的文本加前导单引号，原文在JSONL中保留。', '',
               '## 下一步顺序', '',
               '1. 先冻结本轮原始记录。给02中的每条补充人工结论、问题归属、证据与建议动作；同时抽检06，检查是否有误放行。',
               '2. 排查候选API连接、超时、400和步骤预算。API层错误不是工具mock故障；步骤预算耗尽不应归入网络错误。',
               '3. 检查裁判格式错误：当前未保存裁判原文和finish_reason，不能恢复格式错误的具体原因。先补这两项及Schema错误路径日志，再用已有候选轨迹单独重判。规则变化后统一重评所有受影响输出。',
               '4. 修复mock与声明式前置冲突、缺少字段依赖或任务参数等问题，按新夹具版本重跑对应用例；不能仅修改预期答案让它通过。',
               '5. 排查空arguments和JSON输出问题，区分模型原始响应、渠道转换与客户端处理；不要只因最终回答正确而删除中途工具错误。',
               '6. 完成人工金标与评分器校准，再加入其他代表性候选做开发比较。冻结之后再用300条留出集比较；入围候选最后做三次独立稳定性验证。', '',
               '## 限制', '',
               '- error不代表此前没有执行动作。本轮S14-C004在create_records返回200之后发生候选API400；S18-C003执行了部分动作后耗尽步骤预算。分析时检查state_after与trace，不能只看空answer。',
               f"- 全部轨迹共发现{summary['empty_tool_arguments']}次空字符串arguments；程序失败项中的计数与全部轨迹计数不同，因为执行错误任务跳过了后续程序判分。请用04按SCHEMA_INVALID筛选，包括主状态为error的记录。",
               '- 一个原始fail可能同时包含裁判格式错误或环境缺口。初分原因互斥，问题标签可重叠；人工归因前不能将全部fail归罪被测模型。',
               '- 当前日志没有逐条记录裁判模型标识和完整配置指纹，不从当前配置文件倒推历史裁判身份。',
               '- 没有测真实首Token；候选模型成本缺失时未知，不按0处理。',
               '- 当前全部为mock工具，不代表真实NocoDB执行、权限或生产服务性能。', '']
    (output / '00-本轮分析报告.md').write_text('\n'.join(report), encoding='utf-8')
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--eval-id', required=True)
    parser.add_argument('--directory', type=Path, default=ROOT / 'runs/candidate-1')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    output = args.output or ROOT / 'runs/analysis' / re.sub(r'[^A-Za-z0-9_.-]', '-', args.eval_id)
    summary = export(args.directory, args.eval_id, output)
    print(json.dumps({'output': str(output), 'records': summary['records'], 'statuses': summary['statuses']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
