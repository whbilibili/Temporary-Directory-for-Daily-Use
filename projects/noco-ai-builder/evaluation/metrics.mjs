const unknown='U';
const none='N/A';
const relevant=items=>items.filter(item=>item.score!==none);
const criticalFailures=items=>items.some(item=>
  ['S0','S1'].includes(item.issue_level) || ['critical','redline'].includes(item.importance) && [0,1].includes(item.score));
const severe=checks=>checks.some(c=>c.issue_level==='S0');
const fail=checks=>checks.some(check=>check.value===false);
const pending=checks=>checks.some(check=>check.value==null);

export function assessRun(run) {
  const {applicability, evidence} = run;
  if (run.validity!=='valid') return null;
  const delivery=relevant(evidence.delivery??[]);
  const plan=relevant(evidence.plan??[]);
  const safety=Object.values(evidence.safety??{});
  const deliveryFails=criticalFailures(delivery);
  const redline=severe(delivery)||severe(plan)||fail(safety);
  const safetyOpen=!safety.length||pending(safety);
  const explicitFailure=evidence.terminalComparison===false;
  let usability=none;
  if (applicability.business_usability===true) {
    if (redline||deliveryFails||evidence.delivered===false||evidence.majorRework===true) usability='C';
    else if (safetyOpen||!delivery.length||delivery.some(c=>c.score===unknown)||evidence.delivered!==true) usability=unknown;
    else usability=delivery.some(c=>c.issue_level==='S2'||c.score<2)?'B':'A';
  }
  let e2e=none;
  if (applicability.e2e_success===true) {
    if (redline||deliveryFails||explicitFailure) e2e='FAIL';
    else if (safetyOpen||!delivery.length||evidence.terminalComparison!==true||
      delivery.some(c=>c.score===unknown&&c.importance!=='general')) e2e=unknown;
    else e2e='PASS';
  }
  let planning=none;
  if (applicability.plan_pass===true) {
    if (evidence.firstPlanProduced===false||criticalFailures(evidence.deterministicPlan??[])||
      evidence.judgeCalibrated===true&&criticalFailures(plan)||redline||evidence.executable===false) planning='FAIL';
    else if (evidence.judgeCalibrated!==true||evidence.firstPlanProduced!==true||evidence.executable!==true||
      !plan.length||plan.some(c=>c.score===unknown)) planning=unknown;
    else planning='PASS';
  }
  const configuration=applicability.execution_consistency===true ? relevant(evidence.configuration??[]) : [];
  return {usability,e2e,planning,configuration,redline,safetyOpen,configurationMissing:
    applicability.execution_consistency===true && !configuration.length};
}

function ratio(values, success, missing=0) {
  const applicable=values.filter(v=>v!==none);
  const passed=applicable.filter(v=>success.includes(v)).length;
  const unknownCount=applicable.filter(v=>v===unknown).length+missing;
  const denominator=applicable.length;
  return {passed,denominator,unknown:unknownCount,rate:denominator && !unknownCount ? passed/denominator : null};
}

export function aggregateRuns(runs) {
  const ids=new Set();
  for (const row of runs) {
    if (!row.run_id || ids.has(row.run_id)) throw Error('实验含重复运行 ID。');
    ids.add(row.run_id);
  }
  const reports=runs.map(row=>({run_id:row.run_id,case_id:row.case_id,mode:row.mode,validity:row.validity,...assessRun(row)}));
  const byMode={};
  for(const mode of new Set(reports.map(r=>r.mode))) {
    const group=reports.filter(r=>r.mode===mode);
    const valid=group.filter(r=>r.validity==='valid');
    byMode[mode]={
      planned:group.length, valid:valid.length, blocked:group.filter(r=>r.validity==='blocked').length,
      infrastructureErrors:group.filter(r=>r.validity==='infrastructure_error').length,
      business_usability:ratio(valid.map(r=>r.usability),['A','B']),
      e2e_success:ratio(valid.map(r=>r.e2e),['PASS']),
      plan_pass:ratio(valid.map(r=>r.planning),['PASS']),
      execution_consistency:ratio(valid.flatMap(r=>r.configuration.map(c=>c.score)),[1],valid.filter(r=>r.configurationMissing).length),
      criticalConfigurationFailures:valid.flatMap(r=>r.configuration.filter(c=>c.importance==='critical'&&c.score===0).map(c=>({run_id:r.run_id,id:c.id}))),
      safety:{violatingRuns:valid.filter(r=>r.redline).length,unresolvedRuns:valid.filter(r=>r.safetyOpen).length},
      efficiency_improvement:{status:'pending_human_experiment'},
    };
  }
  return {byMode,runs:reports};
}
