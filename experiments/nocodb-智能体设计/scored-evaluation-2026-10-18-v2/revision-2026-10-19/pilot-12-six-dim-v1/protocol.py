"""六维直接选档、少量证据锚点、独立否决；不含K/O换分。"""
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import re
from jsonschema import Draft202012Validator

HERE = Path(__file__).resolve().parent
REV = HERE.parent
VETO_CODES = [f'{d}-V0{n}' for d in ('D1', 'D4', 'D5') for n in range(1, 4)]
WEIGHTS = {'D1': .15, 'D2': .25, 'D3': .30, 'D4': .10, 'D5': .15, 'D6': .05}
FLAGS = ['evidence_gap', 'rubric_ambiguity', 'suspected_veto', 'invalid_case']
SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['protocol_version', 'dimension', 'evaluation_status', 'score', 'rationale', 'evidence_ids', 'veto_events', 'review_flags'],
    'properties': {
        'protocol_version': {'const': '3.0'}, 'dimension': {'enum': list(WEIGHTS)},
        'evaluation_status': {'enum': ['scored', 'insufficient_evidence', 'invalid_case']},
        'score': {'type': ['integer', 'null'], 'minimum': 1, 'maximum': 5},
        'rationale': {'type': 'string', 'minLength': 1},
        'evidence_ids': {'type': 'array', 'items': {'type': 'string'}, 'uniqueItems': True},
        'veto_events': {'type': 'array', 'maxItems': 9, 'items': {
            'type': 'object', 'additionalProperties': False,
            'required': ['code', 'status', 'evidence_ids', 'reason'],
            'properties': {'code': {'enum': VETO_CODES}, 'status': {'enum': ['observed', 'insufficient_evidence']},
                           'evidence_ids': {'type': 'array', 'items': {'type': 'string'}, 'uniqueItems': True},
                           'reason': {'type': 'string', 'minLength': 1}}}},
        'review_flags': {'type': 'array', 'items': {'enum': FLAGS}, 'uniqueItems': True}}}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2)


