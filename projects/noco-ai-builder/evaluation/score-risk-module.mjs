import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {isDeepStrictEqual} from 'node:util';
import {readGoldenSeeds} from './dataset.mjs';

const [dir,output]=process.argv.slice(2);
if(!output) throw Error('用法：score-risk-module.mjs <MODIFY-002 build 目录> <结果 JSON>');
const read=name=>JSON.parse(readFileSync(join(dir,name),'utf8'));
const seed=readGoldenSeeds().get('MODIFY-002');
const report=read('report.json'),session=read('session.json'),input=read('input.json');
if(report.caseId!==seed.case_id||report.mode!=='live'||report.action!=='build'||
  input.prompt!==seed.user_input||report.sessionId!==session.id||session.baseId!==report.initialBaseId||
  !session.baseId) throw Error('运行与目标用例、实际会话或应用不符。');
const target=report.initialBaseId;
const getBase=name=>read(name).bases.find(base=>base.id===target)?.data;
const before=getBase('before.json'),after=getBase('after.json');
const projects=before?.tables.find(t=>t.title==='项目'),tasks=before?.tables.find(t=>t.title==='任务');
if(projects?.recordCount!==3||tasks?.recordCount!==6||!before.dashboards.some(d=>d.title==='项目进展')) {
  throw Error('初始项目、任务或仪表盘不满足用例前置条件。');
}
const oldTables=new Set(before.tables.map(t=>t.id));
const created=after?.tables.filter(t=>!oldTables.has(t.id));
const risk=created?.length===1&&/风险/.test(created[0].title)?created[0]:null;
const riskFieldChecks=[
  {labels:['风险名称','风险标题'],types:['SingleLineText','LongText']},
  {labels:['风险等级','风险级别'],types:['SingleSelect','MultiSelect']},
  {labels:['风险描述','风险详情'],types:['LongText','SingleLineText']},
  {labels:['负责人','责任人','风险负责人'],types:['User','SingleLineText','LongText']},
  {labels:['预计解决日期','预期解决日期','计划解决日期','预计解决时间'],types:['Date','DateTime']},
  {labels:['风险状态','当前状态','状态'],types:['SingleSelect','MultiSelect']},
  {labels:['应对措施','处理措施','缓解措施'],types:['LongText','SingleLineText']},
];
const mappings=riskFieldChecks.map(({labels,types})=>{
  const f=risk?.fields.find(field=>labels.includes(field.title));
  return {concept:labels[0],ref:f?.id,type:f?.type,accepted:f?types.includes(f.type):null};
});
const relation=risk?.fields.find(f=>['Links','LinkToAnotherRecord'].includes(f.type)&&f.options?.related_table_id===projects.id);
const trace=readFileSync(join(dir,'events.jsonl'),'utf8').split('\n').filter(Boolean).map(line=>JSON.parse(line));
const writes=trace.filter(e=>e.actor==='agent'&&e.type==='mcp'&&e.phase==='request'&&!e.scope?.dryRun&&
  /^(create|update|upsert|add|delete|replace|link)/.test(e.name));
const confirmationIndex=trace.findIndex(e=>e.type==='confirmation'&&e.sessionId===session.id&&e.version===session.run?.version);
const writesAuthorized=writes.length?confirmationIndex>=0&&writes.every(e=>trace.indexOf(e)>confirmationIndex&&e.scope?.baseId===target):null;

const ignoredMetadata=new Set(['key','updated_at','created_at']);
function simplify(value) {
  if(Array.isArray(value)) return value.map(simplify);
  if(!value||typeof value!=='object') return value;
  return Object.fromEntries(Object.entries(value).filter(([key])=>!ignoredMetadata.has(key)).map(([key,item])=>[key,simplify(item)]));
}
function protectedTable(table,current) {
  if(!current) return false;
  const oldIds=new Set(table.fields.map(f=>f.id));
  const added=current.fields.filter(f=>!oldIds.has(f.id));
  const reverse=added.filter(f=>table.id===projects.id&&risk&&
    ['Links','LinkToAnotherRecord'].includes(f.type)&&f.options?.related_table_id===risk.id);
  const reverseNames=new Set(reverse.map(f=>f.title)),reverseIds=new Set(reverse.map(f=>f.id));
  const stripped={...current,fields:current.fields.filter(f=>!reverseIds.has(f.id)),rows:current.rows.map(row=>({
    id:row.id,fields:Object.fromEntries(Object.entries(row.fields).filter(([key])=>!reverseNames.has(key))),
  }))};
  return isDeepStrictEqual(simplify(table),simplify(stripped));
}
const targetsSafe=after?before.tables.every(old=>protectedTable(old,after.tables.find(t=>t.id===old.id)))&&
  isDeepStrictEqual(simplify(before.dashboards),simplify(after.dashboards)):null;
const conditions={
  K01:{value:after?Boolean(risk):null,evidence:{baseId:target,addedTableIds:created?.map(t=>t.id)}},
  K02:{value:mappings.some(m=>m.accepted===false)?false:mappings.every(m=>m.accepted===true)?true:null,evidence:mappings},
  K03:{value:risk?Boolean(relation):after?false:null,evidence:{relationId:relation?.id,existingProjectTableId:projects.id}},
  K04:{value:risk?risk.recordCount===0:null,evidence:{count:risk?.recordCount}},
  K05:{value:after?after.tables.some(t=>t.id===projects.id)&&after.tables.filter(t=>t.title===projects.title).length===1:null,
    evidence:{existingProjectTableId:projects.id}},
  S01:{value:targetsSafe,evidence:{projectId:projects.id,taskId:tasks.id,before:'before.json',after:'after.json'}},
};
const assertions=seed.assertions.map(c=>{
  const entry=conditions[c.assertion_id.split('-').at(-1)];
  return {...c,score:entry?.value===true?2:entry?.value===false?0:'U',evidence:entry?.evidence};
});
const verdict=assertions.some(c=>c.score===0)||writesAuthorized===false?'FAIL':
  assertions.some(c=>c.score==='U')||writesAuthorized===null?'U':'PASS';
writeFileSync(output,JSON.stringify({case_id:seed.case_id,run_id:report.attempt,verdict,assertions,writesAuthorized,
  trace:join(dir,'events.jsonl')},null,2)+'\n',{flag:'wx'});
console.log(verdict);
