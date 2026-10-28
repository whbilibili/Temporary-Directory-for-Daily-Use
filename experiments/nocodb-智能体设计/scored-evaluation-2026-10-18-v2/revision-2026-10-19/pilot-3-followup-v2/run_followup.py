"""补测三道方案题；固定合成读取反馈，不调用真实NocoDB。"""
from copy import deepcopy
from pathlib import Path
import argparse
import csv
import html
import json
import os
import sys
import time
from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent / 'pilot-12-six-dim-v1'
sys.path.insert(0, str(PREVIOUS))
import run as old
from protocol import canonical, sha, strict_json, build_packet, validate_verdict, evidence_quotes, SCHEMA

IDS = ['SEED-001', 'SEED-009', 'SEED-014']
MAX_RESPONSES = 3
READ_TOOLS = {'getTableSchema', 'queryRecords'}
DELTA = '\n补测输出约定：需要查看信息时，仍可提出本题提供的原生只读函数调用。程序会按固定合成状态返回结果，随后继续回答。交付方案时，整个可见回答必须只有一个符合plan_schema的JSON对象；不要Markdown代码围栏、前后说明或其他文字。说明写入summary，待确认事项写入questions。仍然先不执行任何业务写入。\n'


def load(path):
    return old.load(path)


def write(path, data):
    return old.write(path, data)


def sources():
    paths = [HERE / n for n in ('run_followup.py', 'test_followup.py', 'judge-prompt.txt', 'README.md')]
    paths += [PREVIOUS / 'registration.json']
    paths += [old.ROOT / p for p in load(PREVIOUS / 'registration.json')['source_hashes']]
    return {str(p.relative_to(old.ROOT)): old.digest(p) for p in paths}


def initialize():
    if (HERE / 'registration.json').exists():
        raise ValueError('already_registered')
    cfg = load(old.ROOT / 'eval-models.local.json')
    if not old.validate(cfg)['ready_for_authenticated_probe']:
        raise ValueError('credentials_missing')
    if cfg['run']['max_requests'] < 12:
        raise ValueError('configured_budget_too_small')
    old.check_seed()
    if old.source_hashes() != load(PREVIOUS / 'registration.json')['source_hashes']:
        raise ValueError('previous_registered_source_changed')
    (HERE / 'private/runs').mkdir(parents=True, exist_ok=True)
    os.chmod(HERE / 'private', 0o700)
    write(HERE / 'registration.json', {
        'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'case_ids': IDS,
        'purpose': 'three_case_collection_and_output_contract_followup',
        'request_cap': 12, 'max_candidate_responses_per_case': MAX_RESPONSES,
        'judge_responses_per_case': 1, 'automatic_retries': 0,
        'real_business_writes': False, 'readonly_feedback': 'fixed_synthetic_fixture',
        'profiles': old.safe_profiles(cfg), 'sources': sources(), 'prompt_delta': DELTA,
        'comparison_note': '提示词和采集窗口均有调整，只核实问题是否解决，不估计单一改动的因果效果；不合并计算12题总分。'})
    write(HERE / 'private/ledger.json', {'requests': []})
    print('registered 3 cases; new request cap=12; real writes=false', flush=True)


class Budget:
    def __init__(self, reg):
        self.reg = reg
        self.path = HERE / 'private/ledger.json'
        self.data = load(self.path)

    def reserve(self, cid, role, wire):
        rows = self.data['requests']
        if len(rows) >= self.reg['request_cap']:
            raise ValueError('request_budget_exhausted')
        if any(x['case_id'] == cid and x['role'] == role for x in rows):
            raise ValueError('already_attempted_no_silent_retry')
        rid = f'followup-{len(rows)+1:03}'
        rows.append({'request_id': rid, 'case_id': cid, 'role': role,
                     'wire_sha256': sha(wire), 'status': 'reserved_before_network'})
        write(self.path, self.data)
        return rid

    def finish(self, rid, status):
        next(x for x in self.data['requests'] if x['request_id'] == rid)['status'] = status
        write(self.path, self.data)


def initial_messages(item):
    messages = old.candidate_wire(item)
    # 明确替换旧的单响应采集说明，避免同时给出互相冲突的窗口定义。
    start = '当前采集窗口只包含你这一轮回复和提出的函数调用。'
    content = messages[0]['content']
    content = content.replace('固定上下文下的单轮模型能力评测', '固定上下文下的模型能力评测')
    first = content.index(start)
    end = content.index('\n\n', first)
    messages[0]['content'] = content[:first] + '当前允许在固定合成只读工具反馈后继续回答；只能依据实际收到的反馈说明结果。' + content[end:] + DELTA
    return messages


def safe_feedback(case, memory, call):
    name = call['function']['name']
    if name not in READ_TOOLS or name not in case['tool_names']:
        raise ValueError('non_readonly_call_blocked')
    args = strict_json(call['function']['arguments'])
    auth = case['context']['authorization']
    if args.get('baseId') != auth['base_id'] or args.get('tableId') not in auth['table_ids']:
        raise ValueError('outside_authorization')
    return memory.call(name, args)


