import express from 'express';
import { createServer } from 'node:http';
import { resolve } from 'node:path';
import { db, save, stamp, uid } from './store.mjs';
import { authHeaders, config, connect, list, modelReady, readWorkspace, labelOf, idOf, redact } from './mcp.mjs';
import { modelName, testModel } from './model.mjs';
import { planTurn } from './plan.mjs';
import { workspaceBases, availableApplicationName, renameApplicationPlan } from './application-name.mjs';
import { connectionKey, dashboardPlanLimit, execute, isRunning, prepare, preview } from './build.mjs';
import { examples, samplePlan } from './examples.mjs';

const app=express();
app.disable('x-powered-by');
app.use((req,res,next)=>{
  res.setHeader('Referrer-Policy','no-referrer');
  res.setHeader('X-Content-Type-Options','nosniff');
  res.setHeader('Content-Security-Policy',"default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; object-src 'none'; base-uri 'none'; frame-ancestors 'none'");
  if(!/^(localhost|127\.0\.0\.1|\[::1\])(?::\d+)?$/i.test(req.headers.host??'')) return res.status(403).json({error:'请从本机地址打开应用。'});
  const origin=req.headers.origin;
  if(origin&&origin!==`http://${req.headers.host}`&&origin!==`https://${req.headers.host}`) return res.status(403).json({error:'跨站请求已拒绝。'});
  if(req.path.startsWith('/api/')) res.setHeader('Cache-Control','no-store');
  next();
});
app.use(express.json({limit:'80kb'}));

const reject=(message,status=400)=>{throw Object.assign(Error(message),{status});};
const mode=(value)=>['mock','live'].includes(value)?value:reject('运行模式无效。');
const input=(value,limit)=>typeof value==='string'?value.trim().slice(0,limit):'';
const summary=s=>({id:s.id,title:s.title,mode:s.mode,workspaceId:s.workspaceId,workspaceTitle:s.workspaceTitle??null,baseId:s.baseId,baseTitle:s.baseTitle,updated:s.updated,runStatus:s.run?.status});
function publicRun(run) {
  if(!run) return null;
  const {mapping,tasks,...data}=run;
  const {base,url,...rest}=mapping;
  return {...data,tasks:tasks.map(({beforeIds,response,...t})=>({...t,dashboardLimit:t.dashboardLimit??dashboardPlanLimit(t.tool,t.error)})),baseId:base,url,dashboardUrls:Object.entries(rest).filter(([k])=>k.startsWith('url:')).map(([key,url])=>({key:key.slice(4),url}))};
}
function publicSession(s) {
  const versions=s.versions.map(({connection,tools,request,...version})=>version);
  const current=s.current
    ?versions.find(version=>version.version===s.current.version&&version.workspaceId===s.workspaceId)??null
    :null;
  return {...summary(s),thinking:s.thinking,messages:s.messages,versions,current,run:publicRun(s.run),runs:s.runs.map(publicRun),catalog:s.baseline?.tables?.map(({rows,...t})=>redact(t))??[]};
}
const status=()=>{
  const c=config();
  let host='';
  try{host=new URL(c.url).host;}catch{}
  return {mcpConfigured:Boolean(c.url),mcpDisconnected:db.settings.disconnected===true,mcpRevision:db.settings.connectionRevision??null,hasCredential:Boolean(c.token),workspace:c.workspace,auth:c.auth,host,modelConfigured:modelReady(),model:modelName()};
};
const append=(s,role,text,extra={})=>{s.messages.push({id:uid(),role,text,baseId:s.baseId??null,at:stamp(),...extra});};
const editable=s=>{if(s.thinking||isRunning(s)) reject('当前会话正在处理任务。',409);};
const seal=s=>{if(s.run){s.runs.push(s.run);s.run=null;}};
const fromId=req=>Object.hasOwn(db.sessions,req.params.id)?db.sessions[req.params.id]:reject('会话不存在。',404);

