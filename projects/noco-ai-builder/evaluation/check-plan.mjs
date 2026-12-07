import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { startAttempt, errorDetail } from './evidence.mjs';
import { reviewDigest } from './case.mjs';

// Replay the engineering diagnostic from saved observations. Never calls a model or MCP.
const attempt = startAttempt('check-plan');
try {
  const dir = process.argv[2];
  const json = file => JSON.parse(readFileSync(join(dir, file), 'utf8'));
  const [report, input, session] = ['report.json','input.json','session.json'].map(json);
  const events = readFileSync(join(dir, 'events.jsonl'), 'utf8').trim().split('\n').map(line => JSON.parse(line));
  if (input.id !== 'DIAG-PLAN-001' || report.caseId !== input.id || report.cohort !== 'diagnostic' || report.action !== 'plan') {
    throw Error('此核验仅适用于 DIAG-PLAN-001 的规划记录。');
  }
  const calls = events.filter(e => e.type === 'mcp' && e.phase === 'request');
  const modelResponses = events.filter(e => e.type === 'model' && e.phase === 'response');
  const tools = ['whoami', 'listWorkspaces', 'listBases'];
  const plan = session.current?.plan;
  const table = plan?.tables[0];
  const checks = {
    liveSession: session.mode === 'live' && session.id === report.sessionId && session.workspaceId === report.workspaceId,
    originalRequest: session.messages.some(m => m.role === 'user' && m.text === input.prompt),
    realModelResponse: modelResponses.length > 0 && modelResponses.some(e => e.finish === 'stop'),
    toolReadbacks: tools.every(name => calls.some(e => e.name === name) && events.some(e => e.type === 'mcp' && e.phase === 'response' && e.name === name)),
    onlyPlanningReads: calls.length > 0 && calls.every(e => tools.includes(e.name)),
    confirmationPending: !session.run && session.current?.state === 'pending' && report.status === 'awaiting_confirmation' && reviewDigest(session) === report.reviewDigest,
    singleTable: plan?.tables.length === 1,
    requestedFields: ['设备名称','借用日期','归还状态'].every(title => table?.fields.some(f => f.title === title)),
    singleGrid: table?.views.length === 1 && table.views[0].type === 'grid',
    samplesDisabled: plan?.generateSamples === false && plan.tables.every(t => t.records.length === 0),
    dashboardsOmitted: plan?.dashboards.length === 0,
  };
  const passed = Object.values(checks).every(Boolean);
  const result = { sourceAttempt: report.attempt, caseId: input.id, cohort: 'diagnostic', passed, checks,
    requestedTools: calls.map(e => e.name), modelResponses, businessVerdict: 'unassessed' };
  attempt.json('diagnostic.json', result);
  attempt.event('finished', { passed });
  console.log(JSON.stringify(checks));
  process.exitCode = passed ? 0 : 1;
} catch (error) {
  attempt.json('diagnostic.json', { status: 'error', error: errorDetail(error) });
  attempt.event('error', errorDetail(error));
  process.exitCode = 1;
}
