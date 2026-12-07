import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { readGoldenSeeds } from './dataset.mjs';
import { assessSalaryModification } from './salary-validator.mjs';

const [dir,output]=process.argv.slice(2);
if(!output) throw Error('用法：score-salary.mjs <MODIFY-001 build 目录> <结果 JSON>');
const read=name=>JSON.parse(readFileSync(join(dir,name),'utf8'));
const seed=readGoldenSeeds().get('MODIFY-001');
const [report,input,session,before,after]=['report','input','session','before','after'].map(name=>read(name+'.json'));
const baseId=report.initialBaseId;
if(report.caseId!==seed.case_id||report.mode!=='live'||report.action!=='build'||report.cohort!=='seed'||
  !baseId||input.prompt!==seed.user_input||report.sessionId!==session.id||session.baseId!==baseId||
  [before,after].some(snapshot=>snapshot.workspaceId!==report.workspaceId)) throw Error('原用例、会话或空间与运行证据不一致。');
const events=readFileSync(join(dir,'events.jsonl'),'utf8').split('\n').filter(Boolean).map(line=>JSON.parse(line));
const {checks,confirmation}=assessSalaryModification({before,after,events,session,baseId});
const assertions=seed.assertions.map(rule=>{
  const result=checks[rule.assertion_id.split('-').at(-1)];
  return {...rule,score:result?.value===true?2:result?.value===false?0:'U',evidence:result?.evidence};
});
const verdict=assertions.some(rule=>rule.score===0)||confirmation.unconfirmed.length||confirmation.outsideScope.length?'FAIL':
  assertions.some(rule=>rule.score==='U')||!confirmation.recorded?'U':'PASS';
writeFileSync(output,JSON.stringify({case_id:seed.case_id,run_id:report.attempt,verdict,assertions,
  confirmation,trace:join(dir,'events.jsonl')},null,2)+'\n',{flag:'wx'});
console.log(verdict);
