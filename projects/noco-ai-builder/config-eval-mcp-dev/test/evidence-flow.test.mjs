import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {mkdtemp,rm,readFile,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {once} from 'node:events';
import {setTimeout as delay} from 'node:timers/promises';

test('确认搭建的行为、执行、回读和报告',async t=>{
  const dir=await mkdtemp(join(tmpdir(),'noco-routing-'));
  const calls=[];
  let variant='match',created=false,addedField=false;const writes=[];
  const fixture=createServer(async(req,res)=>{
    if(req.method!=='POST'){res.writeHead(405).end();return;}
    let raw='';for await(const chunk of req)raw+=chunk;
    const rpc=JSON.parse(raw);
    if(req.url==='/chat/completions'){
      assert.ok(!raw.includes('评分专用标记'));
      const plan={name:'验收事项',description:'验收用途',goals:[],assumptions:[],generateSamples:false,tables:[{key:'items',title:'事项',description:'',fields:[{key:'title',title:'名称',type:'SingleLineText'}],views:[],records:[]}],relations:[],dashboards:[],changes:[]};
      if(variant==='modify'){
        const context=JSON.parse(rpc.messages[1].content);
        plan.tables=[];plan.changes=[{tool:'createField',table:context.target.tables[0].key,title:'新增日期',payload:{field:{title:'日期',type:'Date'}}}];
      }
      res.writeHead(200,{'content-type':'application/json'}).end(JSON.stringify({choices:[{finish_reason:'stop',message:{content:JSON.stringify({kind:'plan',reply:'等待确认',plan})}}]}));
      return;
    }
    if(rpc.id===undefined){res.writeHead(202).end();return;}
    const target=req.url.slice(1),tool=rpc.params?.name;
    calls.push({target,method:rpc.method,tool});

    const list=['listWorkspaces','listBases','createBase','createTable','getTablesList','listFields','getAppUrl','getBaseSchema','createField','getFieldOptionsSchema'];
    const args=rpc.params?.arguments;
    let reply={list:[]};
    if(tool==='listWorkspaces')reply={list:[{id:'team',title:'隔离空间'}]};
    if(tool==='createBase'){writes.push(tool);created=true;reply={id:'base'};}
    if(tool==='listBases'&&created)reply={list:variant==='missing'?[]:[{id:'base',title:variant==='mismatch'?'不符':'验收事项'}]};
    if(tool==='createTable'){writes.push(tool);reply={id:'table'};}
    if(tool==='getTablesList'&&writes.includes('createTable')&&variant!=='fault')reply={list:[{id:'table',title:'事项'}]};
    if(tool==='listFields')reply={list:[{id:'field',title:'名称',type:'SingleLineText'}]};
    if(tool==='getBaseSchema')reply={tables:[{id:'table',title:'事项',fields:[{id:'field',title:'名称',type:'SingleLineText'}],views:[]}]};
    if(tool==='createField'){addedField=true;writes.push(tool);reply={id:'extra'};}
    if(tool==='listFields'&&addedField)reply.list.push({id:'extra',title:'日期',type:'Date'});
    if(tool==='createTable'&&variant==='fault'){res.writeHead(200,{'content-type':'application/json'}).end(JSON.stringify({jsonrpc:'2.0',id:rpc.id,result:{isError:true,content:[{type:'text',text:'本地替身工具失败'}]}}));return;}
    if(tool==='getAppUrl')reply={url:'http://127.0.0.1/fixture'};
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
  const ds=(await api('/ops/datasets',{name:'证据链替身',purpose:'只验证机制'})).data;
  const row=(await api('/ops/datasets/'+ds.id+'/versions/'+ds.version.id+'/cases',{case_name:'确认搭建',user_input:'搭建事项应用',conversation_context:[],evaluation_mode:'e2e',environment:{},allowed_operations:['read','write'],expected_final_state:{answer:'评分专用标记'},assertions:[{assertion_id:'H01',importance:'general',description:'人工核对建模'}],capability_tags:['机制'],source:{file:'fixture'}})).data;
  let last;const samples=[];
  for(const [sample,expected] of [['match','通过'],['match','通过'],['match','通过'],['mismatch','失败'],['missing','证据不足']]){
    if(variant!==sample){variant=sample;await stop();await start();}
    created=false;writes.length=0;
    const preview=(await api('/ops/runs/preview',{datasetId:ds.id,versionId:row.versionId,cases:[row.case.case_id],mode:'live',workspace:'team',environment:'隔离测试环境'})).data;
    const run=(await api('/ops/runs',{ticket:preview.ticket,confirm:true})).data;
    const path='/ops/runs/'+run.id;
    const waiting=await until(path,v=>v.items?.[0]?.status==='awaiting_confirmation');
    const item=waiting.items[0];
    assert.equal(writes.length,0);
    const accepted=await api(path+'/items/'+item.id+'/confirm',{confirm:true,version:1});
    assert.equal(accepted.status,202,JSON.stringify(accepted.data));
    await until(path,v=>v.items.every(i=>i.finished));
    const report=(await api(path+'/report')).data;
    const check=report.items[0].checks.find(c=>c.id==='readback/base');
    assert.equal(check?.verdict,expected,JSON.stringify(report.items[0]));
    assert.equal(report.config.sampleType,'本地替身');assert.equal(report.caseCount,1);
    assert.equal(report.decidable,report.distribution['通过']+report.distribution['失败']);
    assert.deepEqual((await api(path+'/report?download=1')).data,report);
    assert.equal(writes.filter(t=>t==='createBase').length,1);
    t.diagnostic(sample+' '+expected+' · '+report.passed+'/'+report.decidable+' · 证据覆盖 '+report.decidable+'/'+report.applicable);
    last={run,check};samples.push({run,item:item.id});
  }
  async function compare(a,b){
    const q=new URLSearchParams({left:a.run.id,leftItem:a.item,right:b.run.id,rightItem:b.item});
    return (await api('/ops/compare?'+q)).data;
  }
  const equal=await compare(samples[0],samples[1]);
  assert.equal(equal.differences.length,0);assert.ok(equal.checkpoints.every(c=>!c.changed));
  for(const sample of samples.slice(3)){
    const cmp=await compare(samples[0],sample);assert.ok(cmp.differences.some(d=>d.key==='fixtureVersion'));assert.ok(cmp.checkpoints.some(c=>c.changed));
  }
  const finished=samples[0],reviewPath='/ops/runs/'+finished.run.id+'/items/'+finished.item+'/check-review';
  const human={checkId:'H01',conclusion:'通过',note:'人工核对本地夹具的字段适用性'};
  assert.equal((await api(reviewPath,human,'PATCH',false)).status,403);
  assert.equal((await api(reviewPath,human,'PATCH')).status,200);
  const revised=(await api('/ops/runs/'+finished.run.id+'/report')).data;
  assert.equal(revised.items[0].conclusion,'通过');assert.equal(revised.passed,5);assert.equal(revised.items[0].reviews.length,1);
  assert.equal((await api('/ops/runs/'+samples[3].run.id+'/report')).data.items[0].conclusion,'失败');
  assert.equal((await api('/ops/runs/'+samples[4].run.id+'/report')).data.items[0].conclusion,'证据不足');
  const repeated=await compare(samples[1],samples[2]);assert.equal(repeated.differences.length,0);
  // Configuration comparisons below change the bound connection while retaining the same case version.
  const alternate=(await api('/ops/connections',{name:'比较夹具',environment:'第二连接',auth:'xc-mcp-token',url:origin+'/B'})).data;
  for(const op of ['test','activate'])await api('/ops/connections/'+alternate.id+'/'+op,{});
  created=false;writes.length=0;variant='match';
  const ticket=(await api('/ops/runs/preview',{datasetId:ds.id,versionId:row.versionId,cases:[row.case.case_id],mode:'live',workspace:'team',environment:'隔离测试环境'})).data;
  const other=(await api('/ops/runs',{ticket:ticket.ticket,confirm:true})).data;
  const w=await until('/ops/runs/'+other.id,v=>v.items?.[0]?.status==='awaiting_confirmation');
  for(const sample of samples.slice(0,2)){
    const comparison=await compare(sample,{run:other,item:w.items[0].id});assert.ok(comparison.differences.some(d=>d.key==='mcpBinding'));
  }
  await api('/ops/connections/'+conn.id+'/activate',{});
  // Exercise front-workbench confirmation and build recovery on the same adapter.
  async function planned(baseId=null){
    const sess=(await api('/sessions',{mode:'live',workspaceId:'team',baseId})).data;
    await api('/sessions/'+sess.id+'/message',{text:baseId?'在事项表新增日期字段':'搭建事项应用'});
    return until('/sessions/'+sess.id,v=>!v.thinking);
  }
  async function confirm(s,version=1){return api('/sessions/'+s.id+'/confirm',{version,mode:'live',workspaceId:'team',baseId:s.baseId,special:true});}
  variant='modify';created=true;writes.length=0;
  const mod=await planned('base');assert.ok(mod.current,JSON.stringify(mod.messages));
  assert.equal((await confirm(mod,99)).status,409);assert.equal(writes.length,0);
  const approved=await confirm(mod);assert.equal(approved.status,202,JSON.stringify([approved.data,mod.current.tasks]));
  const changed=await until('/sessions/'+mod.id,s=>s.run&&s.run.status!=='running');
  assert.equal(changed.run.status,'success',JSON.stringify(changed.run.tasks));assert.deepEqual(writes,['createField']);
  variant='match';created=false;writes.length=0;
  const conflict=await planned();created=true;
  assert.equal((await confirm(conflict)).status,202);
  const paused=await until('/sessions/'+conflict.id,s=>s.run&&s.run.status!=='running');
  assert.equal(paused.run.status,'paused');assert.equal(writes.length,0);
  variant='fault';created=false;writes.length=0;
  const recovery=await planned();
  assert.equal((await confirm(recovery)).status,202);
  const failed=await until('/sessions/'+recovery.id,s=>s.run&&s.run.status!=='running');
  assert.ok(['failed','partial'].includes(failed.run.status));
  variant='match';
  const retry=await api('/sessions/'+recovery.id+'/retry',{});
  assert.equal(retry.status,202,JSON.stringify(retry.data));
  const recovered=await until('/sessions/'+recovery.id,s=>s.run&&s.run.status!=='running');
  assert.equal(recovered.run.status,'success',JSON.stringify(recovered.run.tasks));
  assert.equal(writes.filter(t=>t==='createBase').length,1);
  t.diagnostic('门禁拒绝零写入、增量新增字段、同名冲突暂停及工具失败后重试均通过。');
  if(process.env.PLAYWRIGHT_MODULE){
    variant='match';created=false;writes.length=0;
    const {chromium}=await import(process.env.PLAYWRIGHT_MODULE);
    const browser=await chromium.launch({channel:'chrome'});t.after(()=>browser.close());
    const page=await browser.newPage({viewport:{width:1500,height:980}});page.setDefaultTimeout(8000);
    await page.goto(base+'/');
    await page.getByLabel('描述你的业务需求').fill('搭建事项应用');
    await page.getByRole('button',{name:'发送需求',exact:true}).click();
    await page.getByRole('button',{name:/查看方案 · V1/}).click();
    await page.getByRole('button',{name:'确认搭建',exact:true}).click();
    await page.getByRole('button',{name:/查看结果 ·/}).click();
    const events=await until('/ops/activity',rows=>rows.some(e=>e.event==='delivery'));
    const session=events[0].sessionId;
    assert.deepEqual(new Set(events.map(e=>e.event)),new Set(['send','plan','confirm','delivery']));
    assert.ok(events.every(e=>e.sessionId===session));assert.ok(events.filter(e=>e.event!=='send').every(e=>e.version===1));
    const first=events[0];await api('/sessions/'+session+'/activity',Object.fromEntries(['id','event','version','at'].map(k=>[k,first[k]])));
    await page.reload();assert.equal((await api('/ops/activity')).data.length,events.length);
    await page.route('**/activity',r=>r.abort());
    await page.getByRole('button',{name:/查看方案 · V1/}).click();
    await page.getByRole('button',{name:/查看结果 ·/}).click();
    assert.ok(!JSON.stringify(events).includes('搭建事项应用'));
    await page.unroute('**/activity');
    await page.goto(base+'/?desk=traces&view=activity');await page.getByRole('cell',{name:'发起确认'}).waitFor();
    await page.goto(base+'/?desk=runs&id='+last.run.id+'&report=1');
    await page.getByRole('heading',{name:'评测报告'}).waitFor();
    await page.getByRole('link',{name:/步骤 /}).first().click();
    await page.getByRole('heading',{name:'时间线'}).waitFor();
    t.diagnostic('Chrome 前台发送、查看、确认、交付到后台行为和报告步骤通过。');
  }
});
