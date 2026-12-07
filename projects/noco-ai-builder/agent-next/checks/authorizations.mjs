import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { planStore } from '../server/plan-store.mjs';
import { planAssembler, revise } from '../core/plans.mjs';
import { bindMcp, operationIdentity } from '../core/tools.mjs';
import { validateClarification } from '../core/clarify.mjs';

const plan={name:'测试',description:'目的',goals:[],assumptions:[],generateSamples:false,relations:[],dashboards:[],changes:[],
  tables:[{key:'people',title:'联系人',description:'联系人',fields:[{key:'name',title:'姓名',type:'SingleLineText'}],views:[],records:[]}]};
test('校验、增量修订和确认绑定单一会话、版本与连接，重启不可重放', t=>{
  const root=mkdtempSync(join(tmpdir(),'plan-contract-'));
  t.after(()=>rmSync(root,{recursive:true,force:true}));
  const target={workspaceId:'test',signature:'test-connection'};
  const store=planStore(root,'session-a',target);
  const assemble=planAssembler();
  const {tables,...rest}=plan;
  assert.equal(assemble({...rest,submission:'part'}).summary.status,'draft');
  const one=store.submit(assemble({tables,submission:'finish'}).plan,'run-one');
  const two=store.submit(revise(one,{id:one.id,version:one.version,changes:[{path:'/description',valueJson:'"新描述"'}]}),'run-two');
  assert.equal(one.plan.description,'目的');
  assert.deepEqual(two.plan.tables,one.plan.tables);
  assert.throws(()=>store.confirm(one,'stale'));
  assert.throws(()=>planStore(root,'session-b',target).confirm(two,'wrong-session'));
  assert.throws(()=>planStore(root,'session-a',{...target,signature:'changed'}).confirm(two,'wrong-connection'));
  assert.throws(()=>store.confirm({...two,workspaceId:'other'},'wrong-space'));
  assert.equal(store.confirm(two,'build').confirmation.runId,'build');
  assert.throws(()=>planStore(root,'session-a',target).confirm(two,'replay'));
  assert.throws(()=>revise(two,{...two,changes:[{path:'/__proto__/x',valueJson:'1'}]}));
});
const string={type:'string'};
const definition=(name,props,access='write')=>({name,access,
  inputSchema:{type:'object',properties:props,required:Object.keys(props),additionalProperties:false}});
const result=data=>({content:[{type:'text',text:JSON.stringify(data)}]});
test('MCP 凭证权限是业务写入来源，Runtime 仍校验目标、Schema、Discovery 与停止', async()=>{
  const listBases={...definition('listBases',{workspaceId:string},'read'),annotations:{readOnlyHint:true}};
  const listTools={...definition('listTools',{category:string},'read'),annotations:{readOnlyHint:true}};
  const callTool=definition('callTool',{name:string,arguments:{type:'object'}});
  const deleteField=definition('deleteField',{baseId:string,fieldId:string});
  const updateField=definition('updateField',{workspaceId:string,baseId:string,fieldId:string});
  const createRecords=definition('createRecords',{baseId:string,records:{type:'array',items:{type:'object'}}});
  const blocked={...definition('blockedMutation',{baseId:string,fieldId:string}),access:'blocked'};
  const broad={...definition('openWorldAction',{action:string}),annotations:{readOnlyHint:true}};
  const events=[],sent=[];
  const client={
    tools:[listBases,listTools,callTool,deleteField,updateField,createRecords,blocked,broad],
    async call(name,args){
      sent.push([name,args]);
      if(name==='listBases') return result([{id:'base',title:'测试'}]);
      if(name==='listTools') return result({category:args.category,
        tools:args.category==='records'?[createRecords,blocked,broad]:[deleteField]});
      if(name==='deleteField') return result({ok:true});
      if(name==='createRecords') return result({id:'new-record'});
      if(name==='callTool') return result({ok:true,name:args.name});
      throw Error('unexpected fixture call');
    },
  };
  const abort=new AbortController();
  const bound=bindMcp(client,{workspaceOnly:true,workspaceId:'test'},{
    native:client,visible:client.tools,signal:abort.signal,limit:16,
    emit:(type,info)=>events.push({type,...info}),clean:x=>x,
  });
  const exec=(name,args)=>bound.execute({id:name,name,args});
  assert.equal((await exec('updateField',{workspaceId:'outside',baseId:'base',fieldId:'field'})).status,'error');
  assert.equal((await exec('deleteField',{baseId:'outside',fieldId:'field'})).status,'error');
  assert.equal((await exec('deleteField',{baseId:'base',fieldId:1})).status,'error');
  assert.equal((await exec('blockedMutation',{baseId:'base',fieldId:'field'})).status,'error');
  assert.equal((await exec('openWorldAction',{action:'run'})).status,'error');
  assert.equal(sent.filter(([name])=>name!=='listBases').length,0);

  assert.equal((await exec('deleteField',{baseId:'base',fieldId:'field'})).status,'success');
  const discovered=await exec('listTools',{category:'records'});
  assert.equal(discovered.status,'success');
  const listed=events.findLast(e=>e.type==='tool_end'&&e.name==='listTools');
  // 无空间绑定的工具不再被目录预先隐藏，改由执行阶段判定并拒绝。
  assert.deepEqual(listed.result.structuredContent.tools.map(tool=>tool.name).sort(),['createRecords','openWorldAction']);
  const created=await exec('callTool',{name:'createRecords',arguments:{
    baseId:'base',records:[{fields:{name:'合成记录'}}],
  }});
  assert.equal(created.status,'success');
  assert.equal((await exec('callTool',{name:'blockedMutation',arguments:{baseId:'base',fieldId:'field'}})).status,'error');
  // 工具表里有的工具一律按名字直发（服务端拒绝经 callTool 转发它们），哪怕模型用了 callTool、哪怕它也在类别结果里出现。
  assert.deepEqual(sent.filter(([name])=>name!=='listBases').map(([name])=>name),['deleteField','listTools','createRecords']);
  assert.ok(events.some(e=>e.type==='tool_end'&&e.name==='deleteField'&&e.status==='ok'&&e.sent));

  abort.abort();
  assert.equal((await exec('deleteField',{baseId:'base',fieldId:'field'})).status,'error');
  assert.equal(sent.filter(([name])=>name==='deleteField').length,1);
});
test('续建从之前已派发的创建恢复，未知结果不再创建第二个应用',async()=>{
  const create={...definition('createBase',{workspaceId:string,title:string}),access:'create'};
  let writes=0;
  const bound=bindMcp({tools:[create],call:async()=>{writes++;}},{workspaceId:'test'},{
    confirmed:{plan,workspaceId:'test'},priorEvents:[{id:'prior',type:'tool_dispatch',name:'createBase',
      source:'model',actualArgs:{workspaceId:'test',title:plan.name}}],
    signal:new AbortController().signal,emit:()=>{},clean:x=>x,limit:8,
  });
  const result=await bound.execute({id:'retry',name:'createBase',args:{workspaceId:'test',title:plan.name}});
  assert.equal(result.status,'error');
  assert.equal(writes,0);
});

