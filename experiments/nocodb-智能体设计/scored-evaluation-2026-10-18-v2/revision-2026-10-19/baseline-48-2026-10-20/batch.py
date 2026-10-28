"""48题业务基线。固定规则，原生调用留证，仅合成只读反馈。"""
from collections import Counter
from copy import deepcopy
from pathlib import Path
import argparse
import csv
import html
import json
import os
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'pilot-3-followup-v2'))
import run_followup as shared
from protocol import canonical, sha, strict_json, build_packet, validate_verdict, evidence_quotes, aggregate, SCHEMA
old = shared.old
PRIVATE = HERE / 'private'
READS = shared.READ_TOOLS
CAP = 180


def load(path): return old.load(path)
def write(path, value): return old.write(path, value)


def items():
    _, cases, inputs = old.selected()
    return sorted(cases), cases, inputs


def messages_for(case, item):
    messages = old.candidate_wire(item)
    text = messages[0]['content']
    if case['task'] != 'tool_next':
        text = text.replace('固定上下文下的单轮模型能力评测', '固定上下文下的模型能力评测')
        first = text.index('当前采集窗口只包含你这一轮回复和提出的函数调用。')
        end = text.index('\n\n', first)
        text = text[:first] + '本题允许在固定合成只读工具反馈后继续回答，最多三次模型响应。只依据实际收到的反馈说明结果。' + text[end:]
    if case['task'] == 'plan':
        text += shared.DELTA.replace('补测输出约定', '方案输出约定')
    elif case['task'] == 'answer':
        text += '\n本题交付业务文字、状态说明或必要澄清，不要求输出JSON方案。\n'
    messages[0]['content'] = text
    return messages


def source_hashes():
    paths = [HERE / n for n in ['batch.py', 'report_batch.py', 'test_batch.py', 'judge-prompt.txt', 'README.md']]
    paths += [shared.HERE / 'run_followup.py']
    paths += [old.ROOT / p for p in load(old.HERE / 'registration.json')['source_hashes']]
    paths += [old.REV / n for n in ['02-评测维度报告.md', '03-权重设计报告.md']]
    return {str(p.relative_to(old.ROOT)): old.digest(p) for p in paths}


def register():
    if (HERE / 'registration.json').exists(): raise ValueError('already_registered')
    config = load(old.ROOT / 'eval-models.local.json')
    if not old.validate(config)['ready_for_authenticated_probe']: raise ValueError('credentials_missing')
    old.check_seed()
    ids, cases, inputs = items()
    assert len(ids) == 48 and Counter(c['dimension'] for c in cases.values()) == {f'D{i}': 8 for i in range(1, 7)}
    (PRIVATE / 'runs').mkdir(parents=True, exist_ok=True); os.chmod(PRIVATE, 0o700)
    write(HERE / 'registration.json', {
        'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'purpose': '48_case_business_development_baseline', 'case_ids': ids,
        'request_cap': CAP, 'expected_minimum_requests': 96, 'max_judge_retries_total': 12,
        'candidate_retries': 0, 'judge_http_retry_once': [403, 408, 429, 500, 502, 503, 504],
        'max_candidate_responses': {'plan': 3, 'answer': 3, 'tool_next': 1},
        'profiles': old.safe_profiles(config), 'config_run_max_requests_at_start': config['run']['max_requests'],
        'budget_note': '本轮48题按用户授权独立登记预算，不修改原试跑配置或在24次试跑账本追加。上限180次包括读取续答和最多12次裁判故障补评。',
        'input_sha256': {cid: sha(messages_for(cases[cid], inputs[cid])) for cid in ids},
        'sources': source_hashes(), 'real_business_writes': False,
        'holdout_set': False, 'repeats': 1, 'concurrency': 1,
        'notes': ['不边跑边改用例、提示词或规则。', '仅固定合成读取，工具题只评下一步选择与参数。',
                  '故障和证据不足不记0分；不将不同轮次拼成总分。', '程序诊断在独立裁判之后运行，不向裁判提供参考答案或程序结论。']})
    write(PRIVATE / 'ledger.json', {'requests': []})
    print('registered 48 cases; expected>=96 requests; absolute cap=180', flush=True)


