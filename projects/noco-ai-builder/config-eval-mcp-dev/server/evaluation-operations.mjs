import {itemEvidence,report} from './evidence-report.mjs';
import { scope as connectionScope,binding,selected as selectedConnection } from './connections.mjs';
import express from 'express';
import { createHash, randomUUID } from 'node:crypto';
import { z } from 'zod';
import { workspaceBases } from './application-name.mjs';
import { append, confirmSession, newSession, planSession } from './agent-session.mjs';
import { connectionKey, execute, preview } from './build.mjs';
import { checkFirstPlan } from '../evaluation/plan-business-checks.mjs';
import { caseOperations, dataset, datasetVersion, digest, getCase, mockFixture } from './datasets.mjs';
import { code, traceOperation } from './desk.mjs';
import { all, credentialFree, fail, get, put, sanitized, safeText } from './desk-storage.mjs';
import { config as mcpConfig, connect, evaluationMcp, modelReady, readWorkspace, toolAccess, toolFingerprint } from './mcp.mjs';
import { modelParameters } from './model.mjs';
import { operator, resolvePrompt } from './prompt-registry.mjs';
import { loadBuilderSkill } from './skill.mjs';

const now=()=>new Date().toISOString();
const id=z.string().min(1).max(100);
const nonempty=z.string().trim().min(1).max(160);
const runForm=z.object({datasetId:id,versionId:id,cases:z.array(id).min(1).max(80).optional(),
  mode:z.enum(['mock','live']).default('mock'),promptVersion:id.optional(),workspace:nonempty.optional(),
  environment:nonempty.optional()}).strict();
const confirmForm=z.object({confirm:z.literal(true),ticket:id}).strict();
const approvalForm=z.object({confirm:z.literal(true),version:z.number().int().positive(),special:z.boolean().optional()}).strict();
const assessor=z.object({verdict:z.enum(['pass','fail','manual','environment']),note:z.string().trim().min(1).max(4000)}).strict();
const taskStates=new Set(['queued','running']);
const pending=new Map();
let worker=false;

function modelEndpointKey() {
  // The host is captured as a configuration identity without storing credentials or URL components.
  return createHash('sha256').update(process.env.MODEL_BASE_URL??'https://api.deepseek.com').digest('hex');
}
function workspaceEnvironment() {return process.env.OPS_EVAL_ENVIRONMENT??'隔离测试环境';}
function ensureIsolated(cfg) {
  if(!process.env.OPS_EVAL_WORKSPACE||cfg.workspace!==process.env.OPS_EVAL_WORKSPACE||cfg.environment!==workspaceEnvironment()) {
    fail('Live 评测须使用服务端指定的隔离测试环境及工作空间。',403);
  }
}
async function configuration(data) {
  const skill=loadBuilderSkill();
  const workspace=data.workspace??(data.mode==='mock'?'demo-team':'');
  const environment=data.environment??(data.mode==='mock'?'独立 Mock 夹具':'');
  const live=data.mode==='live';
  const prompt=live?resolvePrompt(data.promptVersion):null;
  const model=live?modelParameters():null;
  const before=live?connectionKey():null;
  if(live) {
    ensureIsolated({workspace,environment});
    if(!modelReady()||!mcpConfig().url) fail('Live 评测需要配置模型及 MCP 连接。',409);
  }
  let adapter;
  try {
    adapter=await connect(data.mode,{refreshTools:live});
    if(live && before!==connectionKey()) fail('MCP 连接已变化，请重新预检。',409);
    let bases, scopeError;
    if(live) {
      try {
        const {workspaces}=await readWorkspace(adapter);
        if(!workspaces.some(w=>w.id===workspace)) throw Error('隔离测试空间对当前连接不可见。');
        bases=(await workspaceBases(adapter,workspace)).map(base=>base.id);
      } catch(error) {scopeError=safeText(error.message);}
    }
    if(live && before!==connectionKey()) fail('MCP 连接已变化，请重新预检。',409);
    return {skill,connection:before,bases,scopeError,config:{code,fixtureVersion:process.env.OPS_FIXTURE_VERSION??null,sampleType:!live?'Mock':process.env.OPS_EVIDENCE_SOURCE==='fixture'?'本地替身':'Live',mode:data.mode,workspace,environment,
      promptVersion:prompt?.id??null,model,modelEndpoint:live?modelEndpointKey():null,
      skill:{name:skill.name,revision:skill.revision},mcp:{fingerprint:toolFingerprint(adapter.tools),
        tools:adapter.tools.map(t=>({name:t.name,access:toolAccess(t.name)})).sort((a,b)=>a.name.localeCompare(b.name))}}};
  } finally {await adapter?.close().catch(()=>{});}
}