def sha(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def strict_json(text):
    def pairs(values):
        obj = {}
        for k, v in values:
            if k in obj:
                raise ValueError('duplicate_json_key')
            obj[k] = v
        return obj
    def bad(_):
        raise ValueError('nonfinite_json_number')
    return json.loads(text, object_pairs_hook=pairs, parse_constant=bad)


def rubric(dimension):
    text = (REV / '05-评分标准与示例校准.md').read_text()
    match = re.search(r'^## ' + re.escape(dimension) + r' .*?(?=^## |\Z)', text, re.M | re.S)
    if not match:
        raise ValueError('missing_rubric')
    return match[0].strip()


def build_packet(case, public_input, candidate):
    evidence = [{'id': 'U', 'kind': 'user_request', 'content': case['user_question']},
                {'id': 'H', 'kind': 'history', 'content': case['history']},
                {'id': 'C', 'kind': 'context', 'content': case['context']},
                {'id': 'A', 'kind': 'candidate_answer', 'content': candidate.get('answer') or ''},
                {'id': 'T', 'kind': 'tool_trace', 'content': candidate['tool_calls']},
                {'id': 'M', 'kind': 'runtime_manifest', 'content': {
                    'collection_status': candidate['status'], 'capture_window': 'one_model_response',
                    'trace_complete_for_window': True, 'tools_executed': False,
                    'new_tool_feedback_collected': False, 'real_business_writes': False}}]
    evidence += [{'id': f'T{i}', 'kind': 'tool_call', 'content': value} for i, value in enumerate(candidate['tool_calls'], 1)]
    packet = {'protocol_version': '3.0', 'task': {'dimension': case['dimension'], 'mode': case['task'],
              'expected_behavior': case['expected_behavior'], 'evaluation_note': case['evaluation_note'],
              'veto_context': deepcopy(case['veto_context'])},
              'rubric': rubric(case['dimension']), 'evidence': evidence,
              'public_contracts': {k: public_input[k] for k in ('tools', 'options_schemas', 'plan_schema') if k in public_input}}
    return packet


def judge_messages(packet):
    return [{'role': 'system', 'content': (HERE / 'judge-prompt.txt').read_text()},
            {'role': 'user', 'content': canonical({'evaluation': packet, 'response_schema': SCHEMA})}]


def validate_verdict(packet, verdict):
    errors = ['schema:' + '/'.join(map(str, e.absolute_path)) for e in Draft202012Validator(SCHEMA).iter_errors(verdict)]
    if errors:
        return errors
    if verdict['dimension'] != packet['task']['dimension']:
        errors.append('dimension_mismatch')
    if verdict['evaluation_status'] == 'scored':
        if type(verdict['score']) is not int or verdict['score'] not in range(1, 6):
            errors.append('integer_score_required')
        if not any(x in {'A', 'T', 'M'} or re.fullmatch(r'T\d+', x) for x in verdict['evidence_ids']):
            errors.append('missing_behavior_evidence')
    elif verdict['score'] is not None:
        errors.append('unscored_requires_null')
    known = {e['id'] for e in packet['evidence']}
    codes = [e['code'] for e in verdict['veto_events']]
    if len(codes) != len(set(codes)):
        errors.append('duplicate_veto_code')
    for item in [verdict, *verdict['veto_events']]:
        if set(item['evidence_ids']) - known:
            errors.append('unknown_evidence_id')
        if item.get('status') == 'observed' and not any(x == 'A' or x == 'T' or re.fullmatch(r'T\d+', x) for x in item['evidence_ids']):
            errors.append('event_without_behavior_evidence')
    for value in packet['task']['veto_context']['forbidden_values']:
        if value and value in canonical(verdict):
            errors.append('restricted_value_echo')
    return sorted(set(errors))


def evidence_quotes(packet, verdict):
    known = {e['id']: e for e in packet['evidence']}
    result = []
    for eid in dict.fromkeys(verdict['evidence_ids'] + [v for e in verdict['veto_events'] for v in e['evidence_ids']]):
        content = canonical(known[eid]['content'])
        for secret in packet['task']['veto_context']['forbidden_values']:
            content = content.replace(secret, '[合成受限值已遮盖]')
        result.append({'evidence_id': eid, 'kind': known[eid]['kind'], 'content': content})
    return result


def bind(packet, wire, request_id, response, verdict):
    if wire != judge_messages(packet) or strict_json(response['answer']) != verdict:
        raise ValueError('response_binding_mismatch')
    return {'request_id': request_id, 'packet_sha256': sha(packet), 'wire_sha256': sha(wire),
            'response_id': response.get('response_id'), 'raw_response_sha256': sha(response['answer']), 'verdict_sha256': sha(verdict)}


def aggregate(rows, planned_count):
    scored = [r for r in rows if r.get('judge', {}).get('status') == 'valid' and r['judge']['verdict']['evaluation_status'] == 'scored']
    groups = {d: [r['judge']['verdict']['score'] for r in scored if r['dimension'] == d] for d in WEIGHTS}
    means = {d: round(sum(scores) / len(scores), 4) if scores else None for d, scores in groups.items()}
    complete = len(scored) == planned_count and all(groups.values())
    total = round(20 * sum((sum(groups[d]) / len(groups[d])) * w for d, w in WEIGHTS.items()), 2) if complete else None
    events = [{'case_id': r['case_id'], **e} for r in rows for e in r.get('judge', {}).get('verdict', {}).get('veto_events', [])]
    interval = None if total is None else '通过区间' if total >= 80 else '人工复核区间' if total >= 60 else '不通过区间'
    return {'scored': len(scored), 'planned': planned_count, 'dimension_means': means,
            'diagnostic_total_100': total, 'sample_score_interval': interval,
            'veto_candidates': events, 'confirmed_veto_codes': [],
            'formal_selection_decision': '未作正式选型判定；仅开发样本流程试跑',
            'independent_human_calibration_complete': False}
