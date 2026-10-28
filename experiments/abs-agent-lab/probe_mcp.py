"""Read-only MCP initialization and tool discovery. Credentials stay in .local."""
import json
import re
import urllib.request
from pathlib import Path

root = Path(__file__).resolve().parent
config = (root / '.local/nocodb-mcp.toml').read_text()
url = re.search(r'^url = "([^"]+)"', config, re.M).group(1)
key = re.search(r'"x-api-key" = "([^"]+)"', config).group(1)
headers = {'x-api-key': key, 'Content-Type': 'application/json',
           'Accept': 'application/json, text/event-stream'}

def request(payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers=headers)
    with urllib.request.urlopen(req, timeout=30) as response:
        session = response.headers.get('Mcp-Session-Id')
        if session:
            headers['Mcp-Session-Id'] = session
        raw = response.read().decode()
        if not raw.strip():
            return {}
        if 'text/event-stream' in response.headers.get('Content-Type', ''):
            for block in raw.replace('\r\n', '\n').split('\n\n'):
                data = '\n'.join(line[5:].lstrip() for line in block.splitlines() if line.startswith('data:'))
                if data:
                    obj = json.loads(data)
                    if obj.get('id') == payload.get('id'):
                        return obj
            raise RuntimeError('No matching JSON-RPC response')
        return json.loads(raw)

init = request({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {
    'protocolVersion': '2024-11-05', 'capabilities': {},
    'clientInfo': {'name': 'abs-agent-lab-readonly-probe', 'version': '0.1'}}})
if 'error' in init:
    print('Initialize error:', init['error'].get('code'))
    raise SystemExit(1)
result = init.get('result', {})
headers['MCP-Protocol-Version'] = result.get('protocolVersion', '2024-11-05')
print('Server:', result.get('serverInfo'), 'Protocol:', headers['MCP-Protocol-Version'])
request({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
tools = []
cursor = None
for page in range(20):
    params = {'cursor': cursor} if cursor else {}
    response = request({'jsonrpc': '2.0', 'id': page + 2, 'method': 'tools/list', 'params': params})
    if 'error' in response:
        print('tools/list error:', response['error'].get('code'))
        raise SystemExit(1)
    tools.extend(response.get('result', {}).get('tools', []))
    cursor = response.get('result', {}).get('nextCursor')
    if not cursor:
        break
else:
    raise RuntimeError('Pagination exceeded 20 pages')
out = root / '.local/mcp-tools.json'
out.write_text(json.dumps(tools, ensure_ascii=False, indent=2))
out.chmod(0o600)
print('Tool count:', len(tools))
for tool in tools:
    print(json.dumps({'name': tool['name'], 'description': tool.get('description', '')[:180]}, ensure_ascii=False))

for index, category in enumerate(['identity', 'tables', 'fields', 'views', 'dashboards', 'workflows', 'workflow-nodes']):
    name = 'whoami' if category == 'identity' else 'listTools'
    args = {} if category == 'identity' else {'category': category}
    answer = request({'jsonrpc': '2.0', 'id': 100 + index, 'method': 'tools/call',
                      'params': {'name': name, 'arguments': args}})
    target = root / ('.local/mcp-' + category + '.json')
    target.write_text(json.dumps(answer, ensure_ascii=False, indent=2))
    target.chmod(0o600)
    print('Discovery:', category, 'RPC error:', 'error' in answer,
          'Tool error:', answer.get('result', {}).get('isError', False))
