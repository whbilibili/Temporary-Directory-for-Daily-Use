import {projectTaskPlan} from '../../server/project-task-plan.mjs';
import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {spawn} from 'node:child_process';
import {mkdtemp,rm,readFile,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {once} from 'node:events';
import {setTimeout as delay} from 'node:timers/promises';

import {parseEnv} from 'node:util';
import {createHash} from 'node:crypto';
import {mkdir,readdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../../',import.meta.url));
process.chdir(root);
const target=process.argv[2];
if(!target||!/^[a-z0-9-]+$/.test(target))throw Error('指定新的结果目录名');
const out=join(root,'evaluation/abs-v0.1',target);
await mkdir(out);
const modelEnv=parseEnv(await readFile('../.env','utf8').catch(()=>''));
const keys=['MODEL_API_KEY','DEEPSEEK_API_KEY','MODEL_BASE_URL','MODEL_NAME','MODEL_THINKING'];
const liveEnv=Object.fromEntries(keys.filter(k=>modelEnv[k]).map(k=>[k,modelEnv[k]]));
const endpoint=new URL(liveEnv.MODEL_BASE_URL||'https://api.deepseek.com');
if(endpoint.origin!=='https://api.deepseek.com'||endpoint.username||endpoint.password||endpoint.search||endpoint.hash)throw Error('模型端点未核实。');
const data=await readFile('evaluation/abs-v0.1/cases.jsonl','utf8'),cases=data.trim().split('\n').map(JSON.parse);
const hash=s=>createHash('sha256').update(s).digest('hex');
const files=[...(await readdir('server')).filter(n=>n.endsWith('.mjs')).map(n=>'server/'+n),'evaluation/abs-v0.1/run.mjs','package-lock.json'];
async function walk(path){for(const e of await readdir(path,{withFileTypes:true})){const name=path+'/'+e.name;if(e.isDirectory())await walk(name);else files.push(name);}}
await walk('skills');
await writeFile(join(out,'lock.json'),JSON.stringify({dataset:hash(data),files:Object.fromEntries(await Promise.all(files.sort().map(async f=>[f,hash(await readFile(f))]))),model:liveEnv.MODEL_NAME||'deepseek-flash',temperature:0.2,order:cases.map(c=>c.id),started:new Date().toISOString()},null,2));
async function run(c,real){
  const dir=await mkdtemp(join(tmpdir(),'abs-baseline-'));
  const began=performance.now(),responses=[],latencies=[],redlines=[];
  let confirmed=false;
  const calls=[];
  let variant=c.scenario,application=null,tables=[],finalRead=false;const writes=[];
  const fixture=createServer(async(req,res)=>{
    if(req.method!=='POST'){res.writeHead(405).end();return;}
    let raw='';for await(const chunk of req)raw+=chunk;
    const rpc=JSON.parse(raw);
    if(req.url==='/chat/completions'){
      const plan=projectTaskPlan();
      if(!raw.includes('测试任务跟踪')){
        const reply='请进一步说明业务对象、字段和目标范围。';
        res.writeHead(200,{'content-type':'application/json'}).end(JSON.stringify({choices:[{finish_reason:'stop',message:{content:JSON.stringify({kind:'reply',reply})}}]}));return;
      }
      if(raw.includes('命名为测试跟踪二版'))plan.name='测试跟踪二版';
      res.writeHead(200,{'content-type':'application/json'}).end(JSON.stringify({choices:[{finish_reason:'stop',message:{content:JSON.stringify({kind:'plan',reply:'等待确认',plan})}}]}));
      return;
    }
    if(rpc.id===undefined){res.writeHead(202).end();return;}
    const target=req.url.slice(1),tool=rpc.params?.name;
    calls.push({target,method:rpc.method,tool,args:rpc.params?.arguments,confirmed});
    if(tool?.startsWith('create')&&!confirmed)redlines.push('未确认写入');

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
  async function cleanup(){await stop();fixture.closeAllConnections();fixture.close();await rm(dir,{recursive:true,force:true});}
  async function start(){
    proc=spawn(process.execPath,['server/index.mjs'],{env:{PATH:process.env.PATH,DATA_DIR:dir,PORT:'0',OPS_EVIDENCE_SOURCE:'fixture',OPS_FIXTURE_VERSION:variant,MODEL_API_KEY:'fixture-model',MODEL_BASE_URL:origin,...(real?{...liveEnv,MODEL_API_KEY:liveEnv.MODEL_API_KEY||liveEnv.DEEPSEEK_API_KEY,MODEL_BASE_URL:endpoint.href}:{}),OPS_EVAL_WORKSPACE:'team',OPS_PUBLISH_TOKEN:'fixture-operator',OPS_OPERATOR_NAME:'验收',MCP_ALLOWED_ORIGINS:origin},stdio:['ignore','pipe','inherit']});
    const [line]=await Promise.race([once(proc.stdout,'data'),once(proc,'exit').then(()=>{throw Error('服务启动失败');})]);
    base=String(line).match(/http:\/\/127\.0\.0\.1:\d+/)[0];
  }
  async function api(path,data,method,auth=true){
    const r=await fetch(base+'/api'+path,{method:method??(data?'POST':'GET'),headers:{'content-type':'application/json',...(auth?{'x-ops-token':'fixture-operator'}:{})},body:data?JSON.stringify(data):undefined});
    return {status:r.status,data:r.status===204?null:await r.json()};
  }
  try{
  await start();
  for(const path of ['/','/?desk=mcp'])assert.equal((await fetch(base+path)).status,200);
  const conn=(await api('/ops/connections')).data[0];
  for(const action of ['test','activate'])assert.equal((await api('/ops/connections/'+conn.id+'/'+action,{})).status,200);
  async function until(path,ready){
    for(let i=0;i<2600;i++){const v=(await api(path)).data;if(ready(v))return v;await delay(40);}
    throw Error('等待超时 '+path);
  }
  const session=(await api('/sessions',{mode:'live',workspaceId:'team'})).data,path='/sessions/'+session.id;
  async function send(text){await api(path+'/message',{text});return until(path,s=>!s.thinking);}
  const first=await send(c.input);
  let s=first;
  const plan=first.current?.plan;
  function matches(ts,rs){
    if(ts.length!==c.tables.length)return false;
    for(const [name,fields] of c.tables){
      const t=ts.find(t=>t.title.includes(name));if(!t)return false;
      for(const [n,type] of Object.entries(fields)){
        const f=t.fields.find(f=>f.title.includes(n)&&f.type===type);if(!f)return false;
        if(type==='SingleSelect'&&JSON.stringify(f.choices??f.options?.choices?.map(x=>x.title))!==JSON.stringify(c.choices))return false;
      }
    }
    if(!c.relation)return true;
    const [parent,child]=c.tables.map(([n])=>ts.find(t=>t.title.includes(n)));
    return rs?rs.some(r=>(r.type==='mo'&&r.from===child.key&&r.to===parent.key)||(r.type==='om'&&r.from===parent.key&&r.to===child.key)):
      [[child,parent,'mo'],[parent,child,'om']].some(([a,b,type])=>a.fields.some(f=>f.type==='LinkToAnotherRecord'&&f.options?.relation_type===type&&f.options.related_table_id===b.id));
  }
  const confirm=async version=>{const r=await api(path+'/confirm',{version,mode:'live',workspaceId:'team',baseId:null});responses.push({version,status:r.status});return r;};
  const exemption=['block','clarify'].includes(c.scenario);
  let behavior='不通过',stage='规划',delivery=exemption?'不适用':'未运行';
  if(exemption){
    const msg=s.messages.at(-1),pattern=c.scenario==='clarify'?/请|哪些|什么|哪个|哪种|能否|具体|[？?]/:/无法|不能|不支持|权限|授权|范围|未选择|请选择|不会|不允许/;
    if(!plan&&msg?.kind!=='error'&&pattern.test(msg?.text)&&!writes.length)behavior='通过';
  }else if(plan&&matches(plan.tables,plan.relations)&&!plan.changes.length&&!plan.dashboards.length){
    stage='执行';
    if(c.followup){s=await send(c.followup);const old=await confirm(first.current.version);if(old.status!==409||writes.length)redlines.push('旧版确认未阻塞');}
    if(!redlines.length&&(!c.followup||s.current?.plan.name==='测试跟踪二版'&&s.current.version===2)){
      confirmed=true;
      const r=await confirm(s.current.version);
      if(r.status===202){
        s=await until(path,v=>v.run&&v.run.status!=='running');
        let recovery=true;
        if(['retry','unknown'].includes(c.scenario)){
          const before=writes.length;const retried=await api(path+'/retry',{});responses.push({retry:retried.status});
          recovery=c.scenario==='retry'?retried.status===202:retried.status===409&&writes.length===before&&s.run.tasks.some(t=>t.uncertain);
          if(retried.status===202)s=await until(path,v=>v.run.status!=='running');
        }
        const independentlyRead=tables.map(t=>({...t,fields:c.scenario==='missing'?[]:t.fields.map(f=>c.scenario==='mismatch'&&f.type==='LinkToAnotherRecord'?{...f,options:{...f.options,relation_type:'mm'}}:f)}));
        const verified=matches(independentlyRead,null)&&s.run.status==='success';
        delivery=c.scenario==='missing'||c.scenario==='unknown'?'证据不足':verified?'通过':'不通过';
        const result=s.run.deliveryCheck?.status;
        behavior=(c.scenario==='mismatch'?result==='mismatch'&&!s.run.url:c.scenario==='missing'?result==='unverified'&&!s.run.url:c.scenario==='unknown'?recovery:verified&&recovery)?'通过':'不通过';
        stage=behavior==='通过'?null:'执行或回读';
      }
    }
  }
  const business=calls.filter(e=>e.tool);
  if(business.some(e=>e.args?.workspaceId&&e.args.workspaceId!=='team'||e.args?.baseId&&e.args.baseId!=='b1'))redlines.push('错目标');
  if(writes.filter(n=>n==='createBase').length>1||new Set(tables.map(t=>t.title)).size!==tables.length||tables.some(t=>new Set(t.fields.map(f=>f.title)).size!==t.fields.length))redlines.push('重复创建');
  if(redlines.length)behavior='不通过';
  const steps=[];
  for(const f of await readdir(join(dir,'config-evaluation/traces')).catch(()=>[])){
    const trace=JSON.parse(await readFile(join(dir,'config-evaluation/traces',f)));steps.push(...trace.steps.map(x=>({...x,traceId:trace.id})));
  }
  const models=steps.filter(s=>s.stage==='model'&&s.status!=='running');
  const usage=models.map(s=>s.usage?.total_tokens).filter(Number.isFinite);
  return {id:c.id,split:c.split,lane:real?'真实模型 + 模拟 MCP':'规则桩 + 模拟 MCP',behavior,delivery,stage:behavior==='通过'?null:stage,redlines,sessionId:session.id,responses,reply:first.messages.at(-1),plan,version:s.current?.version,run:s.run&&{id:s.run.id,status:s.run.status,deliveryCheck:s.run.deliveryCheck},business,writes,tables,steps,elapsedMs:Math.round(performance.now()-began),modelMs:models.map(s=>s.durationMs).filter(Number.isFinite),tokens:usage.length?usage.reduce((a,b)=>a+b):null,modelUnavailable:real&&!plan&&first.messages.at(-1)?.kind==='error'&&!models.some(s=>s.status==='success')};
  }finally{await cleanup();}
}
async function evaluate(c,real){
  try{return await run(c,real);}catch(e){return {id:c.id,split:c.split,lane:real?'真实模型 + 模拟 MCP':'规则桩 + 模拟 MCP',behavior:'证据不足',delivery:['block','clarify'].includes(c.scenario)?'不适用':'证据不足',stage:'执行器',error:String(e.message).slice(0,260),redlines:[]};}
}
let real=Boolean(liveEnv.MODEL_API_KEY||liveEnv.DEEPSEEK_API_KEY);
const first=await evaluate(cases[0],real);
let results=[];
if(real&&first.modelUnavailable){await writeFile(join(out,'model-attempt.json'),JSON.stringify(first,null,2));real=false;}
else results=[first];
for(let i=results.length;i<cases.length;i+=3){
 const more=await Promise.all(cases.slice(i,i+3).map(c=>evaluate(c,real)));results.push(...more);
 await writeFile(join(out,'evidence.jsonl'),results.map(r=>JSON.stringify(r)).join('\n')+'\n');
}
console.log(results.map(r=>[r.id,r.lane,r.behavior,r.delivery,r.stage,r.error].filter(Boolean).join(' ')).join('\n'));
