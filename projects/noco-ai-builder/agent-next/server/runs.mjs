import { appendFileSync, existsSync, mkdirSync, readFileSync, readdirSync, renameSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

export function createRunStore(root) {
  mkdirSync(root, { recursive: true, mode: 0o700 });
  const maxParsed = 300;
  const remember = (store, id, value) => {
    store.delete(id);
    store.set(id, value);
    while (store.size > maxParsed) store.delete(store.keys().next().value);
  };
  const deletedDirectory = join(root, '.deleted-sessions');
  const deletedFile = id => join(deletedDirectory, id);
  const deleted = id => existsSync(deletedFile(id));
  const file = id => join(root, id, 'run.json');
  const timeline = id => join(root, id, 'events.jsonl');
  // Session creation, the session list and the run list all scan the same
  // records. Snapshots are large and rarely change, so keep the last parsed
  // value and re-use it until the file is rewritten.
  const parsed = new Map();
  const stamp = id => {
    try { const info = statSync(file(id)); return `${info.mtimeMs}:${info.size}`; }
    catch (error) { if (error.code === 'ENOENT') return null; throw error; }
  };
  const eventStamp = id => {
    try { const info = statSync(timeline(id)); return `${info.mtimeMs}:${info.size}`; }
    catch (error) { if (error.code === 'ENOENT') return null; throw error; }
  };
  const cachedEvents = new Map();
  const update = record => {
    const target = file(record.id);
    writeFileSync(target + '.tmp', JSON.stringify(record, null, 2) + '\n', { mode: 0o600 });
    renameSync(target + '.tmp', target);
    parsed.delete(record.id);
  };
  const read = id => {
    const mark = stamp(id);
    const cached = parsed.get(id);
    if (cached && mark && cached.mark === mark) return cached.record;
    const record = JSON.parse(readFileSync(file(id), 'utf8'));
    if (mark) remember(parsed, id, { mark, record });
    return record;
  };
  const records = () => readdirSync(root, { withFileTypes: true })
    .filter(entry => entry.isDirectory() && /^[a-f0-9-]{36}$/.test(entry.name))
    .flatMap(({ name }) => {
      try { return [read(name)]; } catch { return []; }
    }).sort((a, b) => b.startedAt.localeCompare(a.startedAt));
  const readEvents = id => {
    const mark = eventStamp(id);
    const cached = cachedEvents.get(id);
    if (cached && cached.mark === mark) return cached.rows;
    let rows = [];
    try { rows = readFileSync(timeline(id), 'utf8').trimEnd().split('\n').filter(Boolean).map(line => JSON.parse(line)); }
    catch (error) { if (error.code !== 'ENOENT') throw error; }
    remember(cachedEvents, id, { mark, rows });
    return rows;
  };
  const get = (id, isActive) => {
    const record = read(id);
    const events = readEvents(id);
    return { ...record, status: statusOf(record, isActive), events };
  };
  const summary = (record, isActive) => {
    let events;
    try { events = readEvents(record.id); } catch { events = null; }
    const toolEvents = events?.filter(event => event.type === 'tool_start' || event.type === 'scope_check_start');
    return {
      id: record.id, input: record.input, startedAt: record.startedAt, sessionId: record.sessionId,
      workspaceId: record.mcp?.workspaceId,
      status: statusOf(record, isActive), modelId: record.model?.id,
      promptVersion: record.context?.prompt?.version, skillEnabled: record.context?.skill?.enabled,
      skillMode: record.context?.skill?.mode, skillPack: record.context?.skill?.pack,
      skillChars: record.context?.skill?.chars, skillRevision: record.context?.skill?.revision, elapsedMs: record.elapsedMs, usage: record.usage,
      toolCalls: events?.length ? toolEvents.length : null,
      toolErrors: events?.some(event => ['tool_end', 'scope_check_end'].includes(event.type) && event.status !== 'ok'),
    };
  };
  return {
    deleted,
    deleteConversation(id) {
      mkdirSync(deletedDirectory, { recursive: true, mode: 0o700 });
      writeFileSync(deletedFile(id), '', { flag: 'wx', mode: 0o600 });
    },
    start(record) {
      mkdirSync(join(root, record.id), { mode: 0o700 });
      update(record);
    },
    update,
    event(id, event) {
      appendFileSync(timeline(id), JSON.stringify(event) + '\n', { mode: 0o600 });
    },
    list(isActive) {
      return records().map(record => summary(record, isActive));
    },
    turns(sessionId, isActive) {
      return records().filter(record => record.sessionId === sessionId).reverse().map(record => ({
        ...summary(record, isActive), answer: record.answer, error: record.error, plans:record.plans, verification:record.verification, confirmed:record.confirmed?.confirmation,
        clarifications: record.clarifications, pendingConfirmations: record.pendingConfirmations,
      }));
    },
    conversations() {
      const entries = new Map();
      for (const record of records()) {
        if (deleted(record.sessionId)) continue;
        const previous = entries.get(record.sessionId);
        if (previous) {
          previous.title = record.input;
        } else {
          entries.set(record.sessionId, { id: record.sessionId, title: record.input, updatedAt: record.startedAt });
        }
      }
      return [...entries.values()];
    },
    latestModelRequest(fingerprint) {
      for (const record of records()) {
        const request = record.mcp?.modelRequests?.findLast(item => (!fingerprint || record.mcp?.audit?.fingerprint === fingerprint || item.fingerprint === fingerprint) && item.providerStatus != null);
        if (request) return { runId: record.id, ...request,
          requests: record.mcp.modelRequests.map(({step,count,mcpCount,providerStatus})=>({step,count,mcpCount,providerStatus})),
        };
      }
      try {
        const verified = JSON.parse(readFileSync(join(root, '..', 'verification', 'mcp-catalog.json'), 'utf8'));
        const request = verified.request;
        if (request?.fingerprint === fingerprint && request.providerStatus != null) return { ...request, source: 'catalog-probe' };
      } catch { /* An optional local probe may not have run yet. */ }
      return null;
    },
    latest(sessionId, isActive, workspaceId) {
      const record = records().find(item => item.sessionId === sessionId && (workspaceId === undefined || item.mcp?.workspaceId === workspaceId));
      return record ? get(record.id, isActive) : null;
    },
    get,
    latestAccepted(sessionId, isActive, workspaceId) {
      const record = records().find(item => item.sessionId === sessionId && ['completed', 'stalled'].includes(item.status) &&
        (workspaceId === undefined || item.mcp?.workspaceId === workspaceId));
      return record ? get(record.id, isActive) : null;
    },
  };
}

function statusOf(record, isActive) {
  return record.status === 'running' && !isActive(record.id) ? 'interrupted' : record.status;
}
