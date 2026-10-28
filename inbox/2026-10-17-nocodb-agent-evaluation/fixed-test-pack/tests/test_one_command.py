import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/run_eval.py'
SENTINEL = 'dummy-secret-never-print-123'


class OneCommandTests(unittest.TestCase):
    def load_launcher(self):
        self.assertTrue(SCRIPT.exists(), '缺少单命令启动器')
        spec = importlib.util.spec_from_file_location('one_command', SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def settings(self, folder, extra=''):
        path = folder / 'eval.local.toml'
        path.write_text('[api]\nbase_url="https://gateway.test/v1"\napi_key="' + SENTINEL + '"\n'
                        '[candidate]\nmodel="gpt-6.1-sol"\n[judge]\nmodel="gpt-6-sol"\n' + extra)
        return path

    def test_shared_key_is_in_child_environment_only(self):
        module = self.load_launcher()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = self.settings(root)
            with patch.dict(os.environ, {}, clear=True):
                args, environment = module.prepare(path, root)
                self.assertNotIn('NOCO_EVAL_CANDIDATE_KEY', os.environ)
            self.assertEqual(environment['NOCO_EVAL_CANDIDATE_KEY'], SENTINEL)
            self.assertEqual(environment['NOCO_EVAL_JUDGE_KEY'], SENTINEL)
            models_path = root / 'config/eval-models.local.json'
            evaluation_path = root / 'promptfoo/eval-config.local.json'
            models = json.loads(models_path.read_text())['models']
            self.assertEqual(models['judge']['model'], 'gpt-6-sol')
            evaluation = json.loads(evaluation_path.read_text())
            self.assertEqual(evaluation['tests'], 'file://tests-smoke.json')
            for generated in (models_path, evaluation_path):
                self.assertNotIn(SENTINEL, generated.read_text())
                self.assertEqual(generated.stat().st_mode & 0o777, 0o600)
            self.assertEqual(args[0], 'eval')
            self.assertIn('--no-cache', args)

    def test_separate_judge_connection_and_development_scope(self):
        module = self.load_launcher()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = self.settings(root)
            path.write_text(path.read_text() + 'api_key="judge-dummy"\nbase_url="https://judge.test/v1"\n'
                            '[evaluation]\ndataset="development"\nrepeat=3\nconcurrency=2\n')
            _, env = module.prepare(path, root)
            self.assertEqual(env['NOCO_EVAL_JUDGE_KEY'], 'judge-dummy')
            models = json.loads((root / 'config/eval-models.local.json').read_text())['models']
            self.assertEqual(models['judge']['base_url'], 'https://judge.test/v1')
            evaluation = json.loads((root / 'promptfoo/eval-config.local.json').read_text())
            self.assertEqual(evaluation['tests'], 'file://tests-development.json')
            self.assertEqual(evaluation['evaluateOptions']['repeat'], 3)

    def test_invalid_input_does_not_write_or_echo_secrets(self):
        module = self.load_launcher()
        for bad in ('[evaluation]\ndataset="typo"\n', '[evaluation]\nrepeat=0\n'):
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                path = self.settings(root, bad)
                with self.assertRaises(SystemExit) as error:
                    module.prepare(path, root)
                self.assertNotIn(SENTINEL, str(error.exception))
                self.assertFalse((root / 'config/eval-models.local.json').exists())
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = self.settings(root)
            path.write_text(path.read_text().replace(SENTINEL, 'YOUR_API_KEY'))
            with self.assertRaises(SystemExit):
                module.prepare(path, root)

    def test_check_command_does_not_start_promptfoo(self):
        module = self.load_launcher()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = self.settings(root)
            out = io.StringIO()
            with patch.object(module, 'ROOT', root), patch.object(module.subprocess, 'call') as call, contextlib.redirect_stdout(out):
                self.assertEqual(module.main(['--settings', str(path), '--check']), 0)
            call.assert_not_called()
            self.assertNotIn(SENTINEL, out.getvalue())

    def test_secret_config_is_excluded_from_archive_and_git(self):
        spec = importlib.util.spec_from_file_location('pack_archive', ROOT / 'scripts/build_archive.py')
        archive = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(archive)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            path = self.settings(root)
            with patch.object(archive, 'ROOT', root):
                self.assertFalse(archive.included(path))
        relative = ROOT / 'config/eval.local.toml'
        result = subprocess.run(['git', 'check-ignore', '-q', str(relative)], cwd=ROOT, capture_output=True)
        self.assertEqual(result.returncode, 0, '密钥配置未被Git忽略')


if __name__ == '__main__':
    unittest.main()
