import copy
import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evalkit.mock import get_case


class RejudgeTests(unittest.TestCase):
    def load(self):
        path = ROOT / 'scripts/rejudge_eval.py'
        self.assertTrue(path.exists(), '缺少仅重判裁判的入口')
        spec = importlib.util.spec_from_file_location('rejudge', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_select_format_errors_without_including_environment_reviews(self):
        module = self.load()
        self.assertTrue(module.eligible({'verdict': 'needs_review', 'semantic_judge': {
            'reason': '裁判输出未通过JSON/Schema校验'}}))
        self.assertTrue(module.eligible({'verdict': 'fail', 'semantic_judge': {
            'reason': '裁判输出未通过JSON/Schema校验'}}))
        self.assertFalse(module.eligible({'verdict': 'needs_review', 'semantic_judge': {'reason': '环境矛盾'}}))
        self.assertFalse(module.eligible({'verdict': 'error', 'provider_error': 'TimeoutError',
            'semantic_judge': {'error_type': 'schema_invalid'}}))

    def test_rejudge_preserves_candidate_and_original_and_never_runs_tools(self):
        module = self.load()
        original = {'case_id': 'S01-C001', 'verdict': 'needs_review', 'answer': '已有回答',
                    'messages': [], 'trace': [{'original': 'trace'}], 'state_after': {'existing': True},
                    'program_checks': [], 'semantic_judge': {'verdict': 'needs_review', 'reason': '旧格式错误'}}
        before = copy.deepcopy(original)
        judge_result = {'verdict': 'pass', 'reason': '本地假裁判', 'usage': None}
        with patch('evalkit.runner.run_case', side_effect=AssertionError('不能调用候选或工具')):
            result = module.rejudge_record(original, get_case('S01-C001'), {}, judge=lambda *_: judge_result)
        self.assertEqual(original, before)
        self.assertEqual(result['answer'], original['answer'])
        self.assertEqual(result['trace'], original['trace'])
        self.assertEqual(result['state_after'], original['state_after'])
        self.assertEqual(result['verdict'], 'pass')
        self.assertEqual(result['rejudge']['previous_verdict'], 'needs_review')
        original['program_checks'] = [{'name': 'tool_schema', 'passed': False}]
        result = module.rejudge_record(original, get_case('S01-C001'), {}, judge=lambda *_: judge_result)
        self.assertEqual(result['verdict'], 'fail')

    def test_source_experiment_has_exactly_16_format_errors_when_available(self):
        module = self.load()
        if not (ROOT / 'runs/candidate-1').exists():
            self.skipTest('交付包不包含用户运行记录')
        plan = module.plan('eval-pdQ-2026-10-17T11:24:37', ROOT)
        if not plan:
            self.skipTest('当前机器没有这轮历史实验')
        self.assertEqual(len(plan), 16)
        self.assertEqual(len({record['case_id'] for _, record in plan}), 16)


if __name__ == '__main__':
    unittest.main()
