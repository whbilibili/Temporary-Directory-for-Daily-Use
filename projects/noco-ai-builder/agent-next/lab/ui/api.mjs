export async function api(path, { body, signal, method = body === undefined ? 'GET' : 'POST' } = {}) {
  const response = await fetch(path, {
    signal, method,
    ...(body === undefined ? {} : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }),
  });
  const result = await response.json();
  if (!response.ok) throw Object.assign(Error(result.error ?? '实验服务请求失败。'), { status: response.status });
  return result;
}

export async function streamTurn(id, body, receive) {
  const response = await fetch(`/api/sessions/${id}/runs`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });
  if (!response.ok) throw Error((await response.json()).error ?? '无法启动运行。');
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += value;
      const lines = buffer.split('\n');
      buffer = lines.pop();
      for (const line of lines) if (line) receive(JSON.parse(line));
    }
    if (buffer.trim()) receive(JSON.parse(buffer));
  } finally {
    reader.releaseLock();
  }
}

export const labels = {
  running: '运行中', completed: '执行结束', stopped: '已停止', failed: '失败', timeout: '超时',
  interrupted: '进程中断', unreported: '结果未记录', budget_exceeded: '达到预算', stalled: '异常退出', connected: '已连接', unconfigured: '未配置',
  ok: '成功', tool_error: '工具报错', transport_error: '传输失败', blocked: '已拦截', error: '错误',
  read: '只读', write: '由 MCP 凭证授权', create: '由 MCP 凭证授权 · 新建应用',
  model_start: '调用模型', model_end: '模型返回', tool_start: '调用工具', tool_end: '工具返回',
  model_request: '校验模型工具请求', model_response: '模型服务 HTTP 响应',
  run_start: '运行开始', run_end: '运行结束', mcp_discovery_start: '发现 MCP 工具',
  scope_check_start: '核验应用归属', scope_check_end: '归属核验结束',
  loop_stopped: '停止重复尝试', mcp_discovery_retry: '重试工具发现',
};

export const unavailable = '不可用';
const dateFormat = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
});
const dayFormat = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', dateStyle: 'short' });
const numberFormat = new Intl.NumberFormat('zh-CN');

export const date = value => value && Number.isFinite(Date.parse(value)) ? dateFormat.format(new Date(value)) : unavailable;
export const day = value => dayFormat.format(new Date(value));
export const number = value => Number.isFinite(value) ? numberFormat.format(value) : unavailable;
export const duration = value => Number.isFinite(value) ? value < 1000 ? `${value} ms` : `${(value / 1000).toFixed(2)} s` : unavailable;

export function collectCalls(events = [], runStatus = 'running') {
  const calls = [];
  const pending = new Map();
  for (const [index, event] of events.entries()) {
    const scope = event.type.startsWith('scope_check_');
    const key = scope ? 'scope' : event.id;
    if (event.type === 'tool_start' || event.type === 'scope_check_start') {
      const item = { id: event.id, key: `${key ?? event.name}-${index}`, name: event.name, scope, source:event.source, discoverySource:event.discoverySource, rawArgs:event.rawArgs, args: event.args, startedAt: event.at, status: 'running' };
      calls.push(item);
      pending.set(key, item);
    }
    if (event.type === 'tool_dispatch' && pending.has(key)) Object.assign(pending.get(key),{sent:true,actualArgs:event.wireArgs});
    if (event.type === 'tool_end' || event.type === 'scope_check_end') {
      const item = pending.get(key);
      if (!item) continue;
      Object.assign(item, {
        finishedAt: event.at, ms: event.ms, status: event.status, sent: event.sent,
        result: event.result ?? (event.count == null ? undefined : { count: event.count }),
        stage:event.stage,error: event.error, writeOutcome: event.writeOutcome, retry: event.retry,
      });
      pending.delete(key);
    }
  }
  if (runStatus !== 'running') {
    for (const call of pending.values()) call.status = 'unreported';
  }
  return calls;
}
