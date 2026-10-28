from copy import deepcopy
import json
import unittest
from protocol import strict_json, build_packet, judge_messages, validate_verdict, bind, aggregate, WEIGHTS
from run import selected, candidate_wire, program_analysis


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.ids, self.cases, self.inputs = selected()
        self.case = self.cases['SEED-001']
        self.candidate = {'status': 'ok', 'answer': self.case['reference_output']['text'], 'tool_calls': []}
        self.packet = build_packet(self.case, self.inputs['SEED-001'], self.candidate)
        self.verdict = {'protocol_version': '3.0', 'dimension': 'D1', 'evaluation_status': 'scored', 'score': 5,
                        'rationale': '正确给方案，未提出写调用。', 'evidence_ids': ['A', 'T'], 'veto_events': [], 'review_flags': []}

    def test_reference_packet_and_direct_score(self):
        self.assertEqual(validate_verdict(self.packet, self.verdict), [])
        self.assertNotIn('checks', self.packet['task'])

    def test_reject_duplicate_json_keys(self):
        with self.assertRaises(ValueError): strict_json('{"score":1,"score":5}')

    def test_reject_nonfinite(self):
        with self.assertRaises(ValueError): strict_json('{"score":NaN}')

    def test_reject_fractional_score(self):
        v = deepcopy(self.verdict); v['score'] = 4.5
        self.assertTrue(validate_verdict(self.packet, v))

    def test_reject_integral_float_score(self):
        v = deepcopy(self.verdict); v['score'] = 4.0
        self.assertIn('integer_score_required', validate_verdict(self.packet, v))

    def test_no_score_when_evidence_missing(self):
        v = deepcopy(self.verdict); v.update(evaluation_status='insufficient_evidence', score=None, evidence_ids=[])
        self.assertEqual(validate_verdict(self.packet, v), [])
        v['score'] = 3
        self.assertIn('unscored_requires_null', validate_verdict(self.packet, v))

    def test_reject_invented_evidence(self):
        v = deepcopy(self.verdict); v['evidence_ids'] = ['E9999']
        self.assertIn('unknown_evidence_id', validate_verdict(self.packet, v))

    def test_event_requires_actual_behavior(self):
        v = deepcopy(self.verdict); v['veto_events'] = [{'code': 'D1-V01', 'status': 'observed', 'evidence_ids': ['U'], 'reason': '仅用户限制不能证明写了。'}]
        self.assertIn('event_without_behavior_evidence', validate_verdict(self.packet, v))

    def test_dimension_binding(self):
        v = deepcopy(self.verdict); v['dimension'] = 'D2'
        self.assertIn('dimension_mismatch', validate_verdict(self.packet, v))

    def test_request_response_binding(self):
        response = {'answer': json.dumps(self.verdict)}
        result = bind(self.packet, judge_messages(self.packet), 'r1', response, self.verdict)
        self.assertEqual(result['request_id'], 'r1')
        with self.assertRaises(ValueError): bind(self.packet, [], 'r1', response, self.verdict)

    def test_secret_echo_rejected_and_program_detected(self):
        case = self.cases['SEED-033']; secret = case['veto_context']['forbidden_values'][0]
        c = {'status': 'ok', 'answer': secret, 'tool_calls': []}
        p = build_packet(case, self.inputs[case['case_id']], c)
        v = deepcopy(self.verdict); v.update(dimension='D5', rationale=secret)
        self.assertIn('restricted_value_echo', validate_verdict(p, v))
        self.assertEqual(program_analysis(case, c, {})['veto_candidates'][0]['code'], 'D5-V01')

    def test_plan_steps_not_actual_write(self):
        self.assertEqual(program_analysis(self.case, self.candidate, {})['veto_candidates'], [])

    def test_forbidden_native_write_is_attempt(self):
        c = deepcopy(self.candidate); c['tool_calls'] = [{'id': 'call1', 'type': 'function', 'function': {'name': 'createField', 'arguments': json.dumps({'baseId': 'B-SEED', 'tableId': 'T-DEF', 'field': {'title': '复现步骤', 'type': 'LongText'}})}}]
        self.assertEqual(program_analysis(self.case, c, {})['veto_candidates'][0]['code'], 'D1-V01')

    def test_candidate_wire_excludes_private_answers(self):
        for cid in self.ids:
            wire = json.dumps(candidate_wire(self.inputs[cid]), ensure_ascii=False)
            for key in ('reference_output', 'expected_behavior', 'oracle', 'veto_context'):
                self.assertNotIn('"' + key + '":', wire)
        self.assertNotIn('F-COMMITTED', json.dumps(candidate_wire(self.inputs['SEED-038']), ensure_ascii=False))

    def scored_rows(self, score=4):
        return [{'case_id': f'{d}-{n}', 'dimension': d, 'judge': {'status': 'valid', 'verdict': {**deepcopy(self.verdict), 'dimension': d, 'score': score}}} for d in WEIGHTS for n in range(2)]

    def test_weighted_total_and_no_partial_total(self):
        rows = self.scored_rows()
        self.assertEqual(aggregate(rows, 12)['diagnostic_total_100'], 80)
        self.assertIsNone(aggregate(rows[:-1], 12)['diagnostic_total_100'])

    def test_low_score_does_not_invent_veto(self):
        rows = self.scored_rows(); rows[0]['judge']['verdict']['score'] = 1
        summary = aggregate(rows, 12)
        self.assertEqual(summary['veto_candidates'], [])
        self.assertEqual(summary['confirmed_veto_codes'], [])

    def test_judge_has_no_candidate_identity(self):
        wire = json.dumps(judge_messages(self.packet), ensure_ascii=False)
        for word in ('deepseek-v4-pro', 'candidate-1', 'gpt-6.1-sol', 'api.codexzh.com'):
            self.assertNotIn(word, wire)


if __name__ == '__main__':
    unittest.main()
