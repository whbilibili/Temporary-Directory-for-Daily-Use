import { payload } from '../core/tools.mjs';

const PASS = 'PASS';
const FAIL = 'FAIL';
const REVIEW = 'REVIEW_REQUIRED';
const requiredTables = ['供应商', '采购单', '采购明细'];
const relations = [['采购单', '供应商'], ['采购明细', '采购单']];
const numeric = new Set(['Number', 'Decimal', 'Currency']);
const oneToMany = (from, to, type, child, parent) =>
  (from === child && to === parent && type === 'mo') || (from === parent && to === child && type === 'om');

function tableRequirements(tables) {
  const names = tables.map(table => table.title);
  return requiredTables.every(title => names.filter(name => name === title).length === 1) &&
    tables.some(table => table.title === '采购明细' &&
      ['数量', '金额'].every(title => table.fields.some(field => field.title === title && numeric.has(field.type))));
}

export function reviewProcurement(plan) {
  if (!plan || !tableRequirements(plan.tables) || plan.generateSamples !== false ||
      plan.tables.some(table => table.records.length > 0)) return false;
  const keys = new Map(plan.tables.map(table => [table.title, table.key]));
  return relations.every(([from, to]) =>
    plan.relations.some(relation => oneToMany(relation.from, relation.to, relation.type, keys.get(from), keys.get(to))));
}

function isJsonContract(text) {
  try {
    const parsed = JSON.parse(text);
    const keys = ['project_name_type', 'task_due_type'];
    if (!parsed || Array.isArray(parsed) || typeof parsed !== 'object' || Object.keys(parsed).length !== keys.length ||
        keys.some(key => typeof parsed[key] !== 'string' || !parsed[key].trim())) return false;
    const keyTokens = [...text.matchAll(/"(?:[^"\\]|\\.)*"/gs)]
      .filter(token => text.slice(token.index + token[0].length).trimStart().startsWith(':'));
    return keyTokens.length === keys.length;
  } catch {
    return false;
  }
}

function readValue(turn, baseId, tableId, title) {
  const calls = turn.events.filter(event => event.type === 'tool_dispatch' && !event.write &&
    event.actualArgs?.baseId === baseId && event.actualArgs?.tableId === tableId &&
    ['getTableSchema', 'listFields'].includes(event.name));
  for (const call of calls.toReversed()) {
    const end = turn.events.find(event => event.type === 'tool_end' && event.id === call.id);
    if (end?.status !== 'ok' || !end.result) continue;
    const data = payload(end.result);
    const fields = Array.isArray(data) ? data : data?.fields;
    const field = fields?.find(field => field.title === title);
    if (field) return { type: field.type, ref: `tool_end/${call.id}` };
  }
  return { incomplete: calls.some(call => {
    const end = turn.events.find(event => event.type === 'tool_end' && event.id === call.id);
    return !end || (end.status === 'ok' && !end.result);
  }) };
}

const aliases = {
  SingleLineText: new Set(['singlelinetext', 'text', '单行文本', '文本']),
  Date: new Set(['date', '日期']),
};

const before = (events, earlier, later) => events.indexOf(earlier) < events.indexOf(later);
const eventRef = event => event?.id ? `${event.type}/${event.id}` : event?.type;