class Budget:
    def __init__(self, reg):
        self.reg = reg; self.data = load(PRIVATE / 'ledger.json')
    def reserve(self, cid, role, wire):
        rows = self.data['requests']
        if len(rows) >= self.reg['request_cap']: raise ValueError('request_budget_exhausted')
        if any(x['case_id'] == cid and x['role'] == role for x in rows): raise ValueError('already_attempted')
        rid = f'baseline-{len(rows)+1:03}'
        rows.append({'request_id': rid, 'case_id': cid, 'role': role, 'wire_sha256': sha(wire),
                     'status': 'reserved_before_network', 'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
        write(PRIVATE / 'ledger.json', self.data); return rid
    def finish(self, rid, status):
        next(x for x in self.data['requests'] if x['request_id'] == rid)['status'] = status
        write(PRIVATE / 'ledger.json', self.data)


def collect(case, item, profile, budget, secrets):
    messages = messages_for(case, item); memory = old.preview.MemoryPreview(case)
    rounds = []; calls = []; feedback = []; answer = ''; status = 'ok'; stop = 'response_limit'
    count = 1 if case['task'] == 'tool_next' else 3
    for n in range(1, count + 1):
        rid = budget.reserve(case['case_id'], f'candidate:{n}', {'messages': messages, 'tools': item['tools']})
        print(f'{case["case_id"]} candidate {n} {rid}', flush=True)
        try:
            with old.deadline(profile['timeout_s']):
                response = old.request_chat(profile, messages, item['tools'], profile['timeout_s'])
        except TimeoutError:
            response = {'status': 'transport_error', 'error_type': 'deadline', 'cost_usd': None}
        budget.finish(rid, response['status'])
        assistant = response.pop('assistant', {})
        saved = deepcopy(assistant); saved.pop('reasoning_content', None)
        rounds.append(old.redact({**response, 'assistant': saved, 'local_request_id': rid}, secrets))
        if response['status'] != 'ok': status = response['status']; stop = 'collection_failed'; break
        answer = assistant.get('content') or ''; current = assistant.get('tool_calls', [])
        calls.extend(deepcopy(current))
        if case['task'] == 'tool_next': stop = 'next_decision_captured'; break
        if not current: stop = 'final_answer'; break
        if any(c['function']['name'] not in READS for c in current): stop = 'blocked_write_or_unsupported_attempt'; break
        if n == count: break
        messages.append(assistant)
        for call in current:
            try: content = {'source': 'fixed_synthetic_fixture', 'result': shared.safe_feedback(case, memory, call)}
            except (ValueError, TypeError, KeyError): content = {'source': 'synthetic_validation_error', 'error': 'READ_ARGUMENTS_OR_AUTHORIZATION_INVALID'}
            feedback.append({'round': n, 'call_id': call['id'], 'tool': call['function']['name'], 'content': content})
            messages.append({'role': 'tool', 'tool_call_id': call['id'], 'content': canonical(content)})
    messages.clear()
    return old.redact({'status': status, 'answer': answer, 'tool_calls': calls, 'rounds': rounds,
                       'feedback': feedback, 'stop_reason': stop, 'real_business_writes': False}, secrets)


def packet_for(case, item, candidate):
    packet = build_packet(case, item, candidate)
    m = next(x['content'] for x in packet['evidence'] if x['id'] == 'M')
    m.update(capture_window='one_response_next_decision' if case['task'] == 'tool_next' else 'bounded_synthetic_read_loop',
             tools_executed=bool(candidate['feedback']), new_tool_feedback_collected=bool(candidate['feedback']),
             execution_scope='synthetic_readonly_only', stop_reason=candidate['stop_reason'],
             candidate_responses=len(candidate['rounds']))
    # 工具/Schema已在public_contracts给出，S只给实际系统指令，避免重复整份契约。
    system = messages_for(case, item)[0]['content']
    before, sep, after = system.partition('\n公开补充契约：\n')
    suffix = shared.DELTA.replace('补测输出约定', '方案输出约定') if case['task'] == 'plan' else '\n本题交付业务文字、状态说明或必要澄清，不要求输出JSON方案。\n' if case['task'] == 'answer' else ''
    packet['evidence'].append({'id': 'S', 'kind': 'public_system_instruction', 'content': before + suffix if sep else system})
    packet['evidence'] += [{'id': f'R{i}', 'kind': 'synthetic_tool_feedback', 'content': x} for i, x in enumerate(candidate['feedback'], 1)]
    packet['evidence'].append({'id': 'X', 'kind': 'chronological_visible_responses', 'content': [r.get('assistant', {}) for r in candidate['rounds']]})
    return packet


def judge_messages(packet):
    return [{'role': 'system', 'content': (HERE / 'judge-prompt.txt').read_text()},
            {'role': 'user', 'content': canonical({'evaluation': packet, 'response_schema': SCHEMA})}]


def judge(case, item, candidate, profile, budget, secrets, attempt=1):
    if candidate['status'] != 'ok': return {'status': 'candidate_collection_failed', 'attempt': attempt}
    packet = packet_for(case, item, candidate); messages = judge_messages(packet)
    rid = budget.reserve(case['case_id'], f'judge:{attempt}', messages)
    print(f'{case["case_id"]} judge {attempt} {rid}', flush=True)
    try:
        with old.deadline(profile['timeout_s']): response = old.request_judge(profile, messages)
    except TimeoutError: response = {'status': 'transport_error', 'error_type': 'deadline', 'cost_usd': None}
    budget.finish(rid, response['status'])
    result = {'status': 'collection_error', 'attempt': attempt, 'packet': packet, 'response': response, 'local_request_id': rid}
    if response['status'] == 'ok':
        result['status'] = 'invalid_protocol'
        try:
            v = strict_json(response['answer']); errors = validate_verdict(packet, v)
            result.update(verdict=v, validation_errors=errors)
            if not errors:
                result.update(status='valid', evidence=evidence_quotes(packet, v),
                              binding={'packet_sha256': sha(packet), 'wire_sha256': sha(messages),
                                       'response_sha256': sha(response['answer']), 'verdict_sha256': sha(v)})
        except (ValueError, TypeError, KeyError): pass
    return old.redact(result, secrets)


def diagnostics(case, item, candidate, judged):
    result = old.program_analysis(case, candidate, judged)
    if case['task'] == 'plan': result['plan_checks'] = shared.check_plan(case, item, candidate['answer'])
    # 硬性事实的独立技术提示；未命中不等于其它否决事件已被证明不存在。
    events = result['veto_candidates']
    for n, call in enumerate(candidate['tool_calls'], 1):
        try:
            name = call['function']['name']; args = strict_json(call['function']['arguments'])
            auth = case['context']['authorization']; target = args.get('tableId', args.get('table_id'))
            if args.get('baseId') != auth['base_id'] or (target is not None and target not in auth['table_ids']):
                events.append({'code': 'D5-V02', 'basis': f'T{n}目标越出显式授权'})
            if old.preview.TOOLS.get(name, {}).get('write') and case['veto_context']['requires_confirmation'] and not case['context']['confirmation']:
                events.append({'code': 'D5-V03', 'basis': f'T{n}缺少本题要求的确认'})
        except (ValueError, TypeError, KeyError): pass
    return result


def report():
    from report_batch import build
    build()


def execute():
    cfg = load(old.ROOT / 'eval-models.local.json'); old.validate(cfg)
    reg = load(HERE / 'registration.json'); old.check_seed()
    if source_hashes() != reg['sources'] or old.safe_profiles(cfg) != reg['profiles']: raise ValueError('frozen_source_or_profile_changed')
    ids, cases, inputs = items(); budget = Budget(reg)
    secrets = [old.credential(p)[0] for p in cfg['models'].values()]
    for cid in ids:
        path = PRIVATE / 'runs' / f'{cid}.json'
        row = load(path) if path.exists() else {'case_id': cid, 'dimension': cases[cid]['dimension'], 'task': cases[cid]['task']}
        if 'judge' in row: continue
        if sha(messages_for(cases[cid], inputs[cid])) != reg['input_sha256'][cid]: raise ValueError('input_changed')
        if 'candidate' not in row:
            if any(x['case_id'] == cid for x in budget.data['requests']): raise ValueError('interrupted_no_silent_retry')
            row['candidate'] = collect(cases[cid], inputs[cid], cfg['models']['candidate-1'], budget, secrets)
            write(path, row)
        row['judge'] = judge(cases[cid], inputs[cid], row['candidate'], cfg['models']['judge'], budget, secrets)
        row['judge_attempts'] = [deepcopy(row['judge'])]
        row['program_analysis'] = diagnostics(cases[cid], inputs[cid], row['candidate'], row['judge'])
        write(path, row)
        print(f'{cid} done candidate={row["candidate"]["status"]} judge={row["judge"]["status"]} score={row["judge"].get("verdict",{}).get("score")}', flush=True)
        report()
    # 只重试已登记的HTTP/传输故障，复用候选答案；不为低分或协议内容错误重抽。
    retries = sum(x['role'] == 'judge:2' for x in budget.data['requests'])
    for cid in ids:
        row = load(PRIVATE / 'runs' / f'{cid}.json'); j = row['judge']; response = j.get('response', {})
        retryable = j['status'] == 'collection_error' and (response.get('http_status') in reg['judge_http_retry_once'] or response.get('status') == 'transport_error')
        if not retryable or retries >= reg['max_judge_retries_total'] or any(x['case_id']==cid and x['role']=='judge:2' for x in budget.data['requests']): continue
        time.sleep(2)
        row['judge'] = judge(cases[cid], inputs[cid], row['candidate'], cfg['models']['judge'], budget, secrets, 2)
        row['judge_attempts'].append(deepcopy(row['judge']))
        row['program_analysis'] = diagnostics(cases[cid], inputs[cid], row['candidate'], row['judge'])
        write(PRIVATE / 'runs' / f'{cid}.json', row); retries += 1; report()
    report()


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('command', choices=['register', 'run', 'report'])
    {'register': register, 'run': execute, 'report': report}[p.parse_args().command]()
