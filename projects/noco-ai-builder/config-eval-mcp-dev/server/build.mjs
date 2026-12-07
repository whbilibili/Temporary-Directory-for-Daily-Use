import {approvalForReact,runReact} from './react-execution.mjs';
import {verifyTaskDelivery} from './project-tasks.mjs';
import { observe } from './observe.mjs';
import { createHash } from 'node:crypto';
import { channel } from 'node:diagnostics_channel';
import { authorizeAdapter, assertSchema, config, connect, idOf, labelOf, list, readWorkspace, redact } from './mcp.mjs';
import { materializeChange, snapshot } from './modify.mjs';
import { save, stamp, uid } from './store.mjs';
import { loadBuilderSkill } from './skill.mjs';
import { workspaceBases, applicationNameConflict, ApplicationNameConflict } from './application-name.mjs';

const wait=(ms)=>new Promise(resolve=>setTimeout(resolve,ms));
const hash=(obj)=>createHash('sha256').update(JSON.stringify(obj)).digest('hex');
export const connectionKey=()=>hash(config());
const nullish=(obj)=>Object.fromEntries(Object.entries(obj).filter(([,v])=>v!==undefined&&v!==null));
const terminal=['success','failed','skipped','stopped'];
const same=(a,b)=>String(a)===String(b);
const includes=(data,wanted)=>{
  if(Array.isArray(wanted)) return Array.isArray(data)&&wanted.length===data.length&&wanted.every((x,i)=>includes(data[i],x));
  if(wanted&&typeof wanted==='object') return Object.entries(wanted).every(([k,v])=>includes(data?.[k],v));
  return data===wanted;
};
const fieldArgs=f=>nullish({title:f.title,type:f.type,description:f.description,default_value:f.default_value,unique:f.unique,
  options:f.choices?{choices:f.choices.map(title=>({title}))}:f.formula?{formula:f.formula}:undefined});
function defaultMatches(field,expected) {
  const {default_value:actual}=field;
  if(same(actual,expected)) return true;
  // NocoDB reads SingleSelect defaults as SQL string literals, even when the write took plain text.
  return (field.type??field.uidt)==='SingleSelect'&&typeof expected==='string'
    &&actual===`'${expected.replaceAll("'","''")}'`;
}
const fieldMatch=(x,args)=>labelOf(x)===args.title
  &&((x.type??x.uidt)===args.type||args.type==='LinkToAnotherRecord'&&x.type==='Links')
  &&(!args.options||includes(x.options,args.options))
  &&(!('default_value' in args)||defaultMatches(x,args.default_value));
