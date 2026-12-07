import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {mkdtemp,rm,readFile,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {once} from 'node:events';
import {setTimeout as delay} from 'node:timers/promises';

test('真实 Express 入口在切换和重启后保留会话绑定',async t=>{
  const dir=await mkdtemp(join(tmpdir(),'noco-routing-'));
  const calls=[];
  let unavailable;
  const fixture=createServer(async(req,res)=>{
    if(req.method!=='POST'){res.writeHead(405).end();return;}
    let raw='';for await(const chunk of req)raw+=chunk;
    const rpc=JSON.parse(raw);
    if(req.url==='/chat/completions'){
      const plan={name:'验收事项',description:'验收用途',goals:[],assumptions:[],generateSamples:false,tables:[{key:'items',title:'事项',description:'',fields:[{key:'title',title:'名称',type:'SingleLineText'}],views:[],records:[]}],relations:[],dashboards:[],changes:[]};
      res.writeHead(200,{'content-type':'application/json'}).end(JSON.stringify({choices:[{finish_reason:'stop',message:{content:JSON.stringify({kind:'plan',reply:'等待确认',plan})}}]}));
      return;
    }
    if(rpc.id===undefined){res.writeHead(202).end();return;}
    const target=req.url.slice(1),tool=rpc.params?.name;
    calls.push({target,method:rpc.method,tool});
    if(target===unavailable||target==='invalid'){res.writeHead(503).end();return;}
    const list=['listWorkspaces','listBases','createBase','custom'+target];
    const result=rpc.method==='initialize'?{protocolVersion:rpc.params.protocolVersion,capabilities:{tools:{}},serverInfo:{name:target,version:'1'}}:
      rpc.method==='tools/list'?{tools:list.map(name=>({name,description:target+' documentation https://fixture.invalid/path?signature=private-query',inputSchema:{type:'object',properties:{['field'+target]:{type:'string',description:'Field '+target,default:'private-default'},authorization:{type:'string',description:'private-header'}},required:name==='custom'+target?['field'+target]:[]}}))}:
      {content:[{type:'text',text:JSON.stringify({list:tool==='listWorkspaces'?[{id:'team',title:target}]:[]})}]};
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
    proc=spawn(process.execPath,['server/index.mjs'],{env:{PATH:process.env.PATH,DATA_DIR:dir,PORT:'0',MODEL_API_KEY:'fixture-model',MODEL_BASE_URL:origin,OPS_EVAL_WORKSPACE:'team',OPS_PUBLISH_TOKEN:'fixture-operator',OPS_OPERATOR_NAME:'验收',MCP_ALLOWED_ORIGINS:origin},stdio:['ignore','pipe','inherit']});
    const [line]=await Promise.race([once(proc.stdout,'data'),once(proc,'exit').then(()=>{throw Error('服务启动失败');})]);
    base=String(line).match(/http:\/\/127\.0\.0\.1:\d+/)[0];
  }
  async function api(path,data,method,auth=true){
    const r=await fetch(base+'/api'+path,{method:method??(data?'POST':'GET'),headers:{'content-type':'application/json',...(auth?{'x-ops-token':'fixture-operator'}:{})},body:data?JSON.stringify(data):undefined});
    return {status:r.status,data:await r.json()};
  }
  await start();
  for(const path of ['/','/?desk=mcp'])assert.equal((await fetch(base+path)).status,200);
  const admin='/ops/connections';
  assert.equal((await api(admin,undefined,'GET',false)).status,403);
  const form=name=>({name,environment:'本地替身',url:origin+'/'+name,token:'fixture-secret',auth:'xc-mcp-token'});
  const session=()=>api('/sessions',{mode:'live',workspaceId:'team',url:origin+'/invalid',connectionId:'untrusted'});
  assert.equal((await session()).status,409);
  const migrated=(await api(admin)).data;
  assert.equal(migrated.length,1);assert.equal(migrated[0].status,'unverified');
  const a=(await api(admin+'/'+migrated[0].id,form('A'),'PUT')).data,b=(await api(admin,form('B'))).data;
  assert.ok(a.id&&b.id);
  const action=(r,name)=>api(admin+'/'+r.id+'/'+name,{});
  assert.equal((await action(a,'activate')).status,409);
  for(const r of [a,b]){
    const v=(await action(r,'test')).data;
    assert.equal(v.status,'verified');assert.equal(v.workspaces[0].title,r.name);assert.ok(v.tools.find(t=>t.name==='createBase'));
  }
  await action(a,'activate');const old=(await session()).data;
  await route('legacy','A');
  const dataset=(await api('/ops/datasets',{name:'临时夹具',purpose:'连接绑定验收'})).data;
  const row=(await api('/ops/datasets/'+dataset.id+'/versions/'+dataset.version.id+'/cases',{case_name:'绑定',user_input:'规划事项应用',conversation_context:[],evaluation_mode:'e2e',environment:{},allowed_operations:['read','write'],expected_final_state:{answer:'夹具'},assertions:[{assertion_id:'K01',importance:'critical',description:'等待确认'}],capability_tags:['替身'],source:{file:'fixture'}})).data;
  const pre=await api('/ops/runs/preview',{datasetId:dataset.id,versionId:row.versionId,cases:[row.case.case_id],mode:'live',workspace:'team',environment:'隔离测试环境'});
  assert.equal(pre.status,200,JSON.stringify(pre.data));assert.equal(pre.data.config.mcpBinding.id,a.id);
  const message=await api('/sessions/'+old.id+'/message',{text:'创建事项应用'});
  assert.equal(message.status,202);
  async function until(path,done){for(let i=0;i<100;i++){const v=(await api(path)).data;if(done(v))return v;await delay(50);}assert.fail('等待超时 '+path);}
  const pending=await until('/sessions/'+old.id,v=>!v.thinking);
  assert.equal(pending.current?.state,'pending',JSON.stringify(pending.messages).slice(-700));
  const beforeBatch=calls.length;
  const batch=await api('/ops/runs',{ticket:pre.data.ticket,confirm:true});
  assert.equal(batch.status,202,JSON.stringify(batch.data));
  const batchPath='/ops/runs/'+batch.data.id;
  await action(b,'activate');
  const waiting=await until(batchPath,v=>v.items.every(i=>!['queued','running'].includes(i.status)));
  assert.equal(waiting.items[0].status,'awaiting_confirmation',JSON.stringify(waiting.items));
  assert.ok(calls.slice(beforeBatch).some(x=>x.tool==='listBases'));assert.ok(calls.slice(beforeBatch).every(x=>x.target==='A'));
  assert.equal((await api('/ops/runs',{ticket:pre.data.ticket,confirm:true})).data.id,batch.data.id);
  const fresh=(await session()).data;
  async function route(id,target){
    const n=calls.length;
    const r=await api('/targets?mode=live&session='+id+'&url='+encodeURIComponent(origin+'/invalid')+'&connectionId=untrusted');
    assert.equal(r.status,200);assert.equal(r.data.workspaces[0].title,target);
    assert.ok(calls.slice(n).some(c=>c.tool==='listBases'));assert.ok(calls.slice(n).every(c=>c.target===target));
  }
  for(const [path,method] of [['/settings','PUT'],['/settings/mcp','DELETE'],['/settings/test','POST']])assert.equal((await api(path,{url:origin+'/invalid'},method)).status,404);
  await route(old.id,'A');await route(fresh.id,'B');
  await stop();await start();await route(old.id,'A');await route(fresh.id,'B');
  assert.equal((await api('/bootstrap')).data.settings.name,'B');
  const restored=(await api('/sessions/'+old.id)).data;
  assert.equal(restored.current.state,'pending');assert.equal(restored.current.connectionChanged,false);
  assert.equal((await api(batchPath)).data.config.mcpBinding.id,a.id);
  const state=JSON.parse(await readFile(join(dir,'state.json'),'utf8'));
  assert.equal(state.sessions.legacy.mcpBinding.id,a.id);assert.equal(state.settings.url,undefined);
  assert.equal(state.connections.items.length,2);
  const edited=await api(admin+'/'+a.id,{...form('A'),url:origin+'/invalid'},'PUT');
  assert.equal(edited.data.status,'unverified');assert.equal((await action(a,'test')).data.status,'failed');
  assert.equal((await action(a,'activate')).status,409);assert.ok((await api('/targets?mode=live&session='+old.id)).status>=400);
  assert.equal((await api(batchPath+'/items/'+waiting.items[0].id+'/confirm',{confirm:true,version:1})).status,409);
  const blocked=await api('/sessions/'+old.id+'/confirm',{confirm:true,version:1,mode:'live',workspaceId:'team',baseId:null});
  assert.equal(blocked.status,409);assert.match(blocked.data.error,/连接已失效/);
  await route(fresh.id,'B');
  assert.ok(!JSON.stringify((await api(admin)).data).includes('fixture-secret'));
  if(process.env.PLAYWRIGHT_MODULE){
    const {chromium}=await import(process.env.PLAYWRIGHT_MODULE);
    const browser=await chromium.launch({channel:'chrome',headless:true});
    try{
      const adminPage=await browser.newPage(),front=await browser.newPage();
      await adminPage.goto(base+'/?desk=mcp');await front.goto(base+'/');
      const button=(page,name)=>page.getByRole('button',{name,exact:true});
      await button(adminPage,'本机访问 · 未授权').click();
      await adminPage.getByLabel('运营令牌').fill('fixture-operator');
      await button(adminPage,'验证令牌').click();
      await button(adminPage,'新建连接').click();
      await adminPage.getByLabel('名称',{exact:true}).fill('浏览器 A');
      await adminPage.getByLabel('环境',{exact:true}).fill('浏览器替身');
      await adminPage.getByLabel('MCP 地址').fill(origin+'/A');
      await button(adminPage,'保存连接').click();
      await button(adminPage,'编辑连接').click();
      await adminPage.getByLabel('名称',{exact:true}).fill('浏览器新连接');
      await button(adminPage,'保存连接').click();
      await button(adminPage,'卡片').click();await button(adminPage,'列表').click();
      assert.equal(await button(adminPage,'设为前台生效连接').isDisabled(),true);
      await button(adminPage,'测试连接').click();
      await adminPage.getByText('listBases · 读',{exact:true}).waitFor();
      async function createFromPage(){
        const [r]=await Promise.all([front.waitForResponse(r=>r.url()===base+'/api/sessions'&&r.request().method()==='POST'),front.locator('button.new-session').click()]);
        assert.equal(r.status(),201);return r.json();
      }
      const first=await createFromPage();assert.equal(first.connectionStatus.name,'B');
      await button(adminPage,'设为前台生效连接').click();
      await adminPage.getByText(/浏览器替身.*前台生效/).first().waitFor();
      const second=await createFromPage();assert.equal(second.connectionStatus.name,'浏览器新连接');
      await front.reload();await button(front,'运行设置').click();
      await front.getByText(/浏览器新连接 · 浏览器替身/).waitFor();
      assert.equal(await front.locator('input[type=password],input[type=url]').count(),0);
      await route(first.id,'B');await route(second.id,'A');
      const navigate=label=>adminPage.getByRole('link',{name:label,exact:true}).click();
      await navigate('查看此连接的工具');
      await adminPage.getByRole('link',{name:'customA',exact:true}).waitFor();
      const source=adminPage.getByLabel('连接',{exact:true});
      await source.selectOption(b.id);
      await adminPage.getByRole('link',{name:'customB',exact:true}).waitFor();
      await adminPage.getByLabel('读写属性').selectOption('写');
      assert.equal(await adminPage.getByRole('link',{name:'createBase'}).count(),1);
      await adminPage.getByLabel('读写属性').selectOption('未分类');
      await adminPage.getByRole('link',{name:'customB'}).waitFor();
      await adminPage.getByLabel('读写属性').selectOption('读');
      await adminPage.getByLabel('搜索工具名称').fill('listBases');
      await button(adminPage,'卡片').click();
      await navigate('listBases');
      await adminPage.getByRole('cell',{name:'fieldB',exact:true}).waitFor();
      const deep=adminPage.url();
      await adminPage.reload();
      await adminPage.getByText('请先使用运营身份授权以查看工具目录。').waitFor();
      await button(adminPage,'本机访问 · 未授权').click();
      await adminPage.getByLabel('运营令牌').fill('fixture-operator');
      await button(adminPage,'验证令牌').click();
      await adminPage.getByRole('cell',{name:'fieldB',exact:true}).waitFor();
      assert.equal(adminPage.url(),deep);
      await navigate('← 返回筛选列表');
      assert.equal(await adminPage.getByLabel('搜索工具名称').inputValue(),'listBases');
      assert.equal(await adminPage.getByLabel('读写属性').inputValue(),'读');
      assert.equal(await button(adminPage,'卡片').getAttribute('aria-pressed'),'true');
      const start=calls.length;
      await button(adminPage,'刷新工具目录').click();
      await adminPage.waitForFunction(()=>!Array.from(document.querySelectorAll('button')).find(b=>b.textContent==='刷新工具目录')?.disabled);
      unavailable='B';
      await button(adminPage,'刷新工具目录').click();
      await adminPage.getByRole('status').filter({hasText:'刷新失败 · 上次成功目录'}).waitFor();
      unavailable=undefined;
      assert.ok(calls.slice(start).every(c=>!c.tool));
      await navigate('listBases');await adminPage.getByRole('cell',{name:'fieldB',exact:true}).waitFor();
      const secrets=['private-default','private-query','private-header','fixture-secret'];
      for(const secret of secrets){
        assert.ok(!(await adminPage.locator('body').innerText()).includes(secret));
        assert.ok(!JSON.stringify((await api(admin)).data).includes(secret));
      }
      await navigate('工具目录');
      await adminPage.getByRole('link',{name:'customA',exact:true}).waitFor();
      await navigate('listBases');await adminPage.getByRole('cell',{name:'fieldA',exact:true}).waitFor();
      assert.equal((await api('/bootstrap')).data.settings.name,'浏览器新连接');
      await adminPage.clock.setFixedTime(new Date(Date.now()+360000));
      await navigate('工具目录');
      await adminPage.getByRole('status').filter({hasText:'目录已过期'}).waitFor();
      const draft=(await api(admin,form('draft'))).data;
      await adminPage.goto(base+'/?desk=tools&connection='+draft.id);
      await button(adminPage,'本机访问 · 未授权').click();
      await adminPage.getByLabel('运营令牌').fill('fixture-operator');
      await button(adminPage,'验证令牌').click();
      await adminPage.getByRole('status').filter({hasText:'连接未验证'}).waitFor();
      await adminPage.getByText('暂无可展示的发现记录').waitFor();
      t.diagnostic('工具目录：A/B 同名详情、深链重载与授权、筛选返回、未验证空目录、成功和失败刷新、脱敏与指针隔离通过。');
      t.diagnostic('Chrome 实际操作后台授权、新建、编辑、列表/卡片、测试、工具目录和激活；同一前台标签新建两次，刷新后仍显示最新绑定。');
    }finally{await browser.close();}
  }
  assert.deepEqual([...new Set(calls.map(c=>c.tool).filter(Boolean))].sort(),['listBases','listWorkspaces']);
  t.diagnostic('切换与重启均观察到旧会话 A、新会话 B 的 listBases；写调用 0。');
});
