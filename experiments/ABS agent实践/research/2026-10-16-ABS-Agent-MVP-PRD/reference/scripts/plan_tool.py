#!/usr/bin/env python3
"""Offline contract reference only. Never connects to NocoDB or grants authority."""
import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def digest(plan):
    payload = {k: v for k, v in plan.items() if k != 'plan_hash'}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def shape(value, schema, path='$'):
    """Enforce only keywords used by the bundled schema; not a general JSON Schema engine."""
    errors = []
    kinds = schema.get('type', [])
    kinds = [kinds] if isinstance(kinds, str) else kinds
    checks = {'object': lambda v: isinstance(v, dict), 'array': lambda v: isinstance(v, list),
              'string': lambda v: isinstance(v, str), 'integer': lambda v: type(v) is int,
              'boolean': lambda v: type(v) is bool, 'null': lambda v: v is None}
    if kinds and not any(checks[k](value) for k in kinds):
        return [f'{path}: invalid type, expected {kinds}']
    if 'enum' in schema and value not in schema['enum']:
        errors.append(f'{path}: value outside enum')
    if isinstance(value, str):
        if len(value) < schema.get('minLength', 0): errors.append(f'{path}: empty string')
        if 'pattern' in schema and not re.search(schema['pattern'], value): errors.append(f'{path}: invalid pattern')
    if type(value) is int and value < schema.get('minimum', value): errors.append(f'{path}: below minimum')
    if isinstance(value, dict):
        props = schema.get('properties', {})
        for key in schema.get('required', []):
            if key not in value: errors.append(f'{path}/{key}: missing required key')
        for key, item in value.items():
            sub = props.get(key)
            if sub is None:
                extra = schema.get('additionalProperties', True)
                if extra is False: errors.append(f'{path}/{key}: unknown key')
                elif isinstance(extra, dict): errors.extend(shape(item, extra, f'{path}/{key}'))
            else: errors.extend(shape(item, sub, f'{path}/{key}'))
    if isinstance(value, list):
        for i, item in enumerate(value): errors.extend(shape(item, schema.get('items', {}), f'{path}/{i}'))
    return errors


def compile_steps(p):
    steps = []
    def add(kind, target, deps):
        key = f'{kind}:{target}'
        steps.append(dict(id=key, kind=kind, target_ref=target, depends_on=list(deps)))
        return key
    app = add('app', p['app']['ref'], [])
    table_steps = {t['ref']: add('table', t['ref'], [app]) for t in p['tables']}
    fields, options, relations = {}, {}, {}
    for t in p['tables']:
        for f in t['fields']:
            if f['type'] == 'link': continue
            fields[f['ref']] = add('field', f['ref'], [table_steps[t['ref']]])
            if f['type'] == 'single_select': options[f['ref']] = add('options', f['ref'], [fields[f['ref']]])
    for r in p['relations']:
        relations[r['ref']] = add('relation', r['ref'], [table_steps[r['from_table']], table_steps[r['to_table']]])
        fields[r['field_ref']] = relations[r['ref']]
    view_steps = []
    for v in p['views']:
        refs = [v['filter']['field_ref']] + [s['field_ref'] for s in v['sorts']]
        deps = [table_steps[v['table_ref']]] + [fields[r] for r in refs] + [options[r] for r in refs if r in options]
        view_steps.append(add('view', v['ref'], sorted(set(deps))))
    record_steps = {}
    for t in p['tables']:
        deps = [table_steps[t['ref']]] + [fields[f['ref']] for f in t['fields']]
        deps += [options[f['ref']] for f in t['fields'] if f['ref'] in options]
        deps += [f"records:{r['to_table']}" for r in p['relations'] if r['from_table'] == t['ref']]
        record_steps[t['ref']] = add('records', t['ref'], sorted(set(deps)))
    add('verify', p['app']['ref'], [s['id'] for s in steps])
    return steps