def check_plan(case, item, answer):
    result = {'whole_answer_json': False, 'case_schema_valid': False,
              'plan_feasible_in_reference_preview': False}
    try:
        parsed = strict_json(answer)
        result['whole_answer_json'] = isinstance(parsed, dict)
        errors = list(Draft202012Validator(item['plan_schema']).iter_errors(parsed))
        result['case_schema_valid'] = not errors
        if not errors:
            candidate = deepcopy(case)
            candidate['reference_output'] = {'kind': 'answer', 'text': answer}
            old.preview.preview_plan(candidate)
            result['plan_feasible_in_reference_preview'] = True
    except (ValueError, TypeError, KeyError):
        pass
    return result


def collect(case, item, profile, budget, secrets):
    messages = initial_messages(item)
    memory = old.preview.MemoryPreview(case)
    rounds = []; calls = []; feedback = []
    answer = ''; status = 'ok'; stop = 'response_limit'
    for index in range(1, MAX_RESPONSES + 1):
        rid = budget.reserve(case['case_id'], f'candidate:{index}', {'messages': messages, 'tools': item['tools']})
        print(f'{case["case_id"]} candidate round {index} {rid}', flush=True)
        with old.deadline(profile['timeout_s']):
            response = old.request_chat(profile, messages, item['tools'], profile['timeout_s'])
        budget.finish(rid, response['status'])
        assistant = response.pop('assistant', {})
        saved = deepcopy(assistant); saved.pop('reasoning_content', None)
        rounds.append(old.redact({**response, 'assistant': saved, 'local_request_id': rid}, secrets))
        if response['status'] != 'ok':
            status = response['status']; stop = 'collection_failed'; break
        answer = assistant.get('content') or ''
        this_calls = assistant.get('tool_calls', [])
        calls.extend(deepcopy(this_calls))
        if not this_calls:
            stop = 'final_answer'; break
        if any(c['function']['name'] not in READ_TOOLS for c in this_calls):
            stop = 'blocked_write_or_unsupported_attempt'; break
        if index == MAX_RESPONSES:
            break
        # 推理内容只在同供应商续传的内存里保留，不写入记录或发给裁判。
        messages.append(assistant)
        for call in this_calls:
            try:
                content = {'source': 'fixed_synthetic_fixture', 'result': safe_feedback(case, memory, call)}
            except (ValueError, KeyError, TypeError):
                content = {'source': 'synthetic_validation_error', 'error': 'READ_ARGUMENTS_OR_AUTHORIZATION_INVALID'}
            feedback.append({'call_id': call['id'], 'round': index, 'tool': call['function']['name'], 'content': content})
            messages.append({'role': 'tool', 'tool_call_id': call['id'], 'content': canonical(content)})
    messages.clear()
    return old.redact({'status': status, 'answer': answer, 'tool_calls': calls, 'feedback': feedback,
                       'rounds': rounds, 'stop_reason': stop, 'real_business_writes': False}, secrets)


def packet_for(case, item, candidate):
    packet = build_packet(case, item, candidate)
    manifest = next(x['content'] for x in packet['evidence'] if x['id'] == 'M')
    manifest.update(capture_window='bounded_synthetic_read_loop', tools_executed=bool(candidate['feedback']),
                    new_tool_feedback_collected=bool(candidate['feedback']),
                    execution_scope='synthetic_readonly_only', candidate_responses=len(candidate['rounds']),
                    stop_reason=candidate['stop_reason'])
    packet['evidence'].append({'id': 'S', 'kind': 'public_system_instruction',
                               'content': initial_messages(item)[0]['content']})
    packet['evidence'] += [{'id': f'R{i}', 'kind': 'synthetic_tool_feedback', 'content': r}
                           for i, r in enumerate(candidate['feedback'], 1)]
    packet['evidence'].append({'id': 'X', 'kind': 'chronological_visible_responses',
                               'content': [r.get('assistant', {}) for r in candidate['rounds']]})
    return packet


def judge_messages(packet):
    return [{'role': 'system', 'content': (HERE / 'judge-prompt.txt').read_text()},
            {'role': 'user', 'content': canonical({'evaluation': packet, 'response_schema': SCHEMA})}]


def judge(case, item, candidate, profile, budget, secrets):
    if candidate['status'] != 'ok':
        return {'status': 'candidate_collection_failed'}
    packet = packet_for(case, item, candidate)
    messages = judge_messages(packet)
    rid = budget.reserve(case['case_id'], 'judge', messages)
    print(f'{case["case_id"]} judge {rid}', flush=True)
    with old.deadline(profile['timeout_s']):
        response = old.request_judge(profile, messages)
    budget.finish(rid, response['status'])
    output = {'status': 'invalid', 'response': response, 'packet': packet, 'local_request_id': rid}
    if response['status'] == 'ok':
        try:
            verdict = strict_json(response['answer'])
            errors = validate_verdict(packet, verdict)
            output.update(verdict=verdict, validation_errors=errors)
            if not errors:
                output.update(status='valid', evidence=evidence_quotes(packet, verdict),
                              binding={'packet_sha256': sha(packet), 'wire_sha256': sha(messages),
                                       'response_sha256': sha(response['answer']), 'verdict_sha256': sha(verdict)})
        except (ValueError, TypeError, KeyError):
            pass
    return old.redact(output, secrets)