const unwrap=(row)=>row?.record??row;
const recordValues=(row)=>row?.fields??row;
const resultId=(value,kind)=>idOf(value)??idOf(value?.[kind])??idOf(value?.data);
const resourceList=(mcp,tool,args,kind)=>mcp.call(tool,args).then(r=>list(r,kind));
function checkResource(kind,reader,params,expected,match=(row,args)=>labelOf(row)===args.title) {
  return {kind,reader,params,expected,match};
}
function checkViewResource(params,expected) {
  return {
    ...checkResource('view','listViews',params,expected,(row,args)=>{
      if(labelOf(row)!==args.title||String(row.type).toLowerCase()!==args.type) return false;
      if(!args.options) return true;
      const {stack_by,...options}=args.options;
      if(!row.options||!includes(row.options,options)) return false;
      return stack_by===undefined||same(row.options.stack_by?.field_id??row.options.stack_by,stack_by?.field_id??stack_by)
        &&(typeof stack_by!=='object'||includes(row.options.stack_by,stack_by));
    }),
    async details(mcp,row) {
      // listViews can omit calendar and view options. The detail endpoint includes them.
      const response=await mcp.call('getView',{baseId:params().baseId,viewId:idOf(row)});
      return response.view??response;
    },
  };
}
async function matchesResource(mcp,resource,row) {
  if(!row) return false;
  const expected=resource.expected();
  if(resource.match(row,expected)) return true;
  if(!resource.details||!expected.options) return false;
  const detail=await resource.details(mcp,row);
  return same(idOf(detail),idOf(row))&&resource.match(detail,expected);
}
export function dashboardPlanLimit(tool,message) {
  if(tool!=='createDashboard'||typeof message!=='string') return undefined;
  const limit=message.match(/reached the limit of (\d+) dashboards? for your plan/i)?.[1];
  return limit===undefined?undefined:Number(limit);
}
function tasksFor(session) {
  const v=session.current, p=v.plan, baseline=session.baseline;
  const graph=[];
  const add=(id,label,tool,deps,args,extra={})=>{graph.push({id,label,tool,deps:[...new Set(deps.filter(Boolean))],args,...extra});return id;};
  const lookup=new Map(baseline.tables.map(t=>[t.key,t]));
  const plans=new Map(p.tables.map(t=>[t.key,t]));
  const r=()=>session.run.mapping;
  const base=()=>r().base;
  const b=()=>({baseId:base()});
  const table=k=>r()[`table:${k}`]??lookup.get(k)?.id;
  const bt=k=>({...b(),tableId:table(k)});
  const field=(t,f)=>r()[`field:${t}:${f}`]??lookup.get(t)?.fields.find(x=>x.key===f)?.id;
  const view=(t,v)=>r()[`view:${t}:${v}`]??lookup.get(t)?.views.find(x=>x.key===v)?.id;
  const sourceField=(t,f)=>plans.get(t)?.fields.find(x=>x.key===f)??lookup.get(t)?.fields.find(x=>x.key===f);
  const depTable=k=>plans.has(k)?`table:${k}`:baseDep;
  const depField=(t,f)=>f&&plans.has(t)?`field:${t}:${f}`:depTable(t);
  const depView=(t,v)=>v&&plans.has(t)?`view:${t}:${v}`:depTable(t);
  const baseDep=v.baseId?null:add('base',`创建应用 · ${p.name}`,'createBase',[],()=>({workspaceId:session.run.target?.workspaceId??session.workspaceId,title:p.name,description:p.description,idempotency_key:`${session.id}:${v.version}`}),{
    resource:checkResource('base','listBases',()=>({workspaceId:session.workspaceId}),()=>({title:p.name})),
  });
  for(const t of p.tables) {
    const primary=t.fields[0];
    const args=()=>fieldArgs(primary);
    add(`table:${t.key}`,`创建表格 · ${t.title}`,'createTable',[baseDep],()=>({...b(),title:t.title,description:t.description,fields:[args()]}),{
      resource:checkResource('table','getTablesList',b,()=>({title:t.title})),
    });
    add(`field:${t.key}:${primary.key}`,`校验显示字段 · ${t.title} / ${primary.title}`,'listFields',[depTable(t.key)],()=>bt(t.key),{primary:args});
    for(const f of t.fields.slice(1)) {
      const rel=p.relations.find(x=>x.key===f.relation);
      const fargs=()=>{
        const a=fieldArgs(f);
        if(rel) {
          a.options={related_field_id:r()[`relation:${rel.key}`]};
          a.options[f.type==='Lookup'?'related_table_lookup_field_id':'related_table_rollup_field_id']=field(rel.to,f.sourceField);
          if(f.type==='Rollup') a.options.rollup_function=f.aggregate;
        }
        return a;
      };
      const formulaDeps=f.formula?t.fields.filter(x=>f.formula.includes(`{${x.title}}`)).map(x=>depField(t.key,x.key)):[];
      add(`field:${t.key}:${f.key}`,`配置字段 · ${t.title} / ${f.title}`,'createField',[depTable(t.key),...formulaDeps,...(rel?[`relation:${rel.key}`,depField(rel.to,f.sourceField)]:[])],()=>({...bt(t.key),field:fargs()}),{
        resource:checkResource('field','listFields',()=>bt(t.key),fargs,fieldMatch),
        option:()=>({type:f.type,value:fargs().options}),
      });
    }
  }
  for(const rel of p.relations) {
    const fargs=()=>({title:rel.title,type:'LinkToAnotherRecord',options:{relation_type:rel.type,related_table_id:table(rel.to)}});
    add(`relation:${rel.key}`,`建立关联 · ${rel.title}`,'createField',[depTable(rel.from),depTable(rel.to)],()=>({...bt(rel.from),field:fargs()}),{
      resource:checkResource('field','listFields',()=>bt(rel.from),fargs,fieldMatch),
      option:()=>({type:'LinkToAnotherRecord',value:fargs().options}),
    });
  }
  for(const t of p.tables) {
    const defaultGrid=t.views.find(v=>v.type==='grid'&&!v.filters?.length);
    for(const v of t.views) {
      const options=()=>v.type==='kanban'?{stack_by:field(t.key,v.field)}:['calendar','gantt','timeline'].includes(v.type)?{date_ranges:[{start_date_field_id:field(t.key,v.field)}]}:undefined;
      const id=`view:${t.key}:${v.key}`;
      const deps=[depTable(t.key),depField(t.key,v.field)];
      const viewKey=v===defaultGrid
        ? add(id,`复用默认表格视图 · ${t.title} / ${v.title}`,'listViews',deps,()=>bt(t.key),{defaultGrid:{table:t.key,title:v.title}})
        : add(id,`配置视图 · ${t.title} / ${v.title}`,'createView',[...deps,v.type==='grid'&&defaultGrid?`view:${t.key}:${defaultGrid.key}`:null],()=>nullish({...bt(t.key),title:v.title,type:v.type,options:options()}),{
          resource:checkViewResource(()=>bt(t.key),()=>({title:v.title,type:v.type,options:options()})),
          verifyTools:['calendar','gantt','timeline','kanban'].includes(v.type)?['getView']:[],
        });
      if(v.sort) add(`sort:${t.key}:${v.key}`,`设置排序 · ${v.title}`,'addSort',[viewKey,depField(t.key,v.sort.field)],()=>({...b(),viewId:view(t.key,v.key),field_id:field(t.key,v.sort.field),direction:v.sort.direction}),{repeatable:true,verify:async(mcp,args)=>list(await mcp.call('listSorts',{baseId:base(),viewId:args.viewId}),'sorts').some(x=>x.field_id===args.field_id&&x.direction===args.direction),verifyTools:['listSorts']});
      if(v.filters?.length) add(`filter:${t.key}:${v.key}`,`设置筛选 · ${v.title}`,'replaceFilters',[viewKey,...v.filters.map(f=>depField(t.key,f.field))],()=>({...b(),viewId:view(t.key,v.key),filter:{group_operator:'AND',filters:v.filters.map(f=>({field_id:field(t.key,f.field),operator:f.operator,value:f.value}))}}),{repeatable:true,verify:async(mcp,args)=>{const result=await mcp.call('listFilters',{baseId:base(),viewId:args.viewId}); function flatten(nodes){return nodes.flatMap(n=>[n,...flatten(n.filters??n.children??[])]);} return args.filter.filters.every(f=>flatten(list(result,'filters')).some(a=>a.field_id===f.field_id&&a.operator===f.operator&&same(a.value,f.value)));},verifyTools:['listFilters']});
    }
    if(!t.records.length) continue;
    const marker={title:'模拟数据标识',type:'SingleLineText',description:'本助手写入的模拟记录批次及逻辑 ID'};
    const markerTask=add(`marker:${t.key}`,`设置模拟批次字段 · ${t.title}`,'createField',[depTable(t.key)],()=>({...bt(t.key),field:marker}),{resource:checkResource('field','listFields',()=>bt(t.key),()=>marker,fieldMatch)});
    const primary=t.fields[0];
    const recordBatch=()=>t.records.map(row=>({fields:{...Object.fromEntries(Object.entries(row.values).map(([f,v])=>[sourceField(t.key,f).title,v])),[marker.title]:`${session.id.slice(0,8)}-V${session.current.version}-${t.key}-${row.key}`}}));
    add(`records:${t.key}`,`写入模拟数据 · ${t.title}（${t.records.length} 条）`,'createRecords',[markerTask,...t.fields.filter(f=>!['Lookup','Rollup','Formula'].includes(f.type)).map(f=>depField(t.key,f.key))],()=>({...bt(t.key),records:recordBatch(),returnFields:[primary.title,marker.title]}),{
      verifyTools:['queryRecords'],
      rows:{table:t.key,marker:marker.title,keys:t.records.map(row=>row.key)},
    });
  }
  for(const rel of p.relations.filter(x=>x.links.length)) {
    add(`links:${rel.key}`,`连接模拟记录 · ${rel.title}`,'linkRecords',[`records:${rel.from}`,`records:${rel.to}`,`relation:${rel.key}`],()=>({...bt(rel.from),fieldId:r()[`relation:${rel.key}`],records:rel.links.map(l=>({id:r()[`row:${rel.from}:${l.from}`],links:l.to.map(k=>({id:r()[`row:${rel.to}:${k}`]}))}))}),{
      repeatable:true,verifyTools:['listLinkedRecords'],verify:async(mcp,a)=>{
        for(const row of a.records) {
          const result=await mcp.call('listLinkedRecords',{...bt(rel.from),fieldId:a.fieldId,recordId:row.id,limit:100});
          const links=result.record!==undefined?(result.record?[result.record]:[]):list(result,'records');
          if(!row.links.every(l=>links.some(x=>same(l.id,idOf(x))))) return false;
        }
        return true;
      },
    });
  }
  for(const d of p.dashboards) {
    const dkey=d.targetId?null:add(`dashboard:${d.key}`,`创建仪表盘 · ${d.title}`,'createDashboard',[baseDep],()=>({...b(),title:d.title,description:d.description}),{
      resource:checkResource('dashboard','listDashboards',b,()=>({title:d.title})),
    });
    for(const [i,w] of d.widgets.entries()) {
      const dash=()=>d.targetId??r()[dkey];
      const type=w.type==='metric'?'metric':'chart';
      const options=()=>{
        const metric=nullish({type:w.aggregate==='count'?'count':'summary',field_id:w.aggregate==='count'?undefined:field(w.table,w.field),aggregation:w.aggregate});
        const axis={field_id:field(w.table,w.group)};
        const data_source=w.view?'view':'table';
        if(type==='metric') return {data_source,metric};
        const data=['pie','donut'].includes(w.type)?{category:axis,value:metric}:{x_axis:axis,y_axis:{fields:[{field_id:field(w.table,w.field??w.group),aggregation:w.aggregate}]}};
        return {chart_type:w.type,data_source,data};
      };
      const deps=[dkey,depTable(w.table),depField(w.table,w.field),depField(w.table,w.group),depView(w.table,w.view),...`sort filter`.split(' ').map(k=>`${k}:${w.table}:${w.view}`).filter(k=>graph.some(t=>t.id===k))];
      add(`widget:${d.key}:${w.key}`,`配置组件 · ${w.title}`,'createWidget',deps,()=>nullish({...b(),dashboardId:dash(),title:w.title,type,table_id:table(w.table),view_id:w.view?view(w.table,w.view):undefined,options:options(),position:{x:(i%2)*6,y:Math.floor(i/2)*4,w:6,h:4}}),{
        resource:checkResource('widget','listWidgets',()=>({...b(),dashboardId:dash()}),()=>({title:w.title,options:options(),table_id:table(w.table)}),(row,a)=>labelOf(row)===a.title&&row.table_id===a.table_id&&includes(row.options,a.options)),
        widget:()=>({type,value:options()}),
      });
    }
  }
  for(const [index,c] of p.changes.entries()) {
    const args=()=>materializeChange(c,baseline,base()).args;
    const meta=changeMeta(c,baseline,args);
    add(`change:${index}`,c.title,c.tool,index?[`change:${index-1}`]:[],args,meta);
  }
  const link=(kind,id,params,deps)=>add(id,kind==='base'?'获取应用访问链接':'获取仪表盘访问链接','getAppUrl',deps,()=>({...b(),kind,...params()}),{url:true});
  if(session.mode==='live') {
    link('base','url',()=>({}),[baseDep]);
    for(const d of p.dashboards) link('dashboard',`url:${d.key}`,()=>({dashboardId:d.targetId??r()[`dashboard:${d.key}`]}),d.targetId?[]:[`dashboard:${d.key}`]);
  }
  const keys=new Set();
  const sorted=[];
  while(sorted.length<graph.length) {
    const next=graph.filter(x=>!keys.has(x.id)&&x.deps.every(k=>keys.has(k)));
    if(!next.length) throw Error('任务依赖存在循环或缺失。');
    for(const t of next){keys.add(t.id);sorted.push(t);}
  }
  return sorted;
}
function changeMeta(change,baseline,args) {
  const c=change, t=baseline.tables.find(x=>x.key===c.table);
  const a=()=>args();
  const tableArgs=()=>({baseId:a().baseId,tableId:t.id});
  if(c.tool==='createField') return {
    resource:checkResource('field','listFields',tableArgs,()=>a().field,fieldMatch),
    option:()=>({type:a().field.type,value:a().field.options}),
  };
  if(c.tool==='createView') return {
    resource:checkViewResource(tableArgs,a),
    verifyTools:c.payload.options?['getView']:[],
  };
  if(c.tool==='createRecords') return {unrepeatable:true,verifyTools:['queryRecords'],verify:async(mcp,x,result)=>{
    if(!result) return false;
    const ids=list(result,'records').map(idOf);
    if(ids.length!==x.records.length||ids.some(id=>id===undefined)) return false;
    for(const [i,id] of ids.entries()){
      const data=await mcp.call('getRecord',{...tableArgs(),recordId:id});
      if(!includes(recordValues(unwrap(data)),x.records[i].fields)) return false;
    }
    return true;
  }};
  if(c.tool==='updateRecords'||c.tool==='deleteRecords') return {
    repeatable:true,verifyTools:['getRecord','queryRecords'],verify:async(mcp,x)=>{
      for(const row of x.records){
        if(c.tool==='deleteRecords'){
          const result=await mcp.call('queryRecords',{...tableArgs(),pageSize:2,filter:{field:'Id',operator:'eq',value:row.id}});
          if(list(result,'records').some(r=>same(idOf(r),row.id))) return false;
        }else{
          const result=await mcp.call('getRecord',{...tableArgs(),recordId:row.id});
          if(!includes(recordValues(unwrap(result)),row.fields)) return false;
        }
      }
      return true;
    }};
  const descriptor={
    updateTable:['getTablesList',{kind:'tables',id:t?.id}],
    deleteTable:['getTablesList',{kind:'tables',id:t?.id}],
    updateField:['listFields',{kind:'fields',id:c.resourceId}],
    deleteField:['listFields',{kind:'fields',id:c.resourceId}],
    updateView:['getView',{key:'viewId',id:c.resourceId}],
    updateDashboard:['getDashboard',{key:'dashboardId',id:c.resourceId}],
    updateWidget:['getWidget',{key:'widgetId',id:c.resourceId}],
  }[c.tool];
  const [reader,{kind,id,key}]=descriptor;
  const match=(result)=>{
    if(c.tool!=='updateField') return includes(result,c.payload);
    const {default_value, ...field}=c.payload.field;
    return includes(result,field)&&(!('default_value' in c.payload.field)||defaultMatches(result,default_value));
  };
  return {repeatable:true,verifyTools:[reader],
    ...(c.tool==='updateField'?{option:()=>({type:a().field.type??t.fields.find(x=>x.id===id)?.type,value:a().field.options})}:{}),
    ...(c.tool==='updateWidget'&&c.payload.options?{widget:()=>({type:baseline.dashboards.flatMap(d=>d.widgets).find(w=>w.id===id)?.type,value:a().options})}:{}),
    verify:async(mcp,x)=>{
      if(key){const result=await mcp.call(reader,{baseId:x.baseId,[key]:id});return match(result?.[key.replace('Id','')]??result);}
      const args=kind==='tables'?{baseId:x.baseId}:tableArgs();
      const result=list(await mcp.call(reader,args),kind).find(r=>same(idOf(r),id));
      return c.tool.startsWith('delete')?!result:Boolean(result&&match(result));
    },
  };
}
const required=(d)=>[d.tool,d.resource?.reader,...(d.verifyTools??[]),d.tool==='createRecords'&&d.unrepeatable?'getRecord':null,d.option?'getFieldOptionsSchema':null,d.widget?'getWidgetConfigSchema':null].filter(Boolean);
export function preview(s,tools=s.current?.tools??[]) {
  const set=new Set(tools);
  return tasksFor(s).map(d=>({id:d.id,label:d.label,tool:d.tool,deps:d.deps,missing:required(d).filter(x=>!set.has(x))}));
}
export function availableTasks(tasks=[]) {
  const executable=new Set();
  for(const task of tasks) {
    if(!task.missing?.length&&task.deps.every(id=>executable.has(id))) executable.add(task.id);
  }
  return executable;
}
const running=new Map();
const lockKey=s=>JSON.stringify([s.mode,s.workspaceId,s.current.baseId??['create',s.current.plan.name]]);
export const isRunning=s=>running.has(s.id);
export function prepare(s,retry=false,target) {
  if(isRunning(s)) throw Error('已有任务正在运行。');
  const key=lockKey(s);
  if([...running.values()].includes(key)) throw Error('已有会话在执行同一目标的任务。');
  const {name,revision}=s.evalSkill??loadBuilderSkill();
  const graph=preview(s);
  if(retry&&s.run?.react)throw Error('ReAct 运行已结束，请重新生成方案并确认。');
  const react=!retry&&process.env.ABS_REACT_EXECUTION==='1'&&s.current.projectTasks&&s.mode==='live'?approvalForReact(s,target):null;
  if(!retry) s.run={id:uid(),target,version:s.current.version,status:'running',started:stamp(),mapping:s.current.baseId?{base:s.current.baseId}:{},tasks:graph.map(t=>({...t,status:'waiting',attempts:0}))};
  else {
    s.run.target??=target;
    s.run.status='running';
    s.run.finished=null;
    delete s.run.readback;
    delete s.run.deliveryCheck;
    delete s.run.unchangedTables;
    delete s.run.unverifiedTables;
    for(const t of s.run.tasks) if(t.status!=='success') {
      t.status='waiting';t.attempts=0;t.error=null;
      delete t.reason;
      delete t.phase;
      if(t.dashboardLimit!==undefined){delete t.dashboardLimit;delete t.output;}
    }
  }
  if(react)s.run.react=react;
  if(s.current.projectTasks)s.run.executionSource=s.mode==='mock'?'mock':process.env.OPS_EVIDENCE_SOURCE==='fixture'?'fixture':'live';
  s.run.skill={name,revision};
  s.run.stopRequested=false;
  s.current.state='approved';
  running.set(s.id,key);
  save();
}
async function checkTarget(mcp,s,identity,workspaces) {
  if(!workspaces.some(w=>w.id===s.workspaceId)) throw Error('当前工作空间已不可访问。');
  const baseId=s.run.mapping.base;
  const grant=identity?.grant;
  if(!baseId) {
    if(grant?.pinned_base_id) throw Error('当前 MCP 连接固定在已有应用，无法创建新应用。');
    const scope=grant?.scopes?.find(item=>item.resource_type==='workspace'&&item.resource_id===s.workspaceId);
    const all=grant?.scopes?.some(item=>item.resource_type==='all');
    if(scope?.permissions?.length&&!all && !scope.permissions.some(x=>/create.?base|schema.?write|admin|full|manage/i.test(String(x)))) throw Error('当前凭据未授予创建应用权限。');
    return;
  }
  const baseFound=list(await mcp.call('listBases',{workspaceId:s.workspaceId}),'bases').some(x=>same(idOf(x),baseId));
  if(!baseFound) throw Error('已确认的目标应用已无法访问。');
  if(!s.current.baseId||s.run.tasks.some(t=>t.requestStarted||t.status==='success')) return;
  const fresh=await snapshot(mcp,baseId,s.baseline);
  const structural=tree=>({tables:tree.tables.map(({rows,...t})=>t),dashboards:tree.dashboards});
  if(hash(structural(fresh))!==hash(structural(s.baseline))) throw Error('当前应用结构已更新，请重新生成方案并确认。');
}
async function captureRows(mcp,args,d,s,allowMissing) {
  const recovered=[];
  for(const [i,record] of args.records.entries()) {
    const batch=record.fields[d.rows.marker];
    const data=await mcp.call('queryRecords',{baseId:args.baseId,tableId:args.tableId,filter:{field:d.rows.marker,operator:'eq',value:batch},pageSize:3});
    const candidates=list(data,'records');
    if(candidates.length>1) throw Error('发现重复模拟记录批次，请在应用中核对。');
    if(candidates.length===0) {
      if(allowMissing) continue;
      throw Error('回读时未找到已写入的模拟记录。');
    }
    const row=candidates[0], id=idOf(row);
    if(id===undefined||!Object.entries(record.fields).every(([k,v])=>{
      const actual=recordValues(row)[k];
      return Array.isArray(v)?includes(actual,v):v===null?actual==null:same(actual,v)||k!==d.rows.marker&&typeof v==='string'&&actual?.title===v;
    })) throw Error('模拟记录回读内容与确认方案不一致。');
    s.run.mapping[`row:${d.rows.table}:${d.rows.keys[i]}`]=id;
    recovered.push(i);
  }
  return recovered;
}
async function reuseDefaultGrid(mcp,write,d,t,s,args) {
  const mapping=s.run.mapping;
  const {table,title}=d.defaultGrid;
  const rows=await resourceList(mcp,'listViews',args,'views');
  const grids=rows.filter(row=>String(row.type).toLowerCase()==='grid'&&row.lock_type!=='personal'
    &&(row.table_id===undefined||same(row.table_id,args.tableId))&&idOf(row)!=null);
  let candidate;
  if(mapping[d.id]!==undefined) {
    candidate=grids.find(row=>same(idOf(row),mapping[d.id]));
    if(!candidate) throw Error('已绑定的表格视图回读失败。');
  } else {
    // Older approved tasks may have created the planned grid before recording its ID.
    const priorCreation=t.tool==='createView'&&t.requestStarted;
    const recovered=priorCreation?grids.filter(row=>labelOf(row)===title&&!(t.beforeIds??[]).some(id=>same(id,idOf(row)))):[];
    const used=new Set(Object.entries(mapping).filter(([key])=>key.startsWith(`view:${table}:`)).map(([,id])=>String(id)));
    const available=grids.filter(row=>!used.has(String(idOf(row))));
    if(recovered.length>1||!recovered.length&&available.length>1) throw Error('检测到多个表格视图，无法确定应复用的视图。');
    candidate=recovered[0]??available[0];
    if(!candidate) throw Error('新表的默认表格视图回读失败。');
  }
  const viewId=idOf(candidate);
  mapping[d.id]=viewId;
  if(labelOf(candidate)===title) {
    t.input??=redact(args);
    return {id:viewId,title,type:'grid',reused:true,verified:true};
  }
  if(rows.some(row=>!same(idOf(row),viewId)&&labelOf(row)===title)) throw Error('已有同名视图，无法为默认表格视图重命名。');
  if(t.previousViewTitle&&labelOf(candidate)!==t.previousViewTitle) throw Error('默认表格视图的名称已变更，请重新核对。');
  if(!mcp.tools.some(tool=>tool.name==='updateView')) throw Error('当前连接缺少 updateView，默认表格视图已保留。');
  if(s.run.stopRequested) throw Error('已收到停止请求。');
  const payload={baseId:args.baseId,viewId,title};
  t.previousViewTitle=labelOf(candidate);
  t.tool='updateView';
  t.input=redact(payload);
  t.requestStarted=true;
  t.phase='write';
  save();
  await write.call('updateView',payload);
  t.phase='readback';save();
  const renamed=await resourceList(mcp,'listViews',args,'views');
  if(!renamed.some(row=>same(idOf(row),viewId)&&labelOf(row)===title&&String(row.type).toLowerCase()==='grid')) {
    throw Error('默认表格视图重命名后回读不一致。');
  }
  return {id:viewId,title,type:'grid',reused:true,verified:true};
}
export function deliveryReader(session,graph=tasksFor(session)){
  return (mcp,task)=>{
    const step=graph.find(d=>d.id===task.id);
    if(!step||step.tool!==task.tool||!(step.url&&step.tool==='getAppUrl'||step.primary&&step.tool==='listFields'))throw Error('不属于只读交付步骤。');
    return perform(mcp,null,step,task,session);
  };
}
async function perform(mcp,write,d,t,s) {
  let args=d.args();
  if(d.defaultGrid) return reuseDefaultGrid(mcp,write,d,t,s,args);
  const available=new Set(mcp.tools.map(tool=>tool.name));
  if(s.mode==='live'&&d.tool==='createBase'&&!mcp.tools.find(tool=>tool.name==='createBase')?.inputSchema?.properties?.idempotency_key) delete args.idempotency_key;
  if(d.option) {
    const {type,value}=d.option();
    if(value) assertSchema((await mcp.call('getFieldOptionsSchema',{type})).schema,value,type);
  }
  if(d.widget) {
    const {type,value}=d.widget();
    assertSchema((await mcp.call('getWidgetConfigSchema',{type})).schema,value,type);
  }
  const resource=d.resource;
  let recoveredId;
  const verifyWidgetData=async(id)=>{
    if(d.tool!=='createWidget'||!available.has('getWidgetData')||s.mode!=='live') return;
    const data=await mcp.call('getWidgetData',{baseId:args.baseId,widgetId:id});
    if(data?.error||data?.problems?.length) throw Error('图表数据源校验失败。');
  };
  let before;
  if(d.tool==='createBase') {
    before=await workspaceBases(mcp,args.workspaceId);
    const known=s.run.mapping[d.id];
    const conflict=applicationNameConflict(args.title,before);
    if(known!==undefined) {
      const created=before.find(row=>same(row.id,known));
      if(!created||!resource.match(created,resource.expected())) throw Error('已记录的应用 ID 或名称回读不一致。');
      recoveredId=known;
    } else if(conflict) throw new ApplicationNameConflict(conflict,{uncertain:Boolean(t.requestStarted)});
  } else if(resource) {
    before=await resourceList(mcp,resource.reader,resource.params(),resource.kind+'s');
    const named=before.filter(row=>labelOf(row)===resource.expected().title);
    if(t.requestStarted) {
      const known=s.run.mapping[d.id];
      const candidates=named.filter(row=>known!==undefined?same(idOf(row),known):!(t.beforeIds??[]).some(id=>same(id,idOf(row))));
      if(candidates.length>1) throw Error('检测到多个同名资源，需在 NocoDB 中核对。');
      if(candidates.length) {
        if(!await matchesResource(mcp,resource,candidates[0])) throw Error('检测到同名资源，但配置和计划不一致。');
        recoveredId=idOf(candidates[0]);
      }
    } else if(named.length) throw Error('已有同名资源，请修改方案以避免覆盖。');
  }
  if(d.rows&&t.requestStarted){
    const present=await captureRows(mcp,args,d,s,true);
    args={...args,records:args.records.filter((_,i)=>!present.includes(i))};
    if(!args.records.length) return {recovered:true,count:present.length};
  }
  if(d.unrepeatable&&t.requestStarted) {
    if(t.response&&await d.verify(mcp,args,t.response)) return t.response;
    throw Error('记录写入结果待核对，为避免重复，自动重试已停止。');
  }
  if(d.verify&&d.repeatable&&t.requestStarted&&await d.verify(mcp,args)) return {recovered:true,verified:true};
  t.input=redact(args);
  if(recoveredId!==undefined) {
    s.run.mapping[d.id]=recoveredId;
    await verifyWidgetData(recoveredId);
    return {id:recoveredId,recovered:true,verified:true};
  }
  if(d.primary) {
    const result=list(await mcp.call(d.tool,args),'fields');
    const x=result.find(row=>fieldMatch(row,d.primary()));
    observe('readback',{taskId:t.id,tool:d.tool,status:x&&idOf(x)!==undefined?'success':'failed',comparison:x?'match':result.length?'mismatch':'missing',label:'显示字段'});
    if(!x||idOf(x)===undefined) throw Error('首字段回读校验失败。');
    s.run.mapping[d.id]=idOf(x);
    return x;
  }
  if(d.url) {
    const result=await mcp.call(d.tool,args);
    const url=result.url??(result.url_path?new URL(result.url_path,new URL(config().url).origin).href:undefined);
    if(!url||!['https:','http:'].includes(new URL(url).protocol)||new URL(url).username||new URL(url).password||(config().token&&url.includes(config().token))) throw Error('当前 MCP 未返回可访问的资源链接。');
    s.run.mapping[d.id]=url;
    return {url};
  }
  if(s.run.stopRequested) throw Error('已收到停止请求。');
  if(!t.requestStarted&&before) t.beforeIds=before.map(idOf).filter(id=>id!==undefined);
  t.requestStarted=true;
  t.phase='write';
  save();
  let result;
  observe('writeTask',{taskId:t.id,tool:d.tool,status:'running'});
  try { result=await write.call(d.tool,args); }
  catch(error) {
    if(s.current.projectTasks&&error.writeResultUnknown&&resource){
      try{
        const rows=await resourceList(mcp,resource.reader,resource.params(),resource.kind+'s');
        const candidates=rows.filter(row=>!before.some(old=>same(idOf(old),idOf(row)))&&labelOf(row)===resource.expected().title);
        t.reconciliation={candidates:candidates.map(idOf),status:'unverified'};
      }catch{t.reconciliation={status:'unverified'};}
      observe('readback',{taskId:t.id,tool:d.tool,status:'failed',comparison:'missing',label:'写入结果未知，独立查询后仍无法确认归属'});
      throw error;
    }
    if(d.tool==='createBase'&&!s.run.stopRequested) {
      const latest=await workspaceBases(mcp,args.workspaceId).catch(()=>[]);
      const conflict=applicationNameConflict(args.title,latest);
      if(conflict) throw new ApplicationNameConflict(conflict,{uncertain:true});
    }
    throw error;
  }
  t.phase='readback';save();
  if(resource){
    const id=resultId(result,resource.kind);
    if(id===undefined) throw Error('工具未返回资源 ID，将通过回读核对。');
    if(d.tool==='createBase'&&before.some(row=>same(idOf(row),id))) throw Error('创建工具返回了已有应用 ID，请核对创建结果。');
    s.run.mapping[d.id]=id;
    save();
    const rows=await resourceList(mcp,resource.reader,resource.params(),resource.kind+'s');
    const row=rows.find(row=>same(idOf(row),id));
    const matches=Boolean(row)&&await matchesResource(mcp,resource,row);
    observe('readback',{taskId:t.id,tool:d.tool,status:matches?'success':'failed',comparison:matches?'match':row?'mismatch':'missing',expected:{title:resource.expected().title,type:resource.expected().type},actual:row?{title:labelOf(row),type:row.type??row.uidt}:null,label:resource.kind});
    if(!matches)throw Error('回读资源与确认方案不一致。');
  }
  if(d.rows) await captureRows(mcp,d.args(),d,s,false);
  if(d.unrepeatable) {t.response=result;save();}
  if(d.verify) {
    const began=performance.now();
    if(!await d.verify(mcp,args,result)) {
      observe('readback',{status:'failed',taskId:t.id,tool:d.tool,durationMs:Math.round(performance.now()-began),error:'回读校验失败。'});
      throw Error('回读校验失败，请核对工具结果。');
    }
    observe('readback',{taskId:t.id,tool:d.tool,durationMs:Math.round(performance.now()-began)});
  }
  await verifyWidgetData(s.run.mapping[d.id]);
  return result;
}
export const maxTaskAttempts=3;
async function verifyUnchanged(mcp,session,run) {
  if(!run.target?.applicationId||!session.baseline.tables.length) return;
  const affected=new Set([
    ...session.current.plan.changes.map(c=>c.table),
    ...session.current.plan.relations.flatMap(r=>[r.from,r.to]),
  ]);
  const tables=session.baseline.tables.filter(t=>!affected.has(t.key));
  if(!tables.length) return;
  run.readback='running';save();
  try {
    const fresh=await snapshot(mcp,run.target.applicationId,session.baseline);
    const structure=({rows,...table})=>table;
    run.unchangedTables=tables.filter(t=>{
      const current=fresh.tables.find(row=>row.id===t.id);
      return current&&hash(structure(current))===hash(structure(t));
    }).map(t=>t.title);
    run.unverifiedTables=tables.filter(t=>!run.unchangedTables.includes(t.title)).map(t=>t.title);
    run.readback=run.unverifiedTables.length?'unverified':'success';
  } catch {
    run.unverifiedTables=tables.map(t=>t.title);
    run.readback='unverified';
  }
}
export async function execute(session) {
  const run=session.run;
  let mcp;
  try {
    if(session.mode==='live'&&session.current.connection!==connectionKey()) throw Error('MCP 连接已变更，请重新规划和确认。');
    mcp=await connect(session.mode,{refreshTools:true});
    observe('catalog',mcp.tools);
    const {identity,workspaces}=await readWorkspace(mcp);
    await checkTarget(mcp,session,identity,workspaces);
    const write=authorizeAdapter(mcp), graph=tasksFor(session);
    const available=new Set(mcp.tools.map(t=>t.name));
    if(run.react){
      await runReact(session,mcp,graph,{bound:connectionKey,required,perform,readDelivery:deliveryReader(session,graph),authorize:authorizeAdapter});
      return;
    }
    for(const d of graph) {
      const t=run.tasks.find(t=>t.id===d.id);
      if(t.status==='success') continue;
      if(run.stopRequested){t.status='stopped';save();continue;}
      const missing=required(d).filter(x=>!available.has(x));
      const dependencies=d.deps.map(k=>run.tasks.find(x=>x.id===k));
      if(missing.length || dependencies.some(x=>x?.status!=='success')){
        const limited=dependencies.some(x=>x?.dashboardLimit!==undefined);
        t.status='skipped';
        t.reason=missing.length?'unavailable':'dependency';
        t.error=missing.length?`当前连接缺少 ${missing.join('、')}。该资源仍保留在方案预览中。`:limited?'NocoDB 仪表盘额度已满，相关内容保留在方案预览中。':'依赖任务未完成。';
        save();continue;
      }
      t.started=stamp();t.status='running';save();
      for(let i=0;i<maxTaskAttempts;i++){
        t.attempts=i+1;
        try {
          t.phase='preflight';
          if(session.mode==='mock') await wait(105);
          t.output=redact(await perform(mcp,write,d,t,session));
          t.status='success';t.error=null;delete t.uncertain;delete t.phase;break;
        } catch(error) {
          t.error=redact(error.message);
          channel('noco-ai-builder.recovery').publish({phase:'task_failed',task:t.id,tool:d.tool,attempt:t.attempts,error:t.error});
          if(error instanceof ApplicationNameConflict) {
            observe('conflict',{taskId:t.id,tool:d.tool,status:'paused'});
            run.nameConflict=error.conflict;
            if(error.conflict.uncertain) t.uncertain=true;
            t.status='paused';break;
          }
          const limit=dashboardPlanLimit(t.tool,t.error);
          if(limit!==undefined) {
            t.dashboardLimit=limit;
            t.reason='limit';
            t.output={detail:t.error};
            t.error=`NocoDB 当前套餐的仪表盘额度（${limit} 个）已用满。仪表盘及组件保留在方案预览中。`;
            t.status='skipped';break;
          }
          const recoverable=/timeout|timed out|network|socket|fetch failed|\b50[0234]\b|\b429\b|回读|连接中断|工具未返回资源 ID/i.test(t.error);
          if(run.target&&(t.phase==='readback'||t.phase==='write'&&(error.writeResultUnknown||recoverable))){
            observe('uncertain',{taskId:t.id,tool:d.tool,status:'failed'});
            t.uncertain=true;t.status='failed';break;
          }
          if(run.stopRequested){t.status='stopped';break;}
          if(i===maxTaskAttempts-1||!recoverable||d.unrepeatable){t.status='failed';break;}
          t.status='retrying';save();await wait((i+1)*450);
        }
      }
      t.finished=stamp();save();
      if(session.current.projectTasks&&t.uncertain){
        for(const remaining of run.tasks)if(remaining.status==='waiting')remaining.status='stopped';
        break;
      }
      if(run.nameConflict) break;
    }
    if(session.current.projectTasks&&!run.stopRequested&&run.tasks.filter(t=>t.tool!=='getAppUrl').every(t=>t.status==='success'))await verifyTaskDelivery(mcp,session);
    if(!run.stopRequested&&!run.nameConflict) await verifyUnchanged(mcp,session,run);
  } catch(error) {
    run.error=redact(error.message);
    for(const t of run.tasks) if(!terminal.includes(t.status)){t.status='stopped';t.error=run.error;}
  } finally {
    await mcp?.close().catch(()=>{});
    run.finished=stamp();
    run.status=run.stopRequested?'stopped':run.nameConflict?'paused':run.error?'failed':run.tasks.every(t=>t.status==='success')?'success':'partial';
    if(run.status==='success'&&(run.react||run.deliveryCheck)&&run.deliveryCheck?.status!=='verified')run.status='partial';
    if(run.mapping.base&&!session.baseId&&(!run.target||run.tasks.some(t=>t.id==='base'&&t.status==='success'))) {
      session.baseId=run.mapping.base;
      session.baseTitle=session.current.plan.name;
    }
    const keys=Object.keys(run.mapping);
    run.totals={tables:keys.filter(k=>k.startsWith('table:')).length,fields:keys.filter(k=>k.startsWith('field:')||k.startsWith('relation:')||k.startsWith('marker:')||k.startsWith('change:')&&run.tasks.some(t=>t.id===k&&t.tool==='createField')).length,records:keys.filter(k=>k.startsWith('row:')).length,views:keys.filter(k=>k.startsWith('view:')||k.startsWith('change:')&&run.tasks.some(t=>t.id===k&&t.tool==='createView')).length,relations:keys.filter(k=>k.startsWith('relation:')).length,dashboards:keys.filter(k=>k.startsWith('dashboard:')).length};
    session.updated=stamp();running.delete(session.id);save();
  }
}
