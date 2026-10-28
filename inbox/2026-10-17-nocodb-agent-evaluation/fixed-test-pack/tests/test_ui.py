import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class UiTests(unittest.TestCase):
    def setUp(self):
        source = ROOT / 'scripts/serve_ui.py'
        self.assertTrue(source.exists(), '缺少可视化执行服务')
        spec = importlib.util.spec_from_file_location('eval_ui', source)
        self.ui = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.ui)
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / 'config').mkdir()
        (self.root / 'config/eval.local.toml').write_text(
            '[api]\nbase_url="https://gateway.test/v1"\napi_key="secret-do-not-return"\n'
            '[candidate]\nmodel="candidate-test"\nextra_body={reasoning_effort="low"}\n'
            '[judge]\nmodel="judge-test"\n[evaluation]\ndataset="smoke"\n')
        self.controller = self.ui.Controller(self.root)

    def tearDown(self):
        if hasattr(self, 'controller'):
            self.controller.stop()
            self.temp.cleanup()

    def test_load_and_save_keep_key_private_and_preserve_extra_parameters(self):
        before = self.controller.config()
        self.assertTrue(before['key_configured'])
        self.assertNotIn('secret-do-not-return', json.dumps(before))
        self.controller.save({'base_url': 'https://gateway.test/v1', 'api_key': '',
                              'candidate_model': 'new-model', 'judge_model': 'judge-test',
                              'dataset': 'development', 'repeat': 2, 'concurrency': 1})
        data = tomllib.loads((self.root / 'config/eval.local.toml').read_text())
        self.assertEqual(data['api']['api_key'], 'secret-do-not-return')
        self.assertEqual(data['candidate']['model'], 'new-model')
        self.assertEqual(data['candidate']['extra_body']['reasoning_effort'], 'low')
        self.assertEqual((self.root / 'config/eval.local.toml').stat().st_mode & 0o777, 0o600)

    def test_invalid_save_does_not_overwrite_existing_file(self):
        path = self.root / 'config/eval.local.toml'
        before = path.read_bytes()
        with self.assertRaises(ValueError):
            self.controller.save({'dataset': 'typo'})
        self.assertEqual(path.read_bytes(), before)

    def test_rejudge_button_starts_only_the_judge_worker(self):
        (self.root / 'datasets').mkdir()
        (self.root / 'datasets/cases.json').write_text('[]')
        folder = self.root / 'runs/candidate-1'
        folder.mkdir(parents=True)
        source = folder / 'old.json'
        source.write_text(json.dumps({'case_id': 'S01-C001', 'verdict': 'needs_review',
            'promptfoo_context': {'evaluationId': 'old-eval'},
            'semantic_judge': {'reason': '裁判输出未通过JSON/Schema校验'}}))
        self.assertTrue(hasattr(self.controller, 'experiments'), '缺少可重判实验选择')
        self.assertEqual(self.controller.experiments()[0]['eligible_count'], 1)
        original = subprocess.Popen
        seen = []
        def fake_launch(args, **kwargs):
            seen.append(args)
            return original([sys.executable, '-c', 'import time;time.sleep(60)'], **kwargs)
        with patch.object(self.ui.subprocess, 'Popen', side_effect=fake_launch):
            result = self.controller.start_rejudge('old-eval')
        self.assertEqual(result['kind'], 'rejudge')
        self.assertEqual(result['total'], 1)
        self.assertTrue(seen[0][1].endswith('scripts/rejudge_eval.py'))
        self.assertIn('--execute', seen[0])
        self.assertEqual(json.loads(source.read_text())['verdict'], 'needs_review')

    def test_result_viewer_reused_or_started_without_model_call(self):
        self.assertTrue(hasattr(self.ui, 'ensure_viewer'), '缺少结果服务自动启动')
        with patch.object(self.ui.socket, 'create_connection'), patch.object(self.ui.subprocess, 'Popen') as popen:
            self.ui.ensure_viewer(self.root)
            popen.assert_not_called()
        with patch.object(self.ui.socket, 'create_connection', side_effect=OSError), patch.object(self.ui.subprocess, 'Popen') as popen:
            self.ui.ensure_viewer(self.root)
            command = popen.call_args.args[0]
            self.assertEqual(command[-4:], ['view', '--no', '--port', '15500'])

    def test_real_child_run_progress_result_and_single_job_guard(self):
        original = subprocess.Popen
        def fake_launch(*args, **kwargs):
            program = (
                'import pathlib,json,time; '
                'p=pathlib.Path("runs/candidate-1");p.mkdir(parents=True,exist_ok=True); '
                '(p/"fake.json").write_text(json.dumps({"case_id":"S06-C001","verdict":"pass",'
                '"mode":"online_candidate_with_mock_tools",'
                '"promptfoo_context":{"evaluationId":"eval-local-test"}}));time.sleep(1)')
            return original([sys.executable, '-c', program], **kwargs)
        with patch.object(self.ui.subprocess, 'Popen', side_effect=fake_launch):
            result = self.controller.start()
            self.assertEqual(result['state'], 'running')
            with self.assertRaises(ValueError):
                self.controller.start()
            with self.assertRaises(ValueError):
                self.controller.save({'candidate_model': 'change-during-run'})
            deadline = time.monotonic() + 5
            while self.controller.status()['state'] == 'running' and time.monotonic() < deadline:
                time.sleep(0.03)
        result = self.controller.status()
        self.assertEqual(result['state'], 'finished')
        self.assertEqual(result['completed'], 1)
        self.assertEqual(result['total'], 5)
        self.assertEqual(result['counts']['pass'], 1)
        self.assertIn('eval-local-test', result['result_url'])
        self.assertNotIn('secret-do-not-return', json.dumps(result))

    def test_stop_terminates_our_child_process(self):
        original = subprocess.Popen
        with patch.object(self.ui.subprocess, 'Popen', side_effect=lambda *a, **kw: original(
                [sys.executable, '-c', 'import time;time.sleep(60)'], **kw)):
            self.controller.start()
            self.controller.stop()
        self.assertEqual(self.controller.status()['state'], 'cancelled')

    def test_http_origin_protection_no_secret_download_and_check_no_model_calls(self):
        server = self.ui.make_server(self.controller, 0)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            with urllib.request.urlopen(base + '/api/config') as response:
                self.assertNotIn('secret-do-not-return', response.read().decode())
            for path in ('/config/eval.local.toml', '/%2e%2e/config/eval.local.toml'):
                with self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(base + path)
                self.assertEqual(error.exception.code, 404)
            bad = urllib.request.Request(base + '/api/start', data=b'{}', headers={
                'Origin': 'https://untrusted.test', 'X-Eval-UI': '1', 'Content-Type': 'application/json'})
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(bad)
            self.assertEqual(error.exception.code, 403)
            with patch.object(self.ui.subprocess, 'Popen') as popen:
                request = urllib.request.Request(base + '/api/check', data=b'{}', headers={
                    'Origin': base, 'X-Eval-UI': '1', 'Content-Type': 'application/json'})
                with urllib.request.urlopen(request) as response:
                    self.assertTrue(json.load(response)['ok'])
                popen.assert_not_called()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == '__main__':
    unittest.main()
