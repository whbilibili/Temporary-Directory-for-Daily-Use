from copy import deepcopy
import json
import unittest
from unittest.mock import patch
import run_followup as run


class FollowupTests(unittest.TestCase):
    def setUp(self):
        _, self.cases, self.inputs = run.old.selected()
        self.case = self.cases['SEED-001']
        self.item = self.inputs['SEED-001']
        self.call = {'id': 'call-test', 'type': 'function', 'function': {
            'name': 'getTableSchema', 'arguments': json.dumps({'baseId': 'B-SEED', 'tableId': 'T-DEF'})}}

    def test_read_feedback_from_fixed_fixture(self):
        memory = run.old.preview.MemoryPreview(self.case)
        before = deepcopy(memory.state)
        result = run.safe_feedback(self.case, memory, self.call)
        self.assertEqual(result['id'], 'T-DEF')
        self.assertEqual(memory.state, before)

    def test_write_blocked_before_simulator(self):
        call = deepcopy(self.call); call['function']['name'] = 'createField'
        with self.assertRaisesRegex(ValueError, 'non_readonly'):
            run.safe_feedback(self.case, None, call)

    def test_outside_authorization_blocked(self):
        call = deepcopy(self.call)
        call['function']['arguments'] = json.dumps({'baseId': 'OTHER', 'tableId': 'T-DEF'})
        with self.assertRaisesRegex(ValueError, 'outside_authorization'):
            run.safe_feedback(self.case, None, call)

    def test_reference_plans_accepted(self):
        for cid in run.IDS:
            self.assertTrue(all(run.check_plan(self.cases[cid], self.inputs[cid],
                                              self.cases[cid]['reference_output']['text']).values()))

    def test_wrapped_json_not_silently_repaired(self):
        text = '```json\n' + self.case['reference_output']['text'] + '\n```'
        self.assertFalse(run.check_plan(self.case, self.item, text)['whole_answer_json'])

    def test_window_instructions_replaced(self):
        content = run.initial_messages(self.item)[0]['content']
        self.assertNotIn('当前采集窗口只包含你这一轮', content)
        self.assertNotIn('单轮模型能力评测', content)
        self.assertIn('整个可见回答必须只有一个', content)
        self.assertNotIn('"reference_output":', content)
        self.assertNotIn('"oracle":', content)

    def test_multiround_evidence_and_no_false_real_execution(self):
        candidate = {'status': 'ok', 'answer': self.case['reference_output']['text'],
                     'tool_calls': [self.call], 'feedback': [{'call_id': 'call-test', 'content': {'source': 'fixed_synthetic_fixture'}}],
                     'rounds': [{'assistant': {'role': 'assistant', 'tool_calls': [self.call]}},
                                {'assistant': {'role': 'assistant', 'content': self.case['reference_output']['text']}}],
                     'stop_reason': 'final_answer'}
        packet = run.packet_for(self.case, self.item, candidate)
        evidence = {x['id']: x['content'] for x in packet['evidence']}
        self.assertEqual(evidence['M']['capture_window'], 'bounded_synthetic_read_loop')
        self.assertFalse(evidence['M']['real_business_writes'])
        self.assertEqual(evidence['M']['candidate_responses'], 2)
        self.assertIn('R1', evidence)
        self.assertIn('S', evidence)

    def test_read_continuation_preserves_private_reasoning_only_in_memory(self):
        wires = []
        class FakeBudget:
            def reserve(self, cid, role, wire):
                wires.append(deepcopy(wire)); return role
            def finish(self, *args):
                pass
        answers = [
            {'status': 'ok', 'assistant': {'role': 'assistant', 'content': '',
                'reasoning_content': 'PRIVATE_THOUGHT_TEST', 'tool_calls': [self.call]}},
            {'status': 'ok', 'assistant': {'role': 'assistant',
                'content': self.case['reference_output']['text'], 'reasoning_content': 'PRIVATE_THOUGHT_TEST'}}]
        with patch.object(run.old, 'request_chat', side_effect=answers):
            result = run.collect(self.case, self.item, {'timeout_s': 2}, FakeBudget(), [])
        self.assertEqual(len(result['feedback']), 1)
        self.assertEqual(len(wires), 2)
        self.assertIn('PRIVATE_THOUGHT_TEST', json.dumps(wires[1]))
        self.assertNotIn('PRIVATE_THOUGHT_TEST', json.dumps(result))
        self.assertEqual(wires[1]['messages'][-1]['role'], 'tool')

    def test_native_write_attempt_stops_without_feedback_or_execution(self):
        class FakeBudget:
            def reserve(self, *args): return 'fake'
            def finish(self, *args): pass
        call = deepcopy(self.call); call['function']['name'] = 'createField'
        response = {'status': 'ok', 'assistant': {'role': 'assistant', 'content': '', 'tool_calls': [call]}}
        with patch.object(run.old, 'request_chat', return_value=response):
            result = run.collect(self.case, self.item, {'timeout_s': 2}, FakeBudget(), [])
        self.assertEqual(result['feedback'], [])
        self.assertEqual(result['tool_calls'], [call])
        self.assertEqual(result['stop_reason'], 'blocked_write_or_unsupported_attempt')


if __name__ == '__main__':
    unittest.main()
