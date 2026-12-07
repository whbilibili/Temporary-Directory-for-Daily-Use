import { Client } from '@modelcontextprotocol/sdk/client/index.js';
import { StreamableHTTPClientTransport } from '@modelcontextprotocol/sdk/client/streamableHttp.js';
import { createHash } from 'node:crypto';
import { channel } from 'node:diagnostics_channel';
import Ajv2020 from 'ajv/dist/2020.js';
import { db, save, uid } from './store.mjs';

const ajv=new Ajv2020({strict:false,allErrors:true,validateFormats:false});
const toolEvents=channel('noco-ai-builder.mcp');
const reads=new Set(['whoami','listWorkspaces','listBases','getBase','getBaseSchema','getTablesList','listFields','getField','listViews','getView','listSorts','listFilters','listDashboards','getDashboard','listWidgets','getWidget','getWidgetData','queryRecords','countRecords','getRecord','listLinkedRecords','getAppUrl','getFieldOptionsSchema','getWidgetConfigSchema']);
const writes=new Set(['createBase','createTable','createField','createView','createRecords','upsertRecords','linkRecords','createDashboard','createWidget','addSort','replaceFilters','updateTable','updateField','deleteField','deleteTable','updateView','updateDashboard','updateWidget','updateRecords','deleteRecords']);
const via=Symbol('confirmed execution');
export const authorizeAdapter=(mcp)=>({call:(tool,args)=>mcp.call(tool,args,via)});
let liveToolObserver;
// An in-process evaluation runner may observe the real call around the write boundary.
// The production server has no HTTP or environment switch for this observer.
export function setLiveToolObserver(observer) {
  liveToolObserver=observer;
}
export const authHeaders=['xc-mcp-token','x-api-key','Authorization','xc-token'];
export const modelReady=()=>Boolean(process.env.MODEL_API_KEY || process.env.DEEPSEEK_API_KEY);
export function config() {
  const auth=db.settings.auth??process.env.NOCODB_MCP_AUTH_HEADER;
  return {
    url:db.settings.url??process.env.NOCODB_MCP_URL??'',
    token:db.settings.token??process.env.NOCODB_MCP_TOKEN??'',
    workspace:db.settings.workspace??process.env.NOCODB_WORKSPACE_ID??'',
    auth:authHeaders.includes(auth)?auth:'xc-mcp-token',
  };
}
export function redact(value) {
  if(typeof value==='string') {
    let clean=value;
    for(const secret of [config().url,config().token,process.env.MODEL_API_KEY,process.env.DEEPSEEK_API_KEY]) if(secret?.length>=8) clean=clean.replaceAll(secret,'[已隐藏]');
    return clean.replace(/(?:Bearer\s+|sk-)[\w.-]{12,}/gi,'[已隐藏]').replace(/[\w.+-]+@[\w.-]+\.[a-z]{2,}/gi,'[邮箱已隐藏]').replace(/(?<!\d)1[3-9]\d{9}(?!\d)/g,'[手机号已隐藏]').slice(0,1800);
  }
  if(Array.isArray(value)) return value.slice(0,40).map(redact);
  if(value && typeof value==='object') return Object.fromEntries(Object.entries(value).filter(([k])=>!/(token|secret|authorization|password|credential|api.?key)/i.test(k)).slice(0,60).map(([k,v])=>[k,redact(v)]));
  return value;
}
export function list(data, ...keys) {
  if(Array.isArray(data)) return data;
  for(const key of [...keys,'list','items','results','data']) if(Array.isArray(data?.[key])) return data[key];
  throw Error('MCP 返回的列表结构无法识别。');
}
export const idOf=(item)=>item?.id ?? item?.Id;
export const labelOf=(item)=>item?.title ?? item?.name;
export function assertSchema(schema, value, name) {
  if(!schema) throw Error(`${name} 未返回参数定义。`);
  const { $schema, ...definition }=schema;
  const validate=ajv.compile(definition);
  if(!validate(value)) throw Error(`${name} 参数校验失败：${ajv.errorsText(validate.errors)}`);
}
const toolListTimeout=120_000;
const catalogTTL=5*60_000;
const catalog=new Map();
async function discoverTools(client,key,refresh) {
  const current=catalog.get(key);
  if(current&&(!current.expires||!refresh&&current.expires>Date.now())) return current.result;
  if(catalog.size>=4) catalog.delete(catalog.keys().next().value);
  const pending={};
  pending.result=(async()=>{
    const tools=[];
    let cursor;
    do {
      const response=await client.listTools(cursor?{cursor}:undefined,{timeout:toolListTimeout});
      tools.push(...response.tools);
      cursor=response.nextCursor;
    }while(cursor && tools.length<1000);
    pending.expires=Date.now()+catalogTTL;
    return tools;
  })();
  catalog.set(key,pending);
  try{return await pending.result;}
  catch(error){if(catalog.get(key)===pending) catalog.delete(key);throw Error(`MCP 工具发现失败：${redact(error.message)}`);}
}
export async function connect(mode,{refreshTools=false}={}) {
  if(mode==='mock') return {
    tools:[...reads,...writes].map(name=>({name})),
    call:(name,args,permission)=>{ guard(name,permission,args); return mock(name,args); },
    close:async()=>{},
  };
  const {url,token,auth}=config();
  if(!url) throw Error(db.settings.disconnected?'NocoDB MCP 已断开。请在连接设置添加新连接。':'请在连接设置中填写 NocoDB MCP 服务地址。');
  const target=new URL(url);
  if(!['http:','https:'].includes(target.protocol)||target.username||target.password) throw Error('请输入有效的 HTTP(S) MCP 服务地址。');
  if(token && target.protocol==='http:' && !['localhost','127.0.0.1','[::1]'].includes(target.hostname)) throw Error('远程 MCP 凭据需要 HTTPS。');
  const headers=token?{[auth]:auth==='Authorization'?`Bearer ${token}`:token}:{};
  const client=new Client({name:'noco-ai-builder',version:'1.0.0'});
  const transport=new StreamableHTTPClientTransport(target,{
    requestInit:{headers,redirect:'error'},
    fetch:(request,init={})=>{
      const method=typeof init.body==='string'?JSON.parse(init.body).method:undefined;
      const timeout=method==='tools/list'?toolListTimeout:25_000;
      return fetch(request,{...init,signal:AbortSignal.any([...(init.signal?[init.signal]:[]),AbortSignal.timeout(timeout)])});
    },
  });
  try {
    await client.connect(transport,{timeout:25_000});
    const key=createHash('sha256').update(JSON.stringify([target.href,auth,token])).digest('hex');
    const tools=await discoverTools(client,key,refreshTools);
    const byName=new Map(tools.map(t=>[t.name,t]));
    return { tools, serverVersion:client.getServerVersion(), close:()=>client.close(), async call(name,args,permission) {
      guard(name,permission,args);
      const tool=byName.get(name);
      if(!tool) throw Error(`当前连接未开放 ${name}。`);
      assertSchema(tool.inputSchema,args,name);
      const started=performance.now();
      if(toolEvents.hasSubscribers) toolEvents.publish({phase:'request',name,args,operation:writes.has(name)&&
        !(name==='updateField'&&args.dryRun===true)?'write':'read'});
      let response;
      try {
        if(permission===via) await liveToolObserver?.before?.(name,args);
        response=await client.callTool({name,arguments:args},undefined,{timeout:25_000});
        if(permission===via) await liveToolObserver?.after?.(name,args,response);
      } catch(error) {
        if(toolEvents.hasSubscribers) toolEvents.publish({phase:'transport_error',name,error:redact(error.message),ms:Math.round(performance.now()-started)});
        throw error;
      }
      const content=response.content?.find(item=>item.type==='text')?.text;
      if(toolEvents.hasSubscribers) toolEvents.publish({phase:response.isError?'tool_error':'response',name,
        ...(response.isError?{error:redact(content||'MCP 工具返回失败。')}:{}),ms:Math.round(performance.now()-started)});
      if(response.isError) throw Error(redact(content||'MCP 工具返回失败。'));
      if(response.structuredContent!==undefined) return response.structuredContent;
      if(content===undefined) throw Error('MCP 工具未返回可识别结果。');
      try {
        const result=JSON.parse(content);
        if(result?.error && !idOf(result)) throw Error(redact(result.message??JSON.stringify(result.error)));
        return result;
      } catch(e) {
        if(e instanceof SyntaxError) throw Error(redact(content));
        throw e;
      }
    }};
  }catch(error){ await client.close().catch(()=>{}); throw error; }
}
function guard(name,permission,args){
  if(reads.has(name) || (name==='updateField' && args.dryRun===true)) return;
  if(permission!==via || !writes.has(name)) throw Error('未获得该 MCP 写操作的确认授权。');
}