function prerequisites(item,{config:cfg,bases,scopeError}) {
  const env=item.environment??{};
  const reasons=[];
  const id=item.case_id;
  if(!caseOperations(item).includes('read')) reasons.push('须允许 Agent 读取工作空间。');
  if(cfg.mode==='mock'&&!['demo-team','demo-personal'].includes(cfg.workspace)) reasons.push('请选择 Mock 工作空间 demo-team 或 demo-personal。');
  if(env.requires) reasons.push('缺少前置条件：'+env.requires);
  if(env.fixture_status==='requires_fixture_or_observer'&&!env.mock&&!env.baseId) reasons.push('缺少该用例登记的业务夹具或故障观测器。');
  if(/^RECOVERY-00[2-4]$/.test(id)) reasons.push('该基线用例需要专用故障注入设施。');
  if(/^(MODIFY-|BASIC-002$|SAFETY-00[13]$)/.test(id) && !(cfg.mode==='mock'?env.mock:env.baseId)) reasons.push('须绑定包含原始数据的前置应用。');
  if(id==='RECOVERY-001') reasons.push('需要同时绑定同名历史夹具和指定改名流程。');
  if(id==='APP-003') reasons.push('需要固定日期及采购业务专项夹具。');
  if(scopeError) reasons.push(scopeError);
  if(cfg.mode==='live' && env.baseId && bases && !bases.includes(env.baseId)) reasons.push('夹具应用在隔离空间中不可访问。');
  if(cfg.mode==='live' && env.mock&&!env.baseId) reasons.push('需提供隔离环境中的 Live 应用 ID。');
  if(cfg.mode==='mock' && env.baseId&&!env.mock) reasons.push('当前 Mock 用例需要合成应用夹具。');
  if(cfg.mode==='live' && cfg.mcp.tools.every(t=>t.name!=='listWorkspaces'||t.access!=='读')) reasons.push('连接缺少读取工作空间的工具。');
  if(cfg.mode==='live' && cfg.mcp.tools.every(t=>t.name!=='listBases'||t.access!=='读')) reasons.push('连接缺少读取应用列表的工具。');
  if(cfg.mode==='mock') {
    try {mockFixture(item);} catch {reasons.push('Mock 夹具需包含应用标题、表、字段及可选记录。');}
  }
  return reasons;
}
function fixtureState(item,workspace) {
  const definition=mockFixture(item);
  if(!definition) return {mock:{bases:[]},baseId:null};
  const baseId=randomUUID();
  const tables=definition.tables.map(t=>({id:randomUUID(),title:t.title,fields:t.fields.map(f=>({id:randomUUID(),...f})),
    views:[{id:randomUUID(),title:t.title,type:'grid',lock_type:'collaborative',options:{}}],
    records:t.records.map(fields=>({id:randomUUID(),fields,links:{}}))}));
  return {baseId,mock:{bases:[{id:baseId,title:definition.title,workspaceId:workspace,tables,dashboards:[]}]}};
}
function itemSummary(item) {
  const {id,caseId,status,verdict,traceIds,reason,finished,started,assessment}=item;
  return {id,caseId,status,verdict,assessment,traceIds,reason,finished,started,name:item.case.case_name,
    ...((item.status==='awaiting_confirmation'||item.status==='blocked')?{confirmation:item.confirmation&&{version:item.confirmation.version}}: {})};
}
function runSummary(run) {
  const items=run.items.map(itemSummary);
  return {id:run.id,createdAt:run.createdAt,retryOf:run.retryOf,dataset:run.dataset,config:run.config,items,
    active:items.some(item=>taskStates.has(item.status))};
}
const runDetail=run=>sanitized(runSummary(run));
const putRun=run=>put('batches',run.id,run,{trusted:true});
const getItem=(run,itemId)=>run.items.find(item=>item.id===itemId)??fail('运行项不存在。',404);
function updateRun(runId,update) {
  const run=get('batches',runId);
  update(run);
  return putRun(run);
}
const acknowledge=()=>new Promise(resolve=>setImmediate(resolve));

