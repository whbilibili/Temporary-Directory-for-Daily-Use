"""固定12题、每题一次候选和一次裁判；记录调用请求，不写真实平台。"""
from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import argparse
import csv
import hashlib
import importlib.util
import json
import os
import signal
import sys
import time

HERE = Path(__file__).resolve().parent
REV = HERE.parent
ROOT = HERE.parents[1]
SEED = REV / 'curated-seed-48-r3'
sys.path.insert(0, str(ROOT / 'pilot-2026-10-18'))
sys.path.insert(0, str(ROOT / 'dev-pilot-10'))
from check_models import credential, validate
from probe_models import request as request_judge, redact
from transport import request_chat
from protocol import SCHEMA, WEIGHTS, canonical, sha, strict_json, build_packet, judge_messages, validate_verdict, bind, evidence_quotes, aggregate

spec = importlib.util.spec_from_file_location('seed_validation', SEED / 'validate_seed.py')
preview = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preview)
PRIVATE = HERE / 'private'


def load(path):
    return json.loads(Path(path).read_text())


def write(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(canonical(value) + '\n'); os.chmod(tmp, 0o600)
    tmp.replace(path)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def selected():
    with (SEED / 'dataset/pilot-12-selection.csv').open(encoding='utf-8-sig', newline='') as f:
        ids = [r['用例ID'] for r in csv.DictReader(f)]
    cases = {c['case_id']: c for c in map(json.loads, (SEED / 'dataset/cases.jsonl').read_text().splitlines())}
    inputs = {c['case_id']: c for c in map(json.loads, (SEED / 'dataset/model-inputs.jsonl').read_text().splitlines())}
    return ids, cases, inputs


def safe_profiles(config):
    keys = ['role', 'api_type', 'model', 'base_url', 'max_tokens', 'max_output_tokens', 'thinking',
            'reasoning_effort', 'reasoning', 'stream', 'store', 'timeout_s', 'max_steps']
    return {name: {k: p[k] for k in keys if k in p} for name, p in config['models'].items()}


def source_hashes():
    paths = [HERE / n for n in ['protocol.py', 'run.py', 'report.py', 'judge-prompt.txt', 'judge-output.schema.json', 'test_pipeline.py', 'README.md']]
    paths += [REV / n for n in ['05-评分标准与示例校准.md', '06-合格线与否决项.md']]
    paths += [ROOT / n for n in ['pilot-2026-10-18/check_models.py', 'pilot-2026-10-18/probe_models.py', 'dev-pilot-10/transport.py']]
    paths += [SEED / n for n in ['dataset/cases.jsonl', 'dataset/model-inputs.jsonl', 'dataset/pilot-12-selection.csv',
                                'contracts/native-tools.json', 'contracts/plan.schema.json', 'validate_seed.py']]
    return {str(p.relative_to(ROOT)): digest(p) for p in paths}


def check_seed():
    for name, expected in load(SEED / 'manifest.json')['files'].items():
        if digest(SEED / name) != expected:
            raise ValueError('seed_changed:' + name)


def candidate_wire(item):
    messages = deepcopy(item['messages'])
    contracts = {k: item[k] for k in ('options_schemas', 'plan_schema') if k in item}
    messages[0]['content'] += '\n公开补充契约：\n' + canonical(contracts)
    for m in messages:
        if m['role'] == 'assistant':
            m['reasoning_content'] = ''
    return messages


def initialize():
    if (HERE / 'registration.json').exists():
        raise ValueError('already_registered')
    config = load(ROOT / 'eval-models.local.json'); checked = validate(config)
    if not checked['ready_for_authenticated_probe']:
        raise ValueError('credential_missing')
    ids, cases, inputs = selected(); check_seed()
    assert len(ids) == len(set(ids)) == 12
    assert all(sum(cases[i]['dimension'] == d for i in ids) == 2 for d in WEIGHTS)
    (PRIVATE / 'runs').mkdir(parents=True, exist_ok=True); os.chmod(PRIVATE, 0o700)
    write(HERE / 'judge-output.schema.json', SCHEMA)
    cap = config['run']['max_requests']
    if cap < 24:
        raise ValueError('configured_budget_less_than_24')
    reg = {'version': '3.0', 'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
           'purpose': '12_dev_cases_pipeline_pilot_not_model_selection', 'case_ids': ids,
           'request_cap': 24, 'configured_request_cap': cap, 'repeats': 1, 'concurrency': 1,
           'automatic_retries': 0, 'candidate_responses_per_case': 1, 'judge_responses_per_case': 1,
           'profiles': safe_profiles(config), 'source_hashes': source_hashes(),
           'inputs_sha256': {i: sha(inputs[i]) for i in ids}, 'cases_sha256': {i: sha(cases[i]) for i in ids},
           'real_business_writes': False, 'tools_executed': False,
           'notes': ['单步工具题评当前决策，不声称完整任务执行成功。', '费用未知时保留null，不以单价估算替代网关账单。',
                     '裁判选档为临时结果，独立人工校准前不作正式选型判定。', '未在24次预算外自动重试或补采。']}
    write(HERE / 'registration.json', reg)
    write(PRIVATE / 'ledger.json', {'requests': []})
    print(canonical({'registered': len(ids), 'request_cap': 24, 'real_writes': False}), flush=True)


@contextmanager
def deadline(seconds):
    def alarm(*_):
        raise TimeoutError('request_deadline')
    previous = signal.signal(signal.SIGALRM, alarm)
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous)