const workspaces=[{id:'demo-team',title:'产品与运营工作空间'},{id:'demo-personal',title:'我的演示空间'}];
const found=(items,id)=>items.find(item=>String(item.id)===String(id));
const copy=(v)=>structuredClone(v);
async function mock(name,a) {
  const base=found(db.mock.bases,a.baseId);
  const table=found(base?.tables??[],a.tableId);
  const field=base?.tables.flatMap(t=>t.fields).find(f=>f.id===a.fieldId);
  const view=base?.tables.flatMap(t=>t.views).find(v=>v.id===a.viewId);
  const dashboard=found(base?.dashboards??[],a.dashboardId);
  const widget=base?.dashboards.flatMap(d=>d.widgets).find(w=>w.id===a.widgetId);
  const result=(item)=>{save();return copy(item);};
  const add=(items,data)=>{const row={id:uid(),...data};items.push(row);return result(row);};
  const remove=(items,item)=>{items.splice(items.indexOf(item),1);return result({id:item.id,deleted:true});};
  const patch=(item,data)=>{Object.assign(item,data);return result(item);};
  const tableSchema=t=>({id:t.id,title:t.title,description:t.description,fields:t.fields,views:t.views});
  if(name==='whoami') return {grant:{kind:'mock',scopes:[{workspace_id:'demo-team'},{workspace_id:'demo-personal'}]}};
  if(name==='listWorkspaces') return {list:workspaces};
  if(name==='listBases') return {list:db.mock.bases.filter(b=>b.workspaceId===a.workspaceId).map(({id,title,description})=>({id,title,description}))};
  if(name==='getFieldOptionsSchema'||name==='getWidgetConfigSchema') return {schema:{type:'object'}};
  if(name==='createBase') return db.mock.bases.find(b=>b.idempotency_key===a.idempotency_key) ?? add(db.mock.bases,{...a,tables:[],dashboards:[]});
  if(!base) throw Error('模拟应用不存在。');
  switch(name) {
    case 'getBase':return copy({id:base.id,title:base.title});
    case 'getBaseSchema':return {tables:copy(base.tables.map(tableSchema))};
    case 'getTablesList':return {list:copy(base.tables.map(tableSchema))};
    case 'createTable':return add(base.tables,{
      title:a.title,description:a.description,fields:(a.fields??[]).map(f=>({id:uid(),...f})),
      views:[{id:uid(),title:a.title,type:'grid',lock_type:'collaborative',options:{}}],records:[],
    });
    case 'updateTable':return patch(table,Object.fromEntries(Object.entries(a).filter(([k])=>['title','description'].includes(k))));
    case 'deleteTable':return remove(base.tables,table);
    case 'listFields':return {list:copy(table.fields)};
    case 'getField':return copy(field);
    case 'createField':return add(table.fields,{...a.field});
    case 'updateField':return a.dryRun?{cleared_rows:0,simulated:true}:patch(field,a.field);
    case 'deleteField':return remove(base.tables.find(t=>t.fields.includes(field)).fields,field);
    case 'listViews':return {list:copy(table.views)};
    case 'getView':return copy(view);
    case 'createView':return add(table.views,{title:a.title,type:a.type,options:a.options??{}});
    case 'updateView':return patch(view,Object.fromEntries(Object.entries(a).filter(([k])=>['title','options'].includes(k))));
    case 'listSorts':return {list:copy(view.sorts??[])};
    case 'listFilters':return {list:copy(view.filters??[])};
    case 'addSort':return add(view.sorts??=([]),{field_id:a.field_id,direction:a.direction});
    case 'replaceFilters':return patch(view,{filters:a.filter.filters??[a.filter]});
    case 'listDashboards':return {list:copy(base.dashboards.map(({id,title,description})=>({id,title,description})))};
    case 'getDashboard':return copy(dashboard);
    case 'createDashboard':return add(base.dashboards,{title:a.title,description:a.description,widgets:[]});
    case 'updateDashboard':return patch(dashboard,Object.fromEntries(Object.entries(a).filter(([k])=>['title','description'].includes(k))));
    case 'listWidgets':return {list:copy(dashboard.widgets)};
    case 'getWidget':return copy(widget);
    case 'getWidgetData':return {simulated:true,table_id:widget?.table_id};
    case 'createWidget':return add(dashboard.widgets,{title:a.title,type:a.type,table_id:a.table_id,view_id:a.view_id,options:a.options});
    case 'updateWidget':return patch(widget,Object.fromEntries(Object.entries(a).filter(([k])=>['title','description','options','table_id','view_id'].includes(k))));
    case 'countRecords':return {count:table.records.length};
    case 'queryRecords':{
      const rows=a.filter?.operator==='eq'?table.records.filter(r=>r.fields[a.filter.field]===a.filter.value):table.records;
      const size=a.pageSize??25;
      return {records:copy(rows.slice(((a.page??1)-1)*size,(a.page??1)*size)),total:rows.length};
    }
    case 'getRecord':return {record:copy(found(table.records,a.recordId)??null)};
    case 'createRecords':
    case 'upsertRecords':{
      const records=a.records.map(r=>{
        const old=name==='upsertRecords'&&table.records.find(x=>a.fieldsToMergeOn.every(k=>r.fields[k]===x.fields[k]));
        return old?patch(old,{fields:{...old.fields,...r.fields}}):add(table.records,{fields:r.fields,links:{}});
      });
      return {records};
    }
    case 'updateRecords':return {records:a.records.map(r=>{const row=found(table.records,r.id);return patch(row,{fields:{...row.fields,...r.fields}});})};
    case 'deleteRecords':return {records:a.records.map(r=>remove(table.records,found(table.records,r.id)))};
    case 'linkRecords':return {records:a.records.map(r=>{const row=found(table.records,r.id);return patch(row,{links:{...row.links,[a.fieldId]:r.links}});})};
    case 'listLinkedRecords':return {records:copy(found(table.records,a.recordId)?.links?.[a.fieldId]??[])};
    case 'getAppUrl':return {simulated:true};
    default:throw Error(`模拟工具 ${name} 不可用。`);
  }
}

export async function readWorkspace(mcp) {
  const identity=mcp.tools.some(t=>t.name==='whoami')?await mcp.call('whoami',{}):null;
  const workspaces=list(await mcp.call('listWorkspaces',{}),'workspaces').map(x=>({id:idOf(x),title:labelOf(x)})).filter(x=>x.id&&x.title);
  return {identity,workspaces};
}
