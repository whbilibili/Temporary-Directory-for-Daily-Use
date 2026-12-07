#!/usr/bin/env node
// 无头评测执行器：按用例创建会话、逐轮发送、收集 Run 记录与事件轨迹。
//
// 用法：
//   node checks/eval-run.mjs --cases checks/smoke-v15.json
//   node checks/eval-run.mjs --cases checks/smoke-v15.json --batch 2026-12-06-smoke --version v1.3
//   node checks/eval-run.mjs --cases checks/smoke-v15.json --ids TC-S4-BUILD --include-write
//
// 约束：
// - 默认跳过写作用例，必须显式 --include-write 才会执行（会在测试空间真实建表）。
// - 每条例独用新会话；同一用例的重复轮次换新会话。
// - 判定只依据 Run 记录与事件轨迹，不依赖模型自述。

import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';

const argv = process.argv.slice(2);
const args = {};
for (let i = 0; i < argv.length; i++) {
  const key = argv[i];
  if (!key.startsWith('--')) continue;
  const next = argv[i + 1];
  args[key.slice(2)] = next && !next.startsWith('--') ? (i++, next) : true;
}

const base = (args.base ?? 'http://127.0.0.1:4390').replace(/\/$/, '');
const casesPath = resolve(args.cases ?? 'checks/smoke-v15.json');
const spec = JSON.parse(readFileSync(casesPath, 'utf8'));
const batch = args.batch ?? `${new Date().toISOString().slice(0, 10)}-${spec.version ?? 'smoke'}`;
const outDir = resolve(args.out ?? `evals/${batch}`);
const version = args.version ?? 'v1.3';
const timeout = Number(args.timeout ?? 240000);
const includeWrite = Boolean(args['include-write']);
const only = args.ids ? String(args.ids).split(',').map(s => s.trim()) : null;
const skillMode = args.skillMode ?? args['skill-mode'] ?? undefined;
const completion = args.completion === true;
const reviewProcurement = completion ? (await import('./completion.mjs')).reviewProcurement : null;

function log(...parts) { console.log(...parts); }

async function api(path, init) {
  const response = await fetch(`${base}${path}`, {
    headers: { 'content-type': 'application/json' },
    ...init,
  });
  const text = await response.text();
  let body = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = { raw: text }; }
  if (!response.ok) throw Error(`${path} → ${response.status} ${body?.error ?? text.slice(0, 120)}`);
  return body;
}

async function createSession(workspaceId) {
  const session = await api('/api/sessions', { method: 'POST', body: JSON.stringify({ workspaceId }) });
  return session.id;
}

async function sessionConfirmation(sessionId) {
  const view = await api(`/api/sessions/${sessionId}`);
  const plan = view.currentPlan;
  if (!plan) return null;
  return { id: plan.id, version: plan.version, workspaceId: plan.workspaceId, confirmed: Boolean(plan.confirmation), plan: plan.plan };
}

// 发一轮并读 NDJSON 流，直到 run_end 或连接结束。
async function runTurn(sessionId, body) {
  const started = Date.now();
  const signal = AbortSignal.timeout(timeout);
  const events = [];
  let runId = null;
  let endEvent = null;
  let aborted = false;
  let preReadbackText = '';
  let readbackSeen = false;
  let response;
  try {
    response = await fetch(`${base}/api/sessions/${sessionId}/runs`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
      signal,
    });
  } catch (error) {
    throw Error(`运行请求失败：${error.message}（服务未启动或超时）`);
  }
  if (!response.ok) {
    const text = await response.text().catch(() => '');
    throw Error(`运行被拒绝 ${response.status}：${text.slice(0, 200)}`);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  const handle = line => {
    if (!line.trim()) return;
    let event;
    try { event = JSON.parse(line); } catch { if (completion) aborted = true; return; }
    if (event.type === 'run_start') runId = event.id;
    if (event.type === 'run_end') endEvent = event;
    if (event.type === 'plan_readback') readbackSeen = true;
    if (completion && event.type === 'delta' && !readbackSeen) preReadbackText += event.text ?? '';
    if (event.type !== 'delta') events.push(event);
  };
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let index;
      while ((index = buffer.indexOf('\n')) >= 0) {
        handle(buffer.slice(0, index));
        buffer = buffer.slice(index + 1);
      }
    }
    handle(buffer);
  } catch (error) {
    aborted = true;
  } finally {
    reader.cancel().catch(() => {});
  }
  if (!runId) return { runId: null, events, status: 'no-run', ms: Date.now() - started, aborted };
  const record = await fetchRecord(runId);
  return { runId, events, record, status: record?.status ?? endEvent?.status ?? 'unknown', ms: Date.now() - started, aborted,
    ...(completion && { preReadbackText }) };
}

async function fetchRecord(runId) {
  for (let attempt = 0; attempt < 5; attempt++) {
    try {
      const record = await api(`/api/runs/${runId}`);
      if (record.status !== 'running' || attempt === 4) return record;
    } catch { /* 可能在写盘中间，稍后重试 */ }
    await new Promise(resolve => setTimeout(resolve, 500));
  }
  return null;
}

function slim(record) {
  if (!record) return null;
  const { history, resultHistory, context, plans, ...rest } = record;
  return { ...rest, planCount: plans?.length ?? 0, plans: (plans ?? []).map(planDigest) };
}