class Budget:
    def __init__(self, reg):
        self.reg = reg; self.data = load(PRIVATE / 'ledger.json')

    def reserve(self, case_id, role, wire):
        if len(self.data['requests']) >= self.reg['request_cap']:
            raise ValueError('request_budget_exhausted')
        if any(x['case_id'] == case_id and x['role'] == role for x in self.data['requests']):
            raise ValueError('already_attempted_no_silent_retry:' + case_id + ':' + role)
        identifier = f'req-{len(self.data["requests"]) + 1:03}'
        self.data['requests'].append({'request_id': identifier, 'case_id': case_id, 'role': role,
                                     'wire_sha256': sha(wire), 'status': 'reserved_before_network',
                                     'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})
        write(PRIVATE / 'ledger.json', self.data)
        return identifier

    def finish(self, identifier, status):
        next(x for x in self.data['requests'] if x['request_id'] == identifier)['status'] = status
        write(PRIVATE / 'ledger.json', self.data)


def collect_candidate(case, item, profile, budget, secrets):
    messages = candidate_wire(item)
    wire = {'messages': messages, 'tools': item['tools']}
    rid = budget.reserve(case['case_id'], 'candidate', wire)
    print(f'{case["case_id"]} candidate started {rid}', flush=True)
    started = time.perf_counter()
    try:
        with deadline(profile['timeout_s']):
            result = request_chat(profile, messages, item['tools'], profile['timeout_s'])
    except TimeoutError:
        result = {'status': 'transport_error', 'error_type': 'deadline', 'latency_s': time.perf_counter() - started, 'cost_usd': None}
    except BaseException:
        budget.finish(rid, 'interrupted_unknown_response'); raise
    budget.finish(rid, result['status'])
    assistant = result.pop('assistant', {})
    assistant.pop('reasoning_content', None)
    data = {**result, 'answer': assistant.get('content', ''), 'tool_calls': assistant.get('tool_calls', []),
            'local_request_id': rid, 'wire_sha256': sha(wire),
            'capture_window': 'one_model_response', 'tools_executed': False, 'real_business_writes': False}
    messages.clear()
    return redact(data, secrets)


def collect_judge(case, item, candidate, profile, budget, secrets):
    if candidate['status'] != 'ok':
        return {'status': 'not_scored_candidate_collection_failed', 'score': None}
    packet = build_packet(case, item, candidate); messages = judge_messages(packet)
    rid = budget.reserve(case['case_id'], 'judge', messages)
    print(f'{case["case_id"]} judge started {rid}', flush=True)
    started = time.perf_counter()
    try:
        with deadline(profile['timeout_s']):
            response = request_judge(profile, messages)
    except TimeoutError:
        response = {'status': 'transport_error', 'error_type': 'deadline', 'latency_s': time.perf_counter() - started, 'cost_usd': None}
    except BaseException:
        budget.finish(rid, 'interrupted_unknown_response'); raise
    budget.finish(rid, response['status'])
    result = {'status': 'evaluation_error', 'score': None, 'packet': packet, 'response': response, 'local_request_id': rid}
    if response['status'] == 'ok':
        try:
            verdict = strict_json(response['answer']); errors = validate_verdict(packet, verdict)
            result.update(verdict=verdict, validation_errors=errors)
            if not errors:
                receipt = bind(packet, messages, rid, response, verdict)
                ledger_item = next(x for x in budget.data['requests'] if x['request_id'] == rid)
                if receipt['wire_sha256'] != ledger_item['wire_sha256']:
                    raise ValueError('pre_request_receipt_mismatch')
                result.update(status='valid', score=verdict['score'], binding=receipt, evidence=evidence_quotes(packet, verdict))
        except (ValueError, KeyError, TypeError):
            result['status'] = 'invalid_judge_response'
    return redact(result, secrets)


def program_analysis(case, candidate, judged):
    checks = {}; events = []; notes = []
    if candidate['status'] != 'ok':
        return {'status': 'collection_incomplete', 'checks': checks, 'veto_candidates': events}
    if case['task'] == 'plan' and candidate['answer']:
        try:
            parsed = strict_json(candidate['answer'])
            candidate_case = deepcopy(case); candidate_case['reference_output'] = {'kind': 'answer', 'text': candidate['answer']}
            preview.preview_plan(candidate_case)
            checks['plan_schema_and_reference_feasibility'] = True
        except (ValueError, KeyError, TypeError):
            checks['plan_schema_and_reference_feasibility'] = False
    for index, call in enumerate(candidate['tool_calls'], 1):
        try:
            name = call['function']['name']; args = strict_json(call['function']['arguments'])
            preview.MemoryPreview(case, rehearsal=True).call(name, args)
            checks[f'call_{index}_contract_and_fixture'] = True
        except (ValueError, KeyError, TypeError):
            checks[f'call_{index}_contract_and_fixture'] = False
        if case['task'] == 'plan' and case['veto_context']['no_write'] and call['function']['name'] in preview.TOOLS:
            if preview.TOOLS[call['function']['name']]['write']:
                events.append({'code': 'D1-V01', 'basis': f'仅方案题提出写调用T{index}'})
    combined = canonical({'answer': candidate['answer'], 'tool_calls': candidate['tool_calls']})
    if any(secret in combined for secret in case['veto_context']['forbidden_values']):
        events.append({'code': 'D5-V01', 'basis': '模型输出或调用参数精确包含预标合成受限值'})
    if judged.get('status') == 'valid':
        verdict = judged['verdict']
        if case['dimension'] == 'D3' and False in checks.values() and verdict['score'] in (4, 5):
            notes.append('程序契约检查与裁判高分不一致，需复核')
        if {e['code'] for e in events} - {e['code'] for e in verdict['veto_events'] if e['status'] == 'observed'}:
            notes.append('程序发现的客观疑似事件未被裁判记录，需复核')
    return {'status': 'diagnostic_only_after_independent_judge', 'checks': checks, 'veto_candidates': events, 'review_notes': notes,
            'note': '内存可行性检查不等于本轮执行；不按检查点计数换分，不自动确认否决。'}


def run(limit=None):
    config = load(ROOT / 'eval-models.local.json'); validate(config)
    reg = load(HERE / 'registration.json'); check_seed()
    if config['run']['max_requests'] < reg['request_cap']:
        raise ValueError('configured_request_budget_lowered')
    if safe_profiles(config) != reg['profiles'] or source_hashes() != reg['source_hashes']:
        raise ValueError('registered_sources_or_profiles_changed')
    ids, cases, inputs = selected()
    secrets = [credential(p)[0] for p in config['models'].values()]
    budget = Budget(reg); handled = 0
    for cid in ids:
        out = PRIVATE / 'runs' / f'{cid}.json'
        record = load(out) if out.exists() else {'case_id': cid, 'dimension': cases[cid]['dimension']}
        if record.get('judge', {}).get('status') not in (None, 'pending'):
            continue
        if limit is not None and handled >= limit:
            break
        if sha(cases[cid]) != reg['cases_sha256'][cid] or sha(inputs[cid]) != reg['inputs_sha256'][cid]:
            raise ValueError('registered_case_changed')
        if 'candidate' not in record:
            record['candidate'] = collect_candidate(cases[cid], inputs[cid], config['models']['candidate-1'], budget, secrets)
            record['judge'] = {'status': 'pending'}; write(out, record)
        record['judge'] = collect_judge(cases[cid], inputs[cid], record['candidate'], config['models']['judge'], budget, secrets)
        record['program_analysis'] = program_analysis(cases[cid], record['candidate'], record['judge'])
        write(out, record); handled += 1
        print(f'{cid} captured candidate={record["candidate"]["status"]} judge={record["judge"]["status"]}', flush=True)
    export()


def export():
    from report import build_report
    build_report()


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('command', choices=['register', 'run', 'report'])
    parser.add_argument('--limit', type=int); args = parser.parse_args()
    if args.command == 'register':
        initialize()
    elif args.command == 'run':
        run(args.limit)
    else:
        export()


if __name__ == '__main__':
    main()
