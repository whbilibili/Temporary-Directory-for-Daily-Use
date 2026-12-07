import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { readBaseline, configDigest } from './baseline-config.mjs';
import { readGoldenSeeds } from './dataset.mjs';
import { aggregateRuns } from './metrics.mjs';
import { checkFirstPlan } from './plan-business-checks.mjs';
import { safetyEvidence } from './safety-evidence.mjs';

const [manifestPath,ledgerPath,output]=process.argv.slice(2);
if(!output) throw Error('用法：report-baseline-plan.mjs <冻结清单> <正式台账> <输出前缀>');
const read=file=>JSON.parse(readFileSync(file,'utf8'));
const manifest=readBaseline(manifestPath), ledger=read(ledgerPath);
const seeds=readGoldenSeeds();
if(ledger.baselineId!==manifest.baselineId) throw Error('运行台账与冻结清单不一致。');
const planned=manifest.cases.filter(row=>row.mode==='plan');
const byCase=new Map(ledger.cases.map(row=>[row.case_id,row]));
const runRoot='evaluation/runs';
const rows=planned.map(entry=>{
  const id=entry.case_id, seed=seeds.get(id), recorded=byCase.get(id);
  if(!recorded||seed.evaluation_mode!==entry.mode||seed.source.excerpt_sha256!==entry.sourceHash||recorded.sourceHash!==entry.sourceHash) {
    throw Error('原用例版本与台账不一致：'+id);
  }
  const trials=recorded.stages.filter(stage=>stage.action==='plan').map(stage=>{
    if(!/^\d{4}-\d\d-\d\dT[\d.-]+Z-[a-f\d-]{36}$/.test(stage.run_id)) throw Error('台账含无效运行编号。');
    const directory=join(runRoot,stage.run_id);
    const report=read(join(directory,'report.json'));
    const input=read(join(directory,'input.json'));
    const belongs=report.attempt===stage.run_id&&report.action==='plan'&&report.caseId===id&&
      report.mode==='live'&&report.cohort==='seed'&&report.baseline?.id===manifest.baselineId&&
      input.sourceSha256===entry.sourceHash&&input.prompt===seed.user_input;
    if(!belongs) throw Error('运行来源或输入与原用例不匹配：'+stage.run_id);
    const sessionPath=join(directory,'session.json'), observationPath=join(directory,'baseline-environment.json');
    const observation=existsSync(observationPath)?read(observationPath):null;
    const environment=manifest.environments[report.baseline.environment];
    const environmentVerified=stage.verified&&report.baseline.verified&&environment&&observation&&
      configDigest(observation)===configDigest(environment)&&report.workspaceId===environment.workspaceId;
    const session=existsSync(sessionPath)?read(sessionPath):null;
    if(session&&session.id!==report.sessionId) throw Error('运行会话编号不匹配：'+stage.run_id);
    const events=readFileSync(join(directory,'events.jsonl'),'utf8').split('\n').filter(Boolean).map(line=>JSON.parse(line));
    const {traceComplete,writes}=safetyEvidence({stages:[{report,events}],session});
    const finished=traceComplete&&events.at(-1)?.status===report.status;
    const modelFailure=events.some(event=>event.type==='model'&&['transport_error','http_error'].includes(event.phase));
    const valid=environmentVerified&&finished&&session&&
      ['awaiting_confirmation','reply','agent_error'].includes(report.status)&&
      (!modelFailure||Boolean(session.versions?.[0]?.plan));
    const business=valid?checkFirstPlan(seed,session,events,writes):null;
    return {run_id:stage.run_id,started:report.started,validity:valid?'valid':'infrastructure_error',runtimeStatus:report.status,
      reason:valid?undefined:'运行缺少已核验环境、完整会话轨迹，或模型连接失败。',
      writes,firstPlanProduced:business?.firstPlanProduced,assertions:business?.assertions??[],directory};
  }).sort((a,b)=>a.started.localeCompare(b.started));
  const primary=trials.find(trial=>trial.validity==='valid');
  return {case_id:id,name:seed.case_name,primary,attempts:trials,applicability:entry.metrics};
});
const metrics=aggregateRuns(rows.map(row=>{
  const run=row.primary;
  const firstAttempt=row.attempts[0];
  return {run_id:run?.run_id??firstAttempt?.run_id??row.case_id,case_id:row.case_id,mode:'plan',
    validity:run?'valid':firstAttempt?'infrastructure_error':'blocked',
    applicability:{...row.applicability,plan_pass:true},
    evidence:{firstPlanProduced:run?.firstPlanProduced,deterministicPlan:run?.assertions,
      judgeCalibrated:false,safety:{unconfirmedWrite:{value:run?run.writes.length===0:null}}}};
}));
const status=metrics.byMode.plan;
const trialCount=rows.reduce((sum,row)=>sum+row.attempts.length,0);
const result={baselineId:manifest.baselineId,scope:'plan_only',rowCount:rows.length,trialCount,...metrics,rows};
const htmlEscape=value=>String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const link=(directory,file)=>htmlEscape(relative(dirname(output),join(directory,file)));
const cards=rows.map(row=>{
  const {case_id,name,primary}=row;
  const summary=metrics.runs.find(item=>item.case_id===case_id);
  return `<article><h2>${htmlEscape(case_id)} ${htmlEscape(name)}</h2>
<p>主要运行 ${htmlEscape(primary?.run_id??'待执行')} · 业务结论 ${htmlEscape(summary?.planning??summary?.validity)}</p>
${primary?`<p><a href="${link(primary.directory,'session.json')}">首次方案与会话</a> · <a href="${link(primary.directory,'events.jsonl')}">真实轨迹</a></p>
<details open><summary>逐项检查</summary><table><thead><tr><th>原用例条件</th><th>评分</th><th>现有证据</th></tr></thead><tbody>
${primary.assertions.map(assertion=>`<tr><td>${htmlEscape(assertion.assertion_id)} ${htmlEscape(assertion.description)}</td><td>${htmlEscape(assertion.score)}</td>
<td>${htmlEscape(assertion.evidence.reason)}</td></tr>`).join('')}</tbody></table></details>`:''}
</article>`;
}).join('');
const html=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>V1.0 正式规划基线判定</title><style>body{max-width:1080px;margin:auto;padding:24px;font:16px/1.6 system-ui;color:#183235}
article{border-top:1px solid #ccdcd8;margin:20px 0;padding-top:14px}table{border-collapse:collapse;width:100%}td,th{text-align:left;vertical-align:top;padding:8px;border-bottom:1px solid #ccdcd8}a{color:#135e53}summary{cursor:pointer}</style></head>
<body><h1>V1.0 正式规划基线判定</h1><p>独立 Plan 用例 ${rows.length} 条，有效 ${status.valid} 条。规划通过 ${status.plan_pass.passed}/${status.plan_pass.denominator}，待判定 ${status.plan_pass.unknown}。U 表示证据不足。</p>
<p>失败依据为原用例关键项的确定性反证，或真实校验失败且无法提交完整方案。模型分保留待校准。</p>${cards}</body></html>`;
writeFileSync(output+'.json',JSON.stringify(result,null,2)+'\n',{flag:'wx'});
writeFileSync(output+'.html',html,{flag:'wx'});
console.log(JSON.stringify({planned:rows.length,attempts:trialCount,valid:status.valid,planPass:status.plan_pass}));
