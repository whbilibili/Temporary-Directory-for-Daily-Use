import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { Server, IncomingMessage, ServerResponse } from 'node:http';
import { Socket } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { setTimeout as wait } from 'node:timers/promises';
import { spawnSync } from 'node:child_process';
import { fixtureWorkspace, installWorkbenchFixture } from '../fixtures/workbench.mjs';
import { planDiff } from '../src/plan-scope.mjs';

test('用户工作台的方案确认、交付与写入不确定性',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'noco-workbench-'));
  process.env.DATA_DIR=dir;
  const fixture=installWorkbenchFixture({delay:15});
  t.after(()=>{fixture.close();rmSync(dir,{recursive:true,force:true});});
  const listen=Server.prototype.listen;
  Server.prototype.listen=function(){return this;};
  let app;
  try {app=(await import('../server/index.mjs')).server.listeners('request')[0];}
  finally {Server.prototype.listen=listen;}

  const request=(path,body,status=200,method=body===undefined?'GET':'POST')=>new Promise((resolve,reject)=>{
    const req=new IncomingMessage(new Socket()),res=new ServerResponse(req);
    req.url='/api'+path;req.method=method;req.headers={host:'localhost'};
    if(body!==undefined){
      const json=Buffer.from(JSON.stringify(body));
      Object.assign(req.headers,{'content-type':'application/json','content-length':json.length});
      req.push(json);
    }
    req.push(null);
    res.end=value=>{
      try {const result=value?JSON.parse(value):null;assert.equal(res.statusCode,status,JSON.stringify(result));resolve(result);}
      catch(error){reject(error);}
    };
    app(req,res);
  });
  const create=(extra={})=>request('/sessions',{mode:'live',workspaceId:fixtureWorkspace,...extra},201);
  const path=(s,suffix='')=>'/sessions/'+s.id+suffix;
  const poll=async(s,until)=>{
    for(let i=0;i<200;i++){
      const next=await request(path(s));
      if(until(next)) return next;
      await wait(15);
    }
    assert.fail('任务未在规定时间内结束');
  };
  const send=async(s,text)=>{
    await request(path(s,'/message'),{text},202);
    return poll(s,next=>!next.thinking);
  };
  const approval=(s,overrides={})=>({version:s.current.version,mode:s.mode,workspaceId:s.workspaceId,baseId:s.current.baseId,...overrides});
  const confirm=(s,overrides,status=202)=>request(path(s,'/confirm'),approval(s,overrides),status);
  const result=s=>poll(s,next=>next.run?.status!=='running');

  let s=await create();
  const noTarget=await send(s,'给当前应用的订单表加截止日期');
  assert.equal(noTarget.messages.at(-1).kind,'select-target');
  assert.equal(noTarget.current,null);
  assert.equal(fixture.writes.length,0);
  s=await send(s,'搭建项目与任务应用，先只给我方案，另外包含订单。');
  assert.deepEqual(s.current.target,{mode:'live',workspaceId:fixtureWorkspace,workspace:'替身工作空间',applicationId:null,application:'项目与任务'});
  assert.equal(s.current.plan.generateSamples,false);
  assert.equal(s.run,null);
  const first=s.current;
  s=await send(s,'只给任务表增加截止日期，其他不变');
  assert.equal(s.current.previousVersion,first.version);
  const diff=planDiff(s.current,first);
  assert.deepEqual(diff.added.map(item=>item.label),['任务 / 截止日期']);
  assert(diff.retained.some(item=>item.group==='关联'));
  assert.equal(diff.changed.length,0);
  await confirm(s,{version:first.version},409);
  await confirm(s,{mode:'mock'},409);
  await confirm(s,{workspaceId:'different-space'},409);
  assert.equal(fixture.writes.length,0);
  const started=await confirm(s);
  assert.equal(started.run.status,'running');
  await request(path(s,'/context'),{baseId:'different'},409,'PATCH');
  const during=await request(path(s));
  assert.equal(during.run.id,started.run.id);
  assert.deepEqual(during.run.target,started.run.target);
  s=await result(s);
  assert.equal(s.run.status,'success');
  assert.match(s.run.url,/^https:\/\/noco-fixture.invalid\//);
  assert.equal(s.run.dashboardUrls.length,1);
  assert(s.run.tasks.some(task=>task.id==='widget:overview:count'&&task.status==='success'));
  assert(s.run.tasks.some(task=>task.id==='relation:project'&&task.status==='success'));
  assert(s.run.tasks.some(task=>task.id==='field:tasks:deadline'&&task.status==='success'));
  const writeCount=fixture.writes.length;
  const modified=await send(s,'给当前应用的订单表加截止日期');
  assert.equal(modified.current.target.applicationId,s.run.baseId);
  assert.equal(modified.current.impacts[0].target,'订单');
  assert.equal(fixture.writes.length,writeCount);
  await request(path(s,'/context'),{baseId:null},200,'PATCH');
  await confirm(modified,{},409);
  await request(path(s,'/context'),{baseId:s.run.baseId,baseTitle:'项目与任务'},200,'PATCH');
  await confirm(modified);
  const after=await result(s);
  assert.deepEqual(after.run.unchangedTables,['项目','任务']);
  assert.equal(after.run.status,'success');
  assert.equal(after.runs[0].id,s.run.id);

  for(const [text,state] of [['模拟关联失败场景','failed'],['模拟写入超时场景','unverified'],['模拟写入后回读失败','unverified']]){
    let fault=await create();
    fault=await send(fault,text);
    await confirm(fault);
    fault=await result(fault);
    assert.equal(fault.run.status,'partial');
    assert(fault.run.tasks.filter(task=>task.id.startsWith('table:')).every(task=>task.status==='success'));
    const relation=fault.run.tasks.find(task=>task.id==='relation:project');
    assert.equal(relation.status,'failed');
    assert.equal(Boolean(relation.uncertain),state==='unverified');
    assert.equal(relation.attempts,1);
    assert.equal(fault.run.canRetry,state==='failed');
    const base=fixture.bases.get(fault.run.baseId);
    assert.equal(fixture.writes.filter(call=>call.name==='createField'&&call.args.baseId===base.id).length,1);
    if(state==='unverified') await request(path(fault,'/retry'),{},409);
  }

  let stopped=await create();
  stopped=await send(stopped,'模拟停止场景');
  await confirm(stopped);
  await poll(stopped,next=>next.run?.tasks.some(t=>t.id==='base'&&t.status==='success'));
  await request(path(stopped,'/stop'),{});
  stopped=await result(stopped);
  assert.equal(stopped.run.status,'stopped');
  assert(stopped.run.tasks.some(t=>t.id==='base'&&t.status==='success'));
  assert(stopped.run.tasks.some(t=>t.status==='stopped'));

  const {db,save}=await import('../server/store.mjs');
  const interrupted=db.sessions[stopped.id];
  interrupted.run.status='running';
  Object.assign(interrupted.run.tasks.find(t=>t.id==='table:tasks'),{status:'running',requestStarted:true});
  save();
  const restarted=spawnSync(process.execPath,['--input-type=module','-e',
    "const {db}=await import('./server/store.mjs'); const list=Object.values(db.sessions); console.log(JSON.stringify(list.map(s=>[s.current===s.versions.at(-1),s.run?.id,s.run?.tasks.some(t=>t.uncertain),s.run?.status])));"],
  {env:{...process.env,DATA_DIR:dir},encoding:'utf8'});
  assert.equal(restarted.status,0,restarted.stderr);
  const persisted=JSON.parse(restarted.stdout);
  assert(persisted.every(([linked])=>linked));
  assert.equal(persisted.filter(([, ,uncertain])=>uncertain).length,3);
  assert(persisted.some(([,id,uncertain,status])=>id===stopped.run.id&&uncertain&&status==='stopped'));

  delete db.sessions[stopped.id];
  fixture.close();
  const limited=installWorkbenchFixture({omitTools:['createBase']});
  t.after(limited.close);
  // A distinct connection key forces discovery of the limited fixture catalog.
  process.env.NOCODB_MCP_TOKEN='workbench-limited-fixture-token';
  let preview=await create();
  preview=await send(preview,'搭建项目与任务应用');
  assert.equal(preview.current.canExecute,false);
  assert(preview.current.tasks.every(t=>t.previewOnly));
  await confirm(preview,{},409);
  assert.equal(limited.writes.length,0);
});
