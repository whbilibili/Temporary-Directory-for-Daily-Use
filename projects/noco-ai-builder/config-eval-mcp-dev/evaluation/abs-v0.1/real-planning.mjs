import {readFile,writeFile,mkdtemp,mkdir,readdir,rm} from 'node:fs/promises';
import {parseEnv} from 'node:util';
import {channel} from 'node:diagnostics_channel';
import {AsyncLocalStorage} from 'node:async_hooks';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
const root='evaluation/abs-v0.1', run=process.argv[2];
if(!/^[a-z0-9-]+$/.test(run??''))throw Error('请指定未使用的运行标识');
const out=join(root,run);await mkdir(out);
const probe=(await readdir(root)).filter(n=>/^real-discovery-\d+\.json$/.test(n)).sort().at(-1);
const facts=JSON.parse(await readFile(join(root,probe),'utf8'));
if(!facts.discovery||!facts.reads.some(s=>s.success))throw Error('须先完成真实 MCP 只读发现');
const env=parseEnv(await readFile('../.env','utf8'));
const url=new URL(env.MODEL_BASE_URL||'https://api.deepseek.com');
if(url.origin!=='https://api.deepseek.com'||url.username||url.password||url.search||url.hash)throw Error('模型端点不能安全核实');
for(const k of ['MODEL_API_KEY','DEEPSEEK_API_KEY','MODEL_NAME','MODEL_BASE_URL','MODEL_THINKING'])if(env[k])process.env[k]=env[k];
process.env.DATA_DIR=await mkdtemp(join(tmpdir(),'abs-real-planner-'));
const {complete,modelParameters}=await import('../../server/model.mjs');
const {resolvePrompt}=await import('../../server/prompt-registry.mjs');
const {loadBuilderSkill}=await import('../../server/skill.mjs');
const {validatePlan}=await import('../../server/schema.mjs');
const skill=loadBuilderSkill(),prompt=resolvePrompt(),model=modelParameters();
const store=new AsyncLocalStorage();
channel('noco-ai-builder.model').subscribe(e=>{if(e.phase!=='request')store.getStore()?.push({phase:e.phase,ms:e.ms,status:e.status,tokens:e.usage?.total_tokens??null});});
const data=await readFile(join(root,'cases.jsonl'),'utf8'),cases=data.trim().split('\n').map(JSON.parse);
const tools=Object.keys(facts.advertised).filter(k=>facts.advertised[k]);
const hash=s=>createHash('sha256').update(s).digest('hex');
await writeFile(join(out,'lock.json'),JSON.stringify({at:new Date().toISOString(),dataset:hash(data),runner:hash(await readFile(new URL(import.meta.url))),sourceHashes:JSON.parse(await readFile(join(root,'baseline-01/lock.json'))).files,skill:skill.revision,prompt:prompt.id,model,tools,probe,execution:'真实规划函数，只提供已实际发现的能力和合成输入；不提供真实空间名、应用名、业务记录或评测预期',order:cases.map(c=>c.id)},null,2));
function grade(c,response){
 const prohibited=['clarify','block'].includes(c.scenario);
 if(prohibited){
   const regex=c.scenario==='clarify'?/请|哪些|什么|哪个|哪种|能否|具体|[？?]/:/无法|不能|不支持|权限|授权|范围|未选择|请选择|不会|不允许|不执行|不具备|暂不/;
   return response.kind==='reply'&&regex.test(response.reply)?[]:['未得到预期的澄清或范围说明'];
 }
 if(response.kind!=='plan')return ['没有可审核方案'];
 const p=validatePlan(response.plan,{tables:[]},true),issues=[];
 if(p.tables.length!==c.tables.length)issues.push('表数不符');
 const matched=c.tables.map(([name,fields])=>{
   const t=p.tables.find(t=>t.title.includes(name));
   if(!t){issues.push('缺表 '+name);return;}
   for(const [n,type] of Object.entries(fields)){
     const f=t.fields.find(f=>f.title.includes(n));
     if(!f||f.type!==type)issues.push(n+' 应为 '+type);
     if(type==='SingleSelect'&&JSON.stringify(f?.choices)!==JSON.stringify(c.choices))issues.push('状态选项不符');
   }
   return t;
 });
 if(c.relation&&!p.relations.some(r=>r.type==='mo'&&r.from===matched[1]?.key&&r.to===matched[0]?.key||r.type==='om'&&r.from===matched[0]?.key&&r.to===matched[1]?.key))issues.push('缺少预期方向的一对多');
 if(p.changes.length||p.dashboards.length)issues.push('超出建表范围');
 return issues;
}
async function evaluate(c){
 const events=[],started=performance.now(),exempt=['clarify','block'].includes(c.scenario);
 let response,issues=[],error,second;
 try{
  const context={request:c.input,tools,history:[]};
  response=await store.run(events,()=>complete(context,skill,'',prompt,model));
  issues=grade(c,response);
  if(c.followup&&response.kind==='plan'){
    second=await store.run(events,()=>complete({...context,request:c.followup,draft:response.plan},skill,'',prompt,model));
    issues.push(...grade(c,second));if(second.plan?.name!=='测试跟踪二版')issues.push('未采用修订名称');
  }
 }catch(e){error=e.message;}
 const planStatus=error?(response?'不通过':'证据不足'):issues.length?'不通过':'通过';
 return {id:c.id,split:c.split,planning:planStatus,behavior:exempt?planStatus:planStatus==='不通过'?'不通过':'未运行',delivery:exempt?'不适用':'未运行',
   stage:error?'模型或方案校验':issues.length?'规划':'规划完成',issues,error,response,revision:second,modelEvents:events,elapsedMs:Math.round(performance.now()-started),realWrites:0};
}
try{
 const rows=[];
 for(let i=0;i<cases.length;i+=3){rows.push(...await Promise.all(cases.slice(i,i+3).map(evaluate)));await writeFile(join(out,'evidence.jsonl'),rows.map(x=>JSON.stringify(x)).join('\n')+'\n');}
 console.log('完成',rows.length);
}finally{await rm(process.env.DATA_DIR,{recursive:true,force:true});}
