import { setTimeout as wait } from 'node:timers/promises';

export const fixtureWorkspace='workbench-local';
export const fixtureOrigin='http://127.0.0.1:5099';
const writeTools=new Set(['createBase','createTable','createField','createView','updateView','createDashboard','createWidget']);
const table=(key,title,fields=[])=>({key,title,description:`维护${title}信息`,
  fields:[{key:'title',title:'名称',type:'SingleLineText',description:`${title}的业务名称`},...fields],views:[],records:[]});
const deadline={key:'deadline',title:'截止日期',type:'Date',description:'承诺完成日期'};

export function installWorkbenchFixture({delay=0,omitTools=[]}={}) {
  const bases=new Map(), writes=[];
  let sequence=0;
  const id=()=>String(++sequence);
  const response=(body,status=200)=>new Response(JSON.stringify(body),{status,headers:{'Content-Type':'application/json'}});
  const toolNames=['whoami','listWorkspaces','listBases','getBaseSchema','getTablesList','listFields','listViews','listDashboards',
    'getFieldOptionsSchema','listWidgets','getWidgetConfigSchema','getWidgetData','getAppUrl',...writeTools];
  const tablesFor=app=>app.tables.map(({fault,...t})=>t);
  const planFor=context=>{
    const request=context.request;
    if(context.target.selected) {
      const orders=context.target.tables.find(t=>t.title==='订单');
      if(request.includes('截止日期')&&orders) return {name:context.target.title,description:'补充订单履约时间',goals:[],assumptions:[],generateSamples:false,
        tables:[],relations:[],dashboards:[],changes:[{tool:'createField',table:orders.key,title:'订单 / 截止日期',payload:{field:{title:'截止日期',type:'Date',description:'订单承诺完成日期'}}}]};
      return null;
    }
    const name=request.includes('关联失败')?'关联失败项目':
      request.includes('超时')?'超时项目':request.includes('回读失败')?'回读失败项目':request.includes('停止')?'停止项目':'项目与任务';
    if(context.draft&&request.includes('截止日期')) {
      const next=structuredClone(context.draft);
      next.tables[1].fields.push(deadline);
      return next;
    }
    const dashboard={key:'overview',title:'项目概况',description:'项目总数',widgets:[{key:'count',title:'项目总数',type:'metric',table:'projects',aggregate:'count'}]};
    return {name,description:'管理项目与任务，并按项目查看任务。',goals:['按项目协作'],assumptions:['截止日期按自然日填写。'],generateSamples:false,
      tables:[table('projects','项目'),{...table('tasks','任务'),views:[{key:'all',title:'全部任务',type:'grid'}]},...(request.includes('订单')?[table('orders','订单')]:[])],
      relations:[{key:'project',title:'所属项目',from:'tasks',to:'projects',type:'mo',links:[]}],
      dashboards:request.includes('订单')?[dashboard]:[],changes:[]};
  };
  const oldFetch=globalThis.fetch;
  globalThis.fetch=async (url,init={})=>{
    if(String(url)===fixtureOrigin+'/chat/completions') {
      const context=JSON.parse(JSON.parse(init.body).messages[1].content);
      const plan=planFor(context);
      const content=JSON.stringify(plan?{kind:'plan',reply:'方案已生成。',plan}:{kind:'reply',reply:'请补充业务需求。'});
      return response({choices:[{finish_reason:'stop',message:{content}}]});
    }
    if(String(url)!==fixtureOrigin+'/mcp') throw Error('替身禁止访问其他服务');
    if(init.method==='GET') return new Response(null,{status:405});
    const envelope=JSON.parse(init.body);
    if(envelope.id===undefined) return new Response(null,{status:202});
    const rpc=result=>response({jsonrpc:'2.0',id:envelope.id,result});
    const ok=value=>rpc({structuredContent:value,content:[]});
    const fail=message=>rpc({isError:true,content:[{type:'text',text:message}]});
    if(envelope.method==='initialize') return rpc({protocolVersion:envelope.params.protocolVersion,capabilities:{tools:{}},serverInfo:{name:'workbench-fixture',version:'1'}});
    if(envelope.method==='tools/list') return rpc({tools:toolNames.filter(name=>!omitTools.includes(name)).map(name=>({name,inputSchema:{type:'object'}}))});
    const {name,arguments:args}=envelope.params;
    const base=bases.get(args.baseId);
    const target=base?.tables.find(t=>t.id===args.tableId);
    if(writeTools.has(name)){
      writes.push({name,args});
      if(delay) await wait(delay);
    }
    switch(name) {
      case 'whoami': return ok({grant:{kind:'workspace'}});
      case 'listWorkspaces': return ok({list:[{id:fixtureWorkspace,title:'替身工作空间'}]});
      case 'listBases': return ok({list:[...bases.values()].map(({id,title})=>({id,title}))});
      case 'createBase': {
        const app={id:id(),title:args.title,tables:[],dashboards:[]};
        bases.set(app.id,app);
        return ok({id:app.id});
      }
      case 'getTablesList': return ok({list:tablesFor(base)});
      case 'getBaseSchema': return ok({tables:tablesFor(base)});
      case 'createTable': {
        const t={id:id(),title:args.title,fields:args.fields.map(f=>({id:id(),...f})),
          views:[{id:id(),title:args.title,type:'grid',lock_type:'collaborative'}]};
        base.tables.push(t);
        return ok({id:t.id});
      }
      case 'getFieldOptionsSchema': return ok({schema:{type:'object'}});
      case 'createField': {
        const relation=args.field.type==='LinkToAnotherRecord';
        if(relation&&base.title==='关联失败项目') return fail('不允许创建关联');
        const field={id:id(),...args.field};
        target.fields.push(field);
        if(relation&&base.title==='超时项目') throw Error('write timeout after commit');
        if(relation&&base.title==='回读失败项目') target.fault=true;
        return ok({id:field.id});
      }
      case 'listFields': return target.fault?fail('读取服务不可用'):ok({list:target.fields});
      case 'listViews': return ok({list:target.views});
      case 'updateView': {
        const v=base.tables.flatMap(t=>t.views).find(v=>v.id===args.viewId);
        Object.assign(v,{title:args.title});
        return ok({id:v.id});
      }
      case 'createDashboard': {
        const d={id:id(),title:args.title,description:args.description,widgets:[]};
        base.dashboards.push(d);
        return ok({id:d.id});
      }
      case 'listDashboards': return ok({list:base.dashboards});
      case 'getWidgetConfigSchema': return ok({schema:{type:'object'}});
      case 'createWidget': {
        const widget={id:id(),...args};
        base.dashboards.find(d=>d.id===args.dashboardId).widgets.push(widget);
        return ok({id:widget.id});
      }
      case 'listWidgets': return ok({list:base.dashboards.find(d=>d.id===args.dashboardId).widgets});
      case 'getWidgetData': return ok({value:base.tables.length});
      case 'getAppUrl': return ok({url:`https://noco-fixture.invalid/#/base/${base.id}${args.dashboardId?'/dashboard/'+args.dashboardId:''}`});
      default: throw Error('意外的替身调用 '+name);
    }
  };
  Object.assign(process.env,{MODEL_API_KEY:'workbench-fixture-key',MODEL_BASE_URL:fixtureOrigin,MODEL_NAME:'fixture',
    NOCODB_MCP_URL:fixtureOrigin+'/mcp',NOCODB_MCP_TOKEN:'workbench-fixture-token',NOCODB_WORKSPACE_ID:fixtureWorkspace});
  return {bases,writes,close:()=>{globalThis.fetch=oldFetch;}};
}
