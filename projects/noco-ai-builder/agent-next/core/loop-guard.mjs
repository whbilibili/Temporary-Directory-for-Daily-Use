import { fingerprint } from './tool-audit.mjs';

export const failureLimit = 2;

export function classifyFailure(problem) {
  const code = problem?.code ?? problem?.statusCode ?? problem?.status;
  const message = typeof problem === 'string' ? problem : problem?.message ?? '';
  if ([401, 403, '401', '403', 'PERMISSION_DENIED', 'TOKEN_WRITE_DENIED', 'FORBIDDEN', 'UNAUTHORIZED'].includes(code) ||
      /\b(?:permission[ _-]denied|token_write_denied|forbidden|unauthorized)\b|权限不足|没有权限|拒绝访问/i.test(message)) {
    return 'permission_denied';
  }
  if ([408, 429, 500, 502, 503, 504, -32001, 'ETIMEDOUT', 'ECONNRESET', 'ECONNREFUSED', 'ENOTFOUND', 'EAI_AGAIN',
    'UND_ERR_CONNECT_TIMEOUT', 'MCP_CONNECTION_INVALID', 'SERVICE_UNAVAILABLE', 'UNAVAILABLE', 'TIMEOUT'].includes(Number(code) || code) ||
    problem?.name === 'TimeoutError' || /\b(?:timed out|timeout|fetch failed|service unavailable|temporarily unavailable|internal server error|bad gateway|too many requests)\b|服务不可用|请求超时/i.test(message)) {
    return 'service_unavailable';
  }
}

export function createLoopGuard() {
  const failures = new Map();
  const starts = new Map();
  const writes = new Set();
  let serviceFailures = 0;
  let successfulWrites = 0;
  let unknownWrites = 0;
  let stop;

  function observe(type, event) {
    if (type === 'tool_start' && event.source === 'model') starts.set(event.id, event.args);
    if (type === 'tool_dispatch' && event.source === 'model' && event.write) writes.add(event.id);
    if (type !== 'scope_check_end' && (type !== 'tool_end' || event.source !== 'model')) return;
    const args = event.actualArgs ?? starts.get(event.id) ?? {};
    if (type === 'tool_end') starts.delete(event.id);
    const key = fingerprint([event.name, args]);
    if (writes.delete(event.id)) {
      if (event.status === 'ok') successfulWrites++;
      if (event.writeOutcome === 'unknown') unknownWrites++;
    }
    if (event.failureKind === 'service_unavailable') serviceFailures++;
    else if (type === 'scope_check_end' || event.sent) serviceFailures = 0;
    if (event.status === 'ok') { failures.delete(key); return; }
    if (type === 'scope_check_end' || event.failureKind === 'duplicate_in_flight') {
      if (serviceFailures >= failureLimit) stop ??= { code: 'service_unavailable', tool: event.name, attempts: serviceFailures };
      return;
    }
    const failureKey = event.stage === 'plan_validation' ? fingerprint([event.name, event.error]) : key;
    const kind = event.failureKind ?? event.stage ?? event.status;
    const previous = failures.get(failureKey);
    const attempts = previous?.kind === kind ? previous.attempts + 1 : 1;
    failures.set(failureKey, { kind, attempts });
    if (serviceFailures >= failureLimit || (kind === 'service_unavailable' && attempts >= failureLimit)) {
      stop ??= { code: 'service_unavailable', tool: event.name, attempts: Math.max(serviceFailures, attempts) };
    } else if (attempts >= failureLimit) {
      stop ??= { code: 'no_progress', tool: event.name, attempts, failureKind: kind };
    }
  }

  function report() {
    if (!stop) return null;
    return { ...stop, successfulWrites, unknownWrites };
  }

  return { observe, report };
}
