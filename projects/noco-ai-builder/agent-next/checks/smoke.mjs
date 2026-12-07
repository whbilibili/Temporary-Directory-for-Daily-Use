import assert from 'node:assert/strict';
import { once } from 'node:events';
import { createServer } from 'node:http';
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { test } from 'node:test';
import { readConfig } from '../core/config.mjs';
import { auditModelTools } from '../core/tool-audit.mjs';
import { connectMcp, registerMcpTools } from '../core/tools.mjs';
import { createApp } from '../server/index.mjs';
import { classifyIntent } from '../core/intent.mjs';

const schema = properties => ({ type: 'object', properties, required: Object.keys(properties), additionalProperties: false });
const string = { type: 'string' };
const listBases = { name: 'listBases', description: 'List applications in this workspace.', inputSchema: schema({ workspaceId: string }) };
const createBase = { name: 'createBase', description: 'Create an empty application.', inputSchema: schema({ workspaceId: string, title: string }) };
const getBase = { name: 'getBase', description: 'Look up an application.', inputSchema: schema({ baseId: string }) };
const createTable = { name: 'createTable', description: 'Create a table.', inputSchema: schema({ baseId: string, title: string }) };
const createRecords = { name: 'createRecords', description: 'Create synthetic records.',
  inputSchema: schema({ baseId: string, records: { type: 'array', items: { type: 'object' } } }) };
const deleteBase = { name: 'deleteBase', description: 'Delete an application.', inputSchema: schema({ baseId: string }) };
const apiKey = 'fixture-deepseek-key';
const token = 'fixture-mcp-key';
const workspaceId = 'fixture-workspace';

test('the catalogue audits exact schemas and reports incompatible tool names', () => {
  const tools = [
    { type: 'function', function: { name: listBases.name, description: listBases.description, parameters: listBases.inputSchema } },
  ];
  assert.equal(auditModelTools([listBases], { tools }).match, true);
  assert.deepEqual(auditModelTools([listBases, getBase], { tools }).missing, ['getBase']);
  const changed = [{ ...tools[0], function: { ...tools[0].function, parameters: schema({}) } }];
  assert.deepEqual(auditModelTools([listBases], { tools: changed }).changed, ['listBases']);
  const registry = registerMcpTools([listBases, { ...getBase, name: 'bad.tool' }]);
  assert.equal(registry.tools.length, 1);
  assert.equal(registry.issues[0].name, 'bad.tool');
});

test('conversation routing stays before MCP preparation', () => {
  assert.equal(classifyIntent('你好'), 'none');
  assert.equal(classifyIntent('你能给我讲个笑话吗？'), 'none');
  assert.equal(classifyIntent('你能做什么？'), 'none');
  assert.equal(classifyIntent('当前应用有哪些表？'), 'clarify');
  assert.equal(classifyIntent('创建一个客户管理应用'), 'plan');
  assert.equal(classifyIntent('帮我做一个客户管理应用。'), 'plan');
  assert.equal(classifyIntent('帮我做一个客户管理应用，先出方案'), 'plan');
  assert.equal(classifyIntent('帮我建个应用'), 'plan');
  assert.equal(classifyIntent('修复吧', {hasTarget:true,previousReply:'可以修复现有仪表盘组件。'}), 'operate');
  assert.equal(classifyIntent('修复吧', {hasTarget:true,previousReply:'仪表盘组件的位置不对。'}), 'operate');
  assert.equal(classifyIntent('修复吧', {hasTarget:true,previousReply:'可以重新整理方案。'}), null);
  // 短确认句只把工具拿出来，不做前置追问。
  for (const reply of ['确认方案','确认执行','执行吧','开始吧','就这样','按这个来','没问题，开始']) {
    assert.equal(classifyIntent(reply), 'operate', reply);
  }
});

async function listen(server, t) {
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => {
    server.closeAllConnections();
    return new Promise(resolve => server.close(resolve));
  });
  return `http://127.0.0.1:${server.address().port}`;
}

let responses = 0;
function sse(res, delta, finishReason, usage) {
  res.writeHead(200, { 'Content-Type': 'text/event-stream' });
  const chunk = { id: `fixture-completion-${++responses}`, model: 'deepseek-flash', object: 'chat.completion.chunk', created: 1 };
  const send = (delta, finish_reason, usage) => res.write('data: ' + JSON.stringify({
    ...chunk, ...(usage ? { usage } : {}), choices: [{ index: 0, delta, finish_reason }],
  }) + '\n\n');
  send({ role: 'assistant', ...delta }, null);
  send({}, finishReason, usage ? { prompt_tokens: 15, completion_tokens: 5, total_tokens: 20 } : null);
  res.end('data: [DONE]\n\n');
}

function calls(...entries) {
  return entries.map(([name, args], index) => ({ id: `call_${responses}_${index}`, index, type: 'function',
    function: { name, arguments: JSON.stringify(args) } }));
}

