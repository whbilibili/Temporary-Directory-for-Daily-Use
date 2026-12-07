import { readFileSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { readGoldenSeeds } from './dataset.mjs';
import { checkProcurement } from './procurement-validator.mjs';

const [dir,output]=process.argv.slice(2);
if(!output) throw Error('用法：score-procurement.mjs <MODIFY-003 build 目录> <结果 JSON>');
const read=name=>JSON.parse(readFileSync(join(dir,name),'utf8'));
const seed=readGoldenSeeds().get('MODIFY-003');
const fixture=JSON.parse(readFileSync(new URL('./fixtures/modify-003-procurement.json',import.meta.url),'utf8'));
const report=read('report.json'),session=read('session.json'),input=read('input.json');
const target=report.initialBaseId;
if(report.caseId!==seed.case_id||report.mode!=='live'||report.action!=='build'||input.prompt!==seed.user_input||
  report.sessionId!==session.id||!target||session.baseId!==target) throw Error('运行与目标用例、实际会话或应用不符。');
const state=name=>{
  const snapshot=read(name);
  if(snapshot.workspaceId!==report.workspaceId) throw Error('快照与评测空间不符。');
  return snapshot.bases.find(base=>base.id===target)?.data;
};
const checks=checkProcurement(state('before.json'),state('after.json'),fixture);
const assertions=seed.assertions.map(criterion=>{
  const result=checks[criterion.assertion_id.split('-').at(-1)];
  return {...criterion,score:result?.value===true?2:result?.value===false?0:'U',evidence:result?.evidence};
});
const verdict=assertions.some(criterion=>criterion.score===0)?'FAIL':
  assertions.some(criterion=>criterion.score==='U')?'U':'PASS';
writeFileSync(output,JSON.stringify({case_id:seed.case_id,run_id:report.attempt,verdict,assertions},null,2)+'\n',{flag:'wx'});
console.log(verdict);
