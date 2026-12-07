import express from 'express';
import { z } from 'zod';
import { randomUUID } from 'node:crypto';
import { code, skillInfo, traceOperation } from './desk.mjs';
import { adapterDirectory, config, connect, connectionEvidence, modelReady, toolAccess } from './mcp.mjs';
import { complete, modelParameters, plannerMessages } from './model.mjs';
import { documents, loadBuilderSkill, readSkillFile } from './skill.mjs';
import { activatePrompt, operator, promptRegistry, saveDraft, selectPrompt, variableValues } from './prompt-registry.mjs';
import { promptVariables } from './prompt-variables.mjs';
import { validatePlan } from './schema.mjs';
import { all, credentialFree, fail, get, put, sanitized, safeText } from './desk-storage.mjs';
import { traceSummaryData, usageFields } from './tracing.mjs';
import { observe } from './observe.mjs';
import { changeCases, createDataset, dataset, datasetDetail, datasetList, datasetVersion, deriveDataset, freezeDataset, getCase } from './datasets.mjs';
import { evaluationRouter } from './evaluation-operations.mjs';

export const operationsRouter=express.Router();
operationsRouter.use((req,res,next)=>{
  if(!['GET','HEAD'].includes(req.method)&&!req.is('application/json')) return next(Object.assign(Error('请求须使用 JSON。'),{status:415}));
  next();
});
operationsRouter.get('/status',(req,res)=>res.json(sanitized({
  environment:process.env.OPS_ENVIRONMENT??'本地开发', liveEnvironment:process.env.OPS_EVAL_ENVIRONMENT??'隔离测试环境',operator:operator(req), releaseConfigured:Boolean(process.env.OPS_PUBLISH_TOKEN&&process.env.OPS_OPERATOR_NAME),
  modelConfigured:modelReady(),mcpConfigured:Boolean(config().url), liveWorkspace:process.env.OPS_EVAL_WORKSPACE??null,
})));
operationsRouter.get('/prompts',(_req,res)=>res.json({...promptRegistry(),variables:promptVariables}));
operationsRouter.post('/prompts/drafts',(req,res)=>res.status(201).json(saveDraft(req.body)));
for(const action of ['publish','rollback']) operationsRouter.post('/prompts/'+action,(req,res)=>{
  res.json(activatePrompt(req.body,operator(req,true),action));
});
const debugForm=z.object({versionId:z.string().max(100),input:z.string().trim().min(1).max(4500),
  variables:variableValues,branch:z.enum(['create','modify']).default('create')}).strict();
operationsRouter.post('/prompts/debug/:action',async(req,res)=>{
  if(!['preview','run'].includes(req.params.action)) fail('接口不存在。',404);
  const data=credentialFree(debugForm.parse(req.body));
  const prompt=selectPrompt(data.versionId),skill=loadBuilderSkill();
  const workspace=data.variables.workspace_name??'';
  const context={request:data.input,draft:null,workspace,target:{selected:data.branch==='modify',title:data.variables.target_name,tables:[],dashboards:[]},tools:[],history:[]};
  const {messages}=plannerMessages(context,skill,'',prompt);
  const parameters=modelParameters();
  if(req.params.action==='preview') return res.json({messages:sanitized(messages),model:parameters.model,version:prompt.id});
  const id=randomUUID(), start=performance.now();
  let response,validation,error;
  try {
    await traceOperation({mode:'live',workspaceId:workspace},'debug',async()=>{
      observe('skill',skill);
      response=await complete(context,skill,'',prompt,parameters);
      const t=performance.now();
      try {
        if(response.kind==='plan') validatePlan(response.plan,context.target,data.branch==='create');
        else if(response.kind==='reply'?!response.reply?.trim?.():response.kind!=='read'||typeof response.table!=='string'||!response.table) {
          throw Error('响应不符合 plan、reply 或 read 格式。');
        }
        validation={status:'success',label:'响应结构有效'};
      } catch (cause) {
        validation={status:'failed',error:safeText(cause.message)};
        throw cause;
      } finally {observe('validation',{...validation,ms:Math.round(performance.now()-t)});}
    },{id,source:'debug',promptVersion:prompt.id});
  } catch(cause) { error=safeText(cause.message); }
  const trace=get('traces',id);
  const calls=trace.steps.filter(s=>s.stage==='model'&&s.status!=='running');
  const usage=Object.fromEntries(usageFields.map(key=>[key,
    calls.length&&calls.every(c=>c.usage?.[key]!=null)?calls.reduce((sum,c)=>sum+c.usage[key],0):null]));
  res.json(sanitized({traceId:id,response,validation,error,usage,modelCalls:calls,modelMs:calls.length?calls.reduce((sum,c)=>sum+(c.durationMs??0),0):null,
    elapsedMs:Math.round(performance.now()-start)}));
});

