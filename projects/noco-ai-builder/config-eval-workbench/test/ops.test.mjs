import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { Server, IncomingMessage, ServerResponse } from 'node:http';
import { Socket } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { setTimeout as wait } from 'node:timers/promises';

test('运营后台以本地模型和 MCP 协议替身贯通版本、运行、确认和追溯',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'noco-ops-test-'));
  const mcpKey='fixture-mcp-credential',modelKey='fixture-model-credential',opsKey='fixture-operations-credential';
  const mcpUrl='http://127.0.0.1:5064/mcp?signature=private-fixture';
  const workspace='isolated-workspace',environment='本地协议替身';
  Object.assign(process.env,{DATA_DIR:dir,MODEL_API_KEY:modelKey,MODEL_BASE_URL:'http://127.0.0.1:5064',
    MODEL_NAME:'ops-fixture-model',NOCODB_MCP_URL:mcpUrl,NOCODB_MCP_TOKEN:mcpKey,
    OPS_PUBLISH_TOKEN:opsKey,OPS_OPERATOR_NAME:'验收运营',OPS_EVAL_WORKSPACE:workspace,OPS_EVAL_ENVIRONMENT:environment});
  const savedFetch=globalThis.fetch;
  t.after(()=>{globalThis.fetch=savedFetch;rmSync(dir,{recursive:true,force:true});});
  const calls=[],requests=[];
  let discoveryFailure=false, delayed=false;
  const gate=Promise.withResolvers?.()??(()=>{let resolve;const promise=new Promise(r=>{resolve=r;});return {promise,resolve};})();
  const tools=['whoami','listWorkspaces','listBases','createBase','createTable','getTablesList','listFields','listViews','getAppUrl'].map(name=>({
    name,description:'替身工具 '+name,inputSchema:{type:'object',properties:{workspaceId:{type:'string'},baseId:{type:'string'}}},
  }));
  const fixturePlan={name:'夹具计划',description:'测试表',goals:[],assumptions:[],generateSamples:false,
    tables:[{key:'items',title:'事项',description:'',fields:[{key:'title',title:'名称',type:'SingleLineText'}],views:[],records:[]}],
    relations:[],dashboards:[],changes:[]};
  const json=(value,status=200)=>new Response(JSON.stringify(value),{status,headers:{'Content-Type':'application/json'}});
  globalThis.fetch=async(url,init={})=>{
    const target=String(url);
    const headers=new Headers(init.headers);
    if(target==='http://127.0.0.1:5064/chat/completions') {
      assert.equal(headers.get('authorization'),'Bearer '+modelKey);
      const body=JSON.parse(init.body),context=JSON.parse(body.messages[1].content);
      requests.push(body);
      assert(!JSON.stringify(body).includes('评测端专有答案'));
      assert(!JSON.stringify(body).includes('评测端专有验收'));
      if(context.request==='暂停队列' && !delayed) {delayed=true;await gate.promise;}
      if(context.request==='模型失败') return json({},503);
      const output=context.request==='需要写入'?{kind:'plan',reply:'等待确认',plan:fixturePlan}:{kind:'reply',reply:'替身答复'};
      return json({model:'ops-fixture-model',choices:[{finish_reason:'stop',message:{content:JSON.stringify(output),reasoning_content:'不得外显的私有推理'}}],
        ...(context.request==='无用量'?{}:{usage:{prompt_tokens:10,completion_tokens:4,total_tokens:14}})});
    }
    assert.equal(target,mcpUrl,'不允许访问替身以外的地址');
    assert.equal(headers.get('xc-mcp-token'),mcpKey);
    if(init.method==='GET') return new Response(null,{status:405});
    const envelope=JSON.parse(init.body);
    if(envelope.id===undefined) return new Response(null,{status:202});
    const rpc=result=>json({jsonrpc:'2.0',id:envelope.id,result});
    if(envelope.method==='initialize') return rpc({protocolVersion:envelope.params.protocolVersion,capabilities:{tools:{}},serverInfo:{name:'ops-protocol-fixture',version:'1'}});
    if(envelope.method==='tools/list') {
      if(discoveryFailure) return json({jsonrpc:'2.0',id:envelope.id,error:{code:-32603,message:'替身发现失败 '+mcpUrl+' Bearer '+mcpKey}});
      return rpc({tools});
    }
    assert.equal(envelope.method,'tools/call');
    const {name,arguments:args}=envelope.params;calls.push({name,args});
    const success=value=>rpc({content:[{type:'text',text:JSON.stringify(value)}]});
    if(name==='whoami') return success({grant:{kind:'workspace'}});
    if(name==='listWorkspaces') return success({list:[{id:workspace,title:'实际工作空间'}]});
    if(name==='listBases') return success({list:calls.some(c=>c.name==='createBase')?[{id:'created-base',title:fixturePlan.name}]:[]});
    if(name==='createBase') return success({id:'created-base'});
    if(name==='getTablesList') return success({list:[]});
    if(name==='createTable') return rpc({isError:true,content:[{type:'text',text:'替身工具明确失败 '+mcpUrl+' Bearer '+mcpKey}]});
    assert.fail('意外工具 '+name);
  };

  const originalListen=Server.prototype.listen;
  Server.prototype.listen=function(){return this;};
  let app;
  try {app=(await import('../server/index.mjs')).server.listeners('request')[0];}
  finally {Server.prototype.listen=originalListen;}
  async function request(path,body,{method=body===undefined?'GET':'POST',auth=false,status=200}={}) {
    const req=new IncomingMessage(new Socket()),res=new ServerResponse(req);
    req.url='/api'+path;req.method=method;req.headers={host:'localhost'};
    if(auth) req.headers['x-ops-token']=opsKey;
    if(body!==undefined) {
      const buffer=Buffer.from(JSON.stringify(body));
      Object.assign(req.headers,{'content-type':'application/json','content-length':String(buffer.length)});
      req.push(buffer);
    }
    req.push(null);
    return new Promise((resolve,reject)=>{
      res.end=data=>{
        try {
          const output=data?JSON.parse(data):null;
          assert.equal(res.statusCode,status,JSON.stringify(output).slice(0,450));
          resolve(output);
        }catch(error){reject(error);}
      };
      app(req,res);
    });
  }
  const ops=(path,body,options)=>request('/ops'+path,body,options);
  const poll=async fn=>{
    for(let i=0;i<350;i++){const result=await fn();if(result) return result;await wait(10);}
    throw Error('等待替身执行超时。');
  };
  const newLive=()=>request('/sessions',{mode:'live',workspaceId:workspace},{status:201});
  const send=async(s,text)=>{
    await request('/sessions/'+s.id+'/message',{text},{status:202});
    const done=await poll(async()=>{const result=await request('/sessions/'+s.id);return !result.thinking&&result;});
    assert.notEqual(done.messages.at(-1)?.kind,'error',done.messages.at(-1)?.text);
    assert.equal(JSON.parse(requests.at(-1).messages[1].content).request,text);
    return done;
  };
  const initial=await ops('/prompts'),old=await newLive();
  assert.equal(old.promptVersion,initial.activeId);
  const content='发布标记 {{workspace_name}} / {{workspace_name}} / {{target_name}}';
  const draft=await ops('/prompts/drafts',{baseId:initial.activeId,content},{status:201});
  const invalid=await ops('/prompts/drafts',{baseId:initial.activeId,content:'无效 {{workspace_name.trim()}}'},{status:201});
  const activate=(action,versionId,activeId,options={auth:true})=>ops('/prompts/'+action,{versionId,activeId,confirm:true,note:'替身验收'},options);
  await activate('publish',invalid.id,initial.activeId,{auth:true,status:400});
  await activate('publish',draft.id,initial.activeId,{status:403});
  assert.equal((await ops('/prompts')).activeId,initial.activeId);
  const {inspectTemplate}=await import('../server/prompt-variables.mjs');
  assert.equal(inspectTemplate(content).references.length,2);
  const body={versionId:draft.id,input:'调试需求',variables:{workspace_name:'调试空间'}};
  const preview=await ops('/prompts/debug/preview',{...body,variables:{}},{status:400});
  assert.match(preview.error,/workspace_name/);
  const previewData=await ops('/prompts/debug/preview',body);
  assert.equal(requests.length,0);assert.equal(calls.length,0);
  const debug=await ops('/prompts/debug/run',body);
  assert.deepEqual(requests[0].messages,previewData.messages);
  assert.equal(debug.response.reply,'替身答复');assert.equal(debug.validation.status,'success');
  assert.equal(debug.usage.total_tokens,14);assert.equal(typeof debug.modelMs,'number');assert.equal(calls.length,0);
  const missing=await ops('/prompts/debug/run',{...body,input:'无用量'});
  assert.equal(missing.usage.total_tokens,null);
  const released=await activate('publish',draft.id,initial.activeId);
  const fresh=await newLive();
  await send(fresh,'新会话');
  assert(requests.at(-1).messages[0].content.startsWith('发布标记 实际工作空间 / 实际工作空间 / 新建应用'));
  assert.equal(fresh.promptVersion,released.id);
  await send(old,'旧会话');
  assert(!requests.at(-1).messages[0].content.startsWith('发布标记'));
  await activate('rollback',initial.activeId,released.id);
  const rollback=await newLive();await send(rollback,'回滚后');
  assert(!requests.at(-1).messages[0].content.startsWith('发布标记'));
  await send(fresh,'已启动会话仍用发布版');
  assert(requests.at(-1).messages[0].content.startsWith('发布标记'));

  const skills=await ops('/skills');
  assert.equal(skills[0].files.length,11);
  assert.match((await ops('/skills/abs-app-builder/file?path=SKILL.md')).body,/ABS Application Builder/);
  assert.match((await ops('/skills/abs-app-builder/file?path=workflows%2Fmodify.md')).body,/# Modify/);
  await ops('/skills/abs-app-builder/file?path=..%2F..%2F.env',undefined,{status:404});
  const debugTrace=await ops('/traces/'+debug.traceId);
  assert(debugTrace.snapshot.skill.injected.includes('SKILL.md'));
  assert(!debugTrace.snapshot.skill.injected.includes('workflows/modify.md'));
  const writeCount=()=>calls.filter(c=>c.name.startsWith('create')).length;
  assert.equal(writeCount(),0);
  const firstCatalog=await ops('/mcp/refresh',{});
  const found=firstCatalog.find(c=>c.id==='live');
  assert(found.discovered && !found.tools.find(x=>x.name==='createTable').verified);
  assert.equal(found.tools.find(x=>x.name==='createTable').inputSchema.type,'object');
  discoveryFailure=true;
  const failure=await ops('/mcp/refresh',{});
  assert.match(failure.find(c=>c.id==='live').error,/替身发现失败/);
  discoveryFailure=false;
  assert.equal(writeCount(),0);

  const initialDataset=await ops('/datasets', {name:'替身数据集',purpose:'运营验收'},{status:201});
  let version=initialDataset.version.id;
  const ds=initialDataset.id;
  const datasetVersionPath=()=>'/datasets/'+ds+'/versions/'+version;
  const caseFields=(text,write=false)=>({case_name:text,user_input:text,conversation_context:[],evaluation_mode:write?'e2e':'plan',environment:{},
    allowed_operations:write?['read','write']:['read'],expected_final_state:{answer:'评测端专有答案'},
    assertions:[{assertion_id:'K01',importance:'critical',description:'评测端专有验收'}],capability_tags:['替身'],source:{file:'fixture'}});
  async function createCase(text,write=false) {
    const data=await ops(datasetVersionPath()+'/cases',caseFields(text,write),{status:201});version=data.versionId;return data.case.case_id;
  }
  const one=await createCase('暂停队列'), two=await createCase('模型失败'), three=await createCase('需要写入',true);
  await ops(datasetVersionPath()+'/freeze',{});
  await ops(datasetVersionPath()+'/cases/'+one,caseFields('无法覆盖'),{method:'PUT',status:409});
  const frozenVersion=version;
  async function createRun(cases,mode='live',promptVersion) {
    const preflight=await ops('/runs/preview',{datasetId:ds,versionId:frozenVersion,cases,mode,
      ...(mode==='live'?{workspace,environment,promptVersion}:{})},{auth:true});
    return ops('/runs',{ticket:preflight.ticket,confirm:true},{auth:true,status:202});
  }
  await ops('/runs/preview',{datasetId:ds,versionId:frozenVersion,cases:[one],mode:'live',workspace:'wrong',environment},{auth:true,status:403});
  const stopped=await createRun([one,two,three]);
  await poll(async()=>delayed);
  const stoppedResult=await ops('/runs/'+stopped.id+'/stop',{confirm:true},{auth:true});
  assert.deepEqual(stoppedResult.items.map(i=>i.status),['running','stopped','stopped']);
  gate.resolve();
  await poll(async()=>!(await ops('/runs/'+stopped.id)).active);

  const single=await createRun([one],'mock');
  const singleDone=await poll(async()=>{const r=await ops('/runs/'+single.id);return !r.active&&r;});
  assert.equal(singleDone.items[0].status,'completed');
  assert.equal(singleDone.items[0].verdict,'manual');

  const batch=await createRun(undefined,'live',released.id);
  const repeated=await ops('/runs',{ticket:batch.id,confirm:true},{auth:true,status:202});
  assert.equal(repeated.id,batch.id);
  const batchPath='/runs/'+batch.id;
  const ended=await poll(async()=>{const r=await ops(batchPath);return !r.active&&r;});
  assert.deepEqual(ended.items.map(i=>i.status),['completed','failed','awaiting_confirmation']);
  assert.equal(writeCount(),0);
  const writeItem=ended.items[2];
  const writePath=batchPath+'/items/'+writeItem.id;
  const approval={confirm:true,version:writeItem.confirmation.version};
  await ops(writePath+'/confirm',approval,{status:403});
  await ops(writePath+'/confirm',{...approval,version:99},{status:409,auth:true});
  assert.equal(writeCount(),0);
  await ops(writePath+'/confirm',approval,{status:202,auth:true});
  const built=await poll(async()=>{const item=await ops(writePath);return item.status==='failed'&&item;});
  assert.equal(writeCount(),2);
  const builtTrace=await ops('/traces/'+built.traceIds.at(-1));
  assert.equal(builtTrace.failedStage,'mcp');
  assert.equal(builtTrace.taskId,writeItem.id);
  assert.equal(builtTrace.snapshot.promptVersion,released.id);
  assert(builtTrace.steps.find(s=>s.tool==='createTable'&&s.status==='failed'));
  assert(builtTrace.steps.findIndex(s=>s.stage==='confirmation'&&s.status==='success')<
    builtTrace.steps.findIndex(s=>s.tool==='createBase'));
  const exported=await ops('/traces/'+builtTrace.id+'/export');
  for(const value of [mcpKey,modelKey,opsKey,mcpUrl,'private-fixture','不得外显的私有推理']) {
    assert(!JSON.stringify({firstCatalog,failure,exported,built}).includes(value),value);
  }
  const retry=await ops(batchPath+'/retry',{confirm:true},{status:202,auth:true});
  assert.equal(retry.retryOf,batch.id);
  assert.deepEqual(retry.items.map(x=>x.caseId),[two,three]);
  await poll(async()=>!(await ops('/runs/'+retry.id)).active);
  const compareQuery=new URLSearchParams({left:single.id,leftItem:singleDone.items[0].id,right:batch.id,rightItem:ended.items[0].id});
  const compared=await ops('/compare?'+compareQuery);
  assert(compared.differences.some(d=>d.key==='mode'));
  assert(compared.differences.some(d=>d.key==='promptVersion'));
  const assessed=await ops(batchPath+'/items/'+ended.items[0].id+'/review',{verdict:'pass',note:'仅核验测试替身回包。'},{method:'PATCH'});
  assert.equal(assessed.assessment.verdict,'pass');assert.equal(assessed.status,'completed');

  await ops(datasetVersionPath()+'/derive',{}).then(v=>{version=v.version.id;});
  const {versionId:finalVersion}=await ops(datasetVersionPath()+'/cases/'+one,caseFields('编辑后的原始输入'),{method:'PUT'});
  const historical=await ops(batchPath+'/items/'+ended.items[0].id);
  assert.equal(historical.case.user_input,'暂停队列');
  const currentCase=await ops('/datasets/'+ds+'/versions/'+finalVersion+'/cases/'+one);
  assert.equal(currentCase.user_input,'编辑后的原始输入');
  const stats=await ops('/traces?mode=all');
  assert.equal(stats.statistics.debug.modelCalls,2);
  assert.deepEqual(stats.statistics.debug.tokens.total_tokens,{total:14,sample:1,missing:1});
  assert.equal(stats.statistics.mock.modelCalls,0);
  const expectedDurations=[debug.modelMs,missing.modelMs].sort((a,b)=>a-b);
  assert.deepEqual(stats.statistics.debug.modelMs,{p50:expectedDurations[0],p95:expectedDurations[1],sample:2,missing:0});
  assert.equal(stats.statistics.debug.failureDenominator,2);
  assert.equal(stats.statistics.debug.failureRate,0);
  assert.equal((await ops('/traces?mode=debug&version='+draft.id)).rows.length,2);
  assert(stats.statistics.live.failures.mcp>=1);
  assert(stats.statistics.live.failures.model>=1);

  // Fresh process reloads the same files. No listener or external services are needed.
  const check=spawnSync(process.execPath,['--input-type=module','-e',`
    import { promptRegistry } from './server/prompt-registry.mjs';
    import { get, all } from './server/desk-storage.mjs';
    import { dataset, datasetVersion, getCase } from './server/datasets.mjs';
    import './server/evaluation-operations.mjs';
    const p=promptRegistry(),d=dataset(process.env.CASE_DATASET);
    const run=get('batches',process.env.CASE_BATCH);
    console.log(JSON.stringify({active:p.activeId, drafts:p.drafts.length,
      current:getCase(datasetVersion(d),process.env.CASE_ID).user_input,
      old:run.items[0].case.user_input,batches:all('batches').length}));
  `],{cwd:new URL('../',import.meta.url),env:{...process.env,CASE_DATASET:ds,CASE_BATCH:batch.id,CASE_ID:one},encoding:'utf8'});
  assert.equal(check.status,0,check.stderr);
  assert.deepEqual(JSON.parse(check.stdout),{active:'mvp-1.0',drafts:2,current:'编辑后的原始输入',old:'暂停队列',batches:4});
  const {db}=await import('../server/store.mjs');
  assert.equal(db.mock.bases.length,0);
  const rawState=readFileSync(join(dir,'state.json'),'utf8');
  assert(rawState.includes(released.id));
});

test('版本解析拒绝表达式、错误花括号并兼容基线 JSON 示例',async()=>{
  const {inspectTemplate}=await import('../server/prompt-variables.mjs');
  for(const invalid of ['{{{workspace_name}}}','{{workspace_name','workspace_name}}','{{workspace.name}}','{{secret}}']) {
    assert(inspectTemplate(invalid,{}).errors.length>0,invalid);
  }
  assert.equal(inspectTemplate('{{target_name}}',{}).rendered,'新建应用');
  const {systemInstructions}=await import('../server/prompt.mjs');
  assert.deepEqual(inspectTemplate(systemInstructions,{}).errors,[]);
});
