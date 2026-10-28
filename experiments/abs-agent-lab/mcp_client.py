"""Small lab MCP client. Retries reads only; journals write intent before sending."""
import argparse
import json
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent

class Client:
    def __init__(self):
        cfg = (ROOT / '.local/nocodb-mcp.toml').read_text()
        self.url = re.search(r'^url = "([^"]+)"', cfg, re.M).group(1)
        key = re.search(r'"x-api-key" = "([^"]+)"', cfg).group(1)
        self.headers = {'x-api-key': key, 'Content-Type': 'application/json',
                        'Accept': 'application/json, text/event-stream'}
        self.counter = 0
        r = self.rpc('initialize', {'protocolVersion': '2024-11-05', 'capabilities': {},
            'clientInfo': {'name': 'abs-agent-lab-validation', 'version': '0.1'}}, True)
        self.headers['MCP-Protocol-Version'] = r['result']['protocolVersion']
        self.rpc('notifications/initialized', {}, True, notification=True)

    def rpc(self, method, params, read_only=False, notification=False):
        self.counter += 1
        body = {'jsonrpc': '2.0', 'method': method, 'params': params}
        if not notification:
            body['id'] = self.counter
        attempts = 2 if read_only else 1
        for attempt in range(attempts):
            req = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers=self.headers)
            try:
                with urllib.request.urlopen(req, timeout=25) as r:
                    if r.headers.get('Mcp-Session-Id'):
                        self.headers['Mcp-Session-Id'] = r.headers['Mcp-Session-Id']
                    raw = r.read().decode()
                    if not raw.strip():
                        return {}
                    if 'text/event-stream' not in r.headers.get('Content-Type', ''):
                        result = json.loads(raw)
                    else:
                        result = None
                        for block in raw.replace('\r\n', '\n').split('\n\n'):
                            text = '\n'.join(l[5:].lstrip() for l in block.splitlines() if l.startswith('data:'))
                            if text:
                                obj = json.loads(text)
                                if obj.get('id') == body.get('id'):
                                    result = obj
                                    break
                        if result is None:
                            raise RuntimeError('No matching SSE response')
                    if 'error' in result:
                        raise RuntimeError('JSON-RPC error: ' + json.dumps(result['error']))
                    return result
            except urllib.error.HTTPError:
                raise
            except (urllib.error.URLError, TimeoutError, ConnectionError):
                if attempt + 1 == attempts:
                    raise
                time.sleep(1)

    def call(self, name, args, read_only=False, indirect=False):
        if indirect:
            args = {'name': name, 'arguments': args}
            name = 'callTool'
        return self.rpc('tools/call', {'name': name, 'arguments': args}, read_only)['result']

def decode(result):
    if 'structuredContent' in result:
        return result['structuredContent']
    parts = [c['text'] for c in result.get('content', []) if c.get('type') == 'text']
    if len(parts) == 1:
        try:
            return json.loads(parts[0])
        except ValueError:
            return parts[0]
    return parts

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('job')
    opts = parser.parse_args()
    job_path = Path(opts.job).resolve()
    local = (ROOT / '.local').resolve()
    if local not in job_path.parents:
        raise SystemExit('Jobs must live in .local')
    job = json.loads(job_path.read_text())
    client = Client()
    for step in job:
        target = local / (step['label'] + '.json')
        intent = local / (step['label'] + '.intent.json')
        if target.exists():
            print(step['label'], 'SKIP existing result; inspect before replay', flush=True)
            continue
        if not step.get('read_only'):
            if intent.exists():
                raise SystemExit('Prior write intent without result: inspect server state before replay')
            intent.write_text(json.dumps(step, ensure_ascii=False, indent=2))
            intent.chmod(0o600)
        started = time.monotonic()
        try:
            result = client.call(step['name'], step.get('arguments', {}), step.get('read_only', False), step.get('indirect', False))
        except Exception as exc:
            print(step['label'], 'TRANSPORT/RPC ERROR:', type(exc).__name__, flush=True)
            raise
        target.write_text(json.dumps({'elapsed_seconds': round(time.monotonic()-started, 3),
                                     'result': result, 'data': decode(result)}, ensure_ascii=False, indent=2))
        target.chmod(0o600)
        print(step['label'], 'ERROR' if result.get('isError') else 'OK', flush=True)
        if result.get('isError') and not step.get('continue_on_tool_error', False):
            raise SystemExit('Tool error; inspect saved result before dependent steps')

if __name__ == '__main__':
    main()
