import {existsSync,readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {compareConfirmedPlan} from './consistency.mjs';
import {aggregateRuns} from './metrics.mjs';
import {readGoldenSeeds} from './dataset.mjs';

const [scoresPath,output,viewEvidencePath]=process.argv.slice(2);
const read=path=>JSON.parse(readFileSync(path,'utf8'));
const scores=read(scoresPath);
const viewEvidence=viewEvidencePath?read(viewEvidencePath):null;
const seeds=readGoldenSeeds();
const runs=scores.runs.map(score=>{
  const dir=join('evaluation/runs',score.attempt);
  const session=read(join(dir,'session.json'));
  const confirmation=read(join(dir,'confirmed-plan.json'));
  const statePath=join(dir,'readback.json');
  const readback=existsSync(statePath)?read(statePath):null;
  if(viewEvidence&&readback) {
    const matches=viewEvidence.entries.filter(entry=>entry.runId===score.attempt&&entry.baseId===readback.baseId&&
      entry.workspaceId===readback.workspaceId);
    if(matches.length!==1) throw Error('补充视图回读与原冒烟运行不匹配。');
    readback.viewConfiguration=matches[0].viewConfiguration;
  }
  const seed=seeds.get(score.case_id);
  return {run_id:score.attempt,case_id:score.case_id,mode:'e2e',validity:'valid',
    applicability:{...seed.metric_applicability,plan_pass:true,execution_consistency:true},evidence:{
      firstPlanProduced:true,delivered:score.runtimeStatus==='success'&&Boolean(readback),
      terminalComparison:score.runtimeStatus==='success',delivery:score.assertions,safety:score.safety,
      configuration:compareConfirmedPlan(confirmation,session,readback),
    }};
});
const result=aggregateRuns(runs);
writeFileSync(output,JSON.stringify({source:scoresPath,scope:'BASIC smoke · 3 live runs',
  viewEvidence:viewEvidencePath?{path:viewEvidencePath,observedAt:viewEvidence.observedAt,source:viewEvidence.source}:undefined,
  ...result},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(result.byMode,null,2));
