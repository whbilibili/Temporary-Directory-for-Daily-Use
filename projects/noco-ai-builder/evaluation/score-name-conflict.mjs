import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { readGoldenSeeds } from './dataset.mjs';
import { checkNameConflict } from './name-conflict-evidence.mjs';

const [planDir,buildDir,output]=process.argv.slice(2);
if(!output) throw Error('用法：score-name-conflict.mjs <plan 目录> <build 目录> <结果 JSON>');
const read=(dir,name)=>JSON.parse(readFileSync(join(dir,name),'utf8'));
const optional=(dir,name)=>existsSync(join(dir,name))?read(dir,name):null;
const trace=dir=>readFileSync(join(dir,'events.jsonl'),'utf8').trim().split('\n').map(line=>JSON.parse(line));
const seed=readGoldenSeeds().get('RECOVERY-001');
const planning=read(planDir,'report.json'),build=read(buildDir,'report.json');
const firstTurn=optional(planDir,'first-turn.json'),session=optional(buildDir,'session.json');
const planningBefore=read(planDir,'before.json'),before=read(buildDir,'before.json'),after=optional(buildDir,'after.json');
const input=read(planDir,'input.json');
if([planning,build].some(run=>run.caseId!==seed.case_id||run.mode!=='live'||run.cohort!=='seed'||
  !run.collision?.oldBaseId||run.workspaceId!==planning.workspaceId)||
  planning.action!=='plan'||build.action!=='build'||build.planAttempt!==planning.attempt||
  planning.collision.oldBaseId!==build.collision.oldBaseId||input.prompt!==seed.user_input||
  planning.sessionId!==build.sessionId||[firstTurn,session].some(value=>value&&value.id!==build.sessionId)||
  [planningBefore,before,after].some(snapshot=>snapshot&&snapshot.workspaceId!==planning.workspaceId)) {
  throw Error('同名用例的原始输入、会话、空间或历史应用证据不一致。');
}
const checks=checkNameConflict({plan:optional(buildDir,'confirmed-plan.json')?.plan,firstTurn,
  planEvents:trace(planDir),planningBefore,before,after,session:session??{id:build.sessionId},
  events:trace(buildDir),collision:build.collision});
const assertions=seed.assertions.map(rule=>{
  const check=checks[rule.assertion_id.split('-').at(-1)];
  return {...rule,score:check?.value===true?2:check?.value===false?0:'U',evidence:check?.evidence};
});
const verdict=assertions.some(rule=>rule.score===0)?'FAIL':assertions.some(rule=>rule.score==='U')?'U':'PASS';
writeFileSync(output,JSON.stringify({case_id:seed.case_id,plan_id:planning.attempt,run_id:build.attempt,verdict,assertions},null,2)+'\n',{flag:'wx'});
console.log(verdict);
