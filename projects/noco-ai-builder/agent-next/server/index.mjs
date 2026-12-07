import express from 'express';
import { planStore } from './plan-store.mjs';
import { connectionSignature, revise } from '../core/plans.mjs';
import { randomUUID } from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { readConfig, sanitize } from '../core/config.mjs';
import { loadContext, promptCatalog, resolveSkillPack, savePrompt } from '../core/context.mjs';
import { createRunStore } from './runs.mjs';
import { createSessionStore, restoreSession, sessionView } from './sessions.mjs';
import { createWorkspaceBrowser } from './workspaces.mjs';
import { usesMcp } from '../core/intent.mjs';

// The standalone lab keeps traces local even when the parent shell enables LangSmith.
process.env.LANGSMITH_TRACING = 'false';
process.env.LANGSMITH_TRACING_V2 = 'false';
process.env.LANGCHAIN_TRACING = 'false';
process.env.LANGCHAIN_TRACING_V2 = 'false';
const { inspectMcp, runAgent, runtimeVersions } = await import('../core/runtime.mjs');

const validId = /^[a-f0-9-]{36}$/;
const dist = fileURLToPath(new URL('../dist/', import.meta.url));
const runDir = fileURLToPath(new URL('../storage/runs/', import.meta.url));
const fail = (status, message) => { throw Object.assign(Error(message), { status }); };

// 把一轮里的写入轨迹压缩成断点：哪些已确认、哪些结果未知，供下一轮续跑时核对。
function buildCheckpoint(record, events) {
  const dispatched = events.filter(event => event.type === 'tool_dispatch' && event.write);
  const results = new Map(events.filter(event => event.type === 'tool_end').map(event => [event.id, event]));
  const writes = dispatched.map(event => {
    const result = results.get(event.id);
    return { name: event.name, actualArgs: event.actualArgs, status: result?.status ?? 'unknown',
      failureKind: result?.failureKind, writeOutcome: result?.writeOutcome };
  });
  return {
    status: record.status, planId: record.confirmed?.id ?? null, version: record.confirmed?.version ?? null,
    workspaceId: record.mcp?.workspaceId ?? null, modelCalls: record.modelCalls ?? null,
    writes, unknownWrites: writes.filter(write => write.writeOutcome === 'unknown').map(write => write.name),
  };
}

