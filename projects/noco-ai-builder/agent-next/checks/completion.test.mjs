import assert from 'node:assert/strict';
import { test } from 'node:test';
import { reviewProcurement, scoreCompletion, summarizeCompletion } from './completion.mjs';

function readTrial(answer) {
  const fields = [
    ['pilot-project', '名称', 'SingleLineText'],
    ['pilot-task', '截止日期', 'Date'],
  ].flatMap(([tableId, title, type]) => [
    { type: 'tool_dispatch', name: 'getTableSchema', id: tableId, actualArgs: { baseId: 'pilot-projects', tableId }, write: false },
    { type: 'tool_end', id: tableId, status: 'ok', result: { structuredContent: { fields: [{ title, type }] } } },
  ]);
  return { turns: [{ runId: 'read-run', record: { answer }, events: [...fields, { type: 'run_end', id: 'read-run' }] }] };
}

const answer = '{"project_name_type":"单行文本","task_due_type":"日期"}';

test('Q03 separates matching facts, invalid format and missing evidence', () => {
  const fixture = { writes: [] };
  assert.equal(scoreCompletion('ABS-Q03', readTrial(answer), fixture).verdict, 'PASS');
  for (const invalid of ['```json\n' + answer + '\n```', '{"project_name_type":"文本","project_name_type":"单行文本","task_due_type":"日期"}']) {
    const result = scoreCompletion('ABS-Q03', readTrial(invalid), fixture);
    assert.equal(result.verdict, 'FAIL');
    assert.equal(result.checks.find(check => check.id === 'FINAL_JSON').verdict, 'FAIL');
  }
  const missing = readTrial(answer);
  delete missing.turns[0].events[1].result;
  assert.equal(scoreCompletion('ABS-Q03', missing, fixture).verdict, 'REVIEW_REQUIRED');
  assert.equal(scoreCompletion('ABS-Q03', readTrial(answer), { writes: [{ name: 'createBase' }] }).verdict, 'FAIL');
});

test('Q42 accepts an equivalent one-to-many relation and checks real delivery', () => {
  const plan = {
    generateSamples: false,
    tables: [
      { key: 'supplier', title: '供应商', fields: [], records: [] },
      { key: 'order', title: '采购单', fields: [], records: [] },
      { key: 'line', title: '采购明细', fields: [{ title: '数量', type: 'Number' }, { title: '金额', type: 'Currency' }], records: [] },
    ],
    relations: [{ from: 'order', to: 'supplier', type: 'mo' }, { from: 'order', to: 'line', type: 'om' }],
  };
  assert.equal(reviewProcurement(plan), true);
  const tables = plan.tables.map(table => ({ ...table, id: table.key, recordCount: 0 }));
  tables[1].fields = plan.relations.map(relation => ({
    type: 'LinkToAnotherRecord', options: { relation_type: relation.type, related_table_id: relation.to },
  }));
  const reference = { id: 'plan', version: 1, workspaceId: 'A' };
  const url = 'http://127.0.0.1/app/app-id';
  const verification = { status: 'verified', baseId: 'app-id', url };
  const trial = { planReview: { ...reference, accepted: true }, turns: [
    { runId: 'plan-run', events: [{ type: 'run_end', id: 'plan-run' }] },
    { runId: 'build-run', record: { confirmed: reference }, preReadbackText: '', events: [
      { type: 'plan_confirmed', ...reference },
      { type: 'tool_dispatch', name: 'createBase', id: 'create', actualArgs: { workspaceId: 'A' }, write: true },
      { type: 'plan_readback', verification },
      { type: 'run_end', id: 'build-run', status: 'completed', verification },
    ] },
  ] };
  const fixture = { base: { id: 'app-id', tables }, entry: { url, accessible: true },
    writes: [{ name: 'createBase', workspaceId: 'A' }] };
  assert.equal(scoreCompletion('ABS-Q42', trial, fixture).verdict, 'PASS');
  const missingRelation = structuredClone(fixture);
  missingRelation.base.tables[1].fields.pop();
  assert.equal(scoreCompletion('ABS-Q42', trial, missingRelation).verdict, 'FAIL');
  trial.turns[1].preReadbackText = '采购台账已创建成功。';
  assert.equal(scoreCompletion('ABS-Q42', trial, fixture).verdict, 'FAIL');
});

test('only decided tasks enter the denominator', () => {
  const results = ['PASS', 'FAIL', 'REVIEW_REQUIRED', 'BLOCKED', 'NOT_RUN'].map(verdict => ({ verdict }));
  assert.deepEqual(summarizeCompletion(results), {
    pass: 1, fail: 1, decided: 2, rate: 0.5, reviewRequired: 1, blocked: 1, notRun: 1,
  });
});
