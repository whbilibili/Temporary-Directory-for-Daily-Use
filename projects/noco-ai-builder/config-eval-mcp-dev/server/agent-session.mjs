import { stamp, uid } from './store.mjs';
import { planTurn } from './plan.mjs';
import { connectionKey, isRunning, prepare, preview } from './build.mjs';
import { resolvePrompt } from './prompt-registry.mjs';
import { observe } from './observe.mjs';
import { redact } from './mcp.mjs';

export const reject=(message,status=400)=>{throw Object.assign(Error(message),{status});};
export const mode=(value)=>['mock','live'].includes(value)?value:reject('运行模式无效。');
export const input=(value,limit)=>typeof value==='string'?value.trim().slice(0,limit):'';
export const append=(s,role,text,extra={})=>{s.messages.push({id:uid(),role,text,baseId:s.baseId??null,at:stamp(),...extra});};
export const editable=s=>{if(s.thinking||isRunning(s)) reject('当前会话正在处理任务。',409);};
export const seal=s=>{if(s.run){s.runs.push(s.run);s.run=null;}};

export function sessionSummary(s) {
  return {id:s.id,title:s.title,mode:s.mode,workspaceId:s.workspaceId,baseId:s.baseId,baseTitle:s.baseTitle,
    promptVersion:s.mode==='live'?(s.promptVersion??'mvp-1.0'):null,updated:s.updated,thinking:s.thinking,
    pending:s.current?.state==='pending',hasResult:Boolean(s.run||s.runs?.length),runStatus:s.run?.status};
}

export function newSession(body) {
  const chosen=mode(body.mode??'mock');
  const baseId=input(body.baseId,160)||null;
  return {id:uid(),mode:chosen,workspaceId:input(body.workspaceId,160)||(chosen==='mock'?'demo-team':''),baseId,
    baseTitle:baseId?(input(body.baseTitle,100)||null):null,title:input(body.title,80)||'新建会话',
    ...(chosen==='live'?{promptVersion:resolvePrompt().id}:{}),messages:[],versions:[],runs:[],current:null,run:null,
    baseline:{tables:[],dashboards:[]},thinking:false,updated:stamp()};
}

export function planTarget(s,v=s.current) {
  return v.target??{mode:s.mode,workspaceId:s.workspaceId,applicationId:v.baseId??null,application:v.plan?.name};
}

function changeValues(change,baseline) {
  if(!change.tool.startsWith('update')||change.tool==='updateRecords') return null;
  const table=baseline.tables.find(t=>t.key===change.table);
  const find=items=>items?.find(x=>x.id===change.resourceId);
  const original={
    updateTable:()=>table,
    updateField:()=>find(table?.fields),
    updateView:()=>find(table?.views),
    updateDashboard:()=>find(baseline.dashboards),
    updateWidget:()=>find(baseline.dashboards?.flatMap(d=>d.widgets)),
  }[change.tool]?.();
  if(!original) return null;
  const properties=Object.keys(change.payload.field??change.payload);
  return redact(Object.fromEntries(properties.filter(key=>Object.hasOwn(original,key)).map(key=>[key,original[key]])));
}

export function installPlan(s,result,request,connection) {
  const version=(s.current?.version??0)+1;
  const v={
    version,state:'pending',projectTasks:result.projectTasks===true,plan:result.plan,baseId:s.baseId,connection,tools:result.tools,
    impacts:result.impacts,skill:result.skill,nameConflict:result.nameConflict,nameAdjustment:result.nameAdjustment,
    request,created:stamp(),
    target:{mode:s.mode,workspaceId:s.workspaceId,workspace:result.workspaceTitle??s.current?.target?.workspace,
      applicationId:s.baseId??null,application:s.baseId?(result.baseline.title??s.baseTitle??result.plan.name):result.plan.name},
    catalog:result.baseline.tables.map(({rows,...table})=>table),
    changesBefore:result.plan.changes.map(change=>changeValues(change,result.baseline)),
    previousVersion:s.versions.findLast(previous=>['pending','superseded'].includes(previous.state)&&!previous.nameConflict
      &&(previous.baseId??null)===(s.baseId??null)&&previous.connection===connection)?.version,
  };
  v.tasks=preview({...s,current:v,baseline:result.baseline});
  if(s.current?.state==='pending') s.current.state='superseded';
  seal(s);
  s.baseline=result.baseline;
  s.current=v;s.versions.push(v);
  append(s,'assistant',result.reply,{kind:'plan',version});
}

export async function planSession(s,text,connection,options) {
  const result=await planTurn(s,text,options);
  if(result.kind==='plan') {
    installPlan(s,result,text,connection);
    observe('confirmation',{status:'waiting',version:s.current.version,label:'等待确认方案'});
  } else append(s,'assistant',result.reply);
  return result;
}

export function confirmSession(s,body,{workbench=false}={}) {
  editable(s);
  const v=s.current;
  if(!v||v.state!=='pending'||v.version!==body.version) reject('方案已变更，请重新查看并确认当前版本。',409);
  if(v.nameConflict) reject('请先选择如何处理应用名称冲突。',409);
  if((v.baseId??null)!==(s.baseId??null)) reject('请切回这份方案的应用上下文后再确认。',409);
  if(s.mode==='live'&&v.connection!==connectionKey()) reject('MCP 连接已变更，请重新生成方案。',409);
  if(v.impacts.some(i=>i.risk)&&body.special!==true) reject('该方案包含高风险操作，需要专项确认。',409);
  prepare(s,false,workbench?planTarget(s,v):undefined);
  observe('confirmation',{status:'success',version:v.version,label:'已确认当前方案'});
}
