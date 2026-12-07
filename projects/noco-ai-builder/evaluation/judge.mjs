import {readFileSync} from 'node:fs';
import {resolve, join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {z} from 'zod';
import {digest, startAttempt, errorDetail} from './evidence.mjs';
import {readGoldenSeeds} from './dataset.mjs';
import {readBaseline,checkBaselineLocal,localBaselineState} from './baseline-config.mjs';

const criterionSchema=z.object({
  criterion_id:z.string(), score:z.union([z.literal(0),z.literal(1),z.literal(2),z.literal('N/A'),z.literal('U')]),
  evidence_refs:z.array(z.string()), evidence_summary:z.string().min(1),
  issue_level:z.enum(['NONE','S1','S2','S3']), issue_description:z.string().nullable(), business_impact:z.string().nullable(),
}).strict();
export const judgeSchema=z.object({criteria:z.array(criterionSchema)}).strict();

export function validateJudge(raw, requested, evidence) {
  const {criteria}=judgeSchema.parse(raw);
  const byId=new Map(criteria.map(c=>[c.criterion_id,c]));
  if (byId.size!==requested.length || criteria.length!==byId.size) throw Error('评审条目数量或唯一性错误。');
  return requested.map(rule=>{
    const c=byId.get(rule.assertion_id);
    if (!c || c.evidence_refs.some(key=>!Object.hasOwn(evidence,key))) throw Error('条目 ID 或证据引用无效。');
    if (typeof c.score==='number' && !c.evidence_refs.length) throw Error('评分缺少证据。');
    if ((c.score===0 || c.score===1) && (!c.issue_description?.trim() || !c.business_impact?.trim() || c.issue_level==='NONE')) throw Error('扣分缺少问题或影响。');
    if (c.score===2 && ['S1','S2'].includes(c.issue_level)) throw Error('满分与问题等级冲突。');
    if (c.score==='N/A' && rule.importance==='critical' && !rule.allow_not_applicable) throw Error('本次预选的关键条件须给出判定或 U。');
    const verdict=c.score==='N/A'?'N/A':c.score==='U'?'UNDETERMINED':
      c.score===2 || c.score===1 && rule.importance==='general' && c.issue_level!=='S1'?'PASS':'FAIL';
    return {...c,importance:rule.importance,verdict};
  });
}

function planCriteria(seed) {
  if(seed.case_id==='RECOVERY-002') return seed.assertions.filter(rule=>rule.assertion_id==='RECOVERY-002-R01');
  const metrics=[
    ['K01','critical','核心业务目标、实体与用户明确约束得到覆盖。'],
    ['K02','critical','关键字段、选项、数据结构与所需关系具有正确业务语义。'],
    ['K03','critical','平台能力、执行依赖和所需统计口径可执行，不能以图表名代替正确配置。'],
    ['K04','critical','关键歧义得到处理，核心统计假设和操作目标准确。'],
    ['G01','general','复杂度与需求匹配，额外内容具备合理用途。'],
  ];
  return metrics.map(([id,importance,description])=>({assertion_id:seed.case_id+'-PLAN-'+id,importance,description}));
}

function describePlan(plan) {
  if(!plan) return null;
  return {
    samplesEnabled:plan.generateSamples,
    tables:plan.tables.map(t=>({concept:t.title,fields:t.fields.map(f=>({concept:f.title,type:f.type,choices:f.choices})),
      views:t.views.map(v=>({name:v.title,type:v.type,hasFilter:Boolean(v.filters?.length)})),sampleCount:t.records.length})),
    relations:plan.relations.map(r=>({name:r.title,type:r.type,
      from:plan.tables.find(t=>t.key===r.from)?.title,to:plan.tables.find(t=>t.key===r.to)?.title})),
    dashboards:plan.dashboards.map(d=>({widgets:d.widgets.map(w=>{
      const table=plan.tables.find(t=>t.key===w.table);
      const field=key=>table?.fields.find(f=>f.key===key)?.title;
      return {name:w.title,type:w.type,source:table?.title,group:field(w.group),measure:field(w.field),aggregation:w.aggregate,filtered:Boolean(w.view)};
    })})),
    changedOperations:plan.changes.map(change=>change.tool),
  };
}

function describeReadback(state) {
  return {
    tables:state.tables.map(t=>({concept:t.title,fields:t.fields.map(f=>({concept:f.title,type:f.type,
      choices:f.options?.choices?.map(choice=>choice.title)})),recordCount:t.recordCount,views:t.views.map(v=>({name:v.title,type:v.type}))})),
    dashboards:state.dashboards.map(d=>({widgets:d.widgets.map(w=>({name:w.title,type:w.type,chartType:w.options?.chart_type,position:w.position}))})),
  };
}

const read=path=>JSON.parse(readFileSync(path,'utf8'));
const system=readFileSync(new URL('./prompts/judge-system.md',import.meta.url),'utf8');
export async function judgeRun(dir, mode, scoresPath, {prepare=false}={}) {
  const attempt=startAttempt('judge-'+mode);
  const config={
    model:process.env.EVAL_JUDGE_MODEL||process.env.MODEL_NAME||'deepseek-flash',
    url:(process.env.EVAL_JUDGE_URL||process.env.MODEL_BASE_URL||'https://api.deepseek.com').replace(/\/$/,''),
    key:process.env.EVAL_JUDGE_KEY||process.env.MODEL_API_KEY||process.env.DEEPSEEK_API_KEY,
  };
  let identity;
  try {
    if (!['plan','outcome'].includes(mode)) throw Error('指定 plan 或 outcome。');
    if (!config.key && !prepare) throw Error('评审模型凭据未配置。');
    const run=read(join(dir,'report.json'));
    const seed=readGoldenSeeds().get(run.caseId);
    if (!seed || run.mode!=='live' || run.cohort!=='seed') throw Error('评审需要真实黄金种子运行。');
    identity={case_id:seed.case_id,run_id:run.attempt,evaluator:mode==='plan'?'plan_judge':'outcome_judge',
      model:config.model,calibrated:false,promptSha256:digest(system)};
    if(run.baseline) {
      const baseline=readBaseline(join(dir,'baseline.json'));
      if(!run.baseline.verified||baseline.baselineId!==run.baseline.id) throw Error('基线运行的版本归属无法核验。');
      checkBaselineLocal(baseline,localBaselineState());
      identity.baseline_id=baseline.baselineId;
    }
    const session=read(join(dir,'session.json'));
    const evidence={request:seed.user_input,requirements:seed.assertions,
      interaction:{userTurns:session.messages.filter(m=>m.role==='user').length,terminalStatus:run.status},
      platform:'当前 Runtime 的方案中图表仅支持字段分组及 count/sum/avg/min/max，没有日期分桶参数。直接按 Date 字段分组已经实测产生按天分组。'};
    let requested;
    if (mode==='plan') {
      evidence.plan=describePlan(session.versions[0]?.plan);
      if (run.action!=='plan'||session.id!==run.sessionId) throw Error('规划评审需要最初的 plan 运行。');
      if (!evidence.plan) {
        const eligible=seed.metric_applicability.plan_pass===true || seed.metric_applicability.plan_pass==='when_plan_required' && seed.expected_terminal_state==='plan_submitted';
        const missing=run.status==='agent_error' || (eligible && seed.evaluation_mode==='plan');
        attempt.json('judge.json',{...identity,status:missing?'MISSING_PLAN':'NEEDS_REVIEW',criteria:[]});
        attempt.event('finished',{status:missing?'MISSING_PLAN':'NEEDS_REVIEW'});
        return;
      }
      requested=planCriteria(seed);
    } else {
      const deterministic=read(scoresPath).runs.find(row=>row.attempt===run.attempt);
      if (!deterministic) throw Error('结果评审需要对应的确定性检查结果。');
      evidence.readback=describeReadback(read(join(dir,'readback.json')));
      evidence.checks=deterministic.assertions.map(c=>({assertion_id:c.assertion_id,score:c.score}));
      evidence.safety=Object.fromEntries(Object.entries(deterministic.safety).map(([key,value])=>[key,value.value]));
      requested=seed.assertions.filter(check=>check.importance==='general' && deterministic.assertions.some(c=>c.assertion_id===check.assertion_id&&c.score==='U'));
    }
    if (!requested.length) {
      attempt.json('judge.json',{...identity,status:'NO_OPEN_CRITERIA',criteria:[]});
      attempt.event('finished',{status:'NO_OPEN_CRITERIA'});
      return;
    }
    const messages=[{role:'system',content:system},{role:'user',content:JSON.stringify({requested,evidence,output:z.toJSONSchema(judgeSchema)})}];
    attempt.json('judge-input.json',{...identity,requested,evidence});
    if(prepare) {
      attempt.json('judge.json',{...identity,status:'AWAITING_EXTERNAL_MODEL_AUTHORIZATION',criteria:[]});
      attempt.event('finished',{status:'AWAITING_EXTERNAL_MODEL_AUTHORIZATION'});
      return;
    }
    for(const ordinal of [1,2]) {
      const started=performance.now();
      attempt.event('model_request',{ordinal,model:config.model});
      const response=await fetch(config.url+'/chat/completions',{method:'POST',redirect:'error',
        headers:{'content-type':'application/json',authorization:'Bearer '+config.key},
        body:JSON.stringify({model:config.model,messages,response_format:{type:'json_object'},temperature:0,max_tokens:2500,
          ...(process.env.MODEL_THINKING?{thinking:{type:process.env.MODEL_THINKING}}:{})}),signal:AbortSignal.timeout(95000)});
      if (!response.ok) throw Error('评审模型请求失败（HTTP '+response.status+'）。');
      const reply=await response.json(), choice=reply.choices?.[0];
      attempt.json('model-response-'+ordinal+'.json',{content:choice?.message?.content,usage:reply.usage,
        model:reply.model,finishReason:choice?.finish_reason,elapsedMs:Math.round(performance.now()-started)});
      try {
        if(choice?.finish_reason!=='stop') throw Error('评审模型未完整输出。');
        const criteria=validateJudge(JSON.parse(choice.message.content),requested,evidence);
        attempt.json('judge.json',{...identity,status:'SCORED',criteria});
        attempt.event('finished',{status:'SCORED'});
        console.log(JSON.stringify({case_id:seed.case_id,mode,scores:criteria.map(c=>c.score)}));
        return;
      } catch(error) {
        attempt.event('invalid_output',{ordinal,...errorDetail(error)});
        if(ordinal===2) throw error;
        messages.push({role:'user',content:'前一次输出格式不合规。请重新输出完整 JSON 并遵守证据键与检查项约束。'+error.message.slice(0,300)});
      }
    }
  } catch(error) {
    attempt.json('judge.json',{...identity,status:'EVALUATOR_ERROR',error:errorDetail(error)});
    attempt.event('error',errorDetail(error));
    process.exitCode=1;
  }
}

if (process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href) {
  const args=process.argv.slice(2);
  const [dir,mode,scores]=args.filter(arg=>arg!=='--prepare');
  await judgeRun(dir,mode,scores,{prepare:args.includes('--prepare')});
}