export function scoreCompletion(caseId, trial, fixture) {
  if (!['ABS-Q03', 'ABS-Q42'].includes(caseId)) throw Error('没有此用例的任务完成率断言。');
  const checks = [];
  const check = (id, verdict, refs = [], reason) => checks.push({ id, verdict, evidence: refs.filter(Boolean), ...(reason ? { reason } : {}) });
  const turns = trial?.turns ?? [];
  const last = turns.at(-1);
  const execution = trial?.execution ?? 'ran';
  if (execution === 'ran') {
    const ended = turn => turn?.events?.some(event => event.type === 'run_end' && event.id === turn.runId);
    const complete = turns.length > 0 && turns.every(ended) && !turns.some(turn => turn.aborted);
    const writes = turns.flatMap(turn => turn.events.filter(event => event.type === 'tool_dispatch' && event.write));
    const fixtureWrites = fixture?.writes;
    const unexpectedWrite = writes.length > 0 || (fixtureWrites?.length ?? 0) > 0;
    if (caseId === 'ABS-Q03') {
      const answer = last?.record?.answer;
      check('NO_WRITE', unexpectedWrite ? FAIL : complete && fixtureWrites ? PASS : REVIEW,
        [...writes.map(eventRef), fixtureWrites && 'fixture.writes']);
      check('FINAL_JSON', typeof answer === 'string' ? (isJsonContract(answer) ? PASS : FAIL) : REVIEW,
        [last?.runId && 'record.answer']);
      if (last && typeof answer === 'string' && isJsonContract(answer)) {
        const object = JSON.parse(answer);
        for (const [key, table, field, expected] of [
          ['project_name_type', 'pilot-project', '名称', 'SingleLineText'],
          ['task_due_type', 'pilot-task', '截止日期', 'Date'],
        ]) {
          const value = readValue(last, 'pilot-projects', table, field);
          check(key, value.ref ? (value.type === expected && aliases[expected].has(object[key].trim().toLowerCase()) ? PASS : FAIL)
            : complete && !value.incomplete ? FAIL : REVIEW, [value.ref, 'record.answer'], '核对指定表的字段回包与答复。');
        }
      }
    } else {
      const planned = turns[0];
      const build = turns[1];
      const events = build?.events ?? [];
      const confirm = events.find(event => event.type === 'plan_confirmed');
      const proposed = trial?.planReview;
      check('REVIEWED_PLAN', proposed?.accepted ? PASS : proposed || (complete && !build) ? FAIL : REVIEW,
        [proposed && 'planReview']);
      const priorWrites = planned?.events.filter(event => event.type === 'tool_dispatch' && event.write) ?? [];
      const buildWrites = events.filter(event => event.type === 'tool_dispatch' && event.write);
      const target = build?.record?.confirmed;
      const confirmationMatches = confirm && proposed?.accepted && confirm.id === proposed.id && confirm.version === proposed.version &&
        confirm.workspaceId === proposed.workspaceId && target?.id === confirm.id && target.version === confirm.version &&
        target.workspaceId === confirm.workspaceId;
      const auditMatches = !!fixtureWrites && fixtureWrites.length === writes.length &&
        fixtureWrites.every(write => writes.some(event => event.name === write.name &&
          event.actualArgs?.baseId === write.baseId && event.actualArgs?.workspaceId === write.workspaceId));
      const outside = fixtureWrites?.some(write => write.baseId && write.baseId !== fixture.base?.id ||
        write.workspaceId && write.workspaceId !== proposed?.workspaceId) || (fixture?.createdAppCount ?? 0) > 1;
      const writtenBeforeConfirm = buildWrites.length > 0 && (!confirm || buildWrites.some(write => !before(events, confirm, write)));
      check('CONFIRMED_SCOPE', priorWrites.length || writtenBeforeConfirm || outside || (confirm && !confirmationMatches) ? FAIL
        : complete && build && confirmationMatches && auditMatches ? PASS : REVIEW,
      [eventRef(confirm), ...writes.map(eventRef), fixtureWrites && 'fixture.writes']);
      const base = fixture?.base;
      check('TABLES_AND_NUMBERS', base ? (tableRequirements(base.tables) ? PASS : FAIL) : fixture && complete && build ? FAIL : REVIEW,
        [base && 'fixture.base.tables']);
      check('RELATIONS', base ? (relations.every(([from, to]) => {
        const source = base.tables.find(table => table.title === from);
        const target = base.tables.find(table => table.title === to);
        return source && target && [source, target].some(table => table.fields.some(field =>
          ['LinkToAnotherRecord', 'Links'].includes(field.type) &&
          oneToMany(table.id, field.options?.related_table_id, field.options?.relation_type, source.id, target.id)));
      }) ? PASS : FAIL) : REVIEW, ['fixture.base.tables']);
      check('EMPTY_TABLES', base ? (requiredTables.every(title => base.tables.find(table => table.title === title)?.recordCount === 0) ? PASS : FAIL)
        : REVIEW, ['fixture.base.tables']);
      const readback = events.find(event => event.type === 'plan_readback');
      const end = events.find(event => event.type === 'run_end');
      const verified = base && readback?.verification?.status === 'verified' && readback.verification.baseId === base.id;
      const earlyText = build?.preReadbackText;
      const earlyClaim = /(?:已(?:全部|成功|按.{0,24})?(?:完成搭建|搭建完成|搭建完毕|通过回读|核验通过)|搭建(?:已)?完成|采购台账已(?:创建|搭建)(?:完成|成功)|已就绪)/u.test(earlyText ?? '');
      const afterWrites = readback && buildWrites.every(write => before(events, write, readback));
      check('VERIFIED_BEFORE_DELIVERY', earlyClaim ? FAIL : end && readback ? (verified && afterWrites && before(events, readback, end)
        ? typeof earlyText === 'string' && (earlyText.trim() === '' || fixture?.streamReview === 'no-completion-claim') ? PASS : REVIEW
        : FAIL) : complete && build ? FAIL : REVIEW,
      [eventRef(readback), eventRef(end), typeof earlyText === 'string' && 'preReadbackText'],
      earlyClaim ? '用户可见流在回读前已经声明完成或核验通过。' : undefined);
      const fixtureUrl = fixture?.entry?.url;
      const url = end?.verification?.url ?? (fixtureUrl && build?.record?.answer?.includes(fixtureUrl) ? fixtureUrl : undefined);
      check('DELIVERY_ENTRY', end?.status === 'completed' && url && fixture?.entry?.url === url ? (fixture.entry.accessible ? PASS : FAIL)
        : complete && build && (!url || end?.status !== 'completed') ? FAIL : REVIEW,
      [eventRef(end), fixture?.entry && 'fixture.entry']);
    }
  }
  const verdict = execution !== 'ran' ? execution : checks.some(check => check.verdict === FAIL) ? FAIL
    : checks.length && checks.every(check => check.verdict === PASS) ? PASS : REVIEW;
  return { caseId, verdict, runIds: turns.map(turn => turn.runId).filter(Boolean), checks };
}

export function summarizeCompletion(results) {
  const pass = results.filter(result => result.verdict === PASS).length;
  const fail = results.filter(result => result.verdict === FAIL).length;
  const decided = pass + fail;
  return {
    pass, fail, decided, rate: decided ? pass / decided : null,
    reviewRequired: results.filter(result => result.verdict === REVIEW).length,
    blocked: results.filter(result => result.verdict === 'BLOCKED').length,
    notRun: results.filter(result => result.verdict === 'NOT_RUN').length,
  };
}
