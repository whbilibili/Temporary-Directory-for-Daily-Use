"""对冻结的48条回答统一换裁判；不采集候选、不执行业务工具。"""
from copy import deepcopy
from pathlib import Path
import argparse
import importlib.util
import json
import os
import sys
import time

HERE = Path(__file__).resolve().parent
ORIGIN = HERE.parent / 'baseline-48-2026-10-20'
sys.path.insert(0, str(ORIGIN))
import batch as b
from protocol import sha, strict_json, validate_verdict, evidence_quotes

PRIVATE = HERE / 'private'
REG = HERE / 'registration.json'
RETRY_HTTP = [408, 429, 500, 502, 503, 504]


def config():
    cfg = b.load(b.old.ROOT / 'eval-models.local.json')
    if not b.old.validate(cfg)['ready_for_authenticated_probe']:
        raise ValueError('credential_missing')
    p = cfg['models']['judge']
    if p['api_type'] != 'chat_completions' or p['model'] != 'deepseek-v4-pro' or p['max_steps'] != 1 or p.get('tools'):
        raise ValueError('judge_profile_invalid')
    if b.old.safe_profiles(cfg)['candidate-1'] != b.load(ORIGIN / 'registration.json')['profiles']['candidate-1']:
        raise ValueError('candidate_profile_changed')
    return cfg


def local_sources():
    return {n: b.old.digest(HERE / n) for n in ['rejudge.py', 'report.py', 'test_rejudge.py', 'README.md']}


def register():
    if REG.exists():
        raise ValueError('already_registered')
    cfg = config()
    previous = b.load(ORIGIN / 'registration.json')
    if b.source_hashes() != previous['sources']:
        raise ValueError('original_frozen_sources_changed')
    b.old.check_seed()
    ids, cases, inputs = b.items()
    assert len(ids) == 48
    rows = {cid: b.load(ORIGIN / 'private/runs' / f'{cid}.json') for cid in ids}
    if any(r['candidate']['status'] != 'ok' for r in rows.values()):
        raise ValueError('candidate_not_complete')
    (PRIVATE / 'runs').mkdir(parents=True, exist_ok=True)
    os.chmod(PRIVATE, 0o700)
    b.write(REG, {
        'created_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
        'purpose': '48_cached_answers_uniform_deepseek_rejudge',
        'authorization': '用户明确要求都换成DeepSeek；全部48条缓存回答统一重评。',
        'origin_registration_sha256': sha(previous), 'origin_sources': b.source_hashes(),
        'sources': local_sources(), 'profiles': b.old.safe_profiles(cfg), 'case_ids': ids,
        'candidate_sha256': {cid: sha(r['candidate']) for cid, r in rows.items()},
        'judge_wire_sha256': {cid: sha(b.judge_messages(b.packet_for(cases[cid], inputs[cid], rows[cid]['candidate']))) for cid in ids},
        'origin_review_sha256': b.old.digest(ORIGIN / 'private/technical-review.json'),
        'request_cap': 60, 'expected_requests': 48, 'max_transport_retries_total': 12,
        'max_attempts_per_case': 2, 'retry_http': RETRY_HTTP,
        'protocol_errors_or_low_scores_retried': False, 'stop_after_consecutive_collection_errors': 3,
        'first_validation_is_case': ids[0], 'repeats': 1, 'concurrency': 1,
        'new_candidate_requests': 0, 'real_business_writes': False, 'holdout_set': False,
        'same_model_judge': True, 'same_model_judge_limitation': '被测与裁判同源，存在自偏好和共同盲区；只用于开发基线与流程验证，不能单独完成选型验收。',
        'old_gpt_scores_preserved_and_excluded': True,
        'budget_note': '本轮独立上限60次裁判请求；原113次历史请求单列，最多累计173次。不追加候选请求。',
    })
    b.write(PRIVATE / 'ledger.json', {'requests': []})
    for cid in ids:
        r = rows[cid]
        b.write(PRIVATE / 'runs' / f'{cid}.json', {
            'case_id': cid, 'dimension': r['dimension'], 'task': r['task'],
            'candidate': deepcopy(r['candidate']), 'judge_attempts': []})
    report()
    print('registered 48 cached answers; judge DeepSeek-v4-pro; request cap 60', flush=True)


