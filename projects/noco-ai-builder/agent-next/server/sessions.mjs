import { AIMessage, HumanMessage, ToolMessage, mapStoredMessagesToChatMessages } from '@langchain/core/messages';
import { mkdirSync, readFileSync, readdirSync, renameSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

export function createSessionStore(root) {
  const directory = join(root, '.sessions');
  mkdirSync(directory, { recursive: true, mode: 0o700 });
  const file = id => join(directory, `${id}.json`);
  function get(id) {
    try { return JSON.parse(readFileSync(file(id), 'utf8')); }
    catch (error) { if (error.code !== 'ENOENT') throw error; }
  }
  return {
    get,
    list() {
      return readdirSync(directory).filter(name => /^[a-f0-9-]{36}\.json$/.test(name)).map(name => get(name.slice(0, -5)));
    },
    save(record) {
      const target = file(record.id);
      writeFileSync(target + '.tmp', JSON.stringify(record), { mode: 0o600 });
      renameSync(target + '.tmp', target);
    },
  };
}

export function restoreSession(record) {
  return {
    workspaceId: record.mcp.workspaceId,
    running: false,
    history: record.resultHistory ? mapStoredMessagesToChatMessages(record.resultHistory) :
      record.status === 'completed' ? restoreLegacyHistory(record) : mapStoredMessagesToChatMessages(record.history),
  };
}

function restoreLegacyHistory(record) {
  const previous = mapStoredMessagesToChatMessages(record.history);
  const input = new HumanMessage(record.input);
  const exchanges = [];
  const toolResults = new Map(record.events.filter(event => event.type === 'tool_end').map(event => [event.id, event]));
  for (const event of record.events.filter(event => event.type === 'model_end' && event.status === 'ok')) {
    if (!event.toolCalls?.length) continue;
    if (event.toolCalls.some(call => !toolResults.has(call.id))) {
      return [...previous, input, new AIMessage(record.answer)];
    }
    exchanges.push(new AIMessage({ content: event.content ?? '', tool_calls: event.toolCalls }));
    for (const call of event.toolCalls) {
      const result = toolResults.get(call.id);
      exchanges.push(new ToolMessage({
        content: result.result ? JSON.stringify(result.result) : result.error,
        name: call.name,
        tool_call_id: call.id,
        status: result.status === 'ok' ? 'success' : 'error',
      }));
    }
  }
  return [...previous, input, ...exchanges, new AIMessage(record.answer)];
}

export function sessionView(id, session) {
  return {
    id,
    workspaceId: session.workspaceId,
    running: session.running,
    messages: session.history.flatMap(message => {
      if (message.type === 'human') return [{ role: 'user', text: message.text }];
      if (message.type === 'ai' && !message.tool_calls?.length) return [{ role: 'agent', text: message.text }];
      return [];
    }),
  };
}
