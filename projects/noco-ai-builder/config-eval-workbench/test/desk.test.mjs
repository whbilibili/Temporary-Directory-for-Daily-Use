import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { Server, IncomingMessage, ServerResponse } from 'node:http';
import { Socket } from 'node:net';
import { createHash } from 'node:crypto';

test('离线验收：快照、草稿、权限证据、导出与确认门禁',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'noco-desk-unit-'));
  process.env.DATA_DIR=dir;
  const dummy='desk-unit-only-credential';
  process.env.MODEL_API_KEY=dummy;
  process.env.NOCODB_MCP_TOKEN=dummy;
  const originalFetch=globalThis.fetch;
  globalThis.fetch=()=>assert.fail('本地验收禁止出站调用');
  t.after(()=>{globalThis.fetch=originalFetch;rmSync(dir,{recursive:true,force:true});});

  // Exercise real Express middleware and handlers without binding a socket.
  const listen=Server.prototype.listen;
  Server.prototype.listen=function(){return this;};
  let server;
  try { ({server}=await import('../server/index.mjs')); }
  finally { Server.prototype.listen=listen; }
  const app=server.listeners('request')[0];
  async function request(path,body,method=body?'POST':'GET') {
    const socket=new Socket();
    const req=new IncomingMessage(socket);
    req.url='/api'+path;req.method=method;req.headers={host:'localhost'};
    if(body){
      const json=Buffer.from(JSON.stringify(body));
      Object.assign(req.headers,{'content-type':'application/json','content-length':String(json.length)});
      req.push(json);
    }
    req.push(null);
    const res=new ServerResponse(req);
    return new Promise((resolve,reject)=>{
      res.end=data=>{
        try {resolve({status:res.statusCode,data:data?JSON.parse(data):null,headers:res.getHeaders()});}
        catch(e){reject(e);}
      };
      app(req,res);
    });
  }
  const initial=(await request('/desk/index')).data;
  assert.equal(initial.cases.filter(c=>!c.golden).length,5);
  assert.equal(initial.cases.filter(c=>c.golden).length,25);
  assert.deepEqual(initial.records,[]);
  const config=(await request('/desk/configuration')).data;
  const body={caseId:initial.cases[0].id,mode:'live',branch:'create',workspace:'unit-space',base:'',objective:'离线结构检查'};
  const live=(await request('/desk/records',body)).data;
  assert.equal(live.assessment.status,'未执行');
  assert.equal(live.snapshot.target.base,'未知');
  assert.equal(live.snapshot.prompt.system,config.variants.create);
  assert.equal(live.snapshot.catalog.observations.length,0);
  assert.equal(live.snapshot.skill.files.length,11);
  const exported=async id=>await request('/desk/records/'+id+'/export');
  const before=(await exported(live.id)).data;
  assert.equal((await request('/desk/drafts',{part:'system',content:'离线界面测试用草稿'})).status,201);
  assert.deepEqual((await exported(live.id)).data,before);
  assert.deepEqual((await request('/desk/configuration')).data.variants,config.variants);
  assert.equal((await request('/desk/drafts',{part:'system',content:dummy})).status,400);
  const rejected=await request('/desk/records/'+live.id,{...live.assessment,evidence:'https://example.invalid/log?signature=private'},'PATCH');
  assert.equal(rejected.status,400);
  assert.equal((await request('/desk/records/'+live.id,{...live.assessment,snapshot:{}},'PATCH')).status,400);
  const updated=(await request('/desk/records/'+live.id,{...live.assessment,observation:'单元夹具',stage:'配置登记',evidence:'offline/unit'},'PATCH')).data;
  assert.deepEqual(updated.snapshot,before.snapshot);
  const result=await exported(live.id);
  assert.match(result.headers['content-disposition'],/attachment/);
  assert(!JSON.stringify(result.data).includes(dummy));
  assert(!readFileSync(join(dir,'config-evaluation','records',live.id+'.json'),'utf8').includes(dummy));
  process.env.MODEL_NAME='offline-second-config';
  const later=(await request('/desk/records',body)).data;
  const changes=Object.keys(live.snapshot).filter(k=>JSON.stringify(live.snapshot[k])!==JSON.stringify(later.snapshot[k]));
  assert.deepEqual(changes,['model']);
  const mock=(await request('/desk/records',{...body,mode:'mock'})).data;
  assert.equal(mock.snapshot.model,'不调用模型');
  assert.equal(mock.snapshot.prompt,'不使用模型提示');

  const {traceOperation}=await import('../server/desk.mjs');
  const {observe}=await import('../server/observe.mjs');
  // Synthetic telemetry only. Never call planTurn, execute, the model or a tool.
  const session={id:'fixture',mode:'live',workspaceId:'fixture-space'};
  await traceOperation(session,'plan',async()=>{
    observe('catalog',[{name:'listBases'},{name:'createTable'}]);
    observe('workspaceRead',{name:'listBases',workspace:session.workspaceId});
    observe('model',{system:'fixture-system',parameters:{model:'fixture-model'},attempt:1});
    return {kind:'reply'};
  });
  const [trace]=(await request('/desk/index')).data.traces;
  const traced=(await request('/desk/records',{...body,traceId:trace.id})).data;
  assert.equal(traced.snapshot.target.workspace,session.workspaceId);
  assert.deepEqual(traced.snapshot.prompt.systems,['fixture-system']);
  assert.deepEqual(traced.snapshot.catalog.observations.map(o=>o.name),['listBases']);
  assert.equal(traced.snapshot.skill,'未知');
  assert.equal((await request('/desk/records',{...body,mode:'mock',traceId:trace.id})).status,400);

  const {db}=await import('../server/store.mjs');
  const {connect}=await import('../server/mcp.mjs');
  const adapter=await connect('mock');
  assert.throws(()=>adapter.call('createBase',{}),/未获得/);
  assert.equal(db.mock.bases.length,0);
  db.sessions.unit={id:'unit',mode:'mock',versions:[],messages:[],runs:[],
    current:{version:2,state:'pending',impacts:[{risk:true}]}};
  assert.equal((await request('/sessions/unit/confirm',{version:1})).status,409);
  assert.equal((await request('/sessions/unit/confirm',{version:2})).status,409);
  assert.equal((await request('/sessions/unit/retry',{})).status,409);
  assert.equal(db.sessions.unit.current.state,'pending');
  assert.equal(db.sessions.unit.run,undefined);
  assert.equal((await request('/desk/execute',{})).status,404);
  assert.equal(db.mock.bases.length,0);
});

test('四条 Live 分支的完整系统提示兼容已交付 MVP 1.0',async()=>{
  const {loadBuilderSkill}=await import('../server/skill.mjs');
  const {plannerPrompt}=await import('../server/prompt.mjs');
  const expected=JSON.parse(readFileSync(new URL('./mvp-prompts.json',import.meta.url)));
  const skill=loadBuilderSkill();
  for(const variant of expected) {
    assert.equal(createHash('sha256').update(plannerPrompt(skill,variant)).digest('hex'),variant.sha256);
  }
});