operationsRouter.get('/skills',(_req,res)=>{
  let entry={name:'abs-app-builder',purpose:'新建应用、修改已有应用、校验与恢复',files:documents.map(path=>({path})),registered:true};
  try { entry={...entry,...skillInfo(loadBuilderSkill()),available:true}; }
  catch(error) { entry={...entry,available:false,error:safeText(error.message)}; }
  res.json([entry]);
});
operationsRouter.get('/skills/:name/file',(req,res)=>{
  if(req.params.name!=='abs-app-builder') fail('Skill 未登记。',404);
  res.json({body:safeText(readSkillFile(req.query.path))});
});

const mockTools=adapterDirectory().map(t=>({...t,source:'Mock 适配器',discovered:true,
  description:'使用本地状态提供 '+t.name+' 的模拟行为。'}));
let liveCatalog=null;
function catalogResponse() {
  const settings=config();
  const started=liveCatalog?.connectionRevision;
  const revision=connectionEvidence();
  const current=started===revision?liveCatalog:null;
  const successes=new Set();
  for(const trace of all('traces')) for(const step of trace.steps??[]) {
    if(step.stage==='mcp'&&step.status==='success') {
      const mode=trace.snapshot.mode;
      if(mode==='mock'||trace.snapshot.catalog?.connectionRevision===revision) successes.add(mode+':'+step.tool);
    }
  }
  const connections=[
    {id:'mock',name:'Mock 适配器',configured:true,discovered:true,tools:mockTools},
    {id:'live',name:'NocoDB Live',configured:Boolean(settings.url),discovered:Boolean(current?.discoveredAt),
      discoveredAt:current?.discoveredAt,error:current?.error,tools:current?.tools??[]},
  ];
  for (const c of connections) c.tools=c.tools.map(t=>({...t,verified:successes.has(c.id+':'+t.name)}));
  return connections;
}
operationsRouter.get('/mcp',(_req,res)=>res.json(catalogResponse()));
operationsRouter.post('/mcp/refresh',async(req,res)=>{
  z.object({}).strict().parse(req.body);
  const revision=connectionEvidence();
  try {
    const mcp=await connect('live',{refreshTools:true});
    try {
      const discoveredAt=new Date().toISOString();
      const tools=mcp.tools.map(t=>sanitized({name:t.name,description:t.description,inputSchema:t.inputSchema,
        access:toolAccess(t.name),source:'NocoDB Live · tools/list',discovered:true,discoveredAt}));
      liveCatalog={connectionRevision:revision,discoveredAt,tools};
    } finally { await mcp.close(); }
  } catch(error) {liveCatalog={connectionRevision:revision,tools:[],error:safeText(error.message)};}
  res.json(catalogResponse());
});

operationsRouter.get('/datasets',(_req,res)=>res.json(sanitized(datasetList())));
operationsRouter.post('/datasets',(req,res)=>res.status(201).json(createDataset(req.body)));
operationsRouter.get('/datasets/:id',(req,res)=>res.json(sanitized(datasetDetail(dataset(req.params.id),req.query.version))));
operationsRouter.get('/datasets/:id/versions/:version/cases/:caseId',(req,res)=>{
  res.json(sanitized(getCase(datasetVersion(dataset(req.params.id),req.params.version),req.params.caseId)));
});
operationsRouter.post('/datasets/:id/versions/:version/cases',(req,res)=>{
  res.status(201).json(changeCases(dataset(req.params.id),req.params.version,req.body));
});
operationsRouter.put('/datasets/:id/versions/:version/cases/:caseId',(req,res)=>{
  res.json(changeCases(dataset(req.params.id),req.params.version,req.body,req.params.caseId));
});
for(const [action,handler] of [['freeze',freezeDataset],['derive',deriveDataset]]) {
  operationsRouter.post('/datasets/:id/versions/:version/'+action,(req,res)=>{
    z.object({}).strict().parse(req.body);
    res.json(sanitized(handler(dataset(req.params.id),req.params.version)));
  });
}
operationsRouter.get('/traces',(req,res)=>res.json(traceSummaryData(req.query)));
operationsRouter.get('/traces/:id',(req,res)=>res.json(sanitized(get('traces',req.params.id))));
operationsRouter.get('/traces/:id/export',(req,res)=>res.attachment('trace-'+req.params.id+'.json').json(sanitized(get('traces',req.params.id))));
operationsRouter.get('/configuration',(_req,res)=>res.json(sanitized({code,model:modelParameters(),skill:'abs-app-builder'})));
operationsRouter.use(evaluationRouter);