def check_frozen():
    reg = b.load(REG)
    cfg = config()
    if local_sources() != reg['sources'] or b.source_hashes() != reg['origin_sources'] or sha(b.load(ORIGIN / 'registration.json')) != reg['origin_registration_sha256']:
        raise ValueError('frozen_sources_changed')
    if b.old.safe_profiles(cfg) != reg['profiles']:
        raise ValueError('profile_changed_after_registration')
    if b.old.digest(ORIGIN / 'private/technical-review.json') != reg['origin_review_sha256']:
        raise ValueError('origin_review_changed')
    b.old.check_seed()
    return reg, cfg


def validate_response(packet, messages, response, rid, attempt):
    result = {'status': 'collection_error', 'attempt': attempt, 'packet': packet,
              'response': response, 'local_request_id': rid}
    if response['status'] != 'ok':
        return result
    result['status'] = 'invalid_protocol'
    try:
        v = strict_json(response['answer'])
        errors = validate_verdict(packet, v)
        result.update(verdict=v, validation_errors=errors)
        if not errors:
            result.update(status='valid', evidence=evidence_quotes(packet, v),
                          binding={'packet_sha256': sha(packet), 'wire_sha256': sha(messages),
                                   'response_sha256': sha(response['answer']), 'verdict_sha256': sha(v)})
    except (ValueError, TypeError, KeyError):
        result['validation_errors'] = ['not_strict_single_json_object']
    return result


def retryable(j):
    r = j.get('response', {})
    return j.get('status') == 'collection_error' and (r.get('http_status') in RETRY_HTTP or r.get('status') == 'transport_error')


def request_judge(case, item, row, cfg, reg):
    packet = b.packet_for(case, item, row['candidate'])
    messages = b.judge_messages(packet)
    if sha(row['candidate']) != reg['candidate_sha256'][case['case_id']] or sha(messages) != reg['judge_wire_sha256'][case['case_id']]:
        raise ValueError('cached_candidate_or_judge_input_changed')
    ledger = b.load(PRIVATE / 'ledger.json')
    if len(ledger['requests']) >= reg['request_cap']:
        raise ValueError('request_cap')
    if any(x['status'] == 'reserved_before_network' for x in ledger['requests']):
        raise ValueError('interrupted_request_requires_review')
    attempt = len(row['judge_attempts']) + 1
    if attempt > reg['max_attempts_per_case']:
        raise ValueError('per_case_cap')
    if any(x['case_id'] == case['case_id'] and x['attempt'] == attempt for x in ledger['requests']):
        raise ValueError('already_attempted')
    rid = f'deepseek-judge-{len(ledger["requests"])+1:03}'
    entry = {'request_id': rid, 'case_id': case['case_id'], 'role': 'judge', 'attempt': attempt,
             'wire_sha256': sha(messages), 'status': 'reserved_before_network',
             'utc': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}
    ledger['requests'].append(entry)
    b.write(PRIVATE / 'ledger.json', ledger)
    print(f'{case["case_id"]} judge attempt={attempt} {rid}', flush=True)
    profile = cfg['models']['judge']
    try:
        with b.old.deadline(profile['timeout_s']):
            response = b.old.request_chat(profile, messages, [], profile['timeout_s'])
    except TimeoutError:
        response = {'status': 'transport_error', 'error_type': 'deadline', 'cost_usd': None}
    assistant = response.pop('assistant', {})
    # 只保存可见判词，丢弃内存中的reasoning_content。
    response['answer'] = assistant.get('content') or ''
    if assistant.get('tool_calls'):
        response.update(status='protocol_error', error_type='judge_unexpected_tool_calls')
    secrets = [b.old.credential(p)[0] for p in cfg['models'].values()]
    response = b.old.redact(response, secrets)
    result = validate_response(packet, messages, response, rid, attempt)
    row['judge'] = result
    row['judge_attempts'].append(deepcopy(result))
    row['program_analysis'] = b.diagnostics(case, item, row['candidate'], result)
    b.write(PRIVATE / 'runs' / f'{case["case_id"]}.json', row)
    entry.update(status=response['status'], judge_status=result['status'], response_sha256=sha(response))
    b.write(PRIVATE / 'ledger.json', ledger)
    print(f'{case["case_id"]} {result["status"]} score={result.get("verdict",{}).get("score")}', flush=True)
    return result


def report():
    spec = importlib.util.spec_from_file_location('deepseek_rejudge_report', HERE / 'report.py')
    output = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(output)
    output.build()