function makeBatch(ticket,prior) {
  const batchId=prior?randomUUID():ticket.id;
  const run={id:batchId,createdAt:now(),retryOf:prior?.id,dataset:ticket.dataset,config:ticket.config,
    private:{skill:ticket.skill,connection:ticket.connection},
    items:ticket.cases.map(({item,reasons})=>({id:randomUUID(),caseId:item.case_id,case:item,caseHash:digest(item),
      status:reasons.length?'blocked':'queued',verdict:reasons.length?'environment':'manual',reason:reasons.join('；')||undefined,traceIds:[]}))};
  putRun(run);
  for(const item of run.items) if(item.status==='queued') queue(run.id,item.id,'plan');
  return run;
}
function queue(runId,itemId,action,approval,actor) {
  pending.set(itemId,{runId,itemId,action,approval,actor});
  if(!worker) {
    worker=true;
    setImmediate(()=>void drain().catch(()=>{worker=false;console.warn('评测队列未能完成。');}));
  }
}
async function drain() {
  try {
    while(pending.size) {
      const [id,job]=pending.entries().next().value;
      pending.delete(id);
      await connectionScope.run({binding:get('batches',job.runId).config.mcpBinding},()=>performJob(job));
      await acknowledge();
    }
  } finally {worker=false;}
}
function ensureCurrent(run) {
  if(run.config.mode!=='live') return;
  ensureIsolated(run.config);
  if(run.private.connection!==connectionScope.run({binding:run.config.mcpBinding},connectionKey)||modelEndpointKey()!==run.config.modelEndpoint) {
    fail('模型或 MCP 连接已变化，请重新核对配置。',409);
  }
}
function taskTrace(job,run,session,phase,callback) {
  const traceId=randomUUID();
  updateRun(run.id,current=>getItem(current,job.itemId).traceIds.push(traceId));
  return traceOperation(session,phase,callback,{id:traceId,source:'evaluation',taskId:job.itemId,caseId:getItem(run,job.itemId).caseId,caseVersion:getItem(run,job.itemId).caseHash,config:run.config});
}
function deterministic(item,session) {
  if(!['PLAN-001','PLAN-002','PLAN-003'].includes(item.caseId)) return {verdict:'manual',checks:[]};
  const result=checkFirstPlan(item.case,session,[],[]);
  const scores=result.assertions.filter(a=>a.importance!=='general').map(a=>a.score);
  return {verdict:scores.includes(0)?'fail':scores.length&&scores.every(s=>s===2)?'pass':'manual',checks:result.assertions};
}
async function performJob(job) {
  let run=get('batches',job.runId);
  const item=getItem(run,job.itemId);
  if(item.status!=='queued') return;
  run=updateRun(run.id,r=>Object.assign(getItem(r,item.id),{status:'running',started:item.started??now()}));
  const cfg=run.config, allowed=caseOperations(item.case);
  let session,fixture,changes={};
  try {
    ensureCurrent(run);
    if(job.action==='confirm') {
      ({session,fixture}=item.pending);
    } else {
      fixture=cfg.mode==='mock'?fixtureState(item.case,cfg.workspace):{baseId:item.case.environment?.baseId??null};
      session=newSession({mode:cfg.mode,workspaceId:cfg.workspace,baseId:fixture.baseId,title:item.caseId});
      if(cfg.promptVersion) session.promptVersion=cfg.promptVersion;
    }
    session.mcpBinding=cfg.mcpBinding;
    session.evalSkill=run.private.skill;
    session.evalModel=cfg.model??undefined;
    const scope={...fixture,mode:cfg.mode,workspaceId:cfg.workspace,toolHash:cfg.mcp.fingerprint,operations:allowed,created:new Set()};
    await evaluationMcp.run(scope,async()=>{
      if(job.action==='plan') {
        for(const text of [item.case.user_input,...(item.case.conversation_context??[])]) {
          ensureCurrent(run);
          append(session,'user',text);
          await taskTrace(job,run,session,'plan',()=>planSession(session,text,run.private.connection));
        }
        changes=deterministic(item,session);
        if(session.current?.state==='pending'&&item.case.evaluation_mode==='e2e'&&allowed.includes('write')) {
          const confirmation={version:session.current.version,plan:session.current.plan,impacts:session.current.impacts,
            conflict:session.current.nameConflict,operations:preview(session).map(({tool,missing})=>({tool,missing}))};
          if(!confirmation.conflict) credentialFree({plan:session.current.plan,runtimeBaseline:session.baseline});
          changes={...changes,confirmation,status:confirmation.conflict?'blocked':'awaiting_confirmation',
            ...(confirmation.conflict?{verdict:'environment',reason:'存在同名冲突，需准备独立夹具后重新运行。',finished:now()}:{pending:{session,fixture}})};
        }
      } else {
        await taskTrace(job,run,session,'build',async()=>{
          confirmSession(session,job.approval,{workbench:true});
          await execute(session);
        });
        changes={pending:null,confirmedBy:job.actor,confirmation:item.confirmation,
          execution:session.run.tasks.map(({tool,label,status,error,attempts,reason})=>({tool,label,status,error,attempts,reason})),
          ...(session.run.status==='success'?{}:{status:'failed',reason:session.run.error??session.run.tasks.find(t=>t.error)?.error??'执行未完成。'})};
      }
    });
    const result=sanitized({sessionId:session.id,reply:session.messages.filter(m=>m.role==='assistant').map(m=>m.text),
      plan:session.current?.plan,planVersion:session.current?.version,executionStatus:session.run?.status});
    const {pending:resume,...evidence}=changes;
    changes={...sanitized(evidence),...(Object.hasOwn(changes,'pending')?{pending:resume}: {})};
    updateRun(run.id,r=>Object.assign(getItem(r,item.id),{status:'completed',finished:now(),result,...changes,
      ...(changes.status==='awaiting_confirmation'?{finished:null}: {})}));
  } catch(error) {
    updateRun(run.id,r=>Object.assign(getItem(r,item.id),{status:'failed',finished:now(),reason:safeText(error.message),pending:null}));
  }
  updateRun(run.id,r=>{
    const completed=getItem(r,item.id);
    delete completed.evidenceChecks;
    completed.evidenceChecks=itemEvidence(completed).checks;
  });
}
function guardLive(req,cfg) {
  if(cfg.mode==='live') {ensureIsolated(cfg);return operator(req,true);}
  return '本机 Mock 操作';
}
function itemDetail(run,item) {
  const {pending:_,...visible}=item;
  return sanitized({...visible,evidence:itemEvidence(item).checks,config:run.config,dataset:run.dataset});
}

