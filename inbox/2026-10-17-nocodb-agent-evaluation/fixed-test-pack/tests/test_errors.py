import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evalkit.api import ProviderError
from evalkit.runner import run_case


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


assertions = module('pack_assertions', 'promptfoo/assertions.py')
provider = module('pack_provider', 'promptfoo/provider.py')
launcher = module('pack_launcher', 'scripts/run_promptfoo.py')


class ErrorTests(unittest.TestCase):
    def test_api_failure_skips_quality_checks_and_judge(self):
        def unavailable(*_):
            raise ProviderError('缺少环境变量：TEST_CANDIDATE_KEY')
        with patch('evalkit.runner.judge_record') as judge:
            record = run_case('S06-C001', {}, judge={}, api=unavailable)
        self.assertEqual(record['verdict'], 'error')
        self.assertEqual(record['program_checks'], [])
        self.assertEqual(record['program_checks_status'], 'not_run')
        self.assertEqual(record['semantic_judge']['verdict'], 'not_run')
        self.assertIn('候选模型执行失败', record['semantic_judge']['reason'])
        judge.assert_not_called()

    def test_old_error_records_show_root_cause_before_json_failure(self):
        record = {'verdict': 'error', 'provider_error': '缺少环境变量：TEST_CANDIDATE_KEY',
                  'program_checks': [{'name': 'output_schema', 'passed': False}]}
        result = assertions.get_assert(json.dumps(record), {})
        self.assertFalse(result['pass'])
        self.assertIn('TEST_CANDIDATE_KEY', result['reason'])
        self.assertNotIn('程序检查失败', result['reason'])

    def test_provider_exposes_native_error_and_keeps_trace(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'models.json'
            path.write_text(json.dumps({'models': {'test': {}}}))
            record = {'case_id': 'S06-C001', 'verdict': 'error', 'mode': 'online_candidate_with_mock_tools',
                      'provider_error': '缺少环境变量：TEST_CANDIDATE_KEY'}
            with patch.object(provider, 'run_case', return_value=record), patch.object(provider, 'save_record', return_value='runs/test/trace.json'):
                result = provider.call_api('', {'config': {'models_file': str(path), 'model_alias': 'test'}}, {'vars': {'case_id': 'S06-C001'}})
        self.assertIn('TEST_CANDIDATE_KEY', result.get('error', ''))
        self.assertEqual(result['metadata']['trace_file'], 'runs/test/trace.json')

    def test_preflight_checks_candidate_and_judge_env_without_network(self):
        with tempfile.TemporaryDirectory() as tmp:
            models = Path(tmp) / 'models.json'
            models.write_text(json.dumps({'models': {
                'test': {'api_key_env': 'TEST_CANDIDATE_KEY'},
                'judge': {'api_key_env': 'TEST_JUDGE_KEY'}}}))
            config = Path(tmp) / 'config.json'
            config.write_text(json.dumps({'providers': [{'id': 'file://provider.py', 'config': {
                'mode': 'online', 'models_file': str(models), 'model_alias': 'test', 'judge_alias': 'judge'}}]}))
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(SystemExit) as error:
                    launcher.preflight(['eval', '--config', str(config)])
                self.assertIn('TEST_CANDIDATE_KEY', str(error.exception))
                self.assertIn('TEST_JUDGE_KEY', str(error.exception))
            with patch.dict(os.environ, {'TEST_CANDIDATE_KEY': 'dummy', 'TEST_JUDGE_KEY': 'dummy'}, clear=True):
                launcher.preflight(['eval', '--config', str(config)])


if __name__ == '__main__':
    unittest.main()
