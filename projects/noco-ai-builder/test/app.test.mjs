import assert from 'node:assert/strict';
import { test } from 'node:test';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { setTimeout as sleep } from 'node:timers/promises';
import { Server } from '@modelcontextprotocol/sdk/server/index.js';
import { StreamableHTTPServerTransport } from '@modelcontextprotocol/sdk/server/streamableHttp.js';
import { CallToolRequestSchema, ListToolsRequestSchema } from '@modelcontextprotocol/sdk/types.js';
import { samplePlan, examples } from '../server/examples.mjs';
import { validatePlan } from '../server/schema.mjs';

test('五个示例通过结构、类型和关联校验',()=>{
  for(const ex of examples) {
    const valid=validatePlan(samplePlan(ex.id));
    assert(valid.tables.every(t=>t.records.length===6));
    assert(validatePlan(samplePlan(ex.id,true)).tables.every(t=>t.records.length===0));
  }
  const plan=samplePlan();
  plan.relations[0].links[0].to=['missing'];
  assert.throws(()=>validatePlan(plan),/目标模拟记录无效/);
});

test('Mock 和 Live 共用确认、恢复、验证和增量修改流程',{timeout:45_000},async()=>{
  const dir=await mkdtemp(join(tmpdir(),'noco-builder-'));
  process.env.DATA_DIR=join(dir,'fixture');
  const {connect,authorizeAdapter}=await import('../server/mcp.mjs');
  const {availableApplicationName,requestsNewApplication}=await import('../server/application-name.mjs');
  assert.equal(availableApplicationName('任务台账',[{title:'任务台账'},{title:'任务台账 (2)'}]),'任务台账（2）');
  assert.equal(availableApplicationName('任务台账（2）',[{title:'任务台账'},{title:'任务台账(2)'}]),'任务台账（3）');
  assert(requestsNewApplication('帮我搭建一个团队任务协作系统','团队任务协作系统'));
  assert(!requestsNewApplication('给团队任务协作系统新建一张风险表','团队任务协作系统'));
  const fake=await connect('mock');
  assert.deepEqual(await fake.call('listBases',{workspaceId:'demo-team'}),{list:[]});
  const executor=authorizeAdapter(fake);
  const writes=[];
  const widgetIds=new Set();
  const scopedRequests=[];
  const initialGridIds=new Map();
  const createdGridTitles=[];
  const dashboardViewIds=[];
  let inject=true;
  let injectSelectReadMismatch=true;
  let calendarCreates=0;
  let gridRenameCalls=0;
  let dashboardLimitReached=false;
  let invalidPlanResponse=true;
  const platform=createServer(async(req,res)=>{
    if(req.url==='/chat/completions'){
      let body='';for await(const chunk of req)body+=chunk;
      const model=JSON.parse(body);
      assert.equal(model.response_format.type,'json_object');
      const context=JSON.parse(model.messages[1].content);
      const instructions=model.messages[0].content;
      assert(instructions.includes('## abs-app-builder/SKILL.md'));
      assert(instructions.includes('# Plan：应用方案规划'));
      assert(instructions.includes('## 步骤十：回读并校验结果'));
      assert(instructions.includes('## abs-app-builder/references/nocodb-runtime.md'));
      assert.equal(instructions.includes('# Modify：已有应用配置修改'),Boolean(context.target.selected));
      if(context.request===examples[0].prompt) {
        assert.equal(instructions.includes('# Correction：异常处理与任务恢复'),!invalidPlanResponse);
        if(invalidPlanResponse) {
          invalidPlanResponse=false;
          res.setHeader('Content-Type','application/json');
          res.end(JSON.stringify({choices:[{finish_reason:'stop',message:{content:'{invalid'}}]}));
          return;
        }
      }
      if(context.request.startsWith('上下文验收')){
        scopedRequests.push(context);
        res.setHeader('Content-Type','application/json');
        res.end(JSON.stringify({choices:[{finish_reason:'stop',message:{content:JSON.stringify({kind:'reply',reply:'已读取当前上下文。'})}}]}));
        return;
      }
      const plan=samplePlan('crm');
      plan.name='Live CRM 协议验收';
      plan.tables[0].views.unshift({key:'active',title:'合作客户',type:'grid',filters:[{field:'status',operator:'eq',value:'合作中'}]});
      plan.tables[0].views.find(v=>v.key==='all').sort={field:'date',direction:'desc'};
      plan.dashboards[0].widgets[0].view='all';
      if(dashboardLimitReached){
        plan.name='仪表盘配额验收';
        plan.tables=plan.tables.slice(0,1);
        plan.relations=[];
        plan.dashboards[0].widgets=plan.dashboards[0].widgets.filter(w=>w.table===plan.tables[0].key);
      }
      res.setHeader('Content-Type','application/json');
      res.end(JSON.stringify({choices:[{finish_reason:'stop',message:{content:JSON.stringify({kind:'plan',reply:'已生成方案。',plan})}}]}));
      return;
    }
    if(req.headers['x-api-key']!=='fixture-mcp-key'){res.writeHead(401).end();return;}
    const transport=new StreamableHTTPServerTransport({sessionIdGenerator:undefined,enableJsonResponse:true});
    const sdk=new Server({name:'local-fixture',version:'1.0.0'},{capabilities:{tools:{}}});
    sdk.setRequestHandler(ListToolsRequestSchema,async()=>({
      tools:fake.tools.map(t=>({...t,inputSchema:{
        type:'object',
        ...(t.name==='createBase'?{properties:{idempotency_key:{type:'string'}}}:{}),
      }})),
    }));
    sdk.setRequestHandler(CallToolRequestSchema,async({params:{name,arguments:params}})=>{
      if(name==='getAppUrl') return {content:[{type:'text',text:JSON.stringify({url:'https://nocodb.test/'+params.baseId})}]};
      if(name.startsWith('create')||name==='linkRecords') writes.push(name);
      if(dashboardLimitReached&&name==='createDashboard'){
        return {isError:true,content:[{type:'text',text:'Error: You have reached the limit of 1 dashboard for your plan.'}]};
      }
      const result=await executor.call(name,params);
      if(name==='createTable') initialGridIds.set(result.id,result.views[0].id);
      if(name==='createView'&&params.type==='grid') createdGridTitles.push(params.title);
      if(name==='updateView'&&++gridRenameCalls===1){
        return {isError:true,content:[{type:'text',text:'network timeout after grid rename was committed'}]};
      }
      if(name==='createWidget'&&params.view_id) dashboardViewIds.push(params.view_id);
      if(name==='createView'&&params.type==='calendar'&&++calendarCreates===1){
        return {isError:true,content:[{type:'text',text:'network timeout after calendar view was committed'}]};
      }
      if(name==='listViews'){
        for(const view of result.list) if(view.type==='calendar') delete view.options;
      }
      if(name==='listFields'){
        for(const field of result.list){
          if(field.type==='SingleSelect'&&typeof field.default_value==='string') {
            field.default_value=`'${field.default_value.replaceAll("'","''")}'`;
            if(injectSelectReadMismatch){
              field.default_value="'unexpected default'";
              injectSelectReadMismatch=false;
            }
          }
        }
      }
      if(name==='createWidget') widgetIds.add(result.id);
      if(inject&&name==='createDashboard'){
        inject=false;
        return {isError:true,content:[{type:'text',text:'network timeout after dashboard was committed'}]};
      }
      return {content:[{type:'text',text:JSON.stringify(result)}]};
    });
    try {await sdk.connect(transport);await transport.handleRequest(req,res);}
    finally {res.once('close',()=>void sdk.close());}
  }).listen(0,'127.0.0.1');
  await once(platform,'listening');
  const fixture='http://127.0.0.1:'+platform.address().port;
  const portProbe=createServer().listen(0,'127.0.0.1');
  await once(portProbe,'listening');
  const port=portProbe.address().port;
  await new Promise(resolve=>portProbe.close(resolve));
  const env={...process.env,DATA_DIR:join(dir,'app'),PORT:String(port),MODEL_API_KEY:'server-test-key',MODEL_BASE_URL:fixture,NOCODB_MCP_URL:fixture+'/mcp'};
  let app;
  const origin='http://127.0.0.1:'+port;
  const request=async(path,body,expected=200,method='POST')=>{
    const response=await fetch(origin+'/api'+path,body===undefined?{}:{method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data=await response.json();
    assert.equal(response.status,expected,data.error);
    return data;
  };
  const wait=async(check)=>{
    for(let i=0;i<200;i++){const result=await check().catch(()=>null);if(result)return result;await sleep(60);}
    throw Error('验收等待超时');
  };
  const session=async(mode,extra={})=>request('/sessions',{mode,workspaceId:'demo-team',workspaceTitle:'产品与运营工作空间',...extra},201);
  const read=id=>request('/sessions/'+id);
  const send=async(id,text)=>{
    await request(`/sessions/${id}/message`,{text},202);
    return wait(async()=>{const s=await read(id);return s.thinking?null:s;});
  };
  const run=async(id)=>wait(async()=>{const s=await read(id);return s.run?.status==='running'?null:s;});
  try {
    app=spawn(process.execPath,['server/index.mjs'],{env});
    await wait(()=>request('/bootstrap'));
    const m=await session('mock');
    assert.equal(m.workspaceTitle,'产品与运营工作空间');
    assert.equal((await request('/bootstrap')).sessions.find(item=>item.id===m.id).workspaceTitle,'产品与运营工作空间');
    const plan=await send(m.id,'创建 CRM，不需要模拟数据。');
    assert.equal(plan.current.plan.generateSamples,false);
    assert.equal((await request('/targets?mode=mock')).bases.length,0);
    await request(`/sessions/${m.id}/confirm`,{version:0},409);
    await request(`/sessions/${m.id}/confirm`,{version:1},202);
    await sleep(180);
    await request(`/sessions/${m.id}/stop`,{});
    assert.equal((await run(m.id)).run.status,'stopped');
    await request(`/sessions/${m.id}/retry`,{},202);
    const done=(await run(m.id)).run;
    assert.equal(done.status,'success',JSON.stringify(done.tasks.filter(t=>t.error)));
    assert.equal(plan.current.skill.name,'abs-app-builder');
    assert.match(plan.current.skill.revision,/^[a-f0-9]{64}$/);
    assert.deepEqual(done.skill,plan.current.skill);
    assert.equal(done.totals.records,0);
    assert.equal(done.totals.tables,4);
    assert.equal((await request('/targets?mode=mock')).bases.length,1);
    const entities=await request(`/targets/${done.baseId}/entities?mode=mock&workspace=demo-team`,undefined,200,'GET');
    assert.equal(entities.workspaceId,'demo-team');
    assert.equal(entities.baseId,done.baseId);
    assert.equal(entities.tables.length,plan.current.plan.tables.length);
    assert(entities.tables.every(table=>table.fieldCount>0));
    assert(entities.tables.some(table=>table.views.length>1));
    assert.equal(entities.dashboards.length,plan.current.plan.dashboards.length);
    assert.equal(entities.capabilities.dashboards,true);
    await request(`/targets/${done.baseId}/entities?mode=mock&workspace=demo-personal`,undefined,404,'GET');
    const explicit=await session('mock');
    const suggestion=await send(explicit.id,'创建 CRM，不需要模拟数据。');
    assert.equal(suggestion.current.nameAdjustment.requestedName,plan.current.plan.name);
    assert.equal(suggestion.current.plan.name,`${plan.current.plan.name}（2）`);
    assert.equal(suggestion.current.nameConflict,undefined);
    assert(suggestion.current.plan.assumptions.some(x=>x.includes('已有同名应用')));
    const ambiguous=await session('mock');
    const clarification=await send(ambiguous.id,'客户关系管理系统');
    assert.equal(clarification.current.nameConflict.candidates[0].id,done.baseId);
    await request(`/sessions/${ambiguous.id}/confirm`,{version:1},409);
    await request(`/sessions/${ambiguous.id}/name-conflict`,{version:1,choice:'existing',baseId:'other'},409);
    await request(`/sessions/${ambiguous.id}/name-conflict`,{version:1,choice:'existing',baseId:done.baseId},202);
    const explicitTarget=await wait(async()=>{const s=await read(ambiguous.id);return s.thinking?null:s;});
    assert.equal(explicitTarget.baseId,done.baseId);
    assert.equal((await request('/targets?mode=mock')).bases.length,1);

    const earlier=await session('mock'), later=await session('mock');
    const firstPlan=await send(earlier.id,'创建一个借用管理应用，管理设备。不要生成模拟数据。');
    const secondPlan=await send(later.id,'创建一个借用管理应用，管理设备。不要生成模拟数据。');
    assert.equal(firstPlan.current.plan.name,secondPlan.current.plan.name);
    await request(`/sessions/${earlier.id}/confirm`,{version:1},202);
    const firstRun=(await run(earlier.id)).run;
    assert.equal(firstRun.status,'success',JSON.stringify(firstRun.tasks.filter(t=>t.error)));
    await request(`/sessions/${later.id}/confirm`,{version:1},202);
    const paused=(await run(later.id)).run;
    assert.equal(paused.status,'paused');
    assert.equal(paused.nameConflict.candidates[0].id,firstRun.baseId);
    assert(paused.tasks.slice(1).every(t=>t.status==='waiting'));
    assert.equal((await request('/targets?mode=mock')).bases.length,2);
    const revised=await request(`/sessions/${later.id}/name-conflict`,{version:1,choice:'rename',name:paused.nameConflict.suggestedName});
    assert.equal(revised.current.version,2);
    assert.equal(revised.current.state,'pending');
    assert.equal(revised.current.plan.name,paused.nameConflict.suggestedName);
    assert.equal((await request('/targets?mode=mock')).bases.length,2);
    await request(`/sessions/${later.id}/confirm`,{version:2},202);
    assert.equal((await run(later.id)).run.status,'success');
    const change=await send(m.id,'在客户表增加预算金额字段。');
    assert.equal(change.current.version,2);
    await request(`/sessions/${m.id}/confirm`,{version:2},202);
    const updated=await run(m.id);
    assert.equal(updated.run.baseId,done.baseId);
    assert.equal(updated.run.status,'success');
    assert.equal(updated.runs.length,1);
    const danger=await send(m.id,'删除预算金额字段。');
    assert(danger.current.impacts[0].risk);
    await request(`/sessions/${m.id}/confirm`,{version:3},409);
    const detached=await request(`/sessions/${m.id}/context`,{baseId:null},200,'PATCH');
    assert.equal(detached.baseId,null);
    assert.equal(detached.current.baseId,done.baseId);
    const rejected=await request(`/sessions/${m.id}/confirm`,{version:3,special:true},409);
    assert.match(rejected.error,/应用上下文/);
    const fresh=await send(m.id,'创建 CRM，不需要模拟数据。');
    assert.equal(fresh.current.version,4);
    assert.equal(fresh.current.baseId,null);
    assert(fresh.current.plan.tables.length>0);

    const switching=await session('mock');
    const switchingPlan=await send(switching.id,'创建一个空间切换验收应用。');
    const messagesBeforeSwitch=switchingPlan.messages.length;
    const pendingVersion=switchingPlan.current.version;
    assert.equal(switchingPlan.current.workspaceId,'demo-team');
    assert.equal(switchingPlan.current.state,'pending');
    const switched=await request(`/sessions/${switching.id}/workspace`,{workspaceId:'demo-personal',workspaceTitle:'伪造标题'},200,'PATCH');
    assert.equal(switched.workspaceId,'demo-personal');
    assert.equal(switched.workspaceTitle,'我的演示空间');
    assert.equal(switched.baseId,null);
    assert.equal(switched.current,null);
    assert.equal(switched.messages.length,messagesBeforeSwitch);
    assert.equal(switched.versions.find(version=>version.version===pendingVersion).state,'superseded');
    const switchedPlan=await send(switching.id,'在个人空间创建另一个应用。');
    assert.equal(switchedPlan.workspaceId,'demo-personal');
    assert.equal(switchedPlan.current.version,pendingVersion+1);
    assert.equal(switchedPlan.current.workspaceId,'demo-personal');
    assert.equal(switchedPlan.current.state,'pending');

    const configured=await request('/settings',{url:fixture+'/mcp',auth:'x-api-key',token:'fixture-mcp-key'},200,'PUT');
    assert.equal(configured.auth,'x-api-key');
    assert.equal(configured.hasCredential,true);
    assert.equal(configured.token,undefined);
    const settings=await request('/settings/test',{});
    assert(settings.tools.includes('createWidget'));
    const liveTargets=await request('/targets?mode=live');
    assert(liveTargets.capabilities.表格);
    assert(liveTargets.workspaces.length>0);
    const l=await session('live');
    const livePlan=await send(l.id,examples[0].prompt);
    assert.equal(livePlan.current.plan.name,'Live CRM 协议验收');
    assert.equal(livePlan.current.skill.name,'abs-app-builder');
    assert.equal(writes.length,0);
    await request(`/sessions/${l.id}/confirm`,{version:1},202);
    const live=(await run(l.id)).run;
    assert.equal(live.status,'success',JSON.stringify(live.tasks.filter(t=>t.error)));
    assert.deepEqual(live.skill,livePlan.current.skill);
    assert.equal(live.totals.records,24);
    const recoveredSelect=live.tasks.find(t=>t.tool==='createField'&&t.input?.field?.type==='SingleSelect'&&t.output?.recovered);
    assert.equal(recoveredSelect?.attempts,2);
    assert(recoveredSelect.output.verified);
    const calendar=live.tasks.find(t=>t.tool==='createView'&&t.label.includes('跟进日程'));
    assert.equal(calendar?.status,'success');
    assert.equal(calendar.output.recovered,true);
    assert.equal(calendarCreates,1);
    const {tables:liveTables}=await fake.call('getBaseSchema',{baseId:live.baseId});
    const clients=liveTables.find(t=>t.title==='客户');
    assert.deepEqual(createdGridTitles,['合作客户']);
    assert.equal(gridRenameCalls,liveTables.length);
    assert(liveTables.every(t=>t.views.find(v=>v.id===initialGridIds.get(t.id))?.title===`全部${t.title}`));
    assert.deepEqual(clients.views.filter(v=>v.type==='grid').map(v=>v.title).sort(),['全部客户','合作客户']);
    assert(liveTables.filter(t=>t.id!==clients.id).every(t=>t.views.filter(v=>v.type==='grid').length===1));
    const reused=live.tasks.find(t=>t.id==='view:t1:all');
    assert.equal(reused.output.id,initialGridIds.get(clients.id));
    assert.equal(reused.output.reused,true);
    assert.equal(reused.attempts,2);
    assert.equal(live.tasks.find(t=>t.id==='sort:t1:all').input.viewId,reused.output.id);
    assert.deepEqual(dashboardViewIds,[reused.output.id]);
    assert.equal(live.totals.relations,3);
    assert.equal(live.url,'https://nocodb.test/'+live.baseId);
    assert.equal(widgetIds.size,5);
    assert.equal(writes.filter(x=>x==='createDashboard').length,1);
    await send(l.id,'上下文验收 应用内消息');
    await request(`/sessions/${l.id}/context`,{baseId:null},200,'PATCH');
    await send(l.id,'上下文验收 移除后的消息');
    assert.equal(scopedRequests[0].target.selected,true);
    assert(scopedRequests[0].history.some(x=>x.text==='上下文验收 应用内消息'));
    assert.equal(scopedRequests[1].target.selected,undefined);
    assert(!scopedRequests[1].history.some(x=>x.text==='上下文验收 应用内消息'));
    await request(`/sessions/${l.id}/context`,{baseId:live.baseId,baseTitle:'Live CRM 协议验收'},200,'PATCH');
    await send(l.id,'上下文验收 重新选中应用');
    assert.equal(scopedRequests[2].target.selected,true);
    assert(scopedRequests[2].history.some(x=>x.text==='上下文验收 应用内消息'));
    assert(!scopedRequests[2].history.some(x=>x.text==='上下文验收 移除后的消息'));
    dashboardLimitReached=true;
    const capped=await session('live');
    const cappedPlan=await send(capped.id,'测试仪表盘配额。');
    assert.equal(cappedPlan.current.plan.name,'仪表盘配额验收');
    await request(`/sessions/${capped.id}/confirm`,{version:1},202);
    const limited=(await run(capped.id)).run;
    const limitedDashboard=limited.tasks.find(t=>t.tool==='createDashboard');
    assert.equal(limited.status,'partial');
    assert.equal(limited.totals.dashboards,0);
    assert.equal(limited.totals.records,6,JSON.stringify(limited.tasks.filter(t=>t.error).map(({id,error})=>({id,error}))));
    assert.equal(limitedDashboard.status,'skipped');
    assert.equal(limitedDashboard.dashboardLimit,1);
    assert.equal(limitedDashboard.attempts,1);
    assert(limited.tasks.filter(t=>t.tool==='createWidget').every(t=>t.status==='skipped'&&/额度已满/.test(t.error)));
    assert.equal((await request('/bootstrap')).settings.token,undefined);
    const response=await fetch(origin+'/api/settings/mcp',{method:'DELETE'});
    assert.equal(response.status,200);
    const disconnected=await response.json();
    assert.equal(disconnected.mcpConfigured,false);
    assert.equal(disconnected.mcpDisconnected,true);
    assert.equal(disconnected.hasCredential,false);
    assert.notEqual(disconnected.mcpRevision,configured.mcpRevision);
    await request('/targets?mode=live',undefined,400);
    app.kill();await once(app,'exit');
    app=spawn(process.execPath,['server/index.mjs'],{env});
    const restarted=await wait(()=>request('/bootstrap'));
    assert.equal(restarted.settings.mcpDisconnected,true);
    assert.equal(restarted.settings.mcpConfigured,false);
    await request('/targets?mode=live',undefined,400);
    const replacement=await request('/settings',{url:fixture+'/mcp',auth:'x-api-key',token:'fixture-mcp-key',workspace:'demo-personal'},200,'PUT');
    assert.equal(replacement.mcpDisconnected,false);
    assert.notEqual(replacement.mcpRevision,disconnected.mcpRevision);
    assert.equal((await request('/targets?mode=live')).workspaceId,'demo-personal');
  } finally {
    if(app&&app.exitCode===null){app.kill();await once(app,'exit');}
    await new Promise(resolve=>platform.close(resolve));
    await rm(dir,{recursive:true,force:true});
  }
});