const connectionCapabilities={
  应用:['createBase','listBases'],
  表格:['createTable','createField'],
  视图:['createView','listViews'],
  记录:['createRecords','queryRecords','linkRecords'],
  仪表盘:['createDashboard','createWidget','getWidgetConfigSchema'],
};
const connectionDetails=mcp=>{
  const tools=mcp.tools.map(t=>t.name);
  const available=new Set(tools);
  const capabilities=Object.fromEntries(Object.entries(connectionCapabilities).map(([key,names])=>[key,names.every(name=>available.has(name))]));
  return {toolCount:tools.length,capabilities};
};
const canChangeConnection=()=>{
  if(Object.values(db.sessions).some(s=>s.mode==='live'&&(s.thinking||isRunning(s)))) reject('请等待正在进行的 Live 任务结束。',409);
};

app.get('/api/bootstrap',(_req,res)=>res.json({sessions:Object.values(db.sessions).map(summary).sort((a,b)=>b.updated.localeCompare(a.updated)),settings:status(),examples,sample:samplePlan()}));
app.get('/api/targets',async(req,res)=>{
  const chosen=mode(req.query.mode??'mock');
  const mcp=await connect(chosen);
  try {
    const {workspaces}=await readWorkspace(mcp);
    const selected=req.query.workspace||config().workspace||workspaces[0]?.id;
    const workspaceId=workspaces.some(w=>w.id===selected)?selected:workspaces[0]?.id;
    const bases=workspaceId?list(await mcp.call('listBases',{workspaceId}),'bases').map(x=>({id:idOf(x),title:labelOf(x)})):[];
    res.json({workspaces,workspaceId,bases,...connectionDetails(mcp)});
  }finally{await mcp.close();}
});
app.get('/api/targets/:baseId/entities',async(req,res)=>{
  const chosen=mode(req.query.mode??'mock');
  const selected=input(req.query.workspace,160);
  if(!selected) reject('请选择工作空间。');
  const mcp=await connect(chosen);
  try {
    const {workspaces}=await readWorkspace(mcp);
    if(!workspaces.some(workspace=>workspace.id===selected)) reject('当前工作空间不可访问。',404);
    const bases=list(await mcp.call('listBases',{workspaceId:selected}),'bases');
    const base=bases.find(item=>String(idOf(item))===String(req.params.baseId));
    if(!base) reject('该应用不属于当前工作空间，或已不可访问。',404);
    if(!mcp.tools.some(tool=>tool.name==='getBaseSchema')) reject('当前连接不支持读取应用结构。',409);
    const schema=await mcp.call('getBaseSchema',{baseId:req.params.baseId});
    const tables=list(schema,'tables').map(table=>{
      const fields=Array.isArray(table.fields)?table.fields:Array.isArray(table.columns)?table.columns:[];
      const views=Array.isArray(table.views)?table.views:[];
      return {
        id:idOf(table),
        title:labelOf(table),
        description:table.description??null,
        fieldCount:fields.length,
        views:views.map(view=>({id:idOf(view),title:labelOf(view),type:view.type??'grid'})).filter(view=>view.id&&view.title),
      };
    }).filter(table=>table.id&&table.title);
    let dashboards=[];
    let dashboardError=null;
    if(mcp.tools.some(tool=>tool.name==='listDashboards')) {
      try {
        dashboards=list(await mcp.call('listDashboards',{baseId:req.params.baseId}),'dashboards')
          .map(dashboard=>({id:idOf(dashboard),title:labelOf(dashboard),description:dashboard.description??null}))
          .filter(dashboard=>dashboard.id&&dashboard.title);
      } catch(error) {
        dashboardError=redact(error.message);
      }
    }
    res.json({
      workspaceId:selected,
      baseId:req.params.baseId,
      baseTitle:labelOf(base),
      tables,
      dashboards,
      capabilities:{dashboards:mcp.tools.some(tool=>tool.name==='listDashboards')&&!dashboardError},
      warnings:dashboardError?{dashboards:dashboardError}:{},
    });
  }finally{await mcp.close();}
});
app.put('/api/settings',(req,res)=>{
  canChangeConnection();
  const before=config();
  const {url,token,workspace,auth,clearCredential}=req.body;
  if(typeof url==='string'&&url.trim()){
    let parsed;
    try {parsed=new URL(url.trim());} catch {reject('MCP 地址格式有误。');}
    if(!['http:','https:'].includes(parsed.protocol)||parsed.username||parsed.password) reject('请使用 HTTP(S) 地址，并单独填写凭据。');
    if(db.settings.url!==parsed.href && parsed.href!==config().url && !token) db.settings.token='';
    db.settings.url=parsed.href;
    db.settings.disconnected=false;
  }
  if(typeof token==='string'&&token.trim()) db.settings.token=token.trim().slice(0,8000);
  if(clearCredential===true) db.settings.token='';
  if(typeof workspace==='string') db.settings.workspace=input(workspace,160);
  if(authHeaders.includes(auth)) db.settings.auth=auth;
  const after=config();
  if(after.url!==before.url||after.token!==before.token||after.auth!==before.auth) db.settings.connectionRevision=uid();
  save();res.json(status());
});
app.delete('/api/settings/mcp',(_req,res)=>{
  canChangeConnection();
  Object.assign(db.settings,{url:'',token:'',workspace:'',auth:'xc-mcp-token',disconnected:true,connectionRevision:uid()});
  save();
  res.json(status());
});
app.post('/api/settings/test',async(_req,res)=>{
  const mcp=await connect('live',{refreshTools:true});
  try{
    const {workspaces}=await readWorkspace(mcp);
    const names=mcp.tools.map(t=>t.name);
    res.json({workspaces,toolCount:names.length,capabilities:connectionCapabilities,tools:names});
  }finally{await mcp.close();}
});
app.post('/api/settings/model',async(_req,res)=>{
  const result=await testModel();
  if(typeof result.reply!=='string') reject('模型返回格式无效。');
  res.json({model:modelName()});
});
app.post('/api/sessions',(req,res)=>{
  const chosen=mode(req.body.mode??'mock');
  const baseId=input(req.body.baseId,160)||null;
  const s={id:uid(),mode:chosen,workspaceId:input(req.body.workspaceId,160)||(chosen==='mock'?'demo-team':''),workspaceTitle:input(req.body.workspaceTitle,120)||null,baseId,baseTitle:baseId?(input(req.body.baseTitle,100)||null):null,title:input(req.body.title,80)||'新建会话',messages:[],versions:[],runs:[],current:null,run:null,baseline:{tables:[],dashboards:[]},thinking:false,updated:stamp()};
  db.sessions[s.id]=s;save();res.status(201).json(publicSession(s));
});
app.get('/api/sessions/:id',(req,res)=>res.json(publicSession(fromId(req))));
app.patch('/api/sessions/:id',(req,res)=>{
  const s=fromId(req);editable(s);
  const name=input(req.body.title,80);
  if(!name) reject('请输入会话名称。');
  s.title=name;s.updated=stamp();save();res.json(publicSession(s));
});
app.patch('/api/sessions/:id/context',(req,res)=>{
  const s=fromId(req);editable(s);
  const baseId=req.body.baseId===null?null:input(req.body.baseId,160);
  if(baseId==='') reject('应用上下文无效。');
  if(baseId!==s.baseId) {
    s.baseId=baseId;
    s.baseTitle=baseId?(input(req.body.baseTitle,100)||null):null;
    s.updated=stamp();
    save();
  }
  res.json(publicSession(s));
});
app.patch('/api/sessions/:id/workspace',async(req,res)=>{
  const s=fromId(req);editable(s);
  const workspaceId=input(req.body.workspaceId,160);
  if(!workspaceId) reject('请选择工作空间。');
  let mcp;
  try {
    mcp=await connect(s.mode);
    const {workspaces}=await readWorkspace(mcp);
    const workspace=workspaces.find(item=>item.id===workspaceId);
    if(!workspace) reject('当前工作空间不可访问。',404);
    if(s.workspaceId===workspaceId) {
      s.workspaceTitle=workspace.title;
      s.updated=stamp();
      save();
      return res.json(publicSession(s));
    }
    for(const version of s.versions) {
      if(version.state==='pending'&&(version.workspaceId??s.workspaceId)===s.workspaceId) version.state='superseded';
    }
    if(s.run&&s.run.status!=='running') seal(s);
    s.workspaceId=workspaceId;
    s.workspaceTitle=workspace.title;
    s.baseId=null;
    s.baseTitle=null;
    s.baseline={tables:[],dashboards:[]};
    s.current=null;
    s.updated=stamp();
    save();
    res.json(publicSession(s));
  }finally{
    await mcp?.close().catch(()=>{});
  }
});
app.delete('/api/sessions/:id',(req,res)=>{
  const s=fromId(req);editable(s);delete db.sessions[s.id];save();res.status(204).end();
});
function installPlan(s,result,request,connection) {
  const version=Math.max(0,...s.versions.map(item=>item.version??0))+1;
  const v={
    version,state:'pending',plan:result.plan,workspaceId:s.workspaceId,baseId:s.baseId,connection,tools:result.tools,
    impacts:result.impacts,skill:result.skill,nameConflict:result.nameConflict,nameAdjustment:result.nameAdjustment,
    request,created:stamp(),
  };
  v.tasks=preview({...s,current:v,baseline:result.baseline});
  if(s.current?.state==='pending') s.current.state='superseded';
  seal(s);
  s.baseline=result.baseline;
  s.current=v;s.versions.push(v);
  append(s,'assistant',result.reply,{kind:'plan',version});
}
function startPlanning(s,text,res) {
  if(!s.workspaceId) reject('请选择工作空间。');
  if(s.title==='新建会话') s.title=examples.find(x=>text.includes(x.title))?.title??text.replace(/[\n，。；].*$/s,'').slice(0,21);
  append(s,'user',text);
  s.thinking=true;s.updated=stamp();save();
  res.status(202).json(publicSession(s));
  const connection=s.mode==='live'?connectionKey():null;
  void (async()=>{
    try {
      const result=await planTurn(s,text);
      if(result.kind==='plan') installPlan(s,result,text,connection);
      else append(s,'assistant',result.reply);
    }catch(error){append(s,'assistant',redact(error.message),{kind:'error'});}
    finally{s.thinking=false;s.updated=stamp();save();}
  })();
}
app.post('/api/sessions/:id/message',(req,res)=>{
  const s=fromId(req);editable(s);
  const text=input(req.body.text,4500);
  if(!text) reject('请输入业务需求。');
  startPlanning(s,text,res);
});
function stopNameConflictRun(run) {
  if(!run)return;
  run.status='stopped';
  for(const task of run.tasks) if(['paused','waiting'].includes(task.status)) task.status='stopped';
}
app.post('/api/sessions/:id/name-conflict',async(req,res)=>{
  const s=fromId(req);editable(s);
  const v=s.current;
  const paused=s.run?.status==='paused'&&s.run.version===v?.version?s.run:null;
  const conflict=paused?.nameConflict??(v?.state==='pending'?v.nameConflict:undefined);
  const {choice,version,baseId}=req.body;
  if(!conflict||v.version!==version) reject('名称冲突的方案已更新。',409);
  if(choice==='cancel'){
    stopNameConflictRun(paused);
    v.state='cancelled';
    append(s,'assistant','已取消本次应用搭建。',{baseId:null});
    s.updated=stamp();save();return res.json(publicSession(s));
  }
  if(s.baseId||v.baseId) reject('请先移除当前应用上下文，再处理这个新建方案。',409);
  if(s.mode==='live'&&v.connection!==connectionKey()) reject('MCP 连接已变更，请重新生成方案。',409);
  if(!['rename','existing'].includes(choice)) reject('请选择如何处理名称冲突。');
  if(choice==='existing'&&!conflict.candidates.some(base=>base.id===baseId)) reject('请选择冲突列表中的已有应用。',409);
  const desired=choice==='rename'?input(req.body.name,100):'';
  if(choice==='rename'&&!desired)reject('请输入新应用名称。');
  s.thinking=true;
  let mcp,bases;
  try{
    mcp=await connect(s.mode);
    bases=await workspaceBases(mcp,s.workspaceId);
  }finally{
    await mcp?.close().catch(()=>{});
    s.thinking=false;
  }

  if(choice==='existing'){
    const base=bases.find(item=>item.id===baseId);
    if(!base)reject('该应用已无法访问，请重新选择。',409);
    stopNameConflictRun(paused);
    v.state='superseded';
    seal(s);
    s.baseId=base.id;s.baseTitle=base.title;
    return startPlanning(s,`在当前已有应用「${base.title}」中继续，先检查现有结构，再给出需要的增量方案。原始需求：${v.request??v.plan.description}`,res);
  }
  const name=availableApplicationName(desired,bases);
  const plan=renameApplicationPlan(v.plan,name,conflict.requestedName);
  stopNameConflictRun(paused);
  installPlan(s,{
    ...v,
    plan,
    baseline:s.baseline,
    nameConflict:undefined,
    nameAdjustment:{requestedName:conflict.requestedName},
    reply:`已将新应用名称调整为「${name}」，请核对整体方案并确认。`,
  },v.request,v.connection);
  s.updated=stamp();save();
  return res.json(publicSession(s));
});
app.post('/api/sessions/:id/confirm',(req,res)=>{
  const s=fromId(req);editable(s);
  const v=s.current;
  if(!v||v.state!=='pending'||v.version!==req.body.version) reject('方案已变更，请重新查看并确认当前版本。',409);
  if(v.nameConflict) reject('请先选择如何处理应用名称冲突。',409);
  if((v.baseId??null)!==(s.baseId??null)) reject('请切回这份方案的应用上下文后再确认。',409);
  if(s.mode==='live'&&v.connection!==connectionKey()) reject('MCP 连接已变更，请重新生成方案。',409);
  if(v.impacts.some(i=>i.risk)&&req.body.special!==true) reject('该方案包含高风险操作，需要专项确认。',409);
  prepare(s);
  res.status(202).json(publicSession(s));
  void execute(s);
});
app.post('/api/sessions/:id/cancel',(req,res)=>{
  const s=fromId(req);editable(s);
  if(s.current?.state!=='pending'||req.body.version!==s.current.version) reject('该方案已经更新。',409);
  s.current.state='cancelled';append(s,'assistant','已取消本次方案。你可以继续描述新的需求。',{baseId:s.current.baseId??null});save();
  res.json(publicSession(s));
});
app.post('/api/sessions/:id/stop',(req,res)=>{
  const s=fromId(req);
  if(!isRunning(s)||s.run?.status!=='running') reject('当前没有正在执行的任务。',409);
  s.run.stopRequested=true;save();res.json(publicSession(s));
});
app.post('/api/sessions/:id/retry',(req,res)=>{
  const s=fromId(req);editable(s);
  if(!s.run||!['partial','failed','stopped'].includes(s.run.status)||s.current?.state!=='approved'||s.current.version!==s.run.version) reject('当前方案没有可恢复的执行。',409);
  if((s.run.mapping.base??s.current.baseId??null)!==(s.baseId??null)) reject('请切回这次执行的应用上下文后再重试。',409);
  if(s.mode==='live'&&s.current.connection!==connectionKey()) reject('MCP 连接已变更，请重新规划。',409);
  s.run.error=null;prepare(s,true);
  res.status(202).json(publicSession(s));void execute(s);
});
app.use('/api',(_req,res)=>res.status(404).json({error:'接口不存在。'}));
app.use(express.static(resolve('dist')));
app.use((error,_req,res,_next)=>res.status(error.status??400).json({error:redact(error.message??'请求失败。')}));
const port=Number(process.env.PORT??4386);
export const server=createServer(app).listen(port,'127.0.0.1',()=>console.log(`多维表格智能助手 http://127.0.0.1:${server.address().port}`));
server.on('error',error=>{console.error('启动失败',error.message);process.exitCode=1;});
