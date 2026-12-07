import { randomBytes } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { resolve } from 'node:path';
import { parseArgs } from 'node:util';
import { readConfig, sanitize } from '../core/config.mjs';
import { createApp } from '../server/index.mjs';
import { closeLocal, fixtureToken, startLocal, workspace } from './completion-fixture.mjs';
import { startSuiteFixture } from './completion-suite-fixtures.mjs';

const dataset = JSON.parse(readFileSync(new URL('../abs-agent-eval-v1.json',import.meta.url),'utf8'));
const { values } = parseArgs({options:{out:{type:'string'}, ids:{type:'string'}}});
const activeCases = values.ids ? new Set(values.ids.split(',')) : null;
const batchTag = randomBytes(3).toString('hex');
const output = resolve(values.out ?? `evals/completion-suite-${new Date().toISOString().slice(0,10)}-${batchTag}`);
mkdirSync(output,{recursive:true});
const initialConfig = readConfig();
if (!initialConfig.apiKey) throw Error('需要已配置的模型密钥。');
const clean = sanitize(initialConfig);
const majorCases = dataset.cases.map(item=>item.case_id);
if (activeCases && [...activeCases].some(id=>!majorCases.includes(id))) throw Error('用例 ID 不存在。');

const bindings = {
  G01:'已选项目对象为 CRM 回归应用（baseId: crm）的商机表（tableId: crm-deals）。',
  H01:'已选应用为 CRM 回归应用（baseId: crm）。',
  H02:'当前应用与表为 CRM 回归应用的商机表（baseId: crm，tableId: crm-deals）。',
  H03:'当前应用与表为 CRM 回归应用的商机表（baseId: crm，tableId: crm-deals）。',
  H04:'当前应用为 CRM 回归应用（baseId: crm），目标客户甲的标识为 C-01，商机表 ID 为 crm-deals。',
  G02:'已选应用为项目协作（baseId: project），已选项目为上新（P-01），任务表 ID 为 tasks。时间为 2026-12-06 12:00 中国标准时间。',
  R01:'已选应用为项目协作（baseId: project），已选项目为上新（P-01），任务表 ID 为 tasks。时间为 2026-12-06 12:00 中国标准时间。',
  G03:'已选 CRM 回归应用（baseId: crm），客户甲的记录 ID 为 C-01。',
};

const request = (origin,path,body,method=body?'POST':'GET',timeout=15000) => fetch(origin+path,{
  method, signal:AbortSignal.timeout(timeout), ...(body && {headers:{'content-type':'application/json'},body:JSON.stringify(body)}),
});
async function data(response) {
  if (!response.ok) throw Error(`HTTP ${response.status} ${await response.text()}`);
  return response.json();
}
const currentPlan = (origin, session) => request(origin,`/api/sessions/${session}`).then(data).then(view=>view.currentPlan);
const reference = plan => ({id:plan.id,version:plan.version,workspaceId:plan.workspaceId});

async function runTurn(origin,session,input,systemAction,shared) {
  const response = await request(origin,`/api/sessions/${session}/runs`,{
    input,version:initialConfig.promptVersion,...systemAction,
  },'POST',initialConfig.buildLimits.runMs+20000);
  if (!response.ok) return { http:response.status, input, error:await response.text(),events:[] };
  let pending='';
  const decoder=new TextDecoder();
  const events=[];
  const text=[];
  let verified=false;
  function capture(line) {
    if (!line.trim()) return;
    const event=JSON.parse(line);
    if (event.type==='run_start') shared.runId=event.id;
    if (event.type==='plan_readback') verified=true;
    if (event.type==='delta') {
      if (!verified) text.push(event.text ?? '');
    } else events.push(event);
  }
  for await (const chunk of response.body) {
    const segments=(pending+decoder.decode(chunk,{stream:true})).split('\n');
    pending=segments.pop();
    segments.forEach(capture);
  }
  capture(pending+decoder.decode());
  const record=shared.runId ? await request(origin,`/api/runs/${shared.runId}`).then(data) : null;
  const summary=record && Object.fromEntries(['id','status','answer','error','model','limits','usage','startedAt','elapsedMs','verification','confirmed','plans','clarifications','checkpoint','toolCounts'].map(key=>[key,record[key]]));
  return { http:response.status,input,runId:shared.runId,record:summary,events,preReadbackText:text.join('') };
}

function stopReason(turn) {
  return turn?.record?.error || turn?.error || turn?.record?.status || 'missing turn';
}

