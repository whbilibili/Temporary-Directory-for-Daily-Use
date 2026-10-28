import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ExportTests(unittest.TestCase):
    def load(self):
        path = ROOT / 'scripts/export_eval.py'
        self.assertTrue(path.exists(), '缺少按实验ID导出的脚本')
        spec = importlib.util.spec_from_file_location('export_eval', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_select_one_experiment_without_mixing_or_dropping_repeats(self):
        module = self.load()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            for index, eval_id in enumerate(('target', 'old', 'target')):
                (path / f'{index}.json').write_text(json.dumps({
                    'case_id': 'S01-C001', 'mode': 'online_candidate_with_mock_tools',
                    'promptfoo_context': {'evaluationId': eval_id}}))
            selected = module.select_records(path, 'target')
            self.assertEqual(len(selected), 2)
            self.assertTrue(all(r['promptfoo_context']['evaluationId'] == 'target' for _, r in selected))

    def test_primary_group_does_not_hide_other_problem_tags(self):
        module = self.load()
        record = {'verdict': 'fail', 'program_checks': [{'name': 'tool_schema', 'passed': False}],
                  'semantic_judge': {'reason': '裁判输出未通过JSON/Schema校验'}}
        primary, tags = module.classify(record)
        self.assertEqual(primary, 'tool_schema')
        self.assertIn('judge_format', tags)
        record = {'verdict': 'needs_review', 'semantic_judge': {'reason': '声明式事实与实际mock结构矛盾'}}
        self.assertEqual(module.classify(record)[0], 'fixture_conflict')
        record = {'verdict': 'error', 'provider_error': '超出单轮模型步骤预算，任务未完成',
                  'trace': [{'response': {'error': {'code': 'SCHEMA_INVALID'}}}]}
        self.assertEqual(module.classify(record)[0], 'step_budget')
        self.assertIn('tool_schema', module.classify(record)[1])

    def test_spreadsheet_text_is_not_executed_as_formula(self):
        module = self.load()
        self.assertEqual(module.csv_cell('=HYPERLINK("bad")'), '\'=HYPERLINK("bad")')
        self.assertEqual(module.csv_cell('正常答案'), '正常答案')


if __name__ == '__main__':
    unittest.main()