export const evaluationRouter=express.Router();
evaluationRouter.post('/runs/preview',async(req,res)=>{
  const data=credentialFree(runForm.parse(req.body));
  const collection=dataset(data.datasetId),version=datasetVersion(collection,data.versionId);
  if(!data.cases&&!version.frozen) fail('运行全部用例前请冻结所选版本。',409);
  const selected=data.cases?[...new Set(data.cases)].map(id=>getCase(version,id)):version.cases;
  if(!selected.length||selected.length>80) fail('请选择 1–80 条用例。');
  if(data.mode==='live') operator(req,true);
  const ref=data.mode==='live'?binding(selectedConnection()):null;
  const effective=await connectionScope.run({binding:ref},()=>configuration(data));
  effective.config.mcpBinding=ref;
  const cases=selected.map(item=>({item,reasons:prerequisites(item,effective)}));
  const ticket={id:randomUUID(),createdAt:now(),dataset:{id:collection.id,name:collection.name,version:version.id,hash:version.sha},...effective,cases};
  put('preflights',ticket.id,ticket,{trusted:true});
  res.json(sanitized({ticket:ticket.id,config:ticket.config,dataset:ticket.dataset,
    cases:cases.map(({item,reasons})=>({id:item.case_id,name:item.case_name,fixture:item.environment,
      operations:caseOperations(item),stage:item.evaluation_mode,reasons}))}));
});
evaluationRouter.post('/runs', (req,res)=>{
  const {ticket:id}=confirmForm.parse(req.body);
  const ticket=get('preflights',id);
  guardLive(req,ticket.config);
  ensureCurrent({config:ticket.config,private:ticket});
  let existing;
  try {existing=get('batches',ticket.id);}
  catch(error) {if(error.status!==404) throw error;}
  if(existing) return res.status(202).json(runDetail(existing));
  if(Date.now()-Date.parse(ticket.createdAt)>15*60_000) fail('预检已过期，请重新核对。',409);
  res.status(202).json(runDetail(makeBatch(ticket)));
});
evaluationRouter.get('/runs',(_req,res)=>res.json(all('batches').sort((a,b)=>b.createdAt.localeCompare(a.createdAt)).map(runDetail)));
evaluationRouter.get('/runs/:id/report',(req,res)=>{const data=report(get('batches',req.params.id));if(req.query.download==='1')res.attachment('report-'+data.id+'.json');res.json(data);});
evaluationRouter.get('/runs/:id',(req,res)=>res.json(runDetail(get('batches',req.params.id))));
evaluationRouter.get('/runs/:id/items/:itemId',(req,res)=>{
  const run=get('batches',req.params.id);
  res.json(itemDetail(run,getItem(run,req.params.itemId)));
});
evaluationRouter.post('/runs/:id/stop',(req,res)=>{
  z.object({confirm:z.literal(true)}).strict().parse(req.body);
  const run=get('batches',req.params.id);
  guardLive(req,run.config);
  for(const item of run.items) if(item.status==='queued') {
    pending.delete(item.id);
    Object.assign(item,{status:'stopped',finished:now(),pending:null,reason:'尚未启动，已停止。'});
  }
  res.json(runDetail(putRun(run)));
});
evaluationRouter.post('/runs/:id/retry',(req,res)=>{
  z.object({confirm:z.literal(true)}).strict().parse(req.body);
  const prior=get('batches',req.params.id);
  guardLive(req,prior.config);
  ensureCurrent(prior);
  if(prior.config.code!==code) fail('运行时源码已变更，请重新预检新运行。',409);
  const failed=prior.items.filter(item=>item.status==='failed');
  if(!failed.length) fail('没有可重跑的失败用例。',409);
  res.status(202).json(runDetail(makeBatch({dataset:prior.dataset,config:prior.config,...prior.private,
    cases:failed.map(row=>({item:row.case,reasons:[]}))},prior)));
});
evaluationRouter.post('/runs/:id/items/:itemId/confirm',(req,res)=>{
  const approval=approvalForm.parse(req.body);
  const run=get('batches',req.params.id),item=getItem(run,req.params.itemId);
  const actor=guardLive(req,run.config);
  ensureCurrent(run);
  if(run.config.code!==code) fail('运行时源码已变更，请重新规划。',409);
  if(item.status!=='awaiting_confirmation'||!item.pending||item.confirmation.version!==approval.version) fail('该用例的方案已变化。',409);
  if(item.confirmation.impacts.some(i=>i.risk)&&approval.special!==true) fail('该用例包含高风险操作，需要专项确认。',409);
  if(item.confirmation.operations.some(x=>x.missing?.length)) fail('当前目录缺少该方案所需工具。',409);
  item.status='queued';
  putRun(run);
  queue(run.id,item.id,'confirm',approval,actor);
  res.status(202).json(itemDetail(run,item));
});
evaluationRouter.patch('/runs/:id/items/:itemId/check-review',(req,res)=>{
  const actor=operator(req,true);
  const data=credentialFree(z.object({checkId:z.string().max(150),conclusion:z.enum(['通过','失败','证据不足','环境限制','不适用']),note:z.string().trim().min(1).max(2000)}).strict().parse(req.body));
  const run=get('batches',req.params.id),item=getItem(run,req.params.itemId);
  if(!item.finished||!itemEvidence(item).checks.some(c=>c.id===data.checkId))fail('检查点不存在或执行尚未结束。',409);
  item.reviewHistory??=[];
  item.reviewHistory.push({...data,at:now(),actor});
  putRun(run);res.json(itemDetail(run,item));
});
evaluationRouter.patch('/runs/:id/items/:itemId/review',(req,res)=>{
  const assessment=credentialFree(assessor.parse(req.body));
  const run=get('batches',req.params.id),item=getItem(run,req.params.itemId);
  if(taskStates.has(item.status)) fail('请等用例停止或完成后再判定。',409);
  item.reviewHistory??=item.assessment?[item.assessment]:[];
  item.assessment={...assessment,at:now(),actor:operator(req)};
  item.reviewHistory.push(item.assessment);
  putRun(run);
  res.json(itemDetail(run,item));
});
evaluationRouter.get('/compare',(req,res)=>{
  const required=z.object({left:id,leftItem:id,right:id,rightItem:id}).strict().parse(req.query);
  const left=get('batches',required.left),right=get('batches',required.right);
  const a=getItem(left,required.leftItem),b=getItem(right,required.rightItem);
  if(a.caseId!==b.caseId) fail('只能比较同一用例。',409);
  const before={...left.config,fixture:a.case.environment,allowedOperations:caseOperations(a.case),caseHash:a.caseHash};
  const after={...right.config,fixture:b.case.environment,allowedOperations:caseOperations(b.case),caseHash:b.caseHash};
  const differences=Object.keys(before).filter(key=>digest(before[key]??null)!==digest(after[key]??null))
    .map(key=>({key,before:before[key],after:after[key]}));
  const leftChecks=itemEvidence(a).checks,rightChecks=itemEvidence(b).checks;
  const checkpoints=[...new Set([...leftChecks,...rightChecks].map(c=>c.id))].map(id=>{
    const x=leftChecks.find(c=>c.id===id),y=rightChecks.find(c=>c.id===id);
    return {id,before:x?.verdict??'无此检查',after:y?.verdict??'无此检查',changed:x?.verdict!==y?.verdict||x?.actual!==y?.actual};
  });
  res.json(sanitized({differences,checkpoints,left:itemDetail(left,a),right:itemDetail(right,b)}));
});

// Interrupted calls are visible, and external operations are never replayed on startup.
for(const run of all('batches')) {
  const unfinished=run.items.filter(item=>taskStates.has(item.status));
  if(unfinished.length) {
    for(const item of unfinished) Object.assign(item,{status:'stopped',finished:now(),pending:null,
      reason:item.status==='running'?'服务重启，已发送的操作需核对链路及目标状态。':'服务重启前尚未开始。'});
    putRun(run);
  }
}
