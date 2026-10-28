"""Loopback-only control panel for the existing Promptfoo runner."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, urlsplit, parse_qs
import re
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_eval import DATASETS, prepare
from rejudge_eval import eligible, plan as rejudge_plan

ROOT = Path(__file__).resolve().parents[1]
SIZES = {'smoke': 5, 'development': 150, 'holdout': 300, 'all': 450}


def ensure_viewer(root=ROOT):
    try:
        with socket.create_connection(('127.0.0.1', 15500), timeout=0.3):
            return
    except OSError:
        folder = root / 'runs/ui'
        folder.mkdir(parents=True, exist_ok=True)
        with (folder / 'viewer.log').open('ab') as log:
            os.fchmod(log.fileno(), 0o600)
            subprocess.Popen([sys.executable, str(root / 'scripts/run_promptfoo.py'),
                              'view', '--no', '--port', '15500'], cwd=root,
                             stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                             start_new_session=True)


def toml_text(data, prefix=()):
    """Serialize tables while preserving existing advanced connection settings."""
    lines = ['[' + '.'.join(json.dumps(k) for k in prefix) + ']'] if prefix else []
    for key, value in data.items():
        if value is not None and not isinstance(value, dict):
            lines.append(json.dumps(key) + ' = ' + json.dumps(value, ensure_ascii=False, allow_nan=False))
    for key, value in data.items():
        if isinstance(value, dict):
            lines.extend(['', toml_text(value, prefix + (key,))])
    return '\n'.join(lines) + '\n'


class Controller:
    def __init__(self, root=ROOT):
        self.root = root
        self.settings_path = root / 'config/eval.local.toml'
        self.lock = threading.RLock()
        self.process = None
        self.job = {'state': 'idle', 'completed': 0, 'total': 0, 'counts': {}, 'result_url': None}
        self.baseline = set()
        self.record_folder = root / 'runs/candidate-1'

    def read(self):
        try:
            return tomllib.loads(self.settings_path.read_text(encoding='utf-8'))
        except FileNotFoundError:
            return {'api': {}, 'candidate': {'model': 'gpt-6.1-sol'}, 'judge': {'model': 'gpt-6-sol'}}
        except (OSError, ValueError):
            raise ValueError('本地TOML配置无法读取，请检查格式。') from None

    def config(self):
        with self.lock:
            data = self.read()
            api, evaluation = data.get('api', {}), data.get('evaluation', {})
            return {'base_url': api.get('base_url', ''), 'key_configured': bool(api.get('api_key')),
                    'candidate_model': data.get('candidate', {}).get('model', ''),
                    'judge_model': data.get('judge', {}).get('model', ''),
                    'dataset': evaluation.get('dataset', 'smoke'), 'repeat': evaluation.get('repeat', 1),
                    'concurrency': evaluation.get('concurrency', 1),
                    'knowledge_mode': evaluation.get('knowledge_mode', 'preloaded')}

    def save(self, values):
        with self.lock:
            if self.status()['state'] == 'running':
                raise ValueError('当前有评测运行，请结束后再修改配置。')
            if not isinstance(values, dict):
                raise ValueError('配置必须是JSON对象。')
            data = self.read()
            api = data.setdefault('api', {})
            for field in ('base_url', 'api_key'):
                if field in values:
                    if not isinstance(values[field], str):
                        raise ValueError('地址和API Key必须为字符串。')
                    if field != 'api_key' or values[field].strip():
                        api[field] = values[field].strip()
            parts = urlsplit(api.get('base_url', ''))
            if parts.scheme not in ('http', 'https') or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
                raise ValueError('请填写有效的Base URL。')
            for role in ('candidate', 'judge'):
                field = role + '_model'
                model = values.get(field, data.get(role, {}).get('model', ''))
                if not isinstance(model, str) or not model.strip():
                    raise ValueError('请填写被测模型和裁判模型名称。')
                data.setdefault(role, {})['model'] = model.strip()
            evaluation = data.setdefault('evaluation', {})
            for field, default in (('dataset', 'smoke'), ('repeat', 1), ('concurrency', 1), ('knowledge_mode', 'preloaded')):
                evaluation[field] = values.get(field, evaluation.get(field, default))
            if evaluation['dataset'] not in DATASETS or evaluation['knowledge_mode'] not in ('preloaded', 'retrieval'):
                raise ValueError('测试集或知识模式不正确。')
            if any(type(evaluation[k]) is not int or not 1 <= evaluation[k] <= 10 for k in ('repeat', 'concurrency')):
                raise ValueError('重复次数和并发数必须为1到10的整数。')
            content = toml_text(data)
            tomllib.loads(content)
            self.settings_path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=self.settings_path.parent,
                                             suffix='.local.toml', delete=False) as target:
                temporary = Path(target.name)
                try:
                    os.fchmod(target.fileno(), 0o600)
                    target.write(content)
                    target.flush()
                    os.replace(temporary, self.settings_path)
                finally:
                    temporary.unlink(missing_ok=True)
            return self.config()

    def check(self):
        with self.lock:
            if self.status()['state'] == 'running':
                raise ValueError('当前正在评测，请等待本轮结束。')
            try:
                return prepare(self.settings_path, self.root)
            except SystemExit as exc:
                raise ValueError(str(exc)) from None

    def records(self):
        return set(self.record_folder.glob('*.json'))

    def experiments(self):
        groups = {}
        for file in (self.root / 'runs/candidate-1').glob('*.json'):
            try:
                record = json.loads(file.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            eval_id = record.get('promptfoo_context', {}).get('evaluationId')
            if not eval_id:
                continue
            group = groups.setdefault(eval_id, {'eval_id': eval_id, 'count': 0, 'eligible_count': 0, 'latest': 0})
            group['count'] += 1
            group['eligible_count'] += int(eligible(record))
            group['latest'] = max(group['latest'], file.stat().st_mtime)
        return sorted(groups.values(), key=lambda group: group['latest'], reverse=True)

    def start_rejudge(self, eval_id):
        with self.lock:
            if self.status()['state'] == 'running':
                raise ValueError('已有任务运行，请结束后再重判。')
            if not isinstance(eval_id, str) or len(eval_id) > 200:
                raise ValueError('请选择原始实验。')
            selected = rejudge_plan(eval_id, self.root)
            if not selected:
                raise ValueError('该实验没有可仅重判的裁判格式异常。')
            settings = self.read()
            if not settings.get('judge', {}).get('api_key', settings.get('api', {}).get('api_key')):
                raise ValueError('请先保存裁判API Key。')
            run_id = uuid.uuid4().hex
            output = self.root / 'runs/rejudge' / run_id
            output.mkdir(parents=True)
            self.record_folder = output / 'records'
            self.baseline = set()
            with (output / 'worker.log').open('wb') as log:
                os.fchmod(log.fileno(), 0o600)
                self.process = subprocess.Popen([sys.executable, str(self.root / 'scripts/rejudge_eval.py'),
                    '--eval-id', eval_id, '--settings', str(self.settings_path), '--output', str(output), '--execute'],
                    cwd=self.root, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            self.job = {'state': 'running', 'kind': 'rejudge', 'completed': 0, 'total': len(selected),
                        'counts': {}, 'started_at': time.time(), 'exit_code': None,
                        'result_url': '/api/rejudge/report?run_id=' + run_id}
            return self.status()

    def start(self):
        with self.lock:
            if self.status()['state'] == 'running':
                raise ValueError('已有评测运行，不能重复启动。')
            args, environment = self.check()
            settings = self.config()
            self.record_folder = self.root / 'runs/candidate-1'
            self.baseline = self.records()
            folder = self.root / 'runs/ui'
            folder.mkdir(parents=True, exist_ok=True)
            with (folder / f'{time.time_ns()}.log').open('wb') as log:
                os.fchmod(log.fileno(), 0o600)
                self.process = subprocess.Popen(
                    [sys.executable, str(self.root / 'scripts/run_promptfoo.py'), *args],
                    cwd=self.root, env=environment, stdin=subprocess.DEVNULL,
                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
            self.job = {'state': 'running', 'completed': 0,
                        'total': SIZES[settings['dataset']] * settings['repeat'], 'counts': {},
                        'started_at': time.time(), 'result_url': None, 'exit_code': None}
            return self.status()

    def status(self):
        with self.lock:
            if self.process:
                code = self.process.poll()
                if self.job['state'] == 'running' and code is not None:
                    self.job.update(state='finished' if code in (0, 100) else 'failed', exit_code=code)
                records = []
                for file in sorted(self.records() - self.baseline):
                    try:
                        records.append(json.loads(file.read_text(encoding='utf-8')))
                    except (OSError, ValueError):
                        continue  # The provider may still be writing the file.
                self.job['completed'] = len(records)
                self.job['counts'] = dict(Counter(r.get('verdict', 'needs_review') for r in records))
                eval_ids = [r.get('promptfoo_context', {}).get('evaluationId') for r in records]
                eval_ids = [value for value in eval_ids if isinstance(value, str)]
                if eval_ids and self.job.get('kind') != 'rejudge':
                    self.job['result_url'] = 'http://127.0.0.1:15500/eval?evalId=' + quote(eval_ids[-1], safe='')
            return dict(self.job)

    def stop(self):
        with self.lock:
            if self.process and self.process.poll() is None:
                self.job['state'] = 'cancelled'
                try:
                    os.killpg(self.process.pid, signal.SIGTERM)
                    self.process.wait(timeout=3)
                except ProcessLookupError:
                    pass
                except subprocess.TimeoutExpired:
                    os.killpg(self.process.pid, signal.SIGKILL)
                    self.process.wait(timeout=3)
            return self.status()


def make_server(controller, port=8765):
    class Handler(BaseHTTPRequestHandler):
        def allowed(self):
            return self.headers.get('Host') in (
                f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')

        def reply(self, data, code=200):
            raw = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if not self.allowed():
                return self.reply({'error': '只允许本机访问。'}, 403)
            path = urlsplit(self.path).path
            try:
                if path == '/api/config':
                    return self.reply(controller.config())
                if path == '/api/status':
                    return self.reply(controller.status())
                if path == '/api/experiments':
                    return self.reply(controller.experiments())
                if path == '/api/rejudge/report':
                    run_id = parse_qs(urlsplit(self.path).query).get('run_id', [''])[0]
                    if not re.fullmatch(r'[a-f0-9]{32}', run_id):
                        return self.reply({'error': '结果标识不正确。'}, 400)
                    file = controller.root / 'runs/rejudge' / run_id / 'results.csv'
                    if not file.exists():
                        return self.reply({'error': '尚无重判结果，请等待首条完成。'}, 404)
                    raw = file.read_bytes()
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/csv; charset=utf-8')
                    self.send_header('Content-Disposition', 'attachment; filename="rejudge-results.csv"')
                    self.send_header('Cache-Control', 'no-store')
                    self.send_header('Content-Length', str(len(raw)))
                    self.end_headers()
                    return self.wfile.write(raw)
                assets = {'/': ('index.html', 'text/html'), '/index.html': ('index.html', 'text/html'),
                          '/runner.js': ('runner.js', 'text/javascript')}
                if path not in assets:
                    return self.reply({'error': '页面不存在。'}, 404)
                name, kind = assets[path]
                raw = (ROOT / 'configurator' / name).read_bytes()
                self.send_response(200)
                self.send_header('Content-Type', kind + '; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
            except ValueError as exc:
                self.reply({'error': str(exc)}, 400)

        def do_POST(self):
            origin = self.headers.get('Origin')
            expected = 'http://' + self.headers.get('Host', '')
            if not self.allowed() or origin != expected or self.headers.get('X-Eval-UI') != '1':
                return self.reply({'error': '只接受当前本机页面发起的操作。'}, 403)
            if self.headers.get('Content-Type', '').split(';')[0] != 'application/json':
                return self.reply({'error': '请求须为JSON。'}, 400)
            try:
                length = int(self.headers.get('Content-Length', 0))
                if not 0 <= length <= 16384:
                    return self.reply({'error': '请求过大。'}, 413)
                data = json.loads(self.rfile.read(length) or b'{}')
                if not isinstance(data, dict):
                    raise ValueError('请求必须为JSON对象。')
                path = urlsplit(self.path).path
                if path == '/api/config':
                    return self.reply(controller.save(data))
                if path == '/api/check':
                    controller.check()
                    return self.reply({'ok': True, 'message': '配置检查通过，没有调用模型。'})
                if path == '/api/start':
                    return self.reply(controller.start())
                if path == '/api/rejudge':
                    return self.reply(controller.start_rejudge(data.get('eval_id')))
                if path == '/api/stop':
                    return self.reply(controller.stop())
                self.reply({'error': '接口不存在。'}, 404)
            except (ValueError, TypeError):
                # ValueError from our controller contains only authored diagnostics.
                error = sys.exc_info()[1]
                message = str(error) if type(error) is ValueError else '请求格式不正确。'
                self.reply({'error': message}, 400)
            except OSError:
                self.reply({'error': '本地文件或进程操作失败，请检查运行环境。'}, 500)

        def log_message(self, *_):
            pass

    return ThreadingHTTPServer(('127.0.0.1', port), Handler)


def main():
    parser = argparse.ArgumentParser(description='启动本机可视化评测控制台。')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--open', action='store_true', help='启动后打开本机页面')
    args = parser.parse_args()
    controller = Controller()
    server = make_server(controller, args.port)
    ensure_viewer()
    print(f'评测控制台：http://127.0.0.1:{server.server_port}/', flush=True)
    if args.open:
        import webbrowser
        threading.Timer(0.3, webbrowser.open, args=(f'http://127.0.0.1:{server.server_port}/',)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        controller.stop()
        server.server_close()


if __name__ == '__main__':
    main()