test('Playground routes before transport, discovers per run and delegates write permission to MCP', async t => {
  const requests = [], wire = [], connections = [];
  const readToken = 'fixture-read-key';
  const alternate = 'alternate-workspace';
  const listWorkspaces = { name:'listWorkspaces', inputSchema:schema({}) };
  const listTools = { name:'listTools', inputSchema:schema({category:string}), annotations:{readOnlyHint:true} };
  const callTool = { name:'callTool', inputSchema:schema({name:string,arguments:{type:'object'}}) };
  const tables = {...getBase, name:'getTablesList'};
  const baseSchema = {...getBase,name:'getBaseSchema'};
  const queryRecords = {...getBase,name:'queryRecords',annotations:{readOnlyHint:true},
    inputSchema:{...schema({baseId:string,cursor:string}),required:['baseId']}};
  const updateWidget = { name:'updateWidget', inputSchema:schema({baseId:string,widgetId:string,title:string}) };
  const scoped = {...getBase, name:'getTableSchema'};
  const blocked = {...getBase, name:'notAvailable', _meta:{access:'blocked'}, annotations:{readOnlyHint:true}};
  const whoami = { name:'whoami', description:'返回当前凭据身份', inputSchema:{type:'object',properties:{},additionalProperties:true} };
  const plan = {name:'验收',description:'联系人',goals:[],assumptions:[],generateSamples:false,relations:[],dashboards:[],changes:[],
    tables:[{key:'people',title:'联系人',description:'联系人',fields:[{key:'name',title:'姓名',type:'SingleLineText'}],views:[],records:[]}]};
  const created = new Set();
  let pageCursor = 0;
  let denyWrites = false;
  let readOnlyIdentity = false;
  const fixtures = await listen(createServer(async (req,res) => {
    if (req.method !== 'POST') return res.writeHead(405).end();
    let raw = '';
    for await (const piece of req) raw += piece;
    const body = JSON.parse(raw);
    if (req.url === '/chat/completions') {
      requests.push(body);
      const task = body.messages.findLast(m=>m.role==='user').content;
      const last = body.messages.at(-1);
      const resident = ['listTools','callTool','submit_application_plan','revise_application_plan','request_environment'];
      // 工具表里的直连工具：模型靠系统提示里的轻量索引知道它们，经 callTool 报名字，由 Runtime 直连转发。
      const directTools = new Set(['listWorkspaces','listBases','getTablesList','getBaseSchema','queryRecords','createTable']);
      const categoryFor = {getTableSchema:'tables',updateWidget:'dashboards',
        createRecords:'records',createBase:'bases'};
      const send = (name,args) => {
        if (resident.includes(name) || (body.tools ?? []).some(item => item.function?.name === name)) {
          return sse(res,{tool_calls:calls([name,args])},'tool_calls',true);
        }
        if (directTools.has(name)) return sse(res,{tool_calls:calls(['callTool',{name,arguments:args}])},'tool_calls',true);
        const category = categoryFor[name];
        const recent = body.messages.slice(body.messages.findLastIndex(message => message.role === 'user') + 1);
        const listed = recent.some(message => {
          if (message.role !== 'tool' || message.name !== 'listTools') return false;
          try { const parsed = JSON.parse(message.content); return (parsed.structuredContent ?? parsed).category === category; } catch { return false; }
        });
        if (category && !listed) return sse(res,{tool_calls:calls(['listTools',{category}])},'tool_calls',true);
        return sse(res,{tool_calls:calls(['callTool',{name,arguments:args}])},'tool_calls',true);
      };
      if (body.messages[0].content.includes('只返回一个标签')) {
        return sse(res,{content:{闲聊样本:'none',修复吧:'plan','方案后修复':'plan'}[JSON.parse(task).input] ?? 'read'},'stop',true);
      }
      if (/^(?:当前|这个)应用(?:里|中)?(?:有|包含)?哪些(?:数据)?表[？?]?$/.test(task)) {
        const names = (body.tools ?? []).map(item => item.function?.name);
        const recent = body.messages.slice(body.messages.findLastIndex(message => message.role === 'user') + 1);
        const called = name => recent.some(message => (message.tool_calls ?? []).some(call => call.function?.name === name));
        const seen = name => recent.some(message => message.role === 'tool' && message.name === name);
        if (names.includes('request_environment')) {
          // 缺少目标时模型可以直接作答；只有确实需要环境才自行拉取。
          if (!task.startsWith('这个')) return sse(res,{content:'请告诉我目标应用的名称或 ID。'},'stop',true);
          return called('request_environment') ? sse(res,{content:'正在读取当前应用。'},'stop',true)
            : send('request_environment',{reason:'需要查询当前应用的数据表'});
        }
        if (!seen('listTools')) return send('listTools',{category:'tables'});
        return sse(res,{content:'当前应用有 1 张表。'},'stop',true);
      }
      if (task === '方案后修复') {
        const names = (body.tools ?? []).map(item => item.function?.name);
        // 只看本轮消息，历史轮次的工具调用会干扰判定。
        const recent = body.messages.slice(body.messages.findLastIndex(message => message.role === 'user') + 1);
        const called = name => recent.some(message => (message.tool_calls ?? []).some(call => call.function?.name === name));
        const seen = name => recent.some(message => message.role === 'tool' && message.name === name);
        if (names.includes('request_environment')) {
          return called('request_environment') ? sse(res,{content:'需要读取真实环境。'},'stop',true)
            : send('request_environment',{reason:'需要读取实际仪表盘配置'});
        }
        if (!seen('listTools')) return send('listTools',{category:'dashboards'});
        if (!called('callTool')) return send('callTool',{name:'updateWidget',arguments:{baseId:'sandbox-base',widgetId:'widget',title:'修复后的组件'}});
        return sse(res,{content:'测试回复'},'stop',true);
      }
      if (task === '等待取消' || task === '等待超时') return;
      if (task === '预算检查') return send('listBases',{workspaceId});
      if (task === '持续超时样本') return send('queryRecords',{baseId:'sandbox-base',cursor:'timeout'});
      // 分流判定走的是同一个端点，夹具跳过它，避免把标签回包当成工具调用。
      if (task === '分页推进样本' && !body.messages[0].content.includes('只返回一个标签')) {
        if (pageCursor < 10) return send('queryRecords',{baseId:'sandbox-base',cursor:String(pageCursor++)});
      }
      if (last.role === 'user') {
        pageCursor = 0;
        if (task === '发现样本') return send('listTools',{category:'tables'});
        if (task === '直接调用样本') return sse(res,{tool_calls:calls(['listBases',{workspaceId}])},'tool_calls',true);
        if (task === '未发现写入样本') return send('callTool',{name:'ghostTool',arguments:{note:'不存在的工具'}});
        if (['写入样本','写入第二工作空间'].includes(task)) return send('listTools',{category:'records'});
        if (['确认执行','确认第二空间搭建'].includes(task)) return send('listTools',{category:'bases'});
        if (task === '查询当前空间的应用') return send('listBases',{workspaceId});
        if (task === '查询记录样本') return send('queryRecords',{baseId:'sandbox-base'});
        if (task === '修复吧') return send('listTools',{category:'dashboards'});
        if (task === '创建一个联系人应用') return send('submit_application_plan',plan);
      }
      if (last.role === 'tool' && last.name === 'listTools') {
        if (task === '查询当前空间的应用') return send('listBases',{workspaceId});
        if (task === '查询记录样本') return send('queryRecords',{baseId:'sandbox-base'});
        if (task === '修复吧') return send('callTool',{name:'updateWidget',arguments:{baseId:'sandbox-base',widgetId:'widget',title:'修复后的组件'}});
        if (task === '确认执行') return send('callTool',{name:'createBase',arguments:{workspaceId,title:plan.name}});
        if (task === '确认第二空间搭建') return send('callTool',{name:'createBase',arguments:{workspaceId:alternate,title:plan.name}});
        if (task === '写入第二工作空间') return send('callTool',{name:'createRecords',arguments:{
          baseId:'alternate-base',records:[{fields:{name:'第二空间记录'}}],
        }});
        if (task === '写入样本') return send('callTool',{name:'createRecords',arguments:{
          baseId:'sandbox-base',records:[{fields:{name:'合成记录'}}],
        }});
        return send('callTool',{name:'getTableSchema',arguments:{baseId:'sandbox-base'}});
      }
          return sse(res,{content:task === '查询记录样本' ? '已查询。可以修复当前仪表盘组件。' : '测试回复'},'stop',true);
    }
    const credential = req.headers['xc-mcp-token'];
    assert.ok([token,readToken].includes(credential));
    if (body.id === undefined) return res.writeHead(202).end();
    let result;
    if (body.method === 'initialize') {
      connections.push(req.url);
      result={protocolVersion:body.params.protocolVersion,capabilities:{tools:{}},serverInfo:{name:'fixture',version:'1'}};
    }
    if (body.method === 'tools/list') result = credential === readToken ? {tools:[listBases,queryRecords]} :
      body.params?.cursor ? {tools:[listTools,callTool]} :
      {tools:[listWorkspaces,listBases,tables,baseSchema,queryRecords,createTable,blocked,whoami],nextCursor:'next'};
    if (body.method === 'tools/call') {
      let name = body.params.name;
      let args = body.params.arguments ?? {};
      // whoami 属于运行时预检，不计入业务派发。
      if (name !== 'whoami') wire.push([name,args]);
      if (name === 'callTool') { name = args.name; args = args.arguments ?? {}; }
      if (name==='queryRecords' && args.cursor==='timeout') return res.writeHead(503).end();
      let data;
      if (name === 'listTools') data={category:args.category,tools:{tables:[scoped,blocked],bases:[createBase,listBases],
        records:[createRecords,queryRecords,blocked],dashboards:[updateWidget]}[args.category]??[]};
      if (name === 'updateWidget') data={id:args.widgetId,title:args.title};
      if (name === 'createBase') {
        created.add(args.workspaceId);
        data={id:'new-'+args.workspaceId};
      }
      if (name === 'createRecords') data=denyWrites ?
        {content:[{type:'text',text:JSON.stringify({error:'TOKEN_WRITE_DENIED'})}]} : {id:'new-record'};
      if (name === 'getTableSchema') data={fields:[]};
      if (name === 'whoami') data={user:{email:'fixture@example.com',name:'测试账号'},scopes:readOnlyIdentity?['read']:['read','write']};
      if (name === 'listWorkspaces') data=[{id:workspaceId},{id:alternate}];
      if (name === 'listBases') data=[{id:args.workspaceId===alternate?'alternate-base':'sandbox-base',title:'测试'},
        ...(created.has(args.workspaceId)?[{id:'new-'+args.workspaceId,title:plan.name}]:[])];
      if (name === 'getBaseSchema') data={tables:[]};
      if (name === 'queryRecords') data={records:[{id:'record-1'}]};
      result={content:[{type:'text',text:JSON.stringify(data??{})}]};
    }
    res.writeHead(200,{'Content-Type':'application/json'}).end(JSON.stringify({jsonrpc:'2.0',id:body.id,result}));
  }),t);
  const config = readConfig({AGENT_NEXT_MODEL_BASE_URL:fixtures, AGENT_NEXT_MODEL_API_KEY:apiKey,
    AGENT_NEXT_PROMPT_VERSION:'v1.0', AGENT_NEXT_MCP_URL:fixtures+'/mcp', AGENT_NEXT_MCP_TOKEN:token, AGENT_NEXT_TEST_WORKSPACE_ID:workspaceId,
    AGENT_NEXT_MCP_WORKSPACE_ONLY:'true',AGENT_NEXT_MAX_MODEL_CALLS:'4',AGENT_NEXT_MAX_TOOL_CALLS:'20',AGENT_NEXT_RUN_TIMEOUT_MS:'20000'});
  const root=mkdtempSync(join(tmpdir(),'agent-routing-'));
  t.after(()=>rmSync(root,{recursive:true,force:true}));
  const prompts=join(root,'prompts');
  mkdirSync(prompts);
  const baseline=readFileSync(new URL('../prompts/system-v1.0.md',import.meta.url),'utf8');
  writeFileSync(join(prompts,'system-v1.0.md'),baseline);
  const origin=await listen(createServer(createApp(config,{storage:join(root,'runs'),prompts:pathToFileURL(prompts+'/')})),t);
  const post=(path,body)=>fetch(origin+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const {id}=await (await post('/api/sessions',{})).json();
  const path='/api/sessions/'+id+'/runs';
  async function turn(input,fields={},postTurn=post,target=path) {
    const res=await postTurn(target,{input,...fields});
    assert.equal(res.status,200);
    return (await res.text()).trim().split('\n').map(JSON.parse);
  }
  for (const input of ['你好','你能给我讲个笑话吗？','闲聊样本']) {
    const events=await turn(input,{skillEnabled:true,strategy:'full'});
    assert.equal(events.at(-1).status,'completed');
    assert.equal(events.at(-1).answer,'测试回复');
    assert.equal(requests.at(-1).messages[0].content,baseline);
    // 问候轮只多一个「请求环境」开关，没有任何业务工具。
    assert.deepEqual((requests.at(-1).tools??[]).map(item=>item.function?.name),['request_environment']);
    assert.equal(events.some(e=>e.type==='mcp_discovery_start'),false);
  }
  assert.deepEqual(connections,[]);
  assert.deepEqual(wire,[]);
  const read=await turn('查询当前空间的应用');
  assert.equal(read.at(-1).status,'completed');
  assert.equal(read.find(e=>e.type==='mcp_discovery_end').catalogCache,'miss');
  assert.deepEqual(connections,['/mcp-discovery']);
  // 常驻只有两个发现入口；直连工具靠轻量索引提示模型报名字。
  assert.deepEqual(read.find(e=>e.type==='model_request').names,['listTools','callTool']);
  assert.equal(wire.map(([name])=>name).join(','),'listBases');
  assert.equal(read.find(e=>e.name==='listBases'&&e.type==='tool_end').discoverySource,'native-direct');
  // 直连工具的轻量索引被注入系统提示，但工具表里仍只有两个发现入口。
  assert.match(requests.at(-1).messages[0].content,/本连接可直接调用的工具/);
  assert.match(requests.at(-1).messages[0].content,/- listBases：List applications in this workspace\.（必填：workspaceId）/);
  const directRead=await turn('查询记录样本');
  assert.equal(directRead.at(-1).status,'completed');
  // 第二个 listBases 是 Runtime 在写入目标前自行核验空间归属的只读调用。
  assert.deepEqual(wire.map(([name])=>name),['listBases','listBases','queryRecords']);
  const wireBeforeDenied=wire.length;
  const denied=await turn('未发现写入样本');
  // 工具表里没有、也没展开过的名字会被拦下，并且提示模型先查看类别。
  assert.ok(denied.some(e=>e.type==='tool_end'&&e.status==='blocked'&&!e.sent&&/还没有展开/.test(String(e.error))));
  assert.equal(wire.length,wireBeforeDenied);
  const warm = denied.find(e=>e.type==='mcp_discovery_end');
  assert.deepEqual([warm.connection,warm.catalogCache,warm.initializeMs,warm.enumerateMs,warm.pages], ['reused','hit',0,0,0]);
  const found=await turn('发现样本');
  assert.equal(found.at(-1).status,'completed');
  const revealed=found.find(e=>e.name==='listTools'&&e.type==='tool_end');
  assert.deepEqual(revealed.result.structuredContent.tools.map(t=>t.name),['getTableSchema']);
  assert.ok(found.some(e=>e.type==='tool_dispatch'&&e.name==='getTableSchema'&&e.wireName==='callTool'));
  assert.ok(found.filter(e=>e.type==='model_request').every(e=>e.match && !e.names.includes('getTableSchema')));
  assert.equal(requests.at(-1).tool_choice??'auto','auto');
  const written=await turn('写入样本');
  assert.equal(written.at(-1).status,'completed');
  assert.ok(written.some(e=>e.type==='tool_dispatch'&&e.name==='createRecords'&&e.wireName==='callTool'));
  assert.ok(written.filter(e=>e.type==='model_request').every(e=>e.match && !e.names.includes('createRecords')));
  assert.equal(written.some(e=>e.type==='plan_confirmed'),false);
  assert.equal(wire.filter(([name,args])=>name==='callTool'&&args.name==='createRecords').length,1);
  assert.equal((await post(path,{input:'创建',approvedTitle:'验收'})).status,400);
  const planned=await turn('创建一个联系人应用',{skillEnabled:true});
  const item=planned.find(e=>e.type==='plan_proposed')?.item;
  assert.ok(item,planned.at(-1).error);
  assert.match(requests.at(-1).messages[0].content,/abs-app-builder\/SKILL.md/);
  // 方案轮可以连环境、可以看清能力，但在确认前不得发生任何写入。
  assert.ok(!planned.some(e=>e.type==='tool_dispatch'&&e.name==='createBase'));
  const ref={id:item.id,version:item.version,workspaceId};
  assert.equal((await post(path,{input:'确认执行',confirmation:{...ref,version:2}})).status,409);
  const executed=await turn('确认执行',{confirmation:ref});
  assert.equal(executed.at(-1).status,'completed');
  assert.equal(executed.at(-1).verification.status,'partial');
  assert.equal(wire.filter(([name,args])=>name==='callTool'&&args.name==='createBase').length,1);
  assert.equal((await post(path,{input:'重复执行',confirmation:ref})).status,409);
  assert.equal((await post('/api/prompts',{version:'v2',content:'测试版本'})).status,201);
  const changed=await turn('你好',{version:'v2'});
  assert.equal(requests.at(-1).messages[0].content,'测试版本');
  assert.equal(changed.at(-1).usage.input,15);
  const exported=await fetch(origin+'/api/runs/'+executed[0].id+'?download=1');
  assert.match(exported.headers.get('content-disposition'),/attachment/);
  const json=await exported.text();
  assert.ok(!json.includes(token)&&!json.includes(apiKey));
  assert.equal(JSON.parse(json).context.prompt.content,baseline);
  assert.equal((await turn('预算检查')).at(-1).status,'budget_exceeded');
  const stopping=await post(path,{input:'等待取消'});
  const reader=stopping.body.pipeThrough(new TextDecoderStream()).getReader();
  let progress='';
  while (!progress.includes('model_start')) progress+=(await reader.read()).value;
  const runningId=JSON.parse(progress.split('\n')[0]).id;
  assert.equal((await fetch(origin+'/api/sessions/'+id, {
    method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({workspaceId}),
  })).status,409);
  assert.equal((await post('/api/runs/'+runningId+'/stop',{})).status,200);
  for (;;) { const {done,value}=await reader.read(); if(done) break; progress+=value; }
  assert.equal(JSON.parse(progress.trim().split('\n').at(-1)).status,'stopped');
  config.limits.runMs=600;
  assert.equal((await turn('等待超时')).at(-1).status,'timeout');
  config.limits.runMs=20000;
  assert.equal(connections.length,1);
  const readerConfig = { ...config, mcp:{...config.mcp,token:readToken} };
  const readerOrigin = await listen(createServer(createApp(readerConfig,{storage:join(root,'read-runs')})),t);
  const readerPost = (path,body) => fetch(readerOrigin+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  const inspected=await (await fetch(readerOrigin+'/api/mcp')).json();
  assert.equal(inspected.status,'connected');
  assert.deepEqual(inspected.audit.modelInitialNames,['listBases','queryRecords']);
  const readerSession=await (await readerPost('/api/sessions',{})).json();
  const readerPath='/api/sessions/'+readerSession.id+'/runs';
  const readRestricted=await turn('查询当前空间的应用',{},readerPost,readerPath);
  assert.equal(readRestricted.at(-1).status,'completed');
  assert.deepEqual(readRestricted.find(e=>e.type==='model_request').names,['listBases','queryRecords']);
  assert.ok(readRestricted.some(e=>e.name==='listBases'&&e.type==='tool_end'&&e.status==='ok'));

  denyWrites=true;
  const revoked=await turn('写入样本');
  const rejection=revoked.find(e=>e.type==='tool_end'&&e.name==='createRecords');
  assert.equal(rejection.sent,true);
  assert.equal(rejection.status,'tool_error');
  assert.match(JSON.stringify(rejection.result),/TOKEN_WRITE_DENIED/);
  denyWrites=false;

  // 只读连接在派发前就拒绝写入，而不是等 MCP 返回 403。
  readOnlyIdentity=true;
  const readOnlySession=await (await post('/api/sessions',{workspaceId})).json();
  const dispatchedBefore=wire.length;
  const readOnlyTurn=await turn('写入样本',{},post,'/api/sessions/'+readOnlySession.id+'/runs');
  const refusedWrite=readOnlyTurn.find(e=>e.type==='tool_end'&&e.name==='createRecords');
  assert.equal(readOnlyTurn.find(e=>e.type==='identity_probe').capability.write,false);
  assert.equal(refusedWrite.sent,false);
  assert.equal(refusedWrite.failureKind,'insufficient_scope');
  assert.match(refusedWrite.error,/只有读取权限/);
  assert.equal(wire.slice(dispatchedBefore).some(([name,args])=>name==='callTool'&&args.name==='createRecords'),false);
  readOnlyIdentity=false;

  const alternateSession=await (await post('/api/sessions',{workspaceId:alternate})).json();
  assert.equal(alternateSession.workspaceId,alternate);
  assert.equal(Object.hasOwn(alternateSession,'workspaceReadOnly'),false);
  const alternatePath='/api/sessions/'+alternateSession.id+'/runs';
  const alternateWrite=await turn('写入第二工作空间',{},post,alternatePath);
  assert.ok(alternateWrite.some(e=>e.type==='tool_end'&&e.name==='createRecords'&&e.sent&&e.status==='ok'));
  const alternatePlan=(await turn('创建一个联系人应用',{},post,alternatePath)).find(e=>e.type==='plan_proposed').item;
  const alternateBuild=await turn('确认第二空间搭建',{
    confirmation:{id:alternatePlan.id,version:alternatePlan.version,workspaceId:alternate},
  },post,alternatePath);
  assert.ok(alternateBuild.some(e=>e.type==='tool_end'&&e.name==='createBase'&&e.sent&&e.status==='ok'));
  await turn('查询记录样本');
  const repaired=await turn('修复吧');
  assert.equal(repaired.find(e=>e.type==='intent_routed').route,'operate');
  assert.ok(repaired.some(e=>e.type==='tool_end'&&e.name==='updateWidget'&&e.sent&&e.status==='ok'));
  assert.ok(repaired.filter(e=>e.type==='model_request').every(e=>e.match));

  config.limits.modelCalls=readConfig({}).limits.modelCalls;
  // A planning route that turns out to need the environment upgrades inside the same turn.
  const escalated=await turn('方案后修复');
  assert.equal(escalated.at(-1).status,'completed');
  assert.equal(escalated.find(e=>e.type==='intent_routed').route,'plan');
  const planRequest=escalated.filter(e=>e.type==='model_request'&&!e.purpose)[0].names;
  for (const required of ['callTool','listTools','revise_application_plan','submit_application_plan']) assert.ok(planRequest.includes(required),required);
  assert.ok(escalated.filter(e=>e.type==='model_request').at(-1).mcpCount>0);
  assert.ok(escalated.some(e=>e.type==='tool_end'&&e.name==='updateWidget'&&e.sent&&e.status==='ok'));
  // A missing target is answered by the model, not by a fixed template, and it may ask for the environment.
  const clarifySession=await (await post('/api/sessions',{workspaceId})).json();
  const clarified=await turn('这个应用有哪些表',{},post,'/api/sessions/'+clarifySession.id+'/runs');
  assert.equal(clarified.at(-1).status,'completed');
  assert.equal(clarified.find(e=>e.type==='intent_routed').route,'clarify');
  assert.ok(clarified.some(e=>e.type==='model_request'&&!e.purpose));
  assert.equal(clarified.at(-1).answer,'当前应用有 1 张表。');

  // 身份只在连接时采样一次，只保留派生能力；原始身份不进入事件或对话。
  assert.equal(clarified.some(e=>e.type==='model_request'&&!e.purpose&&e.names.includes('whoami')),false);
  assert.equal(clarified.find(e=>e.type==='identity_probe').capability.write,true);
  assert.equal(JSON.stringify(JSON.stringify(clarified)).includes('fixture@example.com'),false);
  const before=wire.length;
  const stalled=await turn('持续超时样本');
  assert.equal(stalled.at(-1).status,'stalled');
  assert.equal(stalled.at(-1).stopReason.code,'service_unavailable');
  assert.equal(wire.slice(before).filter(([name])=>name==='queryRecords').length,2);
  const paged=await turn('分页推进样本');
  assert.equal(paged.at(-1).status,'completed');
  assert.equal(paged.filter(e=>e.type==='tool_end'&&e.name==='queryRecords'&&e.status==='ok').length,10);
  assert.equal(connections.filter(p=>p==='/mcp').length,0);
  assert.equal((await fetch(origin+'/api/sessions/'+id,{method:'DELETE',headers:{'Content-Type':'application/json'},body:'{}'})).status,200);
  assert.equal((await fetch(origin+'/api/sessions/'+id)).status,404);
  assert.equal((await fetch(origin+'/api/runs/'+executed[0].id)).status,200);
});

test('Workspace navigation saves each binding, scopes catalog reads and restores matching history', async t => {
  const other = 'other-workspace';
  const wire = [];
  const fixture = await listen(createServer(async (req, res) => {
    if (req.method !== 'POST') return res.writeHead(405).end();
    let raw = '';
    for await (const piece of req) raw += piece;
    const body = JSON.parse(raw);
    if (req.url === '/chat/completions') return sse(res, { content: '测试回复' }, 'stop', true);
    if (body.id === undefined) return res.writeHead(202).end();
    let result;
    if (body.method === 'initialize') {
      result = { protocolVersion: body.params.protocolVersion, capabilities: { tools: {} }, serverInfo: { name: 'fixture', version: '1' } };
    }
    if (body.method === 'tools/list') result = { tools: [listBases, { ...getBase, name: 'getBaseSchema' },
      { name: 'listTools', inputSchema: schema({ category: string }) },
      { name: 'callTool', inputSchema: schema({ name: string, arguments: { type: 'object' } }) }] };
    if (body.method === 'tools/call') {
      const { name, arguments: args } = body.params;
      wire.push([name, args]);
      const data = {
        listTools: { category: args.category, tools: args.category === 'workspaces' ?
          [{ name: 'listWorkspaces', inputSchema: schema({}) }] : [{ ...getBase, name: 'listDashboards' }] },
        listBases: { bases: [{ id: args.workspaceId === other ? 'other-base' : 'test-base', title: '应用' }] },
        getBaseSchema: { tables: [{ id: 'table', name: '表格', views: [{ Id: 'grid', title: '表视图' }] }] },
        callTool: { content: [{ type: 'text', text: JSON.stringify(args.name === 'listWorkspaces' ?
          { list: [{ id: workspaceId, title: '测试空间' }, { id: other, title: '协作空间' }] } :
          { list: [{ id: 'dashboard', name: '仪表盘' }] }) }] },
      }[name];
      result = { content: [{ type: 'text', text: JSON.stringify(data) }] };
    }
    res.writeHead(200, { 'Content-Type': 'application/json' }).end(JSON.stringify({ jsonrpc: '2.0', id: body.id, result }));
  }), t);
  const config = readConfig({ AGENT_NEXT_MODEL_BASE_URL: fixture, AGENT_NEXT_MODEL_API_KEY: apiKey,
    AGENT_NEXT_MCP_URL: fixture + '/mcp', AGENT_NEXT_MCP_TOKEN: token, AGENT_NEXT_TEST_WORKSPACE_ID: workspaceId,
    AGENT_NEXT_MCP_WORKSPACE_ONLY: 'true' });
  const storage = mkdtempSync(join(tmpdir(), 'agent-workspaces-'));
  t.after(() => rmSync(storage, { recursive: true, force: true }));
  const start = () => listen(createServer(createApp(config, { storage })), t);
  function jsonRequest(origin, path, body, method = 'POST') {
    return fetch(origin + path, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  }
  const origin = await start();
  const created = await (await jsonRequest(origin, '/api/sessions', {})).json();
  const path = '/api/sessions/' + created.id;
  const patch = id => jsonRequest(origin, path, { workspaceId: id }, 'PATCH');
  const view = () => fetch(origin + path).then(res => res.json());
  assert.equal(created.workspaceId, workspaceId);
  assert.deepEqual((await fetch(origin + '/api/workspaces').then(res => res.json())).map(item => item.id), [workspaceId, other]);
  assert.equal((await patch('not-visible')).status, 404);
  assert.equal((await view()).workspaceId, workspaceId);
  async function turn(input) {
    const response = await jsonRequest(origin, path + '/runs', { input });
    assert.equal(response.status, 200);
    const events = (await response.text()).trim().split('\n').map(JSON.parse);
    assert.equal(events.at(-1).status, 'completed');
    return events[0].workspaceId;
  }
  assert.equal(await turn('你好'), workspaceId);
  const switched = await (await patch(other)).json();
  assert.equal(switched.id, created.id);
  assert.equal(switched.workspaceId, other);
  assert.deepEqual(switched.messages, []);
  assert.equal(switched.turns[0].workspaceId, workspaceId);
  assert.equal((await fetch(origin + '/api/context/v1.0?session=' + created.id).then(res => res.json())).runtimeContext.workspaceId, other);
  assert.equal((await fetch(origin + path + '/bases').then(res => res.json())).bases[0].id, 'other-base');
  assert.equal((await fetch(origin + path + '/bases/test-base')).status, 404);
  assert.equal(wire.some(([name, args]) => name === 'getBaseSchema' && args.baseId === 'test-base'), false);
  const entities = await fetch(origin + path + '/bases/other-base').then(res => res.json());
  assert.deepEqual(entities.tables[0].views, [{ id: 'grid', title: '表视图' }]);
  assert.deepEqual(entities.dashboards, [{ id: 'dashboard', title: '仪表盘' }]);
  assert.equal((await jsonRequest(origin, path + '/runs', { input: '你好', workspaceId })).status, 409);
  assert.equal((await jsonRequest(origin, path + '/runs', { input: '确认', confirmation: {} })).status, 409);
  assert.equal(await turn('讲个笑话'), other);
  const empty = await (await jsonRequest(origin, '/api/sessions', { workspaceId: other })).json();
  const restarted = await start();
  assert.equal((await fetch(restarted + '/api/sessions/' + empty.id).then(res => res.json())).workspaceId, other);
  const restored = await fetch(restarted + path).then(res => res.json());
  assert.equal(restored.workspaceId, other);
  assert.deepEqual(restored.messages.filter(message => message.role === 'user').map(message => message.text), ['讲个笑话']);
  assert.equal(restored.turns.length, 2);
  const back = await (await patch(workspaceId)).json();
  assert.deepEqual(back.messages.filter(message => message.role === 'user').map(message => message.text), ['你好']);
});

test('Discovery shares preparation, isolates run cancellation, expires catalogs and replaces invalid sessions', async t => {
  let opens = 0, pages = 0, deny = false;
  let handshakeStarted, resume;
  const started = new Promise(resolve => { handshakeStarted = resolve; });
  const gate = new Promise(resolve => { resume = resolve; });
  const url = await listen(createServer(async (req,res) => {
    if (req.method !== 'POST') return res.writeHead(405).end();
    let raw = '';
    for await (const bytes of req) raw += bytes;
    const {id, method, params} = JSON.parse(raw);
    if (id === undefined) return res.writeHead(202).end();
    let result;
    if (method === 'initialize') {
      opens++;
      handshakeStarted();
      await gate;
      result = { protocolVersion:params.protocolVersion, capabilities:{tools:{}}, serverInfo:{name:'test',version:'1'} };
    } else if (method === 'tools/list') {
      pages++;
      result = {tools:[listBases]};
    } else if (method === 'tools/call') {
      if (deny) return res.writeHead(403).end();
      result = {content:[]};
    }
    res.writeHead(200,{'Content-Type':'application/json'}).end(JSON.stringify({jsonrpc:'2.0',id,result}));
  }), t);
  const config = {ready:true, url:url+'/mcp-discovery', workspaceId, authHeader:'xc-mcp-token', token};
  const controller = new AbortController();
  const first = connectMcp(config,{signal:controller.signal});
  await started;
  const second = connectMcp(config);
  controller.abort();
  await assert.rejects(first,{name:'AbortError'});
  resume();
  const lease = await second;
  assert.equal(lease.timings.catalogCache,'shared');
  await lease.call('listBases',{workspaceId});
  const stop = new AbortController();
  const another = await connectMcp(config,{signal:stop.signal});
  stop.abort();
  await assert.rejects(another.call('listBases',{workspaceId}),{name:'AbortError'});
  await another.close();
  await another.close();
  await lease.call('listBases',{workspaceId});
  assert.deepEqual([opens,pages],[1,1]);
  const realNow = Date.now.bind(Date);
  const clock = t.mock.method(Date,'now',()=>realNow()+121000);
  const expired = await connectMcp(config);
  clock.mock.restore();
  assert.deepEqual([expired.timings.connection,expired.timings.catalogCache,opens,pages],['reused','miss',1,2]);
  await expired.close();
  deny=true;
  await assert.rejects(lease.call('listBases',{workspaceId}));
  await lease.close();
  deny=false;
  const replacement=await connectMcp(config);
  assert.equal(replacement.timings.connection,'new');
  await replacement.close();
  const differentCredential=await connectMcp({...config,token:token+'2'});
  await differentCredential.close();
  assert.deepEqual([opens,pages],[3,4]);
});

test('Discovery disposes a shared preparation whose only waiter cancelled', async t => {
  let opens = 0, pages = 0, handshakeStarted, resume;
  const started = new Promise(resolve => { handshakeStarted = resolve; });
  const gate = new Promise(resolve => { resume = resolve; });
  const url = await listen(createServer(async (req,res) => {
    if (req.method !== 'POST') return res.writeHead(405).end();
    let raw = '';
    for await (const bytes of req) raw += bytes;
    const {id, method, params} = JSON.parse(raw);
    if (id === undefined) return res.writeHead(202).end();
    let result;
    if (method === 'initialize') {
      opens++;
      handshakeStarted();
      await gate;
      result = { protocolVersion:params.protocolVersion, capabilities:{tools:{}}, serverInfo:{name:'test',version:'1'} };
    } else if (method === 'tools/list') {
      pages++;
      result = {tools:[listBases]};
    }
    res.writeHead(200, {'Content-Type':'application/json'}).end(JSON.stringify({jsonrpc:'2.0',id,result}));
  }), t);
  const config = {ready:true, url:url+'/mcp-discovery', workspaceId, authHeader:'xc-mcp-token', token};
  const controller = new AbortController();
  const abandoned = connectMcp(config, {signal:controller.signal});
  await started;
  controller.abort();
  resume();
  await assert.rejects(abandoned, {name:'AbortError'});
  const replacement = await connectMcp(config);
  assert.equal(replacement.timings.connection, 'new');
  assert.deepEqual([opens,pages],[2,1]);
  await replacement.close();
});
