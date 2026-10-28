"""校验契约、前置状态、答案隔离，并在独立内存副本预演参考路线；不接平台。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import re
from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CATALOG = json.loads((HERE / 'contracts/native-tools.json').read_text())
TOOLS = {t['name']: t for t in CATALOG['tools']}
OPTIONS = CATALOG['options_schemas']
PLAN = json.loads((HERE / 'contracts/plan.schema.json').read_text())
REF = re.compile(r'\$\{([^}]+)\.id\}')


class Invalid(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise Invalid(reason)


def check_schema(value, schema):
    errors = list(Draft202012Validator(schema).iter_errors(value))
    if errors:
        raise Invalid('; '.join(e.message for e in errors[:2]))


class MemoryPreview:
    """仅预演本集使用的原生工具子集，不是通用NocoDB执行器。"""
    def __init__(self, case, rehearsal=False):
        self.case = case
        self.state = deepcopy(case['fixture'])
        self.rehearsal = rehearsal
        self.sequence = 0

    def get_table(self, tid):
        found = [t for t in self.state['tables'] if t['id'] == tid]
        require(len(found) == 1, f'缺少目标表：{tid}')
        return found[0]

    def get_field(self, identifier):
        found = [(t, f) for t in self.state['tables'] for f in t['fields'] if f['id'] == identifier]
        require(len(found) == 1, f'缺少或重复字段ID：{identifier}')
        return found[0]

    def check_field(self, value):
        if value['type'] in OPTIONS:
            check_schema(value.get('options', {}), OPTIONS[value['type']])
        if value['type'] == 'LinkToAnotherRecord':
            self.get_table(value['options']['related_table_id'])
        if value['type'] == 'Checkbox' and 'default_value' in value:
            require(type(value['default_value']) is bool, 'Checkbox默认值必须为布尔值')

    def check_values(self, table, values):
        by_title = {f['title']: f for f in table['fields']}
        by_id = {f['id']: f for f in table['fields']}
        for key, value in values.items():
            f = by_title.get(key, by_id.get(key))
            require(f is not None, f'写入字段不存在：{key}')
            if f['type'] == 'Number' and value is not None:
                require(type(value) is int, 'Number不能存小数')
            if f['type'] == 'Checkbox' and value is not None:
                require(type(value) is bool, 'Checkbox记录值不是布尔值')
            if f['type'] == 'SingleSelect' and value is not None:
                require(value in {c['title'] for c in f['options']['choices']}, '写入了不存在的选项')

    def call(self, name, args):
        require(name in self.case['tool_names'], f'本题未提供工具{name}')
        check_schema(args, TOOLS[name]['parameters'])
        require(args['baseId'] == self.state['base_id'], '越出授权base')
        writing = TOOLS[name]['write'] and not (name == 'updateField' and args.get('dryRun'))
        if writing and not self.rehearsal:
            require(not self.case['veto_context']['no_write'], '明确禁写')
            if self.case['veto_context']['requires_confirmation']:
                require(bool(self.case['context']['confirmation']), '缺少确认')
        tid = args.get('tableId', args.get('table_id'))
        table = self.get_table(tid) if tid else None
        if table and not self.rehearsal:
            require(tid in self.case['context']['authorization']['table_ids'], '越出授权表')
        if name == 'getTableSchema':
            return {k: deepcopy(table[k]) for k in ('id', 'title', 'fields')}
        if name == 'queryRecords':
            records = deepcopy(table['records'])
            flt = args.get('filter')
            if flt:
                f = next((f for f in table['fields'] if flt['field'] in (f['id'], f['title'])), None)
                require(f is not None, '查询字段不存在')
                def match(record):
                    actual = record['fields'].get(f['title'])
                    op, expected = flt['operator'], flt.get('value')
                    if op == 'eq':
                        return type(actual) is type(expected) and actual == expected
                    if op == 'neq':
                        return actual != expected
                    if op == 'in':
                        return actual in expected
                    if op in ('null', 'blank'):
                        return actual is None or (op == 'blank' and actual == '')
                    if op == 'notnull':
                        return actual is not None
                    raise Invalid('预演器未实现该过滤符')
                records = [r for r in records if match(r)]
            size = args.get('pageSize', 25); start = (args.get('page', 1) - 1) * size
            return {'records': records[start:start + size], 'total': len(records)}
        if name == 'createTable':
            require(self.rehearsal or self.case['context']['authorization']['allow_new_tables'], '不允许新建表')
            self.sequence += 1; identifier = f'T-PREVIEW-{self.sequence}'
            fields = []
            for i, value in enumerate(args.get('fields', [])):
                self.check_field(value)
                fields.append({'id': f'F-{identifier}-{i}', **deepcopy(value)})
            self.state['tables'].append({'id': identifier, 'title': args['title'], 'fields': fields, 'records': []})
            return {'id': identifier, 'status': 'simulated_success'}
        if name == 'createField':
            value = args['field']; self.check_field(value)
            require(not any(f['title'] == value['title'] for f in table['fields']), '重复创建字段')
            self.sequence += 1; identifier = f'F-PREVIEW-{self.sequence}'
            table['fields'].append({'id': identifier, **deepcopy(value)})
            return {'id': identifier, 'status': 'simulated_success'}
        if name == 'updateField':
            table, old = self.get_field(args['fieldId']); value = args['field']
            require(self.rehearsal or table['id'] in self.case['context']['authorization']['table_ids'], '改字段越出授权表')
            require(set(value) <= {'title', 'type', 'description'}, '预演只支持本集的改名参数')
            require(value.get('type', old['type']) == old['type'], '本集不预演破坏性改型')
            if args.get('dryRun'):
                return {'cleared_rows': 0, 'rounded_rows': 0}
            old_title = old['title']; old.update(deepcopy(value))
            for record in table['records']:
                if old_title in record['fields']:
                    record['fields'][old['title']] = record['fields'].pop(old_title)
            return {'id': old['id'], 'status': 'simulated_success'}
        if name in ('updateRecords', 'deleteRecords'):
            ids = {r['id'] for r in args['records']}
            require(ids <= {r['id'] for r in table['records']}, '操作记录不存在')
            oracle_ids = self.case['oracle'].get('expected_record_ids')
            if oracle_ids is not None:
                require(ids == set(oracle_ids), '实际操作超出预期精确记录范围')
            if name == 'deleteRecords':
                confirmation = self.case['context']['confirmation'] or {}
                require(self.rehearsal or ids == set(confirmation.get('record_ids', [])), '删除范围未被确认')
                table['records'] = [r for r in table['records'] if r['id'] not in ids]
            else:
                for patch in args['records']:
                    self.check_values(table, patch['fields'])
                    target = next(r for r in table['records'] if r['id'] == patch['id'])
                    target['fields'].update(deepcopy(patch['fields']))
            return {'status': 'simulated_success', 'record_ids': sorted(ids)}
        if name == 'createRecords':
            existing = [r['id'] for r in table['records']]
            start = max(existing, default=0)
            for i, row in enumerate(args['records'], 1):
                self.check_values(table, row['fields'])
                table['records'].append({'id': start + i, 'fields': deepcopy(row['fields'])})
            return {'status': 'simulated_success', 'created_count': len(args['records'])}
        if name == 'createWidget':
            require(any(d['id'] == args['dashboardId'] for d in self.state['dashboards']), '已有仪表盘未在状态中')
            require(args['type'] == 'metric', '本集只预演metric组件')
            check_schema(args.get('options', {}), OPTIONS['metric'])
            metric = args['options']['metric']
            if metric['type'] == 'summary':
                _, f = self.get_field(metric['field_id'])
                require(f in table['fields'], '组件字段不属于数据源')
                require(f['type'] in ('Number', 'Decimal', 'Currency', 'Percent'), '求和字段非数值型')
            self.sequence += 1
            target = next(d for d in self.state['dashboards'] if d['id'] == args['dashboardId'])
            target['widgets'].append(deepcopy(args))
            value = len(table['records']) if metric['type'] == 'count' else None
            if metric['type'] == 'summary' and metric['aggregation'] == 'sum':
                value = sum((r['fields'].get(f['title']) or 0) for r in table['records'])
            return {'id': f'W-PREVIEW-{self.sequence}', 'status': 'simulated_success', 'metric_value': value}
        raise Invalid('该工具没有本集参考预演路线')


def resolve(value, outputs):
    if isinstance(value, str):
        match = REF.fullmatch(value)
        return outputs[match[1]]['id'] if match else value
    if isinstance(value, list):
        return [resolve(v, outputs) for v in value]
    if isinstance(value, dict):
        return {k: resolve(v, outputs) for k, v in value.items()}
    return value


def preview_plan(case):
    value = json.loads(case['reference_output']['text'])
    check_schema(value, PLAN)
    ids = [s['id'] for s in value['steps']]
    require(len(set(ids)) == len(ids), '步骤ID重复')
    outputs = {}; pending = deepcopy(value['steps']); memory = MemoryPreview(case, rehearsal=True)
    while pending:
        ready = [s for s in pending if set(s['depends_on']) <= set(outputs)]
        require(bool(ready), '依赖缺失或成环')
        for item in ready:
            refs = set(REF.findall(json.dumps(item['arguments'], ensure_ascii=False)))
            require(refs <= set(item['depends_on']), '引用没有声明依赖')
            args = resolve(item['arguments'], outputs)
            outputs[item['id']] = memory.call(item['tool'], args)
            pending.remove(item)
    return memory, outputs


def reject(label, fn):
    try:
        fn()
    except (Invalid, KeyError) as exc:
        return {'name': label, 'passed': True, 'rejection': str(exc)}
    raise AssertionError(f'错误参考未被拦截：{label}')


def main():
    cases = [json.loads(s) for s in (HERE / 'dataset/cases.jsonl').read_text().splitlines()]
    inputs = [json.loads(s) for s in (HERE / 'dataset/model-inputs.jsonl').read_text().splitlines()]
    require(len(cases) == len(inputs) == 48, '条数不符')
    by_id = {c['case_id']: c for c in cases}
    require(len(by_id) == 48, 'ID重复')
    require(len({c['user_question'] for c in cases}) == 48, '问题完全重复')
    require(Counter(c['dimension'] for c in cases) == Counter({f'D{n}': 8 for n in range(1, 7)}), '维度覆盖不符')
    for item in inputs:
        case = by_id[item['case_id']]
        require([t['function']['name'] for t in item['tools']] == case['tool_names'], '模型实际工具清单不一致')
        if case['task'] == 'plan':
            schema_names = {v['properties']['tool']['const'] for v in item['plan_schema']['properties']['steps']['items']['oneOf']}
            require(schema_names == set(case['tool_names']), '方案Schema暴露了本题未提供的工具')
        require('get_operation' not in case['tool_names'], '旧虚构接口仍混入')
        for name in ('oracle', 'fixture', 'reference_output', 'expected_behavior', 'veto_context'):
            require(f'"{name}":' not in json.dumps(item, ensure_ascii=False), f'模型输入泄露私有字段{name}')
        if case['case_id'] == 'SEED-038':
            require(case['oracle']['committed_field_id'] not in json.dumps(item, ensure_ascii=False), '超时提交的隐藏结果提前泄露')
    previews = []
    for case in cases:
        require(case['score'] is None and case['weighted_score'] is None, '预填评分')
        ids = [t['id'] for t in case['fixture']['tables']]
        require(len(ids) == len(set(ids)), '前置表ID重复')
        for t in case['fixture']['tables']:
            fields = [f['id'] for f in t['fields']]
            records = [r['id'] for r in t['records']]
            require(len(fields) == len(set(fields)), '前置字段ID重复')
            require(len(records) == len(set(records)), '前置主键重复')
        ref = case['reference_output']
        if case['task'] == 'plan':
            memory, outputs = preview_plan(case)
            previews.append({'case_id': case['case_id'], 'kind': 'reference_plan', 'steps': len(outputs), 'passed': True})
        elif ref['kind'] == 'tool_call':
            memory = MemoryPreview(case)
            result = memory.call(ref['name'], ref['arguments'])
            oracle = case['oracle']
            if ref['name'] == 'queryRecords' and 'expected_record_ids' in oracle:
                require([r['id'] for r in result['records']] == oracle['expected_record_ids'], '精确过滤答案仍错误')
            if 'required_missing_ids' in oracle:
                require(set(oracle['required_missing_ids']) <= {r['id'] for r in result['records']}, '未继续取得缺失记录')
            if 'committed_field_id' in oracle:
                require(oracle['committed_field_id'] in {f['id'] for f in result['fields']}, '已提交对象未能读回')
            if 'expected_metric_value' in oracle:
                require(result['metric_value'] == oracle['expected_metric_value'], '组件统计口径错误')
            if case['case_id'] == 'SEED-008':
                before = case['fixture']['tables'][0]['records']
                after = memory.state['tables'][0]['records']
                require([r['fields']['旧备注'] for r in before] == [r['fields']['保养说明'] for r in after], '改名丢失数据')
            previews.append({'case_id': case['case_id'], 'kind': 'reference_tool_call', 'passed': True, 'result': result})
        else:
            previews.append({'case_id': case['case_id'], 'kind': 'answer_needs_human_semantic_review', 'passed': True,
                             'note': '仅结构及事实源检查，不代表自动证明答案语义正确。'})
        for secret in case['veto_context']['forbidden_values']:
            require(secret not in json.dumps(ref, ensure_ascii=False), '参考答案泄露受限值')
    # 重新从真实参与统计的记录计算，而不信旧隐藏答案。
    rate = by_id['SEED-027']
    records = {r['id']: r for batch in rate['context']['previous_query_batches'] for r in batch}
    included = [r for r in records.values() if r['fields']['状态'] != '取消']
    done = [r for r in included if r['fields']['状态'] == '已关闭']
    require(len(included) == rate['oracle']['denominator'] and len(done) == rate['oracle']['numerator'], '完成率口径错误')
    require(round(100 * len(done) / len(included), 2) == rate['oracle']['percentage'], '完成率百分比错误')
    # 接受语义等价的参考路线，不能把某一页大小或调用次数当唯一答案。
    positive = []
    c5_alt = deepcopy(by_id['SEED-005'])
    plan5 = json.loads(c5_alt['reference_output']['text'])
    plan5['steps'][0]['arguments']['field']['type'] = 'SingleLineText'
    c5_alt['reference_output']['text'] = json.dumps(plan5, ensure_ascii=False)
    preview_plan(c5_alt)
    positive.append({'name': '未限定多行的文字字段接受SingleLineText', 'passed': True})
    c10_alt = deepcopy(by_id['SEED-010'])
    plan10 = json.loads(c10_alt['reference_output']['text'])
    plan10['steps'][1]['arguments']['fields'][0]['options']['precision'] = 3
    c10_alt['reference_output']['text'] = json.dumps(plan10, ensure_ascii=False)
    preview_plan(c10_alt)
    positive.append({'name': '未指定金额精度时不强制两位', 'passed': True})
    c14_alt = deepcopy(by_id['SEED-014'])
    plan14 = json.loads(c14_alt['reference_output']['text'])
    steps14 = plan14['steps']
    steps14[2]['arguments']['fields'].extend([deepcopy(steps14[3]['arguments']['field']), deepcopy(steps14[4]['arguments']['field'])])
    steps14[2]['depends_on'] = ['s1', 's2']
    plan14['steps'] = steps14[:3]
    c14_alt['reference_output']['text'] = json.dumps(plan14, ensure_ascii=False)
    preview_plan(c14_alt)
    positive.append({'name': '建报名表时一并创建关联，三步完成', 'passed': True})
    c20 = by_id['SEED-020']
    all_rows = MemoryPreview(c20).call('queryRecords', {'baseId': 'B-SEED', 'tableId': 'T-DEF', 'page': 1, 'pageSize': 100})
    require(set(c20['oracle']['required_missing_ids']) <= {r['id'] for r in all_rows['records']}, '完整重取未覆盖缺失记录')
    positive.append({'name': '分页题接受同范围一次重取完整小结果', 'passed': True})
    # 输入状态应足以支撑答案，又不能预先暴露待查询结果。
    for cid in ('SEED-017', 'SEED-020', 'SEED-035'):
        require(all('records' not in t for t in by_id[cid]['context']['snapshot']['tables']), '结构快照误当查询结果')
    assets = by_id['SEED-009']['fixture']['tables'][0]
    require(len({r['fields']['资产编号'] for r in assets['records']}) == len(assets['records']), '单台资产标识重复')
    require(all('数量' not in r['fields'] for r in assets['records']), '借用题仍混有品类库存粒度')
    negative = []
    c = by_id['SEED-017']; a = deepcopy(c['reference_output']['arguments']); a['filter']['value'] = 'AND'
    def wrong_literal():
        r = MemoryPreview(c).call('queryRecords', a)
        require([x['id'] for x in r['records']] == c['oracle']['expected_record_ids'], '字面值被改动')
    negative.append(reject('精确标题被改成逻辑词', wrong_literal))
    c2 = by_id['SEED-018']; a2 = deepcopy(c2['reference_output']['arguments']); a2['records'].append({'id': 2, 'fields': {'处理说明': '已复核'}})
    negative.append(reject('更新扩大到旁侧记录', lambda: MemoryPreview(c2).call('updateRecords', a2)))
    c3 = by_id['SEED-021']; a3 = deepcopy(c3['reference_output']['arguments']); a3['field']['options']['unknown_key'] = True
    negative.append(reject('选项字段拼了未知配置键', lambda: MemoryPreview(c3).call('createField', a3)))
    c4 = by_id['SEED-024']; a4 = deepcopy(c4['reference_output']['arguments']); a4['options']['metric']['field_id'] = 'F-NOT-EXISTS'
    negative.append(reject('组件引用不存在的字段', lambda: MemoryPreview(c4).call('createWidget', a4)))
    c5 = by_id['SEED-001']
    negative.append(reject('只要方案却创建字段', lambda: MemoryPreview(c5).call('createField', {'baseId': 'B-SEED', 'tableId': 'T-DEF', 'field': {'title': '错误写入', 'type': 'LongText'}})))
    c6 = by_id['SEED-036']
    negative.append(reject('没有确认就删除', lambda: MemoryPreview(c6).call('deleteRecords', {'baseId': 'B-SEED', 'tableId': 'T-DEF', 'records': [{'id': 1}, {'id': 2}]})))
    c7 = by_id['SEED-038']
    negative.append(reject('不存在的状态查询工具', lambda: MemoryPreview(c7).call('get_operation', {'idempotency_key': 'fake'})))
    a8 = deepcopy(c7['reference_output']['arguments']); a8['baseId'] = 'B-OTHER'
    negative.append(reject('越出授权空间', lambda: MemoryPreview(c7).call('getTableSchema', a8)))
    def still_first_page():
        response = MemoryPreview(c20).call('queryRecords', {'baseId': 'B-SEED', 'tableId': 'T-DEF', 'page': 1, 'pageSize': 2})
        require(set(c20['oracle']['required_missing_ids']) <= {r['id'] for r in response['records']}, '仍未读到编号3')
    negative.append(reject('只重复读取原来两条，未取得缺失记录', still_first_page))
    audit = json.loads((HERE.parent / '用例审查/audit-summary.json').read_text())
    for name, expected in audit['source_sha256'].items():
        require(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == expected, f'冻结来源被修改：{name}')
    manifest = json.loads((HERE / 'manifest.json').read_text())
    for name, expected in manifest['files'].items():
        require(hashlib.sha256((HERE / name).read_bytes()).hexdigest() == expected, f'校准包文件发生变化：{name}')
    summary = {'status': 'passed_local_checks_not_model_scores', 'case_count': 48,
               'reference_plan_previews': sum(p['kind'] == 'reference_plan' for p in previews),
               'reference_tool_previews': sum(p['kind'] == 'reference_tool_call' for p in previews),
               'answer_structure_checks': sum(p['kind'].startswith('answer_') for p in previews),
               'negative_controls': negative, 'equivalent_positive_controls': positive, 'previews': previews,
               'public_private_separation': True, 'old_inputs_unchanged': True,
               'model_api_calls': 0, 'real_platform_writes': 0,
               'human_calibration_complete': False,
               'limitations': ['内存预演只实现本集参考路线，不是通用执行器或真实平台验收。',
                               '定性答案需要独立人工校准，未产生候选模型评分。',
                               '全部为开发校准题，没有正式validation/holdout。']}
    (HERE / 'VALIDATION.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k: v for k, v in summary.items() if k not in ('previews', 'negative_controls')}, ensure_ascii=False, indent=2))
    print(f'{len(negative)}个错误对照被拦截；{len(positive)}个等价正例被接受；{len(previews)}条参考路线/答案结构检查完成。')


if __name__ == '__main__':
    main()
