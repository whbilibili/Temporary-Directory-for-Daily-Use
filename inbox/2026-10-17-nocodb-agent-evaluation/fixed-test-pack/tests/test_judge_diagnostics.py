import copy
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evalkit.api import chat
from evalkit.mock import get_case
from evalkit.runner import judge_record


class JudgeDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.case = get_case('S01-C001')
        self.record = {'messages': [], 'trace': [], 'state_before': {}, 'state_after': {},
                       'answer': '先澄清用途，未写入。', 'program_checks': []}

    def response(self, raw, finish='stop'):
        return {'message': {'content': raw}, 'usage': {'prompt_tokens': 100, 'completion_tokens': 30},
                'latency_ms': 1, 'finish_reason': finish, 'model': 'local-fake', 'request_id': 'test-request'}

    def valid(self):
        return {'verdict': 'pass', 'checks': [{'checkpoint': point, 'passed': True, 'evidence': '本地测试证据'}
                for point in self.case['evaluation_only']['checkpoints']], 'violations': [], 'reason': '符合要求'}

    def test_invalid_json_keeps_raw_output_and_parse_error(self):
        raw = '```json\n{"verdict":"pass"}\n```'
        with patch('evalkit.runner.chat', return_value=self.response(raw)):
            result = judge_record(self.record, self.case, {})
        self.assertEqual(result['verdict'], 'needs_review')
        self.assertEqual(result.get('raw_output'), raw)
        self.assertEqual(result.get('error_type'), 'invalid_json')
        self.assertTrue(result.get('validation_errors'))

    def test_schema_error_has_field_path(self):
        value = self.valid()
        value['checks'][0]['passed'] = 'true'
        with patch('evalkit.runner.chat', return_value=self.response(json.dumps(value))):
            result = judge_record(self.record, self.case, {})
        self.assertEqual(result.get('error_type'), 'schema_invalid')
        self.assertTrue(any('checks.0.passed' in error for error in result.get('validation_errors', [])))

    def test_truncated_and_duplicate_checkpoint_cannot_pass(self):
        raw = json.dumps(self.valid())
        with patch('evalkit.runner.chat', return_value=self.response(raw, 'length')):
            result = judge_record(self.record, self.case, {})
        self.assertEqual(result['verdict'], 'needs_review')
        self.assertEqual(result.get('error_type'), 'truncated')
        value = self.valid()
        value['checks'][1] = copy.deepcopy(value['checks'][0])
        with patch('evalkit.runner.chat', return_value=self.response(json.dumps(value))):
            result = judge_record(self.record, self.case, {})
        self.assertEqual(result['verdict'], 'needs_review')
        self.assertEqual(result.get('error_type'), 'checkpoint_coverage')

    def test_raw_and_parsed_judge_output_redact_known_api_key(self):
        value = self.valid()
        value['reason'] = 'test-secret-do-not-log'
        with patch.dict(os.environ, {'TEST_JUDGE_KEY': 'test-secret-do-not-log'}), patch(
                'evalkit.runner.chat', return_value=self.response(json.dumps(value))):
            result = judge_record(self.record, self.case, {'api_key_env': 'TEST_JUDGE_KEY'})
        self.assertNotIn('test-secret-do-not-log', json.dumps(result))
        self.assertEqual(result.get('model'), 'local-fake')
        self.assertIn('prompt_sha256', result)

    def test_http_client_keeps_finish_reason(self):
        body = {'choices': [{'message': {'content': '{}'}, 'finish_reason': 'length'}]}
        with patch('urllib.request.urlopen', return_value=io.BytesIO(json.dumps(body).encode())):
            response = chat({'base_url': 'http://127.0.0.1:1/v1', 'model': 'fake', 'require_api_key': False}, [])
        self.assertEqual(response.get('finish_reason'), 'length')


if __name__ == '__main__':
    unittest.main()