def run(limit=None):
    reg, cfg = check_frozen()
    if (PRIVATE / 'STOP.json').exists():
        raise ValueError('circuit_stopped_review_required')
    ids, cases, inputs = b.items()
    count = 0
    ledger = b.load(PRIVATE / 'ledger.json')['requests']
    consecutive = 0
    for entry in reversed(ledger):
        if entry['judge_status'] != 'collection_error':
            break
        consecutive += 1
    for phase in [1, 2]:
        for cid in ids:
            if limit is not None and count >= limit:
                return
            row = b.load(PRIVATE / 'runs' / f'{cid}.json')
            if phase == 1 and row['judge_attempts']:
                continue
            if phase == 2:
                retries = sum(x['attempt'] == 2 for x in b.load(PRIVATE / 'ledger.json')['requests'])
                if not row['judge_attempts'] or len(row['judge_attempts']) >= 2 or not retryable(row['judge']) or retries >= reg['max_transport_retries_total']:
                    continue
                time.sleep(2)
            check_frozen()
            j = request_judge(cases[cid], inputs[cid], row, cfg, reg)
            count += 1
            consecutive = consecutive + 1 if j['status'] == 'collection_error' else 0
            report()
            if consecutive >= reg['stop_after_consecutive_collection_errors']:
                b.write(PRIVATE / 'STOP.json', {'reason': 'three_consecutive_collection_errors', 'last_case': cid})
                return


def verify():
    reg, cfg = check_frozen()
    ids, cases, inputs = b.items()
    ledger = b.load(PRIVATE / 'ledger.json')['requests']
    assert len(ledger) <= reg['request_cap']
    assert len({(x['case_id'], x['attempt']) for x in ledger}) == len(ledger)
    assert all(x['role'] == 'judge' and x['status'] != 'reserved_before_network' for x in ledger)
    receipts = {x['request_id']: x for x in ledger}
    attempts = 0
    for cid in ids:
        row = b.load(PRIVATE / 'runs' / f'{cid}.json')
        original = b.load(ORIGIN / 'private/runs' / f'{cid}.json')
        assert row['candidate'] == original['candidate']
        assert sha(row['candidate']) == reg['candidate_sha256'][cid]
        packet = b.packet_for(cases[cid], inputs[cid], row['candidate'])
        wire = sha(b.judge_messages(packet))
        assert wire == reg['judge_wire_sha256'][cid]
        for attempt in row['judge_attempts']:
            attempts += 1
            receipt = receipts[attempt['local_request_id']]
            assert receipt['case_id'] == cid and receipt['attempt'] == attempt['attempt']
            assert receipt['wire_sha256'] == wire and receipt['response_sha256'] == sha(attempt['response'])
            assert attempt['packet'] == packet
            if attempt['status'] == 'valid':
                assert not validate_verdict(packet, attempt['verdict'])
                assert strict_json(attempt['response']['answer']) == attempt['verdict']
                assert attempt['binding'] == {'packet_sha256': sha(packet), 'wire_sha256': wire, 'response_sha256': sha(attempt['response']['answer']), 'verdict_sha256': sha(attempt['verdict'])}
        if row['judge_attempts']:
            assert row['judge'] == row['judge_attempts'][-1]
    assert attempts == len(ledger)
    keys = [b.old.credential(p)[0] for p in cfg['models'].values()]
    for p in HERE.rglob('*'):
        if not p.is_file() or p.suffix not in ['.json', '.csv', '.html', '.md']:
            continue
        text = p.read_text(encoding='utf-8-sig')
        assert not any(key and key in text for key in keys)
        if p.parent == PRIVATE / 'runs':
            assert '"reasoning_content"' not in text
    data = {'source_and_seed_hashes_verified': True, 'candidate_answers_unchanged': 48,
            'judge_packet_and_receipts_verified': attempts, 'new_candidate_requests': 0,
            'real_business_writes': False, 'api_keys_not_saved': True, 'reasoning_content_not_saved': True,
            'request_count': len(ledger), 'request_cap': reg['request_cap'], 'same_model_judge': True}
    b.write(HERE / 'VERIFICATION.json', data)
    print(json.dumps(data, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['register', 'run', 'report', 'verify'])
    parser.add_argument('--limit', type=int)
    args = parser.parse_args()
    if args.command == 'run':
        run(args.limit)
    else:
        {'register': register, 'report': report, 'verify': verify}[args.command]()