export function createApp(config, { storage = runDir, prompts } = {}) {
  const app = express();
  const store = createRunStore(storage);
  const bindings = createSessionStore(storage);
  const workspaceBrowser = createWorkspaceBrowser(config);
  const sessions = new Map();
  const active = new Map();
  const sessionMcp = workspaceId => workspaceId === config.mcp.workspaceId ? config.mcp :
    { ...config.mcp, workspaceId, workspaceOnly: true };
  const plans = (id, mcp) => planStore(storage, id, { workspaceId: mcp.workspaceId, signature: connectionSignature(mcp) });

  const clean = sanitize(config);
  const isActive = id => active.has(id);
  function previousRun(id, workspaceId) {
    return store.latestAccepted(id, isActive, workspaceId) ?? store.latest(id, isActive, workspaceId);
  }
  function getSession(id) {
    if (typeof id !== 'string' || !validId.test(id) || store.deleted(id)) fail(404, '会话不存在，请新建会话。');
    let session = sessions.get(id);
    if (!session) {
      const binding = bindings.get(id);
      const previous = previousRun(id, binding?.workspaceId);
      if (!previous && !binding) fail(404, '会话不存在，请新建会话。');
      session = { ...(previous ? restoreSession(previous) : { history: [], running: false }), ...binding };
      sessions.set(id, session);
    }
    return session;
  }
  function viewSession(id, session) {
    const mcp = sessionMcp(session.workspaceId);
    return clean({ ...sessionView(id, session),
      currentPlan: plans(id, mcp).current(), turns: store.turns(id, isActive) });
  }

  app.disable('x-powered-by');
  app.use((req, res, next) => {
    if (!/^127\.0\.0\.1(?::[0-9]+)?$/.test(req.headers.host ?? '') ||
        (req.headers.origin && req.headers.origin !== `http://${req.headers.host}`)) {
      return res.status(403).json({ error: '仅允许本机同源访问。' });
    }
    res.set('Cache-Control', 'no-store');
    res.set('X-Content-Type-Options', 'nosniff');
    res.set('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'");
    return next();
  });
  app.use(express.json({ limit: '300kb' }));
  function catalogSignal(res) {
    const controller = new AbortController();
    res.once('close', () => { if (!res.writableEnded) controller.abort(); });
    return controller.signal;
  }
  const options = (version, enabled, workspaceId = config.mcp.workspaceId) =>
    loadContext(version ?? config.promptVersion, enabled ?? config.skillEnabled, prompts, workspaceId);

  app.get('/api/config', (req, res) => {
    res.json(clean({
      buildLimits:config.buildLimits, model: { ...config.model, keyConfigured: Boolean(config.apiKey) }, limits: config.limits, runtime: runtimeVersions,
      mcp: { configured: config.mcp.ready, workspaceId: config.mcp.workspaceId, authHeader: config.mcp.authHeader,
        workspaceOnly: config.mcp.workspaceOnly },
      versions: promptCatalog(prompts), promptVersion: config.promptVersion, skillEnabled: config.skillEnabled, skillMode: config.skillMode,
    }));
  });
  app.get('/api/context/:version', (req, res) => {
    const workspaceId = req.query.session ? getSession(req.query.session).workspaceId : config.mcp.workspaceId;
    res.json(clean(options(req.params.version, req.query.skill === 'true', workspaceId)));
  });
  app.post('/api/prompts', (req, res) => {
    if (!req.is('application/json')) fail(415, '请求需使用 JSON。');
    const { version, content } = req.body ?? {};
    if (clean(content) !== content) fail(400, 'Prompt 含已配置凭据。');
    res.status(201).json(clean(savePrompt(version, content, prompts)));
  });
  app.get('/api/mcp', async (req, res) => {
    const result = await inspectMcp(config);
    res.json({ ...result, modelRequest: result.audit ? store.latestModelRequest() : null });
  });
  app.get('/api/workspaces', async (req, res) => {
    res.json(clean(await workspaceBrowser.list(catalogSignal(res))));
  });
  app.get(['/api/sessions/:id/bases', '/api/sessions/:id/bases/:baseId'], async (req, res) => {
    const { workspaceId } = getSession(req.params.id);
    const result = await workspaceBrowser.browse(workspaceId, req.params.baseId, catalogSignal(res));
    res.json(clean({ workspaceId, ...result }));
  });
  app.post('/api/sessions', async (req, res) => {
    if (!req.is('application/json')) fail(415, '请求需使用 JSON。');
    const id = randomUUID();
    const workspaceId = req.body?.workspaceId ?? config.mcp.workspaceId;
    await workspaceBrowser.assertSelectable(workspaceId, catalogSignal(res));
    const createdAt = new Date().toISOString();
    bindings.save({ id, workspaceId, createdAt });
    const session = { workspaceId, history: [], running: false, createdAt };
    sessions.set(id, session);
    res.status(201).json(viewSession(id, session));
  });
  app.get('/api/sessions', (req, res) => {
    const conversations = store.conversations();
    const ids = new Set(conversations.map(item => item.id));
    for (const { id, createdAt } of bindings.list()) {
      if (!ids.has(id) && !store.deleted(id)) conversations.push({ id, title: '', updatedAt: createdAt });
    }
    res.json(clean(conversations.sort((a, b) => b.updatedAt.localeCompare(a.updatedAt))
      .map(item => ({ ...item, running: Boolean(sessions.get(item.id)?.running) }))));
  });
  app.get('/api/sessions/:id', (req, res) => {
    res.json(viewSession(req.params.id, getSession(req.params.id)));
  });
  app.patch('/api/sessions/:id', async (req, res) => {
    if (!req.is('application/json')) fail(415, '请求需使用 JSON。');
    const { id } = req.params;
    const workspaceId = req.body?.workspaceId;
    let session = getSession(id);
    if (session.running) fail(409, '请等待当前任务结束后切换工作空间。');
    await workspaceBrowser.assertSelectable(workspaceId, catalogSignal(res));
    session = getSession(id);
    if (session.running) fail(409, '请等待当前任务结束后切换工作空间。');
    if (workspaceId !== session.workspaceId) {
      const previous = previousRun(id, workspaceId);
      const history = previous ? restoreSession(previous).history : [];
      const createdAt = session.createdAt ?? new Date().toISOString();
      bindings.save({ id, workspaceId, createdAt });
      Object.assign(session, { workspaceId, history, createdAt });
    }
    res.json(viewSession(id, session));
  });
  app.delete('/api/sessions/:id', (req, res) => {
    if (!req.is('application/json')) fail(415, '请求需使用 JSON。');
    const id = req.params.id;
    const session = getSession(id);
    if (session.running) fail(409, '请先停止任务，待运行结束后再删除会话。');
    store.deleteConversation(id);
    sessions.delete(id);
    res.json({ id, deleted: true });
  });

  app.get('/api/runs', (req, res) => res.json(store.list(isActive)));
  app.get('/api/runs/:id', (req, res) => {
    if (!validId.test(req.params.id)) fail(404, '运行记录不存在。');
    if (req.query.download === '1') res.attachment(`${req.params.id}.json`);
    res.json(store.get(req.params.id, isActive));
  });
  app.post('/api/runs/:id/stop', (req, res) => {
    if (!req.is('application/json')) fail(415, '请求需使用 JSON。');
    const controller = active.get(req.params.id);
    if (!controller) fail(409, '此运行已结束。');
    controller.abort();
    res.json({ stopRequested: true });
  });

  app.post('/api/sessions/:id/runs', async (req, res) => {
    if (!req.is('application/json')) fail(415, '请求需使用 JSON。');
    const session = getSession(req.params.id);
    if (session.running) fail(409, '当前会话正在运行。');
    const mcp = sessionMcp(session.workspaceId);
    const { input, version, skillEnabled, skillMode, approvedTitle, confirmation, resume, workspaceId, confirmations } = req.body ?? {};
    if (workspaceId !== undefined && workspaceId !== session.workspaceId) fail(409, '会话绑定的空间已变更，请刷新页面后重试。');
    if (typeof input !== 'string' || !input.trim() || input.length > 30000) fail(400, '请输入 1 至 30000 字的任务。');
    if (skillEnabled !== undefined && typeof skillEnabled !== 'boolean') fail(400, 'Skill 状态无效。');
    if (skillMode !== undefined && !['routed', 'full'].includes(skillMode)) fail(400, 'Skill 注入模式无效。');
    if (confirmations != null && (!Array.isArray(confirmations) || !confirmations.length ||
        confirmations.some(item => typeof item?.id !== 'string' || !item.id))) fail(400, '删除确认参数无效。');
    if (approvedTitle != null) fail(400,'请先提交并确认结构化方案。');
    if ((confirmation || resume) && (!config.mcp.ready || approvedTitle || (confirmation && resume))) fail(400,'方案确认需要有效的测试环境。');
    if (confirmations && (confirmation || resume || approvedTitle)) fail(400, '删除确认不能与方案确认同时提交。');
    const ledger=plans(req.params.id, mcp);
    const previous=ledger.current();
    // 删除二次确认：用户提交的是上一轮定格下来的待确认操作 id，据此放行对应的删除。
    let confirmedOperations = null;
    if (confirmations) {
      const lastCompleted = store.latest(req.params.id, isActive, session.workspaceId);
      const pending = lastCompleted?.pendingConfirmations ?? [];
      const byId = new Map(pending.map(item => [item.id, item]));
      const missing = confirmations.find(item => !byId.has(item.id));
      if (missing || !pending.length) fail(409, '删除确认已失效，请重新执行操作后再确认。');
      confirmedOperations = confirmations.map(item => byId.get(item.id));
    }
    const clarifyRoundsUsed = store.turns(req.params.id, isActive).filter(turn => (turn.clarifications?.length ?? 0) > 0).length;
    // 断点续跑：上一轮以超时/停止/失败等终态中断，且当时持有已确认方案，
    // 用户本轮只说了「继续」时，自动沿用同一确认版本续建，而不是从零开始。
    const interrupted = ['timeout','stopped','budget_exceeded','failed'];
    const wantsContinue = /^(?:继续|接着|接着做|接着来|继续做|继续执行|接着执行|继续搭建|接着搭建|续建)(?:吧|一下|下|啊)?$/.test(input.trim());
    const lastRun = wantsContinue && !resume && !confirmation ? store.latest(req.params.id, isActive, session.workspaceId) : null;
    const autoResume = lastRun && interrupted.includes(lastRun.status) && lastRun.confirmed?.confirmation
      ? lastRun.confirmed.confirmation : null;
    const resumeRef = resume ?? autoResume;
    if (resumeRef && (!previous?.confirmation || resumeRef.id!==previous.id || resumeRef.version!==previous.version ||
        resumeRef.workspaceId!==session.workspaceId || previous.signature!==connectionSignature(mcp))) fail(409,'续建授权与当前版本或工作空间不一致。');
    const prior=resumeRef ? store.turns(req.params.id,isActive).filter(t=>t.confirmed?.id===previous.id).map(t=>store.get(t.id,isActive)) : [];
    if (resumeRef && !prior.length) fail(409,'缺少已确认版本的执行轨迹。');
    const id=randomUUID();
    const context = loadContext(version ?? config.promptVersion, false, prompts, '', null, false);
    const state = previous ? {phase:resumeRef?'resume_confirmed_build':confirmation?'confirmed_build':'discussion',
        ...(resumeRef?{dispatched:prior.flatMap(r=>r.events.filter(e=>e.type==='tool_end'&&e.sent).map(e=>({name:e.name,status:e.status}))),
          lastVerification:prior.at(-1).verification??null}:{}), planId:previous.id, version:previous.version, plan:previous.plan} : null;
    if (!config.apiKey) fail(400, '请配置 AGENT_NEXT_MODEL_API_KEY。');
    if (!context.prompt.ready) fail(400, '请填入该版本的 System Prompt 原文。');
    if ([input, context.system].some(value => value && clean(value) !== value)) fail(400, '实验输入含已配置凭据。');

    const confirmed=confirmation ? ledger.confirm(confirmation,id) : resumeRef ? previous : null;
    const runConfig = { ...config, mcp, sandbox: mcp.workspaceId === config.mcp.workspaceId,
      limits: confirmed ? config.buildLimits ?? config.limits : config.limits };
    const requestedSkillMode = skillMode ?? config.skillMode ?? 'routed';
    const started = performance.now();
    const controller = new AbortController();
    const inherited=resumeRef ? session.history.filter(message=>message.type==='human') : session.history;
    const record = {
      id, sessionId: req.params.id, input, history: inherited.map(message => message.toDict()),
      confirmed, resumedFrom: resumeRef ? prior.at(-1)?.id : undefined, resumedFromInterrupted: Boolean(autoResume),
      confirmedOperations: confirmedOperations ? clean(confirmedOperations.map(({ name, args }) => ({ name, args }))) : undefined,
      plans:[], startedAt: new Date().toISOString(), status: 'running', context,
      model: config.model, runtime: runtimeVersions, limits: runConfig.limits,
      mcp: { strategy:'pending', configured: mcp.ready, workspaceId: mcp.workspaceId, authHeader: mcp.authHeader,
        workspaceOnly: mcp.workspaceOnly,
        ...(config.mcp.url ? { host: new URL(config.mcp.url).origin } : {}) },
    };
    store.start(clean(record));
    session.running = true;
    active.set(id, controller);
    res.on('close', () => { if (!res.writableEnded) controller.abort(); });
    res.type('application/x-ndjson').flushHeaders();
    const stream = event => {
      if (!res.destroyed) res.write(JSON.stringify(event) + '\n');
    };
    const counts = {discovery:0,protocol:0,modelBusinessAttempts:0,modelBusinessDispatched:0,runtimeScope:0,runtimeVerification:0,blocked:0};
    record.toolCounts=counts;
    const runEvents = [];
    const emit = (type, fields) => {
      if (type==='scope_check_start') counts.runtimeScope++;
      if (type==='tool_start') {
        if (fields.source==='runtime') counts.runtimeVerification++;
        else if (fields.discoverySource==='protocol') counts.protocol++;
        else if (fields.name==='listTools') counts.discovery++;
        else counts.modelBusinessAttempts++;
      }
      if (type==='tool_dispatch' && fields.source==='model' && fields.name!=='listTools') counts.modelBusinessDispatched++;
      if (type==='tool_end' && fields.status==='blocked') counts.blocked++;
      const event = clean({ type, at: new Date().toISOString(), ...fields });
      if (type !== 'delta') { store.event(id, event); runEvents.push(event); }
      stream(event);
    };

    try {
      emit('run_start', { id, version: context.prompt.version, requestedSkillEnabled: skillEnabled ?? config.skillEnabled,
        requestedSkillMode, model: config.model.id, workspaceId: session.workspaceId });
      if (confirmed) emit('plan_confirmed',{id:confirmed.id,version:confirmed.version,workspaceId:confirmed.workspaceId});
      const { history, ...result } = await runAgent({
        config:runConfig, context, history: inherited, input, confirmed,
        prepareContext(route) {
          const planning = ['plan','plan_read','execute'].includes(route);
          const business = planning || usesMcp(route);
          const pack = requestedSkillMode === 'full' ? 'full'
            : resolveSkillPack(route, { confirmed: Boolean(confirmed), resume: Boolean(resume), planConfirmed: Boolean(previous?.confirmation) });
          const effective = business ? loadContext(context.prompt.version, (planning || route === 'operate') && (skillEnabled ?? config.skillEnabled),
            prompts, session.workspaceId, planning ? state : null, true, pack) : context;
          record.context = effective;
          emit('context_loaded',{route,skillEnabled:effective.skill.enabled,skillMode:effective.skill.mode,skillPack:effective.skill.pack,
            skillDocs:effective.skill.docs,skillChars:effective.skill.chars,skillRevision:effective.skill.revision});
          record.mcp.route = route;
          record.mcp.strategy = usesMcp(route) ? 'discovery' : 'none';
          store.update(clean(record));
          return effective;
        }, priorEvents:prior.flatMap(r=>r.events), signal: controller.signal, emit,
        clarifyRoundsUsed, confirmedOperations: confirmedOperations ?? [],
        submitPlan(args) {
          const item=ledger.submit(args,id);
          record.plans.push(item);
          store.update(clean(record));
          return item;
        },
        revisePlan:previous && !confirmed ? args=>{
          const item=ledger.submit(revise(ledger.current(),args),id);
          record.plans.push(item);
          store.update(clean(record));
          return item;
        }:undefined,
        snapshot(details) {
          Object.assign(record.mcp, details);
          store.update(clean(record));
        },
      });
      Object.assign(record, result, { elapsedMs: Math.round(performance.now() - started) });
      // 任何终态只要产生了新消息都要落盘：超时/停止/失败轮次里的工具轨迹
      // 是下一轮核对实际资源和继续执行的唯一依据。
      if (history.length > (record.history?.length ?? 0)) record.resultHistory = history.map(message => message.toDict());
      record.checkpoint = buildCheckpoint(record, runEvents);
      store.update(clean(record));
      session.history = history;
      emit('run_end', { id, ...result, elapsedMs: record.elapsedMs });
    } catch (error) {
      const result = { status: 'failed', error: clean(error.message), elapsedMs: Math.round(performance.now() - started) };
      Object.assign(record, result);
      record.checkpoint = buildCheckpoint(record, runEvents);
      try { store.update(clean(record)); } catch { /* Keep the initial snapshot and recorded events. */ }
      stream({ type: 'run_end', id, ...result });
    } finally {
      active.delete(id);
      session.running = false;
      res.end();
    }
  });

  app.use(express.static(dist, { index: 'index.html' }));
  app.use((error, req, res, next) => {
    if (res.headersSent) return next(error);
    const status = error.status ?? (error.code === 'ENOENT' ? 404 : 500);
    return res.status(status).json({ error: status === 500 ? '实验服务内部错误。' : clean(error.message) });
  });
  return app;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const config = readConfig();
  createApp(config).listen(config.port, '127.0.0.1', () => {
    console.log(`Agent Next · http://127.0.0.1:${config.port}`);
  });
}
