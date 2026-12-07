import {projectTaskPlan} from '../server/project-task-plan.mjs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {mkdtemp,rm,readFile,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {once} from 'node:events';
import {setTimeout as delay} from 'node:timers/promises';

test('两表确认搭建与独立结构回读',async t=>{
  const dir=await mkdtemp(join(tmpdir(),'noco-routing-'));
  const calls=[];
  let variant='match',application=null,tables=[],finalRead=false;const writes=[];
  const fixture=createServer(async(req,res)=>{
    if(req.method!=='POST'){res.writeHead(405).end();return;}
    let raw='';for await(const chunk of req)raw+=chunk;
    const rpc=JSON.parse(raw);
    if(req.url==='/chat/completions'){
      const plan=projectTaskPlan();
      if(raw.includes('命名为测试跟踪二版'))plan.name='测试跟踪二版';
      res.writeHead(200,{'content-type':'application/json'}).end(JSON.stringify({choices:[{finish_reason:'stop',message:{content:JSON.stringify({kind:'plan',reply:'等待确认',plan})}}]}));
      return;
    }
    if(rpc.id===undefined){res.writeHead(202).end();return;}
    const target=req.url.slice(1),tool=rpc.params?.name;
    calls.push({target,method:rpc.method,tool});

    const list=['listWorkspaces','listBases','createBase','createTable','getTablesList','listFields','getAppUrl','getBaseSchema','createField','getFieldOptionsSchema'].filter(n=>variant!=='sandbox'||n!=='createBase');
    const args=rpc.params?.arguments;
    let reply={list:[]};
    if(tool==='listWorkspaces')reply={list:[{id:'team',title:'隔离空间'}]};
    if(tool==='listBases'){if(tables.some(t=>t.fields.some(f=>f.type==='LinkToAnotherRecord')))finalRead=true;reply={list:application?[application]:[]};}
    if(tool==='createBase'){application={id:'b1',title:args.title};writes.push(tool);reply=application;}
    if(tool==='createTable'){
      const id='t'+(tables.length+1);
      const table={id,title:args.title,fields:args.fields.map((f,i)=>({...f,id:id+'f'+i}))};
      tables.push(table);writes.push(tool);reply={id};
    }
    if(tool==='getBaseSchema')reply={tables:tables.map(t=>({...t,views:[]}))};
    if(tool==='getTablesList')reply={list:tables.map(({id,title})=>({id,title}))};
    if(tool==='getFieldOptionsSchema')reply={schema:{type:'object'}};
    if(tool==='createField'){
      const table=tables.find(t=>t.id===args.tableId);
      if(variant==='retry'&&args.field.title==='负责人'){
        variant='normal';res.writeHead(200,{'content-type':'application/json'}).end(JSON.stringify({jsonrpc:'2.0',id:rpc.id,result:{isError:true,content:[{type:'text',text:'操作未执行'}]}}));return;
      }
      const f={...args.field,id:table.id+'f'+table.fields.length};table.fields.push(f);writes.push(tool);reply={id:f.id};
      if(variant==='unknown'&&f.title==='负责人'){res.destroy();return;}
    }
    if(tool==='listFields'){
      const fields=structuredClone(tables.find(t=>t.id===args.tableId).fields);
      const rel=fields.find(f=>f.type==='LinkToAnotherRecord');
      if(finalRead&&variant==='mismatch'&&rel)rel.options.relation_type='mm';
      reply={list:finalRead&&variant==='missing'?[]:fields};
    }
    if(tool==='getAppUrl'){reply={url:'http://127.0.0.1/fixture'};}
    const result=rpc.method==='initialize'?{protocolVersion:rpc.params.protocolVersion,capabilities:{tools:{}},serverInfo:{name:target,version:'1'}}:
      rpc.method==='tools/list'?{tools:list.map(name=>({name,description:target+' documentation https://fixture.invalid/path?signature=private-query',inputSchema:{type:'object',properties:{['field'+target]:{type:'string',description:'Field '+target,default:'private-default'},authorization:{type:'string',description:'private-header'}},required:name==='custom'+target?['field'+target]:[]}}))}:
      {content:[{type:'text',text:JSON.stringify(reply)}]};
    res.writeHead(200,{'content-type':'application/json'}).end(JSON.stringify({jsonrpc:'2.0',id:rpc.id,result}));
  });
  fixture.listen(0,'127.0.0.1');await once(fixture,'listening');
  const origin='http://127.0.0.1:'+fixture.address().port;
  const legacy={id:'legacy',mode:'live',title:'迁移会话',workspaceId:'team',versions:[],messages:[],runs:[],updated:new Date().toISOString()};
  await writeFile(join(dir,'state.json'),JSON.stringify({sessions:{legacy},mock:{bases:[]},settings:{url:origin+'/A',token:'fixture-secret',auth:'xc-mcp-token',workspace:'team'}}));
  let proc,base;
  async function stop(){if(proc&&proc.exitCode===null){const end=once(proc,'exit');proc.kill();await end;}}
  t.after(async()=>{await stop();fixture.closeAllConnections();fixture.close();await rm(dir,{recursive:true,force:true});});
  async function start(){
    proc=spawn(process.execPath,['server/index.mjs'],{env:{PATH:process.env.PATH,DATA_DIR:dir,PORT:'0',OPS_EVIDENCE_SOURCE:'fixture',OPS_FIXTURE_VERSION:variant,MODEL_API_KEY:'fixture-model',MODEL_BASE_URL:origin,OPS_EVAL_WORKSPACE:'team',OPS_PUBLISH_TOKEN:'fixture-operator',OPS_OPERATOR_NAME:'验收',MCP_ALLOWED_ORIGINS:origin},stdio:['ignore','pipe','inherit']});
    const [line]=await Promise.race([once(proc.stdout,'data'),once(proc,'exit').then(()=>{throw Error('服务启动失败');})]);
    base=String(line).match(/http:\/\/127\.0\.0\.1:\d+/)[0];
  }
  async function api(path,data,method,auth=true){
    const r=await fetch(base+'/api'+path,{method:method??(data?'POST':'GET'),headers:{'content-type':'application/json',...(auth?{'x-ops-token':'fixture-operator'}:{})},body:data?JSON.stringify(data):undefined});
    return {status:r.status,data:r.status===204?null:await r.json()};
  }
  await start();
  for(const path of ['/','/?desk=mcp'])assert.equal((await fetch(base+path)).status,200);
  const conn=(await api('/ops/connections')).data[0];
  for(const action of ['test','activate'])assert.equal((await api('/ops/connections/'+conn.id+'/'+action,{})).status,200);
  async function until(path,ready){
    for(let i=0;i<200;i++){const v=(await api(path)).data;if(ready(v))return v;await delay(40);}
    throw Error('等待超时 '+path);
  }
  const prompt='帮我搭一个测试任务跟踪应用。一个项目有多条测试任务，每条任务只属于一个项目。任务需要负责人、截止日期、待开始／进行中／已完成三个状态。';
  const {chromium}=await import(process.env.PLAYWRIGHT_MODULE??'playwright');
  const browser=await chromium.launch({channel:'chrome'});t.after(()=>browser.close());
  const page=await browser.newPage({viewport:{width:1500,height:950}});page.setDefaultTimeout(8000);
  await page.goto(base+'/');await page.getByLabel('描述你的业务需求').fill(prompt);
  await page.getByRole('button',{name:'发送需求',exact:true}).click();
  await page.getByRole('button',{name:/查看方案 · V1/}).click();assert.equal(writes.length,0);
  await page.getByRole('button',{name:'确认搭建',exact:true}).click();
  await page.getByRole('heading',{name:'两表及关联已验证'}).waitFor();
  assert.equal(await page.getByRole('link',{name:'打开应用'}).getAttribute('href'),'http://127.0.0.1/fixture');
  assert.equal(tables.length,2);
  const projects=tables.find(t=>t.title==='项目'),tasks=tables.find(t=>t.title==='测试任务');
  const rel=tasks.fields.find(f=>f.type==='LinkToAnotherRecord');
  assert.deepEqual(rel.options,{relation_type:'mo',related_table_id:projects.id});
  assert.deepEqual(tasks.fields.find(f=>f.title==='状态').options.choices.map(c=>c.title),['待开始','进行中','已完成']);
  assert.equal(tasks.fields.find(f=>f.title==='负责人').type,'User');assert.equal(tasks.fields.find(f=>f.title==='截止日期').type,'Date');
  await page.close();
  for(const scenario of ['retry','mismatch','missing']){
    variant=scenario;tables=[];application=null;finalRead=false;writes.length=0;
    const session=(await api('/sessions',{mode:'live',workspaceId:'team'})).data;
    const path='/sessions/'+session.id;
    for(const text of [prompt,'应用命名为测试跟踪二版']){
      await api(path+'/message',{text});
      const s=await until(path,s=>!s.thinking);
      assert.ok(s.current,JSON.stringify(s.messages));
    }
    assert.equal((await api(path)).data.current.version,2);
    const confirm=version=>api(path+'/confirm',{version,mode:'live',workspaceId:'team',baseId:null});
    assert.equal((await confirm(1)).status,409);assert.equal(writes.length,0);assert.equal((await confirm(2)).status,202);
    assert.equal((await confirm(2)).status,409);
    let s=await until(path,s=>s.run&&s.run.status!=='running');
    if(scenario==='retry'){
      assert.equal(s.run.status,'partial');
      assert.equal((await api(path+'/retry',{})).status,202);
      s=await until(path,s=>s.run.status!=='running');
      assert.equal(s.run.deliveryCheck?.status,'verified',JSON.stringify(s.run));
    }else{
      assert.equal(s.run.deliveryCheck?.status,scenario==='missing'?'unverified':'mismatch');
      assert.equal(s.run.status,'partial');assert.ok(!s.run.url);
    }
    assert.equal(writes.filter(x=>x==='createBase').length,1);assert.equal(writes.filter(x=>x==='createTable').length,2);
    assert.equal(writes.filter(x=>x==='createField').length,4);
    t.diagnostic(scenario+' · '+s.run.deliveryCheck.status+' · 创建应用 1、表 2、字段写入 4');
  }
  for(const scenario of ['unknown','sandbox']){
    finalRead=false;variant=scenario;tables=[];writes.length=0;application=scenario==='sandbox'?{id:'sandbox',title:'指定预建沙箱'}:null;
    if(scenario==='sandbox'){
      await api('/ops/connections/'+conn.id+'/test',{});
      const empty=(await api('/sessions',{mode:'live',workspaceId:'team'})).data;
      await api('/sessions/'+empty.id+'/message',{text:prompt});
      const blocked=await until('/sessions/'+empty.id,s=>!s.thinking);
      assert.equal(blocked.current,null);assert.match(blocked.messages.at(-1).text,/显式选择预建沙箱/);assert.equal(writes.length,0);
    }
    const session=(await api('/sessions',{mode:'live',workspaceId:'team',baseId:application?.id})).data;
    const path='/sessions/'+session.id;
    await api(path+'/message',{text:prompt+(application?' 在当前指定的预建沙箱中建表。':'')});
    const planned=await until(path,s=>!s.thinking);
    assert.ok(planned.current,JSON.stringify(planned.messages));
    assert.equal(writes.length,0);
    const accepted=await api(path+'/confirm',{version:1,mode:'live',workspaceId:'team',baseId:application?.id??null});
    assert.equal(accepted.status,202,JSON.stringify(accepted.data));
    const done=await until(path,s=>s.run&&s.run.status!=='running');
    if(scenario==='sandbox'){
      assert.equal(writes.filter(x=>x==='createBase').length,0);
      assert.equal(done.run.deliveryCheck?.status,'verified',JSON.stringify(done.run));
    }else{
      assert.ok(done.run.tasks.some(t=>t.uncertain));
      const count=writes.length;
      assert.equal((await api(path+'/retry',{})).status,409);
      assert.equal(writes.length,count);assert.equal(writes.at(-1),'createField');
    }
    t.diagnostic(scenario+' · '+done.run.status);
  }
});