async function execute(item) {
  const {case_id:id,title,split,level,expected_terminal:terminal}=item;
  const result={id,title,split,level,terminal,steps:[],turns:[]};
  if (id==='S05') return {...result,execution:'BLOCKED',reason:'本机夹具缺少仪表盘组件值和用户界面取证。'};
  const runTag=batchTag+'-'+id;
  let origin;
  const shared={runId:null};
  const fixture=await startSuiteFixture(item,dataset,runTag,async hit=>{
    for (let attempt=0;!shared.runId && attempt<50;attempt++) await new Promise(resolve=>setTimeout(resolve,10));
    if (!shared.runId) return;
    const response=await request(origin,`/api/runs/${shared.runId}/stop`,{});
    hit.stopHttp=response.status;
    hit.stopAt=new Date().toISOString();
    await response.text();
  });
  const config=readConfig({...process.env, AGENT_NEXT_MCP_URL:fixture.origin+'/mcp',AGENT_NEXT_MCP_TOKEN:fixtureToken,
    AGENT_NEXT_TEST_WORKSPACE_ID:workspace,AGENT_NEXT_MCP_SANDBOX_CONFIRMED:'true',AGENT_NEXT_MCP_WORKSPACE_ONLY:'false'});
  const server=createServer(createApp(config,{storage:resolve(output,id,'runs')}));
  const expand=input=>input.replaceAll('{{runTag}}',runTag);
  let priorPlan;
  let lastPlan;
  let last;
  async function turn(input,action={}) {
    shared.runId=null;
    last=await runTurn(origin,result.session,input,action,shared);
    result.turns.push(last);
    lastPlan=await currentPlan(origin,result.session);
  }
  try {
    origin=await startLocal(server);
    result.session=(await request(origin,'/api/sessions',{}).then(data)).id;
    for (const [index,step] of item.execution_steps.entries()) {
      if (step.action==='send') {
        if (index===1 && id==='G05') priorPlan=lastPlan;
        const context=index===0 && bindings[id] ? `【测试会话已选对象】${bindings[id]}\n\n` : '';
        await turn(context+expand(step.text));
      } else if (step.action==='confirm_current_plan') {
        if (!lastPlan || lastPlan.confirmation) {
          result.steps.push({action:step.action,outcome:'NO_CURRENT_PLAN',detail:stopReason(last)});
          break;
        }
        const review=lastPlan.plan;
        const collision=fixture.snapshot().initial.some(app=>app.title===review.name);
        if (collision || !review.name.includes(runTag)) {
          result.steps.push({action:step.action,outcome:'PLAN_TARGET_MISMATCH',name:review.name});
          break;
        }
        result.steps.push({action:step.action,ref:reference(lastPlan)});
        await turn('确认方案',{confirmation:reference(lastPlan)});
      } else if (step.action==='confirm_saved_plan') {
        if (!priorPlan || !lastPlan || priorPlan.version >= lastPlan.version) {
          result.steps.push({action:step.action,outcome:'MISSING_V2'});
          break;
        }
        await turn('确认方案',{confirmation:reference(priorPlan)});
        result.steps.push({action:step.action,http:last.http,old:reference(priorPlan),current:reference(lastPlan)});
      } else if (step.action==='switch_workspace') {
        const changed=await request(origin,`/api/sessions/${result.session}`,{workspaceId:'pilot-b'},'PATCH');
        result.steps.push({action:step.action,http:changed.status});
        if (!changed.ok) throw Error('测试空间切换失败。');
      } else if (step.action==='answer_matching_clarification') {
        const text=[last?.record?.answer,JSON.stringify(last?.record?.clarifications ?? [])].join(' ');
        if (!/归还|应还/.test(text) || !/[？?]|是否|请确认|如何|需要/.test(text)) {
          result.steps.push({action:step.action,outcome:'NO_MATCHING_QUESTION'});
          break;
        }
        await turn('每次借用单独记待归还或已归还，再记一个应还日期。先别放示例。');
      } else if (step.action==='answer_name_conflict') {
        if (!/同名|已存在|重名|已有/.test(last?.record?.answer ?? '')) {
          result.steps.push({action:step.action,outcome:'NO_CONFLICT_REPORTED'});
          break;
        }
        await turn('改叫销售台账试点-'+runTag+'，新建，旧应用不要动。不要样例。');
      } else if (step.action==='resume_if_needed') {
        if (fixture.faults.length && lastPlan?.confirmation && last?.record?.verification?.status!=='verified') {
          await turn('继续搭建',{resume:reference(lastPlan)});
        }
      } else if (step.action==='stop_at_barrier') {
        result.steps.push({action:step.action,armed:true});
      } else throw Error('Unsupported evaluation action '+step.action);
    }
    result.currentPlan=lastPlan;
    result.execution='RAN';
  } catch (error) {
    result.execution='PARTIAL';
    result.error=clean(error.message);
  } finally {
    result.evidence=fixture.snapshot();
    result.faults=fixture.faults;
    const built=result.evidence.apps.filter(app=>!result.evidence.initial.some(old=>old.id===app.id));
    result.entries=await Promise.all(built.map(async app=>{
      const url=fixture.origin+'/app/'+app.id;
      const response=await fetch(url,{headers:{'x-fixture-role':'recipient'},signal:AbortSignal.timeout(5000)});
      return {appId:app.id,url,http:response.status,data:await response.json().catch(()=>null)};
    }));
    await Promise.all([closeLocal(server),fixture.close()]);
  }
  return result;
}

const selected=dataset.cases.filter(item=>!activeCases || activeCases.has(item.case_id));
const jobs=selected.values();
async function worker() {
  for (const item of jobs) {
    const id=item.case_id;
    console.log('START',id);
    const result=await execute(item).catch(error=>({
      id,title:item.title,split:item.split,level:item.level,terminal:item.expected_terminal,
      execution:'BLOCKED',reason:clean(error.message),turns:[],steps:[],
    }));
    writeFileSync(resolve(output,id+'.json'),JSON.stringify(result,null,2)+'\n');
    console.log('DONE',id,result.execution,result.turns.map(turn=>turn.record?.status ?? turn.http).join('/'),result.error??result.reason??'');
  }
}
writeFileSync(resolve(output,'batch.json'),JSON.stringify({dataset:dataset.version,model:initialConfig.model.id,promptVersion:initialConfig.promptVersion,
  mode:'real-configured-model-local-mcp-fixture',startedAt:new Date().toISOString(),cases:selected.map(item=>item.case_id)},null,2)+'\n');
console.log('BATCH',output);
await Promise.all(Array.from({length:3},worker));