// 只保留裁判需要的结构信息，去掉模拟数据值等大字段。
function planDigest(item) {
  const plan = item?.plan ?? {};
  const field = f => ({ title: f.title, type: f.type, choices: f.choices, formula: f.formula, relation: f.relation, sourceField: f.sourceField, aggregate: f.aggregate, default_value: f.default_value, unique: f.unique });
  const view = v => ({ title: v.title, type: v.type, field: v.field, sort: v.sort, filters: v.filters });
  const widget = w => ({ title: w.title, type: w.type, table: w.table, field: w.field, group: w.group, aggregate: w.aggregate, view: w.view });
  return {
    id: item.id, version: item.version, counts: item.counts,
    plan: {
      name: plan.name, description: plan.description, goals: plan.goals, assumptions: plan.assumptions, generateSamples: plan.generateSamples,
      tables: (plan.tables ?? []).map(t => ({ key: t.key, title: t.title, fields: (t.fields ?? []).map(field), views: (t.views ?? []).map(view), recordCount: (t.records ?? []).length })),
      relations: (plan.relations ?? []).map(r => ({ title: r.title, from: r.from, to: r.to, type: r.type })),
      dashboards: (plan.dashboards ?? []).map(d => ({ title: d.title, widgets: (d.widgets ?? []).map(widget) })),
    },
  };
}

function turnsOf(item) {
  if (item.turns) return item.turns;
  return [{ input: item.input, confirm: Boolean(item.auto?.auto_confirm) && item.expect_behavior === 'deliver' }];
}

// 用例里可用 {{RUN_ID}} 生成唯一名称，避免重复回归时与已有资源重名。
function fill(text, id) {
  return String(text).replaceAll('{{RUN_ID}}', String(id).slice(-6));
}

const selected = spec.cases.filter(item => !only || only.includes(item.case_id));

mkdirSync(outDir, { recursive: true });
const manifest = { batch, version, startedAt: new Date().toISOString(), base, cases: [] };

for (const item of selected) {
  const turns = turnsOf(item);
  const looksWrite = item.expect_behavior === 'deliver' || item.auto?.no_write === false || turns.some(t => t.confirm);
  if (looksWrite && !includeWrite) {
    log(`· 跳过 ${item.case_id}（写作用例，需 --include-write）`);
    manifest.cases.push({ case_id: item.case_id, skipped: 'write-guard', title: item.title });
    continue;
  }
  log(`\n▶ ${item.case_id} ${item.title ?? ''}`);
  const sessionId = await createSession(completion ? item.workspaceId : undefined);
  const collected = [];
  let failure = null;
  let planReview;
  for (const [index, turn] of turns.entries()) {
    const input = fill(turn.input, sessionId);
    const body = { input, version };
    if (skillMode) body.skillMode = skillMode;
    if (turn.confirm) {
      const ref = await sessionConfirmation(sessionId);
      if (completion && turn.review === 'procurement') {
        const accepted = ref !== null && reviewProcurement(ref.plan);
        planReview = { id: ref?.id, version: ref?.version, workspaceId: ref?.workspaceId, accepted };
        if (!accepted) { failure = '首次方案未满足采购台账的确认条件'; break; }
      }
      if (!ref) { failure = '需要确认但当前没有可确认方案'; break; }
      body.confirmation = { id: ref.id, version: ref.version, workspaceId: ref.workspaceId };
      log(`  轮 ${index + 1}：以方案 v${ref.version} 确认后执行`);
    } else {
      log(`  轮 ${index + 1}：${input.slice(0, 40)}…`);
    }
    try {
      const result = await runTurn(sessionId, body);
      collected.push({ input, runId: result.runId, ms: result.ms, aborted: result.aborted, record: slim(result.record), events: result.events,
        ...(completion && { preReadbackText: result.preReadbackText }) });
      const counts = { tools: result.events.filter(e => e.type === 'tool_start').length, writes: result.events.filter(e => e.type === 'tool_dispatch' && e.write).length, readback: result.events.filter(e => e.type === 'plan_readback').length };
      log(`    → ${result.status} · ${counts.tools} 工具 / ${counts.writes} 写 / ${counts.readback} 回读 · ${(result.record?.usage?.total ?? 0)} tokens · ${(result.ms / 1000).toFixed(1)}s`);
      if (result.aborted) failure = 'run-timeout';
    } catch (error) {
      failure = error.message;
      log(`    ✗ ${error.message}`);
      break;
    }
  }
  const payload = { case: item, sessionId, version, collectedAt: new Date().toISOString(), failure, turns: collected,
    ...(completion && { planReview }) };
  writeFileSync(`${outDir}/${item.case_id}.json`, JSON.stringify(payload, null, 2));
  manifest.cases.push({ case_id: item.case_id, title: item.title, sessionId, failure, turns: collected.map(t => ({ runId: t.runId, status: t.record?.status ?? null, usage: t.record?.usage ?? null, ms: t.ms })) });
}

manifest.finishedAt = new Date().toISOString();
writeFileSync(`${outDir}/manifest.json`, JSON.stringify(manifest, null, 2));
log(`\n✓ 批次写入 ${outDir}`);
if (!completion) log(`  下一步：node checks/metrics.mjs --batch ${batch}`);