test('缺少真实视图和记录不能被计为业务验证成功',async()=>{
  const {verifyPlan}=await import('../core/verify-plan.mjs');
  const p=structuredClone(plan);
  p.tables[0].views=[{key:'all',title:'全部联系人',type:'grid'}];
  p.tables[0].records=[{key:'test',values:{name:'模拟联系人'}}];
  const report=await verifyPlan({plan:p,workspaceId:'test'},'base',async name=>{
    if (name==='listBases') return [{id:'base',title:p.name}];
    if (name==='getBaseSchema') return {tables:[{id:'t',name:'联系人',fields:p.tables[0].fields,views:[]}]};
    if (name==='queryRecords') return {records:[]};
    return {};
  });
  assert.equal(report.status,'partial');
  assert.deepEqual(report.checks.filter(c=>!c.match).map(c=>c.type),['view','record']);
});

test('删除在非测试空间软拦截为二次确认，确认后按资源身份放行',async()=>{
  const listBases={...definition('listBases',{workspaceId:string},'read'),annotations:{readOnlyHint:true}};
  const deleteField=definition('deleteField',{baseId:string,fieldId:string});
  const sent=[];
  const client={tools:[listBases,deleteField],
    async call(name,args){
      sent.push([name,args]);
      if(name==='listBases') return result([{id:'base',title:'测试'}]);
      if(name==='deleteField') return result({ok:true});
      throw Error('unexpected fixture call');
    }};
  const events=[];
  const first=bindMcp(client,{workspaceOnly:true,workspaceId:'test'},{
    native:client,visible:client.tools,signal:new AbortController().signal,limit:16,
    emit:(type,info)=>events.push({type,...info}),clean:x=>x,sandbox:false,
  });
  const blocked=await first.execute({id:'del',name:'deleteField',args:{baseId:'base',fieldId:'field'}});
  assert.equal(blocked.status,'error');
  assert.deepEqual(sent.map(([name])=>name),[]);
  const request=events.find(e=>e.type==='confirmation_required');
  assert.ok(request,'应发出二次确认请求');
  assert.equal(request.identity,'deleteField|baseId:base|fieldId:field');
  assert.ok(request.confirmationId);
  assert.equal(first.pendingConfirmations.length,1);
  // 按资源身份放行：参数措辞变化但目标一致仍命中同一确认。
  const allowed=bindMcp(client,{workspaceOnly:true,workspaceId:'test'},{
    native:client,visible:client.tools,signal:new AbortController().signal,limit:16,
    emit:()=>{},clean:x=>x,sandbox:false,
    confirmedOperations:new Set([operationIdentity('deleteField',{baseId:'base',fieldId:'field'})]),
  });
  const executed=await allowed.execute({id:'del2',name:'deleteField',args:{baseId:'base',fieldId:'field'}});
  assert.equal(executed.status,'success');
  assert.equal(sent.at(-1)[0],'deleteField');
  assert.equal(sent.filter(([name])=>name==='deleteField').length,1);
});

test('澄清问题结构受 Schema 与校验约束',()=>{
  assert.equal(validateClarification({questions:[{key:'scope',question:'目标是什么？',kind:'single',options:['A','B']}]}).questions.length,1);
  assert.throws(()=>validateClarification({questions:[]}));
  assert.throws(()=>validateClarification({questions:[{key:'x',question:'q',kind:'single',options:['仅一个']}]}));
  assert.throws(()=>validateClarification({questions:[{key:'x',question:'q',kind:'bad'}]}));
  assert.throws(()=>validateClarification({questions:[
    {key:'a',question:'一',kind:'text'},{key:'b',question:'二',kind:'text'},{key:'c',question:'三',kind:'text'},
    {key:'d',question:'四',kind:'text'},{key:'e',question:'五',kind:'text'}]}));
  assert.throws(()=>validateClarification({questions:[{key:'a',question:'一',kind:'text'},{key:'a',question:'二',kind:'text'}]}));
});