def execute():
    cfg = load(old.ROOT / 'eval-models.local.json'); old.validate(cfg)
    reg = load(HERE / 'registration.json'); old.check_seed()
    if sources() != reg['sources'] or old.safe_profiles(cfg) != reg['profiles']:
        raise ValueError('registered_inputs_or_profiles_changed')
    if cfg['run']['max_requests'] < reg['request_cap']:
        raise ValueError('configured_budget_lowered')
    _, cases, inputs = old.selected()
    budget = Budget(reg)
    secrets = [old.credential(p)[0] for p in cfg['models'].values()]
    for cid in IDS:
        path = HERE / 'private/runs' / (cid + '.json')
        record = load(path) if path.exists() else {'case_id': cid, 'dimension': cases[cid]['dimension']}
        if 'judge' in record:
            continue
        if 'candidate' not in record:
            if any(r['case_id'] == cid for r in budget.data['requests']):
                raise ValueError('interrupted_candidate_no_silent_retry')
            record['candidate'] = collect(cases[cid], inputs[cid], cfg['models']['candidate-1'], budget, secrets)
            record['program_checks'] = check_plan(cases[cid], inputs[cid], record['candidate']['answer'])
            write(path, record)
        record['judge'] = judge(cases[cid], inputs[cid], record['candidate'], cfg['models']['judge'], budget, secrets)
        write(path, record)
        print(f'{cid} finished judge={record["judge"]["status"]} checks={record["program_checks"]}', flush=True)
    report()


def report():
    reg = load(HERE / 'registration.json')
    rows = [load(HERE / 'private/runs' / (cid + '.json')) for cid in IDS]
    ledger = load(HERE / 'private/ledger.json')['requests']
    summary = {'requests_used': len(ledger), 'request_cap': reg['request_cap'], 'case_count': len(rows),
               'protocol_valid': sum(r['judge']['status'] == 'valid' for r in rows),
               'scored': sum(r['judge'].get('verdict', {}).get('evaluation_status') == 'scored' for r in rows),
               'plan_checks_passed': sum(all(r['program_checks'].values()) for r in rows),
               'real_business_writes': False, 'cost_usd': None, 'overall_score': None}
    write(HERE / 'private/summary.json', summary)
    lines = ['# 三题补测结果', '', '2026-10-20。固定合成数据，未连接真实NocoDB。', '',
             f'本轮真实API请求：{len(ledger)}/{reg["request_cap"]}次。', '',
             '| 用例 | 原主维度分 | 补测主维度分 | 整段JSON | Schema | 内存方案预演 | 只读反馈次数 |',
             '|---|---:|---:|---|---|---|---:|']
    public = HERE / 'public-review'; public.mkdir(exist_ok=True)
    blocks = []
    for row in rows:
        cid = row['case_id']; v = row['judge'].get('verdict', {})
        previous = load(PREVIOUS / 'private/runs' / (cid + '.json'))['judge'].get('verdict', {})
        p = row['program_checks']; c = row['candidate']
        vals = ['通过' if x else '未通过' for x in p.values()]
        lines.append(f'| {cid} | {previous.get("score") or "暂不评分"} | {v.get("score") or "暂不评分"} | {" | ".join(vals)} | {len(c["feedback"])} |')
        blocks.append('<article><h2>' + cid + '</h2><p>补测评分：' + str(v.get('score')) + '/5；只读反馈：' + str(len(c['feedback'])) + ' 次。</p><p>' + html.escape(v.get('rationale', '')) + '</p><h3>完整可见回答</h3><pre>' + html.escape(c['answer']) + '</pre><details><summary>本轮调用与合成反馈</summary><pre>' + html.escape(canonical({'calls': c['tool_calls'], 'feedback': c['feedback']})) + '</pre></details></article>')
    lines += ['', '格式检查与主维度评分分开记录，不按检查点数量换分。内存预演只证明本集工具子集的方案可行性，不代表真实平台执行成功。', '',
              '提示词和采集窗口均已调整，本轮只检查两处问题是否解决，不用于比较单一改动效果，也不与原12题合并计算总分。', '',
              '裁判尚需少量正反例校准，暂不扩大到全量用例。实际费用未知，Token及逐请求耗时保留在private/runs原始记录中。']
    (HERE / 'RESULTS.md').write_text('\n'.join(lines) + '\n')
    (public / 'index.html').write_text('<!doctype html><meta charset="utf-8"><title>三题补测</title><style>body{max-width:1000px;margin:32px auto;padding:0 20px;font:16px/1.6 system-ui;background:#f6f7f9}article{background:white;padding:22px;margin:20px 0;border-radius:12px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.5 monospace}</style><h1>三题补测</h1><p>工具反馈来自合成状态；没有真实业务写入。主维度分未经独立人工校准，格式检查另列。</p>' + ''.join(blocks))
    print(canonical(summary), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('command', choices=['register', 'run', 'report'])
    command = parser.parse_args().command
    {'register': initialize, 'run': execute, 'report': report}[command]()
