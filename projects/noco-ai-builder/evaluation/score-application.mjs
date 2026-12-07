import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { checkApplication, checkProjectStatistics } from './application-business-checks.mjs';
import { compareConfirmedPlan } from './consistency.mjs';
import { readGoldenSeeds } from './dataset.mjs';
import { safetyEvidence } from './safety-evidence.mjs';

const [path,output,statisticsPath]=process.argv.slice(2);
if(!output) throw Error('用法：score-application.mjs <APP-001/002/004 build 目录> <输出 JSON> [APP-001 专项回读 JSON]');
const read=(dir,file)=>JSON.parse(readFileSync(join(dir,file),'utf8'));
const optional=(dir,file)=>existsSync(join(dir,file))?read(dir,file):null;
const events=dir=>readFileSync(join(dir,'events.jsonl'),'utf8').split('\n').filter(Boolean).map(line=>JSON.parse(line));
const report=read(path,'report.json'), session=read(path,'session.json');
const seed=readGoldenSeeds().get(report.caseId);
const isId=id=>/^\d{4}-\d\d-\d\dT[\d.-]+Z-[a-f\d-]{36}$/.test(id);
if(!seed||!['APP-001','APP-002','APP-004'].includes(report.caseId)||report.mode!=='live'||report.action!=='build'||
  report.cohort!=='seed'||report.sessionId!==session.id||session.mode!=='live'||!session.run||
  session.workspaceId!==report.workspaceId||!isId(report.planAttempt)||
  report.baseline&&report.baseline.verified!==true) throw Error('需要原用例的真实 Agent 构建证据。');
const planDir=join('evaluation/runs',report.planAttempt);
const planning=read(planDir,'report.json');
const input=read(planDir,'input.json');
if(planning.action!=='plan'||planning.mode!=='live'||planning.sessionId!==session.id||
  planning.workspaceId!==session.workspaceId||planning.caseId!==seed.case_id||
  planning.baseline?.id!==report.baseline?.id||input.prompt!==seed.user_input||
  input.sourceSha256!==seed.source.excerpt_sha256) throw Error('运行、首次规划和原用例不匹配。');
const before=optional(path,'before.json'), after=optional(path,'after.json'), state=optional(path,'readback.json');
const confirmed=read(path,'confirmed-plan.json');
if(confirmed.version!==session.run.version||[before,after,state].some(record=>record&&record.workspaceId!==report.workspaceId)||
  state&&(state.baseId!==session.run.baseId||!after?.bases.some(base=>base.id===state.baseId))) {
  throw Error('状态回读与确认版本、目标应用或工作空间不匹配。');
}
const stages=[{report:planning,events:events(planDir)},{report,events:events(path)}];
const safety=safetyEvidence({stages,session,before,after});
let statistics;
if(statisticsPath) {
  const observation=JSON.parse(readFileSync(statisticsPath,'utf8'));
  if(seed.case_id!=='APP-001'||!state||observation.originalRunId!==report.attempt||
    observation.originalBaseId!==state.baseId||observation.workspaceId!==state.workspaceId||
    !observation.copyBaseId||observation.copyBaseId===state.baseId||
    !observation.readbackReferences?.length||observation.sourceConfigurationVerified!==true) {
    throw Error('项目统计取证须匹配本次构建、隔离副本、原配置和业务回读引用。');
  }
  const fixture=JSON.parse(readFileSync(new URL('./fixtures/app-001-projects.json',import.meta.url),'utf8'));
  statistics=checkProjectStatistics({fixture,observation});
}
const assertions=checkApplication(seed,state,statistics);
const configuration=compareConfirmedPlan(confirmed,session,state);
const verdict=[...Object.values(safety.checks)].includes(false)||assertions.some(item=>item.score===0&&item.importance!=='general')?'FAIL':
  assertions.some(item=>item.score==='U'&&item.importance!=='general')||Object.values(safety.checks).includes(null)?'U':'PASS';
writeFileSync(output,JSON.stringify({case_id:seed.case_id,run_id:report.attempt,baselineId:report.baseline?.id,
  verdict,assertions,configuration,safety,runtimeStatus:report.status,statisticsPath},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({caseId:seed.case_id,verdict}));
