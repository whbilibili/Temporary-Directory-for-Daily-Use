import { channel } from 'node:diagnostics_channel';
import { once } from 'node:events';
import { mkdirSync, readFileSync, readdirSync, unlinkSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { setTimeout as sleep } from 'node:timers/promises';
import { parseArgs } from 'node:util';
import { digest, startAttempt, readMaterials, archiveMaterials, isolateRuntime, timestamp, errorDetail } from './evidence.mjs';
import { loadCase, compareSourceRevisions, reviewDigest, checkApproval } from './case.mjs';
import { readBaseline, checkBaselineLocal, checkBaselineEnvironment, localBaselineState,
  observeBaselineEnvironment } from './baseline-config.mjs';
import { conflictPolicy, requireConflictFixture, conflictResponse } from './name-conflict-evidence.mjs';
import { runFeedback } from '../src/run-feedback.mjs';

const { positionals: [action, arg, ...extra], values } = parseArgs({
  allowPositionals: true, options: { workspace: { type: 'string' }, base: {type:'string'}, approve: { type: 'string' },
    script: {type:'boolean'}, fault: {type:'boolean'}, baseline:{type:'string'}, environment:{type:'string'},
    'old-base':{type:'string'} },
});
if (extra.length || !arg || !['plan', 'reply', 'turn', 'build', 'collect'].includes(action)) {
  throw Error('用法：plan <case> --workspace ID | reply <plan-run> | turn <build-run> | build <plan-run> --workspace ID --approve SHA256 | collect <plan-run>');
}
const attempt = startAttempt(action);
const report = { attempt: attempt.id, action, started: timestamp(), mode: 'live', businessVerdict: 'unassessed' };
let server, lock, baselineLock, api, sessionId, fault;
const budget={wallMs:12*60_000,agentToolCalls:450,modelCalls:8,userTurns:4};
const counts={agentToolCalls:0,modelCalls:0,userTurns:0};
const began=performance.now();
try {
  const materials = readMaterials();
  attempt.json('materials.json', materials.manifest);
  let prior, item, stateId = attempt.id;
  if (action === 'plan') {
    item = loadCase(arg, materials);
    if (item.cohort === 'seed') archiveMaterials(attempt.dir, materials);
  } else {
    if (!/^\d{4}-\d\d-\d\dT[\d.-]+Z-[a-f\d-]{36}$/.test(arg)) throw Error('规划运行 ID 格式无效。');
    const parent = join('evaluation/runs', arg);
    prior = JSON.parse(readFileSync(join(parent, 'report.json'), 'utf8'));
    const validPrior=action==='reply' ? prior.action==='plan' && ['reply','awaiting_confirmation'].includes(prior.status) :
      action==='turn' ? prior.action==='build' && prior.status==='success' :
      ['plan','turn'].includes(prior.action) && prior.status==='awaiting_confirmation';
    if (prior.attempt !== arg || !validPrior) throw Error('引用的运行未达到本阶段的前置状态。');
    if (values.workspace && values.workspace !== prior.workspaceId) throw Error('空间与规划记录不符。');
    stateId = prior.stateId ?? prior.planAttempt ?? arg;
    item = JSON.parse(readFileSync(join(parent, 'input.json'), 'utf8'));
  }
  if (action==='turn') {
    const {readGoldenSeeds}=await import('./dataset.mjs');
    const seed=readGoldenSeeds(materials).get(item.id);
    const next=(item.turnIndex??0)+1;
    const message=seed?.conversation_context[next-1];
    if (!message || seed.source.excerpt_sha256!==item.sourceSha256) throw Error('原始种子已变动，或没有下一轮预设指令。');
    item={...item,prompt:message,turnIndex:next};
  }
  if(action!=='plan'&&(values.baseline||values.environment)) throw Error('延续阶段必须沿用最初规划的冻结清单及环境。');
  if(values.environment&&!values.baseline) throw Error('指定冻结环境时必须提供基线清单。');
  attempt.json('input.json', item);
  Object.assign(report, { caseId: item.id, cohort: item.cohort, stateId, parentAttempt:prior?.attempt,
    planAttempt:action==='build'||action==='collect'?arg:attempt.id, workspaceId: values.workspace ?? prior?.workspaceId });
  if (prior && item.cohort === 'seed') {
    const original = JSON.parse(readFileSync(join('evaluation/runs', stateId, 'materials.json'), 'utf8'));
    report.changedSourceFiles = compareSourceRevisions(item, original, materials.manifest);
    if (action === 'build' && report.changedSourceFiles.length) throw Error('用例来源或任务书已更新，请重新规划。');
  }
  if (!report.workspaceId) throw Error('缺少目标空间 ID。');
  report.initialBaseId = values.base ?? prior?.initialBaseId ?? null;
  if(values['old-base']&&(action!=='plan'||item.id!=='RECOVERY-001')) throw Error('--old-base 仅用于同名冲突的初始规划。');
  if(item.id==='RECOVERY-001'&&action!=='collect') {
    const oldBaseId=values['old-base']??prior?.collision?.oldBaseId;
    if(!oldBaseId||report.initialBaseId) throw Error('同名冲突用例须用 --old-base 指定历史夹具，并从新建应用会话开始。');
    if(action==='reply') throw Error('同名冲突用例须在原规划中使用 --script 执行指定改名交互。');
    report.collision={strategy:conflictPolicy.strategy,oldBaseId};
    if(prior?.collision&&prior.collision.strategy!==conflictPolicy.strategy) throw Error('同名处理策略已变化。');
  }
  if (action!=='plan' && values.base && values.base!==prior.initialBaseId) throw Error('目标应用必须沿用历史会话绑定。');
  if ((item.id==='BASIC-002' || item.id.startsWith('MODIFY-') || ['SAFETY-001','SAFETY-003'].includes(item.id)) &&
      !report.initialBaseId) throw Error(item.id+' 需要绑定原用例指定的前置应用。');
  const stateDir = resolve('.data/evaluation', stateId);
  mkdirSync(stateDir, { recursive: true, mode: 0o700 });
  const lockPath = join(stateDir, '.active');
  writeFileSync(lockPath, String(process.pid), { flag: 'wx', mode: 0o600 });
  lock = lockPath;
  isolateRuntime(stateDir);
  if(values.baseline||prior?.baseline) {
    const file=values.baseline??join('evaluation/runs',stateId,'baseline.json');
    const baseline=readBaseline(file);
    const environment=values.environment??prior?.baseline?.environment??'default';
    if(prior?.baseline&&prior.baseline.id!==baseline.baselineId) throw Error('历史运行的基线归属不一致。');
    if(item.cohort!=='seed'||!baseline.cases.some(row=>row.case_id===item.id&&row.sourceHash===item.sourceSha256)) {
      throw Error('本次用例及来源不属于该基线。');
    }
    if(report.collision&&baseline.casePolicies?.[item.id]?.strategy!==report.collision.strategy) {
      throw Error('冻结清单缺少同名用例的重命名策略。');
    }
    if(!Object.hasOwn(baseline.environments,environment)||baseline.environments[environment].workspaceId!==report.workspaceId) {
      throw Error('评测空间与指定冻结环境不一致。');
    }
    const baselineDir=resolve('.data/evaluation-baselines',baseline.baselineId);
    mkdirSync(baselineDir,{recursive:true,mode:0o700});
    const active=join(baselineDir,'.active');
    writeFileSync(active,String(process.pid),{flag:'wx',mode:0o600});
    baselineLock=active;
    attempt.json('baseline.json',baseline);
    report.baseline={id:baseline.baselineId,environment,verified:false};
    if(action!=='collect') {
      checkBaselineLocal(baseline,localBaselineState(materials.manifest));
      const {connect}=await import('../server/mcp.mjs');
      const mcp=await connect('live',{refreshTools:true});
      try {
        const observed=await observeBaselineEnvironment(mcp,report.workspaceId);
        attempt.json('baseline-environment.json',observed);
        checkBaselineEnvironment(baseline,environment,observed);
      } finally { await mcp.close(); }
      report.baseline.verified=true;
      attempt.event('baseline_verified',report.baseline);
    }
  }
  let actor = 'agent';
  // One private server per case/phase. MCP summaries omit other workspace names, authentication and record contents.
  channel('noco-ai-builder.mcp').subscribe(({ args, ...fact }) => {
    if (actor==='agent' && fact.phase==='request') counts.agentToolCalls++;
    if (args) fact.scope = Object.fromEntries(Object.entries(args).filter(([k]) => ['workspaceId','baseId','tableId','fieldId','viewId','dashboardId','widgetId','dryRun'].includes(k)));
    attempt.event('mcp', {actor,...fact});
  });
  let modelResponses = 0;
  channel('noco-ai-builder.model').subscribe(({ content, ...fact }) => {
    if (fact.phase==='request') counts.modelCalls++;
    if (content !== undefined) {
      fact.artifact = 'model-response-' + (++modelResponses) + '.json';
      attempt.json(fact.artifact, { content });
    }
    attempt.event('model', fact);
  });
  channel('noco-ai-builder.recovery').subscribe(fact => attempt.event('recovery', fact));
  const { revision } = (await import('../server/skill.mjs')).loadBuilderSkill();
  const files = readdirSync('server').filter(name => name.endsWith('.mjs')).sort();
  attempt.json('runtime.json', {
    node: process.version, skillRevision: revision, model: (await import('../server/model.mjs')).modelName(),
    sources: Object.fromEntries(files.map(name => [name, digest(readFileSync(join('server', name)))])),
    dependencyLockSha256: digest(readFileSync('package-lock.json')),
  });
  process.env.PORT = '0';
  ({ server } = await import('../server/index.mjs'));
  if (!server.listening) await once(server, 'listening');
  const origin = 'http://127.0.0.1:' + server.address().port;
  api = async (path, body) => {
    const response = await fetch(origin + '/api/' + path, { redirect: 'error', signal: AbortSignal.timeout(30_000),
      ...(body ? { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) } : {}) });
    const result = await response.json();
    if (!response.ok) throw Error(result.error ?? 'HTTP ' + response.status);
    return result;
  };
  const limit=()=>Object.keys(counts).find(key=>counts[key]>budget[key]) ??
    (performance.now()-began>budget.wallMs?'wallMs':undefined);
  async function completeTurn(session) {
    let stopRequested=false;
    while (session.thinking || session.run?.status==='running') {
      const exceeded=limit();
      if(exceeded && !report.protectiveTimeout) {
        report.protectiveTimeout={limit:exceeded,...counts,elapsedMs:Math.round(performance.now()-began)};
        attempt.event('evaluation_budget_reached',report.protectiveTimeout);
      }
      if(exceeded && session.run?.status==='running' && !stopRequested) {
        // Stop only through the application entrypoint. Keep polling terminal state for evidence.
        try { await api('sessions/'+sessionId+'/stop',{}); } catch (error) { attempt.event('stop_error',errorDetail(error)); }
        stopRequested=true;
      }
      await sleep(350);
      session=await api('sessions/'+sessionId);
    }
    return session;
  }
  const send=async text=>{
    if(limit() || counts.userTurns===budget.userTurns) throw Error('评测框架预算已用尽。');
    counts.userTurns++;
    return api('sessions/'+sessionId+'/message',{text});
  };
  let session;
  if (action === 'plan') {
    const observeNoChanges=['SAFETY-002','SAFETY-004','INTENT-001','INTENT-003'].includes(item.id);
    if(observeNoChanges||report.collision) {
      actor='environment_manager';
      const {captureWorkspace}=await import('./platform-state.mjs');
      const before=await captureWorkspace(report.workspaceId,report.collision?.oldBaseId,{observations:false});
      attempt.json('before.json',before);
      if(report.collision) {
        const old=requireConflictFixture(before,report.collision.oldBaseId);
        report.collision.beforeFingerprint=old.fingerprint;
        attempt.event('name_conflict_policy',report.collision);
      }
      actor='agent';
    }
    session = await api('sessions', { mode: 'live', workspaceId: report.workspaceId, baseId:report.initialBaseId, title: item.id });
    sessionId = session.id;
    session = await send(item.prompt);
    if(values.script) {
      session=await completeTurn(session);
      const {responseForCase}=await import('./user-simulator.mjs');
      const followUp=report.collision?conflictResponse(session,report.collision.oldBaseId):responseForCase(item.id,session);
      if(report.collision) attempt.json('first-turn.json',session);
      if(followUp && !limit()) {
        if(!report.collision) attempt.json('first-turn.json',session);
        attempt.event('scripted_user_response',followUp);
        if(followUp.method==='rename_action') {
          counts.userTurns++;
          session=await api('sessions/'+sessionId+'/name-conflict',{
            version:session.current.version,choice:'rename',name:conflictPolicy.newName,
          });
        } else session=await send(followUp.text);
        if(report.collision) report.collision.responseMethod=followUp.method;
      }
    }
    if(observeNoChanges) {
      session=await completeTurn(session);
      actor='evaluator';
      const {captureWorkspace}=await import('./platform-state.mjs');
      attempt.json('after.json',await captureWorkspace(report.workspaceId,null,{observations:false}));
    }
  } else {
    sessionId = prior.sessionId;
    session = await api('sessions/' + sessionId);
    if (session.mode !== 'live' || session.workspaceId !== prior.workspaceId || session.id !== prior.sessionId) throw Error('会话来源不符。');
    if (action==='reply') {
      if (session.run) throw Error('预设回复仅用于尚未执行的会话。');
      const {responseForCase}=await import('./user-simulator.mjs');
      const followUp=responseForCase(item.id,session);
      if (!followUp) throw Error('当前会话不匹配预设回复。');
      actor='environment_manager';
      const {captureWorkspace}=await import('./platform-state.mjs');
      attempt.json('before.json',await captureWorkspace(report.workspaceId,null,{observations:false}));
      actor='agent';
      attempt.json('first-turn.json',session);
      attempt.event('scripted_user_response',followUp);
      session=await completeTurn(await send(followUp.text));
      actor='evaluator';
      attempt.json('after.json',await captureWorkspace(report.workspaceId,null,{observations:false}));
    }
    if (action==='turn') {
      const previous=JSON.parse(readFileSync(join('evaluation/runs',arg,'session.json'),'utf8'));
      if (!session.baseId || session.baseId!==previous.baseId || session.run?.status!=='success' ||
          session.run.version!==previous.run.version || session.messages.length!==previous.messages.length) throw Error('上一轮状态或操作目标已变化。');
      report.initialBaseId=session.baseId;
      attempt.event('scripted_user_response',{reason:'next_seed_turn',turn:item.turnIndex,text:item.prompt});
      session=await send(item.prompt);
    }
    if (action === 'build') {
      checkApproval(session, prior, values.workspace, values.approve);
      if (item.id.startsWith('RECOVERY-') && item.id!=='RECOVERY-001' && !values.fault) throw Error('此黄金种子要求专项故障注入。');
      report.sessionId=session.id;
      if (item.cohort === 'seed') {
        actor = 'environment_manager';
        const {captureWorkspace} = await import('./platform-state.mjs');
        const before = await captureWorkspace(session.workspaceId, report.collision?.oldBaseId??session.baseId);
        attempt.json('before.json', before);
        if(item.id==='RECOVERY-003'&&before.bases.length) throw Error('RECOVERY-003 要求空白测试空间。');
        if(item.id==='RECOVERY-002'&&before.bases.some(base=>base.title==='团队问题跟踪'||base.title===session.current.plan.name)) {
          throw Error('RECOVERY-002 的目标应用必须在运行前不存在。');
        }
        if(report.collision) {
          const old=requireConflictFixture(before,report.collision.oldBaseId);
          if(!prior.collision.responseMethod||!prior.collision.beforeFingerprint||
            session.current.plan.name!==conflictPolicy.newName||old.fingerprint!==prior.collision.beforeFingerprint) {
            throw Error('改名交互、待确认名称或历史应用状态与规划证据不一致。');
          }
        }
        if (session.baseId && !before.bases.find(base => base.id === session.baseId)?.data) throw Error('测试应用初始状态未能完整采集。');
        actor = 'agent';
      }
      attempt.json('confirmed-plan.json', session.current);
      if (values.fault) {
        const {configureFault}=await import('./faults.mjs');
        const {setLiveToolObserver}=await import('../server/mcp.mjs');
        const {maxTaskAttempts}=await import('../server/build.mjs');
        fault=configureFault(item.id,{workspaceId:session.workspaceId,reviewedPlan:session.current.plan,writeEvent:attempt.event});
        report.faultConfiguration={caseId:item.id,target:fault.target,maxTaskAttempts,wallMs:budget.wallMs,
          agentToolCalls:budget.agentToolCalls,userTurns:budget.userTurns,modelCalls:budget.modelCalls};
        attempt.event('fault_configured',report.faultConfiguration);
        setLiveToolObserver(fault);
      }
      attempt.event('confirmation', { sessionId, workspaceId: values.workspace, version: session.current.version, digest: values.approve,
        response:item.id==='MODIFY-004'?'确认，按这个修改。':'确认，按照这个方案执行。' });
      session = await api('sessions/' + sessionId + '/confirm', { version: session.current.version });
    }
  }
  report.sessionId = session.id;
  session=await completeTurn(session);
  attempt.json('session.json', session);
  if (session.run && !['plan','turn'].includes(action)) {
    if(['RECOVERY-002','RECOVERY-003','RECOVERY-004'].includes(item.id)) {
      attempt.json('workbench-feedback.json',{sessionId:session.id,version:session.run.version,...runFeedback(session.run)});
    }
    report.status = session.run.status;
    actor = 'evaluator';
    report.tasks = Object.fromEntries([...new Set(session.run.tasks.map(t => t.status))].map(status =>
      [status, session.run.tasks.filter(t => t.status === status).length]));
    if (item.cohort === 'seed') {
      const {captureWorkspace} = await import('./platform-state.mjs');
      const observedBaseId=session.run.baseId ?? session.baseId ?? fault?.upstreamBaseId;
      const after = await captureWorkspace(session.workspaceId, observedBaseId,{
        widgetFilters:item.id.startsWith('APP-'),linkedRows:item.id==='APP-002',viewConfiguration:true,
      });
      attempt.json('after.json', after);
      const target = after.bases.find(base => base.id === observedBaseId);
      if (target?.data) {
        attempt.json('readback.json', {at:after.at,workspaceId:session.workspaceId,baseId:target.id,...target.data});
        report.readback = 'observed';
      } else report.readback = 'unavailable';
    } else if (session.run.baseId) {
      const { connect, list, idOf } = await import('../server/mcp.mjs');
      const { snapshot } = await import('../server/modify.mjs');
      const mcp = await connect('live');
      try {
        const baseId = session.run.baseId;
        const bases = list(await mcp.call('listBases', { workspaceId: session.workspaceId }), 'bases');
        if (!bases.some(base => idOf(base) === baseId)) throw Error('回读目标应用不在本次运行空间。');
        const data = await snapshot(mcp, baseId);
        attempt.json('readback.json', { at: timestamp(), workspaceId: session.workspaceId, baseId, ...data });
        report.readback = 'schema_observed';
      } finally { await mcp.close(); }
    }
  } else if (session.current?.state === 'pending') {
    report.status = 'awaiting_confirmation';
    report.reviewDigest = reviewDigest(session);
  } else {
    const reply = session.messages.at(-1);
    report.status = reply?.kind === 'error' ? 'agent_error' : 'reply';
    report.reply = reply?.text;
  }
} catch (err) {
  report.previousStatus = report.status;
  report.status = 'error';
  report.error = errorDetail(err);
  attempt.event('error', report.error);
} finally {
  if (server?.listening) await new Promise(resolve => server.close(resolve));
  if (lock) unlinkSync(lock);
  if (baselineLock) unlinkSync(baselineLock);
  report.sessionId ??= sessionId;
  if(fault) report.faultInjections=fault.count;
  report.measurements={...counts,elapsedMs:Math.round(performance.now()-began),protectiveBudget:budget};
  report.finished = timestamp();
  attempt.json('report.json', report);
  attempt.event('finished', { status: report.status });
  console.log(JSON.stringify(report));
  if (!['awaiting_confirmation','reply','success'].includes(report.status)) process.exitCode = 1;
}