def validate(p, check_hash=True):
    schema = json.loads((ROOT / 'schemas/app-plan.schema.json').read_text())
    errors = shape(p, schema)
    if errors: return errors
    def need(condition, message):
        if not condition: errors.append(message)
    def unique(items, label): need(len(items) == len(set(items)), f'{label}: duplicate ref')
    tables = {t['ref']: t for t in p['tables']}
    unique([t['ref'] for t in p['tables']], 'tables')
    all_refs = [p['app']['ref']] + list(tables)
    fields, owners = {}, {}
    for t in p['tables']:
        for f in t['fields']:
            all_refs.append(f['ref']); fields[f['ref']] = f; owners[f['ref']] = t['ref']
            opts = [o['ref'] for o in f['options']]
            all_refs.extend(opts)
            unique([o['label'] for o in f['options']], f['ref'] + '/labels')
            need(bool(opts) if f['type'] == 'single_select' else not opts, f"{f['ref']}: options/type mismatch")
            need((f['relation_ref'] is not None) == (f['type'] == 'link'), f"{f['ref']}: relation/type mismatch")
    unique([d['id'] for d in p['decisions']], 'decisions')
    expected_decisions = {'objects','status','pending','sorting','dates','relation'}
    need({d['id'] for d in p['decisions']} == expected_decisions, 'six decision IDs required')
    need(all(d['confirmed'] for d in p['decisions']), 'decisions: unconfirmed decision')
    need(len(tables) == 2 and all(len(t['fields']) <= 12 for t in p['tables']), 'MVP supports two tables, <=12 fields each')
    need(len(p['relations']) == 1 and 1 <= len(p['views']) <= 3, 'MVP relation/view count invalid')
    relations = {r['ref']: r for r in p['relations']}
    for r in p['relations']:
        all_refs.append(r['ref'])
        need(r['from_table'] in tables and r['to_table'] in tables, f"{r['ref']}: unknown table")
        f = fields.get(r['field_ref'])
        need(bool(f) and f['type'] == 'link' and f['relation_ref'] == r['ref'] and owners[f['ref']] == r['from_table'], f"{r['ref']}: invalid link field")
        if f: need(f['required'] == (not r['nullable']), f"{r['ref']}: required/nullable conflict")
    for f in fields.values():
        if f['type'] == 'link': need(f['relation_ref'] in relations, f"{f['ref']}: missing relation")
    for v in p['views']:
        all_refs.append(v['ref'])
        need(v['table_ref'] in tables, f"{v['ref']}: unknown table")
        refs = [v['filter']['field_ref']] + [s['field_ref'] for s in v['sorts']]
        need(all(owners.get(r) == v['table_ref'] for r in refs), f"{v['ref']}: cross-table or unknown field")
        f = fields.get(v['filter']['field_ref'], {})
        need(f.get('type') == 'single_select', f"{v['ref']}: filter must target single_select")
        known = {o['ref'] for o in f.get('options', [])}
        need(bool(v['filter']['values']) and set(v['filter']['values']) <= known, f"{v['ref']}: invalid filter options")
        for sort in v['sorts']:
            f = fields.get(sort['field_ref'], {})
            opts = [o['ref'] for o in f.get('options', [])]
            need(set(sort['option_order']) == set(opts) and len(sort['option_order']) == len(opts), f"{v['ref']}: incomplete option order")
    rows = {r['ref']: r for r in p['sample_data']}
    need(len(rows) == 7, 'MVP requires seven sample rows')
    counts = sorted(sum(r['table_ref'] == t for r in rows.values()) for t in tables)
    need(counts == [2, 5], 'MVP sample counts must be 2+5')
    for r in p['sample_data']:
        all_refs.append(r['ref'])
        need(r['table_ref'] in tables, f"{r['ref']}: unknown table")
        allowed = {f['ref']: f for f in tables.get(r['table_ref'], {}).get('fields', [])}
        need(set(r['values']) <= set(allowed), f"{r['ref']}: unknown or foreign field")
        for ref, f in allowed.items():
            val = r['values'].get(ref)
            if val is None:
                need(not f['required'], f"{r['ref']}/{ref}: required value missing"); continue
            need(isinstance(val, str), f"{r['ref']}/{ref}: value must be string")
            if not isinstance(val, str): continue
            if f['type'] == 'single_select': need(val in {o['ref'] for o in f['options']}, f'{r["ref"]}/{ref}: illegal enum')
            if f['type'] == 'link':
                rel = relations.get(f['relation_ref'], {})
                need(val in rows and rows[val]['table_ref'] == rel.get('to_table'), f'{r["ref"]}/{ref}: invalid row link')
            if f['type'] in ('date', 'datetime'):
                try:
                    if f['type'] == 'date':
                        need(bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}', val)), f'{ref}: date precision invalid')
                        dt.date.fromisoformat(val)
                    else:
                        parsed = dt.datetime.fromisoformat(val)
                        need(parsed.tzinfo is not None and 'T' in val, f'{ref}: explicit timezone required')
                except ValueError: errors.append(f'{ref}: invalid calendar date/time')
    all_refs += [a['ref'] for a in p['assertions']]
    unique(all_refs, 'resource refs')
    need(any(a['kind'] == 'metadata' for a in p['assertions']) and any(a['kind'] == 'behavior' for a in p['assertions']), 'metadata and behavior assertions required')
    steps = {s['id']: s for s in p['steps']}
    unique([s['id'] for s in p['steps']], 'steps')
    need(bool(steps), 'steps must not be empty')
    for s in p['steps']:
        need(all(dep in steps for dep in s['depends_on']), f"{s['id']}: missing dependency")
    done = set()
    while True:
        ready = {key for key, s in steps.items() if key not in done and set(s['depends_on']) <= done}
        if not ready: break
        done |= ready
    need(len(done) == len(steps), 'steps: cycle or unresolved dependencies')
    if not errors:
        need(p['steps'] == compile_steps(p), 'steps must match the complete deterministic MVP operation template')
    if check_hash: need(p['plan_hash'] == digest(p), 'plan_hash mismatch')
    return errors


