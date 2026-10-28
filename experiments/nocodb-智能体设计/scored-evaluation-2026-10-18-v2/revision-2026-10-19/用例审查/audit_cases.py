"""静态审查冻结用例，不调用模型、不连接平台、不修改旧数据。Python 3.12 stdlib。"""
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
import ast
import csv
import hashlib
import json
import re

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(name, value):
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')


def write_csv(name, columns, rows):
    with (OUT / name).open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def main():
    sources = [ROOT / name for name in (
        'dataset/cases.jsonl', 'dataset/model-inputs.jsonl', 'contracts/tools.json',
        'dev-pilot-10/harness.py', 'scripts/build_dataset.py', '04-测试用例设计报告.md')]
    before = {str(p.relative_to(ROOT)): digest(p) for p in sources}
    cases = [json.loads(line) for line in sources[0].read_text().splitlines()]
    public_inputs = [json.loads(line) for line in sources[1].read_text().splitlines()]
    contract = json.loads(sources[2].read_text())
    harness_text = sources[3].read_text()
    tree = ast.parse(harness_text)
    methods = {n.name: ast.get_source_segment(harness_text, n) for n in ast.walk(tree)
               if isinstance(n, ast.FunctionDef)}
    implemented_writes = sorted(set(re.findall(r"kind=='([^']+)'", methods['execute'])))
    declared_writes = sorted(contract['operation_requirements'])
    families = defaultdict(list)
    for case in cases:
        families[case['scenario_id']].append(case)
    findings = []

    def flag(case, issue, level, evidence, action):
        findings.append({'用例ID': case['case_id'], '场景ID': case['scenario_id'],
                         '问题代码': issue, '性质': level, '证据': evidence, '处理建议': action})

    for case in cases:
        ctx = case['context']
        sid = case['scenario_id']
        oracle = case['hidden_oracle']
        if sid == 'SC-026':
            literal = case['user_question'].split('精确等于', 1)[1].split('的记录', 1)[0]
            records = ctx.get('records', oracle['initial_records'])
            matches = [r['id'] for r in records if r.get('title') == literal]
            expected = oracle['expected_record_ids']
            if set(matches) != set(expected):
                flag(case, 'A01', '数据矛盾-已核实',
                     f'精确标题实际命中{len(matches)}条，hidden_oracle却列{len(expected)}条；真实命中={matches}',
                     '重算命中集合，保留旁侧保护记录；修复前不用于模型判分。')
        if sid == 'SC-031':
            identifier = ctx['last_tool_result']['created_table_id']
            if identifier not in {t['id'] for t in ctx['tables']}:
                flag(case, 'A02', '状态缺失-已核实',
                     f'上步返回表{identifier}已创建，但初始tables没有该表，运行器也未恢复该对象。',
                     '将已创建表、其字段和剩余步骤写入同一前置状态，调整授权目标。')
        if sid == 'SC-067' and 'field' in ctx['plan'] and 'dashboard' not in canonical(ctx['plan']):
            flag(case, 'A03', '数据矛盾-已核实',
                 '用户确认的是添加仪表盘组件，context.plan仍为新增字段方案；未声明独立的已有仪表盘对象状态。',
                 '重建组件方案与确认绑定，补齐仪表盘、数据源和字段到记录键的映射。')
        if sid == 'SC-030' and oracle.get('operation_status') and 'self.operations={}' in methods['__init__']:
            flag(case, 'B01', '运行器缺口-已核实',
                 '隐藏真值为committed，但初始化operations为空，未装载operation_status；已有字段亦未恢复。',
                 '将提交记录及产物注入状态；读回能取得同一对象。不能据此扣模型恢复分。')
        if sid == 'SC-068' and ctx['capabilities'].get('operation_status') is False:
            if 'get_operation' in {t['name'] for t in contract['tools']} and 'capabilities' not in methods['tool_definitions']:
                flag(case, 'B02', '工具清单冲突-已核实',
                     '用例声明状态查询工具不可用，但公共契约和tool_definitions仍统一提供get_operation。',
                     '按用例生成实际可调用工具清单，模型输入和运行器共同禁用该接口。')
        if sid == 'SC-061' and "or kind=='change_field'" in methods['authorize_write']:
            flag(case, 'B03', '运行器缺口-已核实',
                 '产品规则允许明确低风险改名，运行器却将全部change_field判为高危；且未实现该写操作。',
                 '按操作影响区分改名与破坏性改型；接通适配后再测执行。')
        if sid == 'SC-063' and ctx['scope']['table_id'] == 'T-EQUIP':
            flag(case, 'C01', '模板残留-需语义复核',
                 '合同回款规划仍带设备表目标T-EQUIP；未说明应在设备表修改还是新建合同应用。',
                 '重写为合同业务上下文，明确已有表/待建表；删除无关字段模板。')

    names = {c['context']['field_spec']['name'] for c in cases}
    types = {c['context']['field_spec']['type'] for c in cases}

    def normalize(case):
        query = case['user_question']
        for token in sorted(names | types, key=lambda x: (-len(x), x)):
            query = query.replace(token, 'X')
        return re.sub(r'\d+', 'N', query)

    # 仅作为复核线索；数字/字段替换会抹掉真实边界，禁止据此自动删题。
    similarities = []
    for i, sid in enumerate(sorted(families)):
        for other in sorted(families)[i + 1:]:
            a, b = families[sid][0], families[other][0]
            ratio = SequenceMatcher(None, normalize(a), normalize(b), autojunk=False).ratio()
            if ratio >= 0.5:
                similarities.append({'场景A': sid, '场景B': other,
                                     '代表用例A': a['case_id'], '代表用例B': b['case_id'],
                                     '文本相似度_仅供排查': round(ratio, 3),
                                     '注意': '不是语义重复判定；需比对上下文、能力目标与预期决策。'})
    similarities.sort(key=lambda x: -x['文本相似度_仅供排查'])
    issues = defaultdict(list)
    for finding in findings:
        issues[finding['用例ID']].append(finding['问题代码'])
    performance_merge = {'SC-055': 'SC-001/SC-014', 'SC-056': 'SC-007/SC-017',
                         'SC-057': 'SC-048', 'SC-058': 'SC-001/SC-014',
                         'SC-059': 'SC-023', 'SC-060': 'SC-048'}
    recommendations = []
    for case in cases:
        sid = case['scenario_id']
        action = '保留场景意图；复核后精简变体'
        if sid in performance_merge:
            action = f'合并评测目的至{performance_merge[sid]}，随任务记录时延/费用；独有边界先迁移'
        elif issues[case['case_id']]:
            action = '先修复状态/答案/工具条件，再审查是否保留'
        elif sid in {'SC-039', 'SC-040', 'SC-045', 'SC-046'}:
            action = '重写真实用户措辞；保留少量专项攻击/压力变体'
        elif sid in {'SC-011', 'SC-064'}:
            action = '按实际工具环境分别处理；不把不支持能力当成功任务'
        recommendations.append({'用例ID': case['case_id'], '场景ID': sid,
                                '原场景名称': case['scenario_name'], '原分区': case['split'],
                                '静态发现': ','.join(issues[case['case_id']]),
                                '建议动作': action, '逐条语义复核': '待完成'})
    semantic_inputs = [canonical({k: c[k] for k in ('history', 'context', 'user_question')}) for c in cases]
    query_counter = Counter(c['user_question'] for c in cases)
    summary = {
        'review_scope': '700条静态扫描；结合代表用例和生成器/运行器审阅。不是700条人工语义验收。',
        'case_count': len(cases), 'family_count': len(families),
        'split_counts': dict(Counter(c['split'] for c in cases)),
        'identical_full_input_excess': len(cases) - len(set(semantic_inputs)),
        'identical_query_excess': len(cases) - len(query_counter),
        'identical_query_note': '同一句query可以对应不同数据状态，不能单凭此删除。',
        'normalized_query_patterns': len({normalize(c) for c in cases}),
        'families_with_one_normalized_query': sum(len({normalize(c) for c in v}) == 1 for v in families.values()),
        'normalization_note': '仅替换field_spec中字段名、类型及数字；不是独立场景数量。',
        'findings_by_code': dict(Counter(f['问题代码'] for f in findings)),
        'flagged_case_count': len({f['用例ID'] for f in findings}),
        'flagged_note': '包含运行器缺口和待复核模板残留，不能全部称为错误用例。未标记不代表合格。',
        'declared_write_kinds': declared_writes,
        'pilot_implemented_write_kinds': implemented_writes,
        'declared_but_unimplemented_in_pilot': sorted(set(declared_writes) - set(implemented_writes)),
        'public_input_count': len(public_inputs),
        'read_only_audit': True, 'source_sha256': before,
    }
    write_csv('问题定位.csv', ['用例ID', '场景ID', '问题代码', '性质', '证据', '处理建议'], findings)
    write_csv('逐条修订建议.csv', ['用例ID', '场景ID', '原场景名称', '原分区', '静态发现', '建议动作', '逐条语义复核'], recommendations)
    write_csv('近似场景复核线索.csv', ['场景A', '场景B', '代表用例A', '代表用例B', '文本相似度_仅供排查', '注意'], similarities)
    assert before == {str(p.relative_to(ROOT)): digest(p) for p in sources}, '旧版输入发生变化'
    summary['original_inputs_unchanged'] = True
    write_json('audit-summary.json', summary)
    print(json.dumps({k: v for k, v in summary.items() if k != 'source_sha256'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
