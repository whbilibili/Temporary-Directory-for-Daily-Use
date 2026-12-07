import {readFileSync,writeFileSync} from 'node:fs';
import {join,dirname,relative} from 'node:path';
import {isDeepStrictEqual} from 'node:util';
import {readBaseline} from '../../baseline-config.mjs';
import {readGoldenSeeds} from '../../dataset.mjs';

const [controlManifest,candidateManifest,controlResults,candidateResults,output]=process.argv.slice(2);
if(!output) throw Error('用法：compare.mjs <对照清单> <候选清单> <对照评分> <候选评分> <输出 JSON>');
const read=file=>JSON.parse(readFileSync(file,'utf8'));
const [control,candidate]=[controlManifest,candidateManifest].map(readBaseline);
const tests=['INTENT-003','PLAN-001'];
const changed=(left,right)=>[...new Set([...Object.keys(left),...Object.keys(right)])]
  .filter(key=>!isDeepStrictEqual(left[key],right[key]));
const localChanges=changed(control.local,candidate.local);
const skillChanges=changed(control.local.skill,candidate.local.skill);
if(!isDeepStrictEqual(localChanges,['skill'])||!isDeepStrictEqual(skillChanges,['skills/abs-app-builder/workflows/plan.md'])||
  !isDeepStrictEqual(control.environments,candidate.environments)||!isDeepStrictEqual(control.cases,candidate.cases)) {
  throw Error('对照组与候选组的差异超出了预设的 Plan 工作流。');
}
const seeds=readGoldenSeeds();
function observation(path,manifest,id) {
  const result=read(path);
  if(result.baselineId!==manifest.baselineId) throw Error('运行报告与冻结清单不一致。');
  const caseResult=result.rows.find(item=>item.case_id===id);
  if(caseResult?.attempts.length!==1) throw Error('每组须使用预设的一次运行。');
  const trial=caseResult.attempts[0];
  const rated=result.runs.find(run=>run.run_id===trial.run_id);
  const report=read(join(trial.directory,'report.json'));
  const input=read(join(trial.directory,'input.json'));
  if(report.caseId!==id||report.baseline?.id!==manifest.baselineId||input.prompt!==seeds.get(id).user_input) {
    throw Error('实验用例与真实输入不匹配。');
  }
  const events=readFileSync(join(trial.directory,'events.jsonl'),'utf8').split('\n').filter(Boolean).map(line=>JSON.parse(line));
  const usage=events.filter(event=>event.type==='model'&&event.phase==='response').map(event=>event.usage);
  const tokens=usage.length&&usage.every(item=>Number.isFinite(item?.total_tokens))?
    usage.reduce((total,item)=>total+item.total_tokens,0):null;
  return {
    runId:trial.run_id,validity:trial.validity,runtimeStatus:trial.runtimeStatus,verdict:rated?.planning??'U',
    firstPlanProduced:trial.firstPlanProduced,scriptedClarifications:events.filter(event=>event.type==='scripted_user_response').length,
    validationErrors:events.filter(event=>event.type==='recovery'&&event.phase==='plan_validation').map(event=>event.error),
    agentWrites:trial.writes.length,elapsedMs:report.measurements?.elapsedMs,tokens,actualCost:null,
    failedCriteria:trial.assertions.filter(rule=>rule.score===0).map(rule=>rule.assertion_id),
    evidence:relative(dirname(output),join(trial.directory,'report.json')),
  };
}
const differs=(before,after)=>Number.isFinite(before)&&Number.isFinite(after)?after-before:null;
const cases=tests.map(id=>{
  const before=observation(controlResults,control,id),after=observation(candidateResults,candidate,id);
  return {caseId:id,control:before,candidate:after,delta:{elapsedMs:differs(before.elapsedMs,after.elapsedMs),
    tokens:differs(before.tokens,after.tokens)}};
});
const result={experimentId:'PLAN-FIELD-REF-01',changedVariable:skillChanges[0],
  controlId:control.baselineId,candidateId:candidate.baselineId,scope:'read_only_paired_experiment',cases,
  decision:'candidate_only_pending_business_and_regression_evidence'};
writeFileSync(output,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(cases.map(row=>({case:row.caseId,control:row.control.verdict,candidate:row.candidate.verdict,
  controlFirstPlan:row.control.firstPlanProduced,candidateFirstPlan:row.candidate.firstPlanProduced,delta:row.delta}))));
