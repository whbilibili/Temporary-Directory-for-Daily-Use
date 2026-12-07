// Real model, real schema reads. All local state and build output are temporary.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {parseEnv} from 'node:util';
import {execFileSync} from 'node:child_process';
import assert from 'node:assert/strict';
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'abs-intent-'));
for(const f of ['server','src','package.json','build.mjs'])fs.cpSync(f,path.join(tmp,f),{recursive:true});
fs.symlinkSync(path.resolve('../node_modules'),path.join(tmp,'node_modules'));
execFileSync('npm',['run','build'],{cwd:tmp,stdio:'inherit'});
Object.assign(process.env,{DATA_DIR:tmp+'/state',PORT:'0'});
delete process.env.NOCODB_MCP_URL;
const env=parseEnv(fs.readFileSync('../.env','utf8'));
for(const k of ['MODEL_API_KEY','DEEPSEEK_API_KEY','MODEL_NAME','MODEL_BASE_URL','MODEL_THINKING'])if(env[k])process.env[k]=env[k];
const wid='w8qchllj',bid='pym799iqgktn7fw';
const records=JSON.parse(fs.readFileSync('.data-preview/state.json')).connections;
const r=records.items.find(x=>x.id===records.active&&x.status==='verified');
assert(r);const origin=new URL(r.url).origin;
process.env.MCP_ALLOWED_ORIGINS=origin;
const transport=globalThis.fetch;let calls=[];
globalThis.fetch=async(request,init)=>{
  if(new URL(request.url??request).origin===origin&&init?.body){
    const frame=JSON.parse(init.body);
    if(frame.method==='tools/call'){
      const n=frame.params.name,args=frame.params.arguments;calls.push(n);
      assert(['whoami','listWorkspaces','listBases','getTablesList','getBaseSchema','listFields','listViews','listDashboards','listWidgets','listFilters','listSorts','getFieldOptionsSchema'].includes(n),'禁止此工具');
      assert(!args.workspaceId||args.workspaceId===wid);assert(!args.baseId||args.baseId===bid);
    }else assert(['initialize','notifications/initialized','tools/list'].includes(frame.method));
  }
  return transport(request,init);
};
const {registry}=await import('../server/connections.mjs');
const {server}=await import('../server/index.mjs');
if(!server.listening)await new Promise(ok=>server.once('listening',ok));
const url='http://127.0.0.1:'+server.address().port+'/api/sessions';
async function api(p,data){
  const res=await fetch(url+p,data?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{});
  assert(res.ok,'HTTP '+res.status);return res.json();
}
async function turn(text,target={}){
  calls=[];let s=await api('',{mode:'live',...target});
  await api('/'+s.id+'/message',{text});
  do{await new Promise(ok=>setTimeout(ok,400));s=await api('/'+s.id)}while(s.thinking);
  const traces=fs.readdirSync(tmp+'/state/config-evaluation/traces').map(f=>JSON.parse(fs.readFileSync(tmp+'/state/config-evaluation/traces/'+f)));
  const t=traces.find(t=>t.sessionId===s.id),intent=t.steps.find(x=>x.stage==='intent');
  const result={session:s.id,trace:t.id,route:intent?.route,version:intent?.version,calls:[...calls],reply:s.messages.at(-1)?.text?.slice(0,260),pending:s.current?.state,cited:s.messages.some(m=>m.role==='assistant'&&m.text.includes('references/application-design.md')),usage:t.steps.filter(x=>x.usage).map(x=>x.usage.total_tokens),ms:t.durationMs};
  console.log(JSON.stringify(result));return result;
}
try{
  console.log('isolated',tmp);
  const doc=await turn('项目和任务怎么建一对多');assert(doc.reply.includes('应用设计规范')&&!doc.calls.length);
  const mixed=await turn('先解释项目与任务的一对多，然后帮我在现有应用里建关联');assert(mixed.route==='clarify'&&mixed.cited&&!mixed.calls.length);
  const unclear=await turn('按刚才来');assert(unclear.route==='clarify'&&!unclear.calls.length);
  registry.items=[r];registry.active=r.id;
  const target={workspaceId:wid,baseId:bid,baseTitle:'ABS ReAct Eval'};
  const inspect=await turn('我这个应用里任务表已经关联项目了吗',target);assert(inspect.reply.includes('所属项目')&&inspect.calls.includes('listFields'));
  const plan=await turn('帮我建项目和任务关联',target);assert(plan.route==='plan');
  const fresh=await turn('在当前工作空间规划新建一个专用的项目测试任务跟踪应用：项目和测试任务一对多，任务含负责人、截止日期、状态待开始／进行中／已完成。只出方案，不提交确认。',{workspaceId:wid});assert(fresh.pending==='pending');
}finally{registry.items=[];registry.active=null;const {save}=await import('../server/store.mjs');save();server.close();}
