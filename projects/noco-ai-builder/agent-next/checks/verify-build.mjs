// Independent, read-only MCP verification of the immutable plan and confirmed run.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {readConfig,sanitize} from '../core/config.mjs';
import {connectMcp} from '../core/tools.mjs';
import {connectionSignature} from '../core/plans.mjs';
import {verifyPlan} from '../core/verify-plan.mjs';

const id=process.argv[2];
if (!/^[a-f0-9-]{36}$/.test(id)) throw Error('需要已确认搭建 Run ID。');
const path=new URL('../storage/runs/'+id+'/',import.meta.url);
const run=JSON.parse(readFileSync(new URL('run.json',path),'utf8'));
const events=readFileSync(new URL('events.jsonl',path),'utf8').trim().split('\n').map(JSON.parse);
const env=readConfig(), clean=sanitize(env), item=run.confirmed;
if (!item || item.signature!==connectionSignature(env.mcp) || item.confirmation.runId!==id) throw Error('运行确认与当前测试连接不一致。');
const unwrap=r=>r.structuredContent ?? JSON.parse(r.content.find(b=>b.type==='text').text);
const bases=events.filter(e=>e.type==='tool_end' && e.name==='createBase' && e.status==='ok');
if(bases.length!==1) throw Error('无法确认本轮创建的唯一应用。');
const newBase=unwrap(bases[0].result);
const calls=[];
const client=await connectMcp(env.mcp,{signal:AbortSignal.timeout(180000),timeout:env.limits.requestMs});
try {
  const report=await verifyPlan(item,newBase.id,async(name,args)=>{
    if (client.tools.find(t=>t.name===name)?.access!=='read') throw Error('需要真实只读工具。');
    const r=await client.call(name,args);
    calls.push({name,args,result:clean(r)});
    if(r.isError)throw Error('MCP 回读失败：'+JSON.stringify(clean(r)));
    return unwrap(r);
  });
  const dir=new URL('../storage/verification/',import.meta.url);
  mkdirSync(dir,{recursive:true});
  writeFileSync(new URL('build-'+id+'-'+Date.now()+'.json',dir),JSON.stringify(clean({verifiedAt:new Date().toISOString(),runId:id,planId:item.id,version:item.version,report,calls}),null,2),{mode:0o600});
  console.log(JSON.stringify({status:report.status,verified:report.checks.filter(c=>c.match).length,pending:report.checks.filter(c=>!c.match),error:report.error,callCount:calls.length}));
} finally {await client.close();}
