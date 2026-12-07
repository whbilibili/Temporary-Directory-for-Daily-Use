import { createHash } from 'node:crypto';
import { AsyncLocalStorage } from 'node:async_hooks';
import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';

const ttlMs = 120_000;
const idleMs = 300_000;
const pool = new Map();
const requestScope = new AsyncLocalStorage();
const digest = value => createHash('sha256').update(JSON.stringify(value)).digest('hex');

async function enumerate(client, options) {
  const tools = [];
  const seen = new Set();
  let cursor;
  let pages = 0;
  do {
    const response = await client.listTools(cursor ? { cursor } : undefined, options);
    tools.push(...response.tools);
    pages++;
    cursor = response.nextCursor;
    if (cursor && seen.has(cursor)) throw Error('MCP 工具分页返回重复游标。');
    seen.add(cursor);
  } while (cursor);
  if (new Set(tools.map(tool => tool.name)).size !== tools.length) throw Error('MCP 返回了重复工具名。');
  return { tools, pages, at: Date.now(), fingerprint: digest(tools) };
}

function invalidate(entry) {
  if (pool.get(entry.key) === entry) pool.delete(entry.key);
  entry.invalid = true;
}

function newEntry(config, key) {
  const client = new Client({ name: 'noco-agent-next', version: '0.1.0' });
  const entry = { key, client, initialized: false, users: 0, pending: null, catalog: null };
  const token = config.authHeader === 'Authorization' ? 'Bearer ' + config.token : config.token;
  entry.transport = new StreamableHTTPClientTransport(new URL(config.url), {
    requestInit: { headers: { [config.authHeader]: token }, redirect: 'error' },
    async fetch(input, init = {}) {
      // The SDK multiplexes POSTs on one transport. Its background SSE stream
      // belongs to the client, while each outgoing request has its own deadline.
      const scope = init.method === 'POST' && requestScope.getStore();
      const signal = scope ? AbortSignal.any([scope, ...[init.signal].filter(Boolean)]) : init.signal;
      signal?.throwIfAborted();
      const response = await fetch(input, { ...init, signal });
      if ([401, 403, 404, 410].includes(response.status) && init.method === 'POST') invalidate(entry);
      return response;
    },
  });
  client.onclose = () => invalidate(entry);
  return entry;
}

function dispose(entry) {
  if (entry.closing) return entry.closing;
  invalidate(entry);
  entry.closing = entry.client.close().catch(() => {});
  return entry.closing;
}

async function prepare(entry, timeout, timings) {
  const signal = AbortSignal.timeout(timeout);
  const options = { signal, timeout };
  await requestScope.run(signal, async () => {
    if (!entry.initialized) {
      const start = performance.now();
      await entry.client.connect(entry.transport, options);
      timings.initializeMs = Math.round(performance.now() - start);
      entry.initialized = true;
    }
    const start = performance.now();
    entry.catalog = await enumerate(entry.client, options);
    timings.enumerateMs = Math.round(performance.now() - start);
    timings.pages = entry.catalog.pages;
  });
}

// A waiting run can leave immediately while another finishes the same handshake.
function waitFor(promise, signal) {
  if (!signal) return promise;
  signal.throwIfAborted();
  let abort;
  const stopped = new Promise((_, reject) => {
    abort = () => reject(signal.reason);
    signal.addEventListener('abort', abort, { once: true });
  });
  return Promise.race([promise, stopped]).finally(() => signal.removeEventListener('abort', abort));
}

export async function acquireMcp(config, { signal, timeout = 60_000, refresh = false, cache = {} } = {}) {
  if (!config.ready) throw Error('请配置 MCP 地址、凭据、测试空间及访问范围。');
  signal?.throwIfAborted();
  const catalogTtl = cache.catalogTtlMs ?? ttlMs;
  const keepIdle = cache.idleMs ?? idleMs;
  const pooled = /\/mcp-discovery(?=\/|$)/.test(new URL(config.url).pathname);
  const key = digest([config.url, config.authHeader, config.token, config.workspaceId, config.workspaceOnly, catalogTtl, keepIdle]);
  const existing = pooled && pool.get(key);
  const entry = existing || newEntry(config, key);
  if (pooled && !existing) pool.set(key, entry);
  clearTimeout(entry.idle);
  entry.users++;
  let released = false;
  function release() {
    if (released) return;
    released = true;
    if (--entry.users) return;
    if (!pooled || entry.invalid) return dispose(entry);
    if (entry.pending) {
      // A cancelled caller must return immediately. Dispose invalidates the
      // pool entry synchronously, while close finishes in the background.
      void dispose(entry);
      return;
    }
    entry.idle = setTimeout(() => { void dispose(entry); }, keepIdle).unref();
  }
  const timings = { connection: existing ? (entry.initialized ? 'reused' : 'shared') : 'new',
    catalogCache: 'hit', initializeMs: 0, enumerateMs: 0, pages: 0 };
  try {
    if (entry.pending) timings.catalogCache = 'shared';
    else if (refresh || !entry.catalog || Date.now() - entry.catalog.at >= catalogTtl) {
      timings.catalogCache = 'miss';
      entry.pending = prepare(entry, timeout, timings).catch(error => {
        invalidate(entry);
        throw error;
      }).finally(() => {
        entry.pending = null;
        // The last waiting run may have cancelled while preparation was still
        // in flight. At that point release() could not schedule idle cleanup.
        if (!entry.users) void dispose(entry);
      });
    }
    if (entry.pending) await waitFor(entry.pending, signal);
    signal?.throwIfAborted();
    const catalog = entry.catalog;
    return {
      tools: structuredClone(catalog.tools), server: entry.client.getServerVersion(), close: release,
      timings: { ...timings, catalogAt: new Date(catalog.at).toISOString(), catalogFingerprint: catalog.fingerprint },
      async call(name, args, options = {}) {
        if (entry.invalid || released) {
          throw Object.assign(Error('MCP 连接已失效。'), { code: 'MCP_CONNECTION_INVALID' });
        }
        const wait = options.timeout ?? timeout;
        const deadline = AbortSignal.timeout(wait);
        const callSignal = signal ? AbortSignal.any([signal, deadline]) : deadline;
        callSignal.throwIfAborted();
        try {
          return await requestScope.run(callSignal, () => entry.client.callTool(
            { name, arguments: args }, undefined, { signal: callSignal, timeout: wait }));
        } catch (error) {
          if (!callSignal.aborted && error instanceof TypeError) invalidate(entry);
          throw error;
        }
      },
    };
  } catch (error) {
    await release();
    throw error;
  }
}