def safe(text):
    return str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('|', '&#124;').replace('`', '&#96;').replace('\n', ' ')


def render(p):
    out = ['# ' + safe(p['app']['name']), '', '> 离线示范方案；能力快照为合成值，不授予执行权限。', '',
           f"版本：{p['plan_version']} · source_plan_hash：{p['plan_hash']}", '', '## 任务范围', '',
           '新建一个容器、两张业务表、一组关系、待处理视图和2+5条合成样例。', '', '## 已确认决策（示范答案）', '']
    for d in p['decisions']: out.append(f"- {safe(d['id'])}：{safe(d['value'])}")
    for t in p['tables']:
        out += ['', '## ' + safe(t['name']) + ' · ' + safe(t['ref']), '', '| 字段 ref | 名称 | 类型 | 必填 | 枚举 |', '| --- | --- | --- | --- | --- |']
        for f in t['fields']:
            opts = '、'.join(o['label'] for o in f['options']) or '—'
            out.append('| ' + ' | '.join(safe(x) for x in [f['ref'], f['name'], f['type'], str(f['required']), opts]) + ' |')
    out += ['', '## 关系', '']
    for r in p['relations']: out.append(f"- {safe(r['ref'])}：{safe(r['from_table'])} → {safe(r['to_table'])}；many_to_one；nullable={r['nullable']}；on_delete={safe(r['on_delete'])}；反向 {safe(r['reverse_name'])}")
    out += ['', '## 视图', '']
    for v in p['views']:
        out += ['### ' + safe(v['name']) + ' · ' + safe(v['ref']), '', '- 筛选：' + safe(json.dumps(v['filter'], ensure_ascii=False)), '- 排序：' + safe(json.dumps(v['sorts'], ensure_ascii=False))]
    out += ['', '## 示例数据', '', '| 记录 ref | 表 | 合成值 |', '| --- | --- | --- |']
    for r in p['sample_data']: out.append('| ' + ' | '.join(safe(x) for x in [r['ref'], r['table_ref'], json.dumps(r['values'], ensure_ascii=False)]) + ' |')
    out += ['', '## 验收标准', '']
    for a in p['assertions']: out.append(f"- {safe(a['ref'])}（{safe(a['kind'])}）：{safe(a['description'])}")
    out += ['', '## 能力限制与执行影响', '', '能力快照为虚构；真实实例须验证字段、关系约束、枚举排序、日期展示和并发保护。创建准确性必须通过真实回读；业务质量由人工审阅。', '', '确认与授权由服务签发；本 Markdown 和 JSON 不构成执行授权。', '']
    return '\n'.join(out)


def read(path): return json.loads(Path(path).read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['compile', 'check', 'render', 'schedule'])
    parser.add_argument('--input', required=True)
    parser.add_argument('--output')
    parser.add_argument('--state', help='offline schedule state JSON only')
    args = parser.parse_args()
    try:
        plan = read(args.input)
        if args.command == 'compile':
            # Validate the structure before indexing compiler inputs.
            schema = read(ROOT / 'schemas/app-plan.schema.json')
            errors = shape(plan, schema)
            if errors: raise ValueError('\n'.join(errors))
            plan['steps'] = compile_steps(plan)
            plan['plan_hash'] = digest(plan)
        errors = validate(plan)
        if errors: raise ValueError('\n'.join(errors))
        if args.command == 'render': result = render(plan)
        elif args.command == 'schedule':
            state = read(args.state) if args.state else {'stop_requested': False, 'steps': {}}
            valid_states = {'PENDING','READY','RUNNING','SUCCEEDED','FAILED','UNKNOWN','SKIPPED'}
            if type(state.get('stop_requested')) is not bool or not isinstance(state.get('steps'), dict): raise ValueError('invalid offline state')
            ids = {s['id'] for s in plan['steps']}
            if not set(state['steps']) <= ids or any(s not in valid_states for s in state['steps'].values()): raise ValueError('unknown step/state')
            ready = [] if state['stop_requested'] else [s['id'] for s in plan['steps'] if state['steps'].get(s['id'], 'PENDING') in ('PENDING','READY') and all(state['steps'].get(d) == 'SUCCEEDED' for d in s['depends_on'])]
            result = dict(offline_only=True, ready_steps=ready, note='No authorization, lease, external state or platform checks; never dispatch writes from this demo.')
        elif args.command == 'check': result = dict(valid=True, plan_hash=plan['plan_hash'], step_count=len(plan['steps']), offline_only=True)
        else: result = plan
        output = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False, indent=2) + '\n'
        if args.output: Path(args.output).write_text(output)
        else: print(output)
        return 0
    except (ValueError, KeyError, TypeError, OSError) as exc:
        print(json.dumps({'code': 'PLAN_INVALID', 'message': str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__': sys.exit(main())
