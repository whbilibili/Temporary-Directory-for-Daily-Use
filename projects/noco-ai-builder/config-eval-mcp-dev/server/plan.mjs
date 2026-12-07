import {projectTaskRequest,projectTaskPlan,validateTaskScope} from './project-task-plan.mjs';
import { observe } from './observe.mjs';
import { examples, samplePlan } from './examples.mjs';
import { channel } from 'node:diagnostics_channel';
import { validatePlan } from './schema.mjs';
import { complete, modelParameters } from './model.mjs';
import { resolvePrompt, originalPrompt } from './prompt-registry.mjs';
import { workspaceBases, applicationNameConflict, requestsNewApplication, renameApplicationPlan } from './application-name.mjs';
import { loadBuilderSkill } from './skill.mjs';
import { connect, readWorkspace, list, idOf, redact } from './mcp.mjs';
import { snapshot, materializeChange } from './modify.mjs';

const noSamples=/(?:不需要|无需|不要|不生成|取消|去掉|删除|别生成).{0,10}(?:模拟|样例|示例)数据|不生成模拟数据/;
const requestedSamples=(text)=>!noSamples.test(text)&&/(?:生成|填充|添加|写入|提供).{0,14}(?:模拟|样例|示例)数据/.test(text);
const exampleId=(text)=>examples.find(e=>text.includes(e.title))?.id??[/客户|CRM|商机/i,/研发|项目|迭代/,/招聘|候选人|面试/,/商品|库存|仓库/,/团队|协作|任务/].map((r,i)=>r.test(text)&&examples[i].id).find(Boolean);
function newTable(name,n) {
  return {key:`add${n}`,title:name,description:`登记、协作与跟踪${name}`,
    fields:[{key:'title',title:`${name}名称`,type:'SingleLineText'},{key:'state',title:'状态',type:'SingleSelect',choices:['待处理','进行中','已完成']},{key:'notes',title:'说明',type:'LongText'},{key:'date',title:'登记日期',type:'Date'}],
    views:[{key:'grid',title:`全部${name}`,type:'grid'}],records:Array.from({length:6},(_,i)=>({key:`r${i+1}`,values:{title:`${name}演示 ${i+1}`,state:['待处理','进行中','已完成'][i%3],notes:['待团队确认','已安排负责人','完成验收'][i%3],date:`2026-11-${String(5+i*3).padStart(2,'0')}`}})),
  };
}
function mockPlan(text, draft, baseline) {
  const creating=!baseline.tables.length && !baseline.dashboards?.length && !baseline.selected;
  const example=exampleId(text);
  const read=/统计|查询|多少|分析|列出|有哪些/.test(text)&&!/创建|搭建|增加|新增|修改|调整/.test(text);
  if(read&&baseline.tables.length) {
    const selected=baseline.tables.find(t=>text.includes(t.title))??baseline.tables[0];
    return {kind:'read',table:selected.key};
  }
  if(creating && !draft && !example && !/管理|跟踪|登记|搭建|创建/.test(text)) return {kind:'reply',reply:'你希望管理哪些业务对象？可以描述需要记录的信息、跟踪的流程，或选择一个示例任务。'};
  const generic=!draft&&!example&&creating;
  const genericName=text.match(/(?:创建|搭建|做)(?:一个|一套)?([^，。；\n]{2,20}?)(?:管理系统|管理应用|系统|应用)/)?.[1]??'业务';
  const p=draft?structuredClone(draft):creating?samplePlan(example??'team',noSamples.test(text)):{name:baseline.title,description:'基于当前应用结构的增量修改。',goals:['落实本轮变更'],assumptions:[],generateSamples:requestedSamples(text),tables:[],relations:[],dashboards:[],changes:[]};
  if(generic) {
    const names=text.match(/(?:管理|包含|记录|追踪)([^。；\n]{3,80})/)?.[1]?.split(/[、，和与]/).map(s=>s.trim()).filter(s=>s.length>=2&&s.length<=12).slice(0,5);
    p.name=`${genericName}管理应用`;
    p.description=text.slice(0,240);
    p.goals=[text.slice(0,240)];
    p.tables=(names?.length?names:[genericName]).map((name,i)=>newTable(name,i+1));
    p.relations=[];
    p.dashboards=[{key:'dashboard',title:'业务进展概览',description:'记录状态与总量',widgets:[{key:'total',title:'登记总数',type:'metric',table:p.tables[0].key,aggregate:'count'},{key:'distribution',title:'状态分布',type:'donut',table:p.tables[0].key,group:'state',aggregate:'count'}]}];
  }
  let changed=Boolean(creating&&!draft);
  if(noSamples.test(text)) {p.generateSamples=false;changed=true;}
  const add=text.match(/(?:新增|增加|添加|加)(?:一张|一个|一份|个|张)?\s*([^，。；\n、]{1,18}?)表(?:[，。；\s]|$)/);
  if(add&&(draft||!creating)) {
    const name=add[1].trim().replace(/^(?:一张|一个)/,'');
    if(![...baseline.tables,...p.tables].some(t=>t.title===name)) {p.tables.push(newTable(name,p.tables.length+1));changed=true;}
  }
  const table=[...p.tables,...baseline.tables].find(t=>text.includes(t.title))??p.tables[0]??baseline.tables[0];
  const addField=text.match(/(?:增加|新增|添加|加)(?:一个|一列|个)?[「“「]?([^，。；\n」”]{1,16}?)[」”]?(?:字段|一列)/)
    ??text.match(/(?:增加|新增|添加|加)(截止日期)(?=[，。；\s]|$)/);
  if(addField&&table&&(draft||!creating)) {
    const title=addField[1].trim();
    const type=/日期|时间/.test(title)?'Date':/金额|预算|成本/.test(title)?'Currency':/数量|评分/.test(title)?'Number':'SingleLineText';
    if(table.id) p.changes.push({tool:'createField',table:table.key,title:`新增${title}字段`,payload:{field:{title,type}}});
    else table.fields.push({key:`custom${table.fields.length+1}`,title,type,description:'根据当前会话补充的业务字段'});
    changed=true;
  }
  const status=text.match(/状态.{0,7}(?:为|成)[：:\s]*([^。；\n]+)/);
  if(status&&table&&(draft||!creating)) {
    const opts=status[1].split(/[、，,\/]/).map(x=>x.trim()).filter(Boolean);
    const field=table.fields.find(f=>f.title==='状态');
    if(field&&opts.length>1) {
      if(table.id) p.changes.push({tool:'updateField',table:table.key,resourceId:field.id,title:`调整${table.title}状态选项`,payload:{field:{options:{choices:opts.map(title=>field.options?.choices?.find(old=>old.title===title)??{title})}}}});
      else {field.choices=opts;field.default_value=opts[0];table.records.forEach((row,i)=>{row.values[field.key]=opts[i%opts.length];});}
      changed=true;
    }
  }
  const deletion=text.match(/(?:删除|去掉|移除)(?:一个|一列)?[「“]?([^，。；\n」”]{1,14}?)(?:管理相关|相关)?[」”]?字段/);
  if(deletion&&table&&(draft||!creating)) {
    const f=table.fields.find(f=>f.title.includes(deletion[1].trim()));
    if(f && f!==table.fields[0]) {
      if(table.id) p.changes.push({tool:'deleteField',table:table.key,resourceId:f.id,title:`删除${f.title}字段`,payload:{}});
      else {table.fields=table.fields.filter(x=>x!==f);table.records.forEach(row=>delete row.values[f.key]);}
      changed=true;
    }
  }
  if(/图表|分布|趋势/.test(text)&&(draft||!creating)&& table) {
    const chartTable=add?(p.tables.find(t=>t.title===add[1].trim())??table):table;
    const date=chartTable.fields.find(f=>['Date','DateTime'].includes(f.type));
    const axis=chartTable.fields.find(f=>f.type==='SingleSelect')??date;
    const amount=chartTable.fields.find(f=>['Currency','Number','Decimal'].includes(f.type));
    if(axis){
      const trend=/月份|趋势|按月/.test(text)&&date;
      const target=baseline.dashboards?.find(d=>text.includes(d.title))??baseline.dashboards?.[0];
      if(!p.dashboards.length) p.dashboards.push({key:'dashboard',title:target?.title??'业务补充分析',...(target?{targetId:target.id}:{}),description:'分析本轮指定的业务指标',widgets:[]});
      const widgets=p.dashboards[0].widgets;
      widgets.push({key:`extra${widgets.length}`,title:`${chartTable.title}${trend?'日期趋势':'分类分布'}`,type:trend?'line':'bar',table:chartTable.key,group:(trend?date:axis).key,aggregate:trend&&amount?'sum':'count',...(trend&&amount?{field:amount.key}:{})});
      changed=true;
    }
  }
  if(!changed) return {kind:'reply',reply:'请补充要调整的表格或字段。例如「新增一张风险管理表」或「把客户状态调整为待跟进、合作中、已签约」。'};
  return {kind:'plan',reply:creating?(draft?'我已按你的要求更新应用设计。请核对本次修订和执行范围。':'我已整理业务对象、字段和关联关系，并生成右侧应用方案。你可以继续描述调整，或确认后进入执行。'):'我已读取当前应用结构，并整理了本轮增量修改。请核对目标和影响范围。',plan:p};
}
export async function planTurn(s,text,{planOnly=false}={}) {
  const skillStarted=performance.now();
  let skill;
  try {skill=s.evalSkill??loadBuilderSkill();}
  catch(error) {
    observe('stageFailure',{stage:'skill',error:error.message,durationMs:Math.round(performance.now()-skillStarted)});
    throw error;
  }
  const prompt=s.mode==='live'?resolvePrompt(s.promptVersion??originalPrompt.id):undefined;
  const parameters=s.evalModel??modelParameters();
  observe('skill',{...skill,ms:Math.round(performance.now()-skillStarted)});
  const mcp=await connect(s.mode);
  observe('catalog',mcp.tools);
  try {
    const {workspaces}=await readWorkspace(mcp);
    if(!workspaces.some(w=>w.id===s.workspaceId)) throw Error('当前工作空间不可访问。');
    const bases=await workspaceBases(mcp,s.workspaceId);
    observe('workspaceRead',{name:'listBases',workspace:s.workspaceId});
    const sameTarget=s.current&&(s.current.baseId??null)===(s.baseId??null);
    const previous=sameTarget?s.baseline:undefined;
    let baseline={tables:[],dashboards:[]};
    if(s.baseId) {
      const base=bases.find(b=>b.id===s.baseId);
      if(!base) throw Error('选中的应用已不可访问，请重新选择。');
      baseline={...await snapshot(mcp,s.baseId,previous),title:base.title,selected:true};
    }
    const draft=sameTarget&&s.current.state==='pending'?s.current.plan:null;
    if(draft&&previous?.tables) {
      for(const b of baseline.tables) {
        const old=previous.tables.find(t=>t.id===b.id);
        if(old?.rows) b.rows=[...new Map([...old.rows,...(b.rows??[])].map(r=>[idOf(r),r])).values()];
      }
    }
    const context={request:text,draft,existingApplicationNames:s.baseId?undefined:bases.map(base=>base.title),workspace:workspaces.find(w=>w.id===s.workspaceId)?.title,target:{...baseline,tables:baseline.tables.map(({rows,...t})=>t)},tools:mcp.tools.map(t=>t.name),history:s.messages.filter(m=>m.baseId===(s.baseId??null)).slice(-10).map(({role,text})=>({role,text}))};
    const taskScope=projectTaskRequest(text)||Boolean(draft&&s.current?.projectTasks);
    if(taskScope&&!s.baseId&&!mcp.tools.some(t=>t.name==='createBase'))throw Error('该连接未发现创建应用工具。请显式选择预建沙箱应用后提出在其中建表的需求。');
    if(taskScope&&s.baseId&&!draft&&!/沙箱/.test(text))throw Error('请明确指定在所选预建沙箱中建表。');
    if(taskScope)context.request+='（本次仅创建项目、测试任务两表；负责人 User、截止日期 Date、状态 SingleSelect，任务到项目为多对一真实关联。无视图、数据、仪表盘或已有资源变更。）';
    let out=s.mode==='mock'&&taskScope&&!draft?{kind:'plan',plan:projectTaskPlan(),reply:'请核对两表方案及关联方向。'}:s.mode==='mock'?mockPlan(text,draft,baseline):await complete(context,skill,'',prompt,parameters);
    if(taskScope&&!['plan','reply'].includes(out.kind))throw Error('两表搭建仅接受待确认方案或需求澄清。');
    if(planOnly&&out.kind==='read')throw Error('变更方案不执行记录查询。');
    if(out.kind==='read'){
      const t=baseline.tables.find(t=>t.key===out.table);
      if(!t) throw Error('无法定位查询的数据表。');
      const field=t.fields.find(f=>f.title===out.field);
      const filter=field&&['eq','like'].includes(out.operator)&&typeof out.value==='string'?{field:field.title,operator:out.operator,value:out.value}:undefined;
      const page=await mcp.call('queryRecords',{baseId:s.baseId,tableId:t.id,pageSize:100,...(filter?{filter}:{})});
      t.rows=list(page,'records');
      observe('readback',{label:'查询记录',count:t.rows.length});
      if(s.mode==='mock') return {kind:'reply',reply:`「${t.title}」本次读取了 ${t.rows.length} 条模拟记录${t.rows.length===100?'（最多读取 100 条）':''}。`};
      context.readback={table:t.title,count:t.rows.length,possiblyTruncated:t.rows.length===100,filter,rows:redact(t.rows)};
      out=await complete(context,skill,'',prompt,parameters);
    }
    for(let attempt=0;attempt<2;attempt++) {
      if(out.kind==='reply'&&typeof out.reply==='string'&&out.reply.trim()) {
        observe('validation',{status:'success',label:'澄清或回答'});
        return {kind:'reply',reply:out.reply.slice(0,3000)};
      }
      try {
        if(out.kind!=='plan') throw Error('模型未返回可识别的方案。');
        const rawPlan=noSamples.test(text)&&out.plan?{...out.plan,generateSamples:false}:out.plan;
        const validationStarted=performance.now();
        let plan=validatePlan(rawPlan,baseline,!s.baseId);
        if(!s.baseId && text===examples[0].prompt && (plan.relations.length<3 || plan.generateSamples&&plan.relations.filter(r=>r.links.length).length<3)) {
          throw Error('CRM 示例需要至少三条表间关联，并为关联提供可追溯模拟记录。');
        }
        if(taskScope)validateTaskScope(plan);
        const impacts=[];
        for(const c of plan.changes) {
          const change=materializeChange(c,baseline,s.baseId);
          let dryRun;
          if(change.conversion && mcp.tools.some(t=>t.name==='updateField')) {
            try {dryRun=redact(await mcp.call('updateField',{...change.args,dryRun:true}));} catch {dryRun={note:'当前连接无法完成影响预检查。'};}
          }
          let affected;
          const table=baseline.tables.find(t=>t.key===c.table);
          if(change.risk && table && ['deleteTable','deleteField'].includes(c.tool) && mcp.tools.some(t=>t.name==='countRecords')) {
            try {
              const result=await mcp.call('countRecords',{baseId:s.baseId,tableId:table.id});
              affected=result.count??result.total;
            } catch {}
          }
          impacts.push({title:c.title,target:change.target,risk:change.risk,dryRun,affected,details:redact(c.payload)});
        }
        let reply=String(out.reply??'应用方案已生成。').slice(0,3000);
        let nameConflict=!s.baseId?applicationNameConflict(plan.name,bases):undefined;
        let nameAdjustment=draft?.name===plan.name?s.current.nameAdjustment:undefined;
        if(nameConflict&&requestsNewApplication(text,plan.name)) {
          const {requestedName,suggestedName}=nameConflict;
          plan=renameApplicationPlan(plan,suggestedName,requestedName);
          nameAdjustment={requestedName};
          nameConflict=undefined;
          reply=`工作空间里已有「${requestedName}」。建议将新应用命名为「${suggestedName}」，请随整体方案确认。`;
        }else if(nameConflict) {
          observe('conflict',{taskId:'base',tool:'createBase',status:'paused'});
          reply=`工作空间里已有「${nameConflict.requestedName}」。请确认要在已有应用中继续，还是搭建一个独立的新应用。`;
        }
        observe('validation',{status:'success',label:'方案结构与引用',ms:Math.round(performance.now()-validationStarted)});
        return {kind:'plan',projectTasks:taskScope,reply,plan,baseline,workspaceTitle:context.workspace,tools:mcp.tools.map(t=>t.name),impacts,nameConflict,nameAdjustment,skill:{name:skill.name,revision:skill.revision}};
      } catch(error) {
        const diagnosis=error.issues?.slice(0,8).map(x=>`${x.path.join('.')}: ${x.message}`).join('。')??error.message;
        channel('noco-ai-builder.recovery').publish({phase:'plan_validation',attempt:attempt+1,error:redact(diagnosis)});
        if(attempt||s.mode==='mock') throw Error(`方案校验失败。 ${diagnosis.slice(0,500)}`);
        out=await complete(context,skill,redact(diagnosis).slice(0,1400),prompt,parameters);
      }
    }
  } finally {await mcp.close();}
}
