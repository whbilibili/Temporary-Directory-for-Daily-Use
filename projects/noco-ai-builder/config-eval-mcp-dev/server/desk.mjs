import express from 'express';
import { createHash, randomUUID } from 'node:crypto';
import { readFileSync, readdirSync } from 'node:fs';
import { z } from 'zod';
import { adapterDirectory, connectionEvidence, toolFingerprint } from './mcp.mjs';
import { loadBuilderSkill } from './skill.mjs';
import { plannerPrompt, systemInstructions } from './prompt.mjs';
import { flowPrompts } from './prompt-parts.mjs';
import { modelParameters } from './model.mjs';
import { observers } from './observe.mjs';
import { captureTimeline, finishTrace } from './tracing.mjs';
import { all, credentialFree, fail, get, put, unknown, sanitized } from './desk-storage.mjs';

const sha = value => createHash('sha256').update(value).digest('hex');
const now = () => new Date().toISOString();
const root = new URL('../',import.meta.url);
const bytes = path => readFileSync(new URL(path,root));
const sources = ['server','src'].flatMap(dir => readdirSync(new URL(dir+'/',root)).filter(name=>/\.(mjs|jsx|css|html)$/.test(name)).sort().map(name => dir+'/'+name));
export const code = sha(JSON.stringify([...sources,'package-lock.json','build.mjs','evaluation/plan-business-checks.mjs'].map(p => [p,sha(bytes(p))])));
const parts = {system:systemInstructions,...flowPrompts};
const presets = [
  ['create',false,false],['modify',true,false],['createRepair',false,true],['modifyRepair',true,true],
];
const modeType = z.enum(['mock','live']);
const text = n => z.string().trim().max(n);
const newRecord = z.object({
  caseId:text(100).min(1), mode:modeType, workspace:text(160), base:text(160),
  objective:text(500), branch:z.enum(['create','modify']), traceId:z.string().uuid().optional(),
}).strict();
const review = z.object({
  status:z.enum(['未执行','通过','失败','环境限制']), observation:text(4000), stage:text(120), evidence:text(2000),
}).strict();
const draft = z.object({part:z.enum(['system','repair','retry']),content:z.string().max(16000).refine(s=>s.trim().length>0)}).strict();
const readCaseFile = name => bytes('evaluation/datasets/'+name+'.jsonl').toString().trim().split('\n').map(line=>JSON.parse(line));
const cases = [...readCaseFile('development-candidates-v1'),...readCaseFile('golden_seeds')];
const directory = adapterDirectory();
export function skillInfo(skill) {
  return {name:skill.name,revision:skill.revision,entry:'SKILL.md',
    files:Object.entries(skill.text).map(([path,content])=>({path,sha256:sha(content)}))};
}
function configuration(mode, branch, skill=loadBuilderSkill()) {
  return {
    code,mode,branch,skill:skillInfo(skill),
    model:mode==='mock'?'不调用模型':modelParameters(),
    prompt:mode==='mock'?'不使用模型提示':{
      system:plannerPrompt(skill,{modifying:branch==='modify',correcting:false}),
      correctionSystem:plannerPrompt(skill,{modifying:branch==='modify',correcting:true}),
      flows:flowPrompts,
    },
    catalog:{source:mode==='mock'?'Mock 适配器':'静态适配器（Live 发现目录未知）',tools:directory,observations:[]},
  };
}
function catalogOf(tools, mode) {
  return {source:mode==='mock'?'Mock 适配器':'Live MCP tools/list',
    tools:tools.map(t=>({name:t.name,access:directory.find(row=>row.name===t.name)?.access??'未适配',
      ...(t.inputSchema?{schemaHash:sha(JSON.stringify(t.inputSchema))}:{})})).sort((a,b)=>a.name.localeCompare(b.name)),observations:[]};
}
// Captures only the runtime configuration and scoped tool names, never chat, model outputs,
// MCP arguments, returned business data, URLs or connection fingerprints.
export async function traceOperation(session, phase, work, details={}) {
  const id=details.id??randomUUID(), started=now(), clock=performance.now();
  const snapshot={code,connectionId:session.mcpBinding?.id??details.config?.mcpBinding?.id,connectionVersion:session.mcpBinding?.version??details.config?.mcpBinding?.version,mode:session.mode,branch:phase==='build'?'build':session.baseId?'modify':'create',
    skill:phase==='build'?(session.run?.skill??unknown):unknown,
    model:session.mode==='mock'||phase==='build'?'不调用模型':unknown,
    prompt:session.mode==='mock'||phase==='build'?'不使用模型提示':unknown,
    promptVersion:details.promptVersion??(session.mode==='live'?(session.promptVersion??'mvp-1.0'):null),
    evaluatedConfig:details.config,
    catalog:{source:unknown,tools:[],observations:[]}};
  const trace={id,execution:phase==='build'?(session.run?.react?'react':'fixed'):undefined,sampleType:session.mode==='mock'?'Mock':process.env.OPS_EVIDENCE_SOURCE==='fixture'?'本地替身':'Live',evidenceVersion:1,runId:phase==='build'?session.run?.id:null,caseVersion:details.caseVersion,caseId:details.caseId,sessionId:session.id,source:details.source??'agent',taskId:details.taskId,phase,started,workspace:session.workspaceId||unknown,base:session.baseId||'新建应用',
    planVersion:['confirmation','build'].includes(phase)?session.current?.version??unknown:unknown,snapshot};
  const timeline=captureTimeline(trace);
  trace.status='running';
  const checkpoint=()=>put('traces',id,sanitized(trace),{trusted:true});
  try {checkpoint();} catch {console.warn('本次配置轨迹未能开始保存。');}
  if(details.rejected)timeline('confirmation',{status:'failed',label:'服务端拒绝确认'});
  if(details.confirmed) timeline('confirmation',{status:'success',version:session.current.version,label:'已确认当前方案'});
  function capture(event, value) {
    try{
    timeline(event,value);
    if(event==='reactModel'||event==='reactAction'){
      trace.execution='react';
      trace.runId=session.run?.id;
      snapshot.prompt={version:'react-selector-v1'};
      if(event==='reactModel')snapshot.model={model:value.model,temperature:0,max_tokens:1024};
      checkpoint();
    }
    if(event==='render'&&typeof snapshot.skill==='object') snapshot.skill.injected=[...new Set([...(snapshot.skill.injected??[]),...value.files])];
    if(event==='catalog') snapshot.catalog={...catalogOf(value,session.mode),fingerprint:toolFingerprint(value),...(session.mode==='live'?{connectionRevision:connectionEvidence()}: {})};
    if(event==='skill') snapshot.skill=skillInfo(value);
    if(event==='model') {
      snapshot.model=value.parameters;
      if(typeof snapshot.prompt==='string') snapshot.prompt={systems:[],calls:[]};
      const {systems,calls}=snapshot.prompt;
      if(!systems.includes(value.system)) systems.push(value.system);
      calls.push({systemIndex:systems.indexOf(value.system),attempt:value.attempt,
        flows:[...(value.repair?[flowPrompts.repair]:[]),...(value.retry?[flowPrompts.retry]:[])]});
    }
    const scopedRead=event==='baseRead' && value.base===(session.run?.mapping?.base??session.baseId);
    if(session.mode==='live' && (event==='writeReturned'||event==='workspaceRead'||scopedRead)) {
      const item=event==='writeReturned'?{name:value,evidence:'已确认执行内调用返回成功'}:
        {name:value.name,evidence:scopedRead?'目标应用读取成功':'此空间列举应用成功'};
      if(!snapshot.catalog.observations.some(o=>o.name===item.name)) snapshot.catalog.observations.push(item);
    }
    if(['model','modelResult','mcpCall','confirmation','readback','dispatch'].includes(event)) checkpoint();
    }catch{trace.evidenceIncomplete=true;}
  }
  let error;
  try {
    const result=await observers.run(capture,work);
    if(phase==='plan'&&session.current?.version)trace.planVersion=session.current.version;
    if(phase==='plan'&&result?.kind==='plan') trace.planVersion=session.current?.version??unknown;
    if(phase==='build'){trace.runId=session.run?.id;trace.planVersion=session.current?.version;}
    if(phase==='build')timeline('delivery',{status:session.run?.status,label:'执行交付状态'});
    if(phase==='build'&&['failed','partial'].includes(session.run?.status)) error=Error(session.run.error??session.run.tasks.find(t=>t.error)?.error??'部分任务未完成。');
    return result;
  } catch (cause) { error=cause; throw cause; }
  finally {
    try { finishTrace(trace,clock,error); }
    catch { console.warn('本次配置轨迹未能保存。'); }
  }
}
const summary=({id,createdAt,snapshot,assessment,caseId})=>({id,createdAt,caseId,mode:snapshot.mode,status:assessment.status});
const traceSummary=({id,started,workspace,base,phase,sessionId,planVersion,snapshot})=>({id,started,workspace,base,phase,sessionId,planVersion,mode:snapshot.mode});
export const deskRouter=express.Router();
deskRouter.get('/configuration',(_req,res)=>{
  const skill=loadBuilderSkill();
  res.json(credentialFree({code,parts,skill:skillInfo(skill),model:modelParameters(),directory,
    variants:Object.fromEntries(presets.map(([key,modifying,correcting])=>[key,plannerPrompt(skill,{modifying,correcting})])),
    drafts:all('drafts').sort((a,b)=>b.createdAt.localeCompare(a.createdAt))}));
});
deskRouter.post('/drafts',(req,res)=>{
  const v=draft.parse(req.body),id=randomUUID();
  res.status(201).json(put('drafts',id,{id,...v,base:parts[v.part],createdAt:now()}));
});
deskRouter.get('/index',(_req,res)=>res.json({
  cases:cases.map(c=>({id:c.case_id,name:c.case_name,version:c.case_version,golden:c.is_golden_seed})),
  traces:all('traces').map(traceSummary).sort((a,b)=>b.started.localeCompare(a.started)),
  records:all('records').map(summary).sort((a,b)=>b.createdAt.localeCompare(a.createdAt)),
}));
deskRouter.get('/cases/:id',(req,res)=>{
  const item=cases.find(c=>c.case_id===req.params.id)??fail('未知用例。',404);
  res.json(sanitized(item));
});
deskRouter.get('/traces/:id',(req,res)=>res.json(sanitized(get('traces',req.params.id))));
deskRouter.post('/records',(req,res)=>{
  const v=newRecord.parse(req.body);
  const item=cases.find(c=>c.case_id===v.caseId)??fail('未知用例。');
  const trace=v.traceId?get('traces',v.traceId):null;
  if(trace && trace.snapshot.mode!==v.mode) fail('记录模式与实际轨迹不符。');
  const snapshot={...(trace?.snapshot??configuration(v.mode,v.branch)),
    source:trace?'实际运行轨迹':'创建记录时的配置（未观测运行）',
    target:{workspace:trace?.workspace??(v.workspace||unknown),base:trace?.base??(v.base||unknown),objective:v.objective||unknown},
    caseVersion:item.case_version,caseHash:sha(JSON.stringify(item))};
  const id=randomUUID();
  const record={id,caseId:item.case_id,case:item,createdAt:now(),snapshot,
    trace:trace?traceSummary(trace):null,assessment:{status:'未执行',observation:'',stage:'',evidence:''}};
  res.status(201).json(put('records',id,record));
});
deskRouter.get('/records/:id',(req,res)=>res.json(credentialFree(get('records',req.params.id))));
deskRouter.patch('/records/:id',(req,res)=>{
  const assessment=review.parse(req.body);
  const record=get('records',req.params.id);
  res.json(put('records',record.id,{...record,assessment}));
});
deskRouter.get('/records/:id/export',(req,res)=>{
  const record=credentialFree(get('records',req.params.id));
  res.attachment('evaluation-'+record.caseId+'-'+record.id+'.json').json(record);
});
