import { createHash, randomUUID } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { z } from 'zod';
import { all, credentialFree, fail, get, put } from './desk-storage.mjs';

export const digest=value=>createHash('sha256').update(JSON.stringify(value)).digest('hex');
const now=()=>new Date().toISOString();
const readCases=name=>readFileSync(new URL('../evaluation/datasets/'+name+'.jsonl',import.meta.url),'utf8').trim().split('\n').map(line=>JSON.parse(line));
const builtIns=Object.fromEntries([
  ['golden-seeds','黄金种子','原始 25 条黄金种子。','golden_seeds'],
  ['development-candidates','开发候选','开发副本已选取的原格式候选。','development-candidates-v1'],
].map(([id,name,purpose,file])=>{
  const cases=readCases(file);
  return [id,{id,name,purpose,current:'v1',versions:[{id:'v1',frozen:true,cases,sha:digest(cases),origin:file}]}];
}));
const text=(n)=>z.string().trim().max(n);
const assertion=z.object({assertion_id:text(100).min(1),importance:z.enum(['critical','general','redline']),description:text(2000).min(1)}).passthrough();
const fixtureField=z.object({title:text(100).min(1),type:text(40).min(1),options:z.record(z.string(),z.unknown()).optional()}).strict();
const fixtureTable=z.object({title:text(100).min(1),fields:z.array(fixtureField).min(1).max(30),
  records:z.array(z.record(z.string(),z.union([z.string(),z.number(),z.boolean(),z.null()]))).max(50).default([])}).strict();
const fixture=z.object({
  baseId:text(160).optional(),description:text(3000).optional(),requires:text(2000).optional(),
  mock:z.object({title:text(100).min(1),tables:z.array(fixtureTable).min(1).max(10)}).strict().optional(),
}).strict();
const caseEdit=z.object({
  case_name:text(150).min(1),user_input:text(4500).min(1),conversation_context:z.array(text(4500).min(1)).max(10),
  evaluation_mode:z.enum(['plan','e2e']),environment:fixture.or(z.record(z.string(),z.unknown())),
  allowed_operations:z.array(z.enum(['read','write'])).max(2).refine(v=>v.includes('read'),'需允许 Agent 读取工作空间。'),
  expected_final_state:z.record(z.string(),z.unknown()),assertions:z.array(assertion).max(30),
  capability_tags:z.array(text(80).min(1)).max(20),source:z.record(z.string(),z.unknown()),
}).strict();
const summary=(item)=>({id:item.id,name:item.name,purpose:item.purpose,current:item.current,
  frozen:item.versions.find(v=>v.id===item.current).frozen,count:item.versions.find(v=>v.id===item.current).cases.length});
const caseSummary=c=>({id:c.case_id,name:c.case_name,version:c.case_version,tags:c.capability_tags??[],type:c.evaluation_mode});

export function datasetList() {
  return [...Object.values(builtIns),...all('datasets')].map(summary);
}
export function dataset(id) {
  return Object.hasOwn(builtIns,id)?builtIns[id]:get('datasets',id);
}
export function datasetVersion(item,id) {
  return item.versions.find(v=>v.id===(id??item.current))??fail('数据集版本不存在。',404);
}
export function datasetDetail(item,versionId) {
  const version=datasetVersion(item,versionId);
  return {...summary(item),version:{...version,cases:version.cases.map(caseSummary)},
    versions:item.versions.map(({cases,...other})=>({...other,count:cases.length}))};
}
const persist=item=>put('datasets',item.id,item,{trusted:true});
function revision(cases,from) {
  return {id:randomUUID(),at:now(),frozen:false,from,cases,sha:digest(cases)};
}
function versionGuard(item,expected) {
  if(item.current!==expected) fail('数据集已经更新，请刷新后重试。',409);
  return datasetVersion(item);
}
export function createDataset(body) {
  const {name,purpose}=credentialFree(z.object({name:text(100).min(1),purpose:text(500)}).strict().parse(body));
  const version=revision([]);
  return datasetDetail(persist({id:randomUUID(),name,purpose,current:version.id,versions:[version]}),version.id);
}
export function getCase(version,id) {
  return version.cases.find(c=>c.case_id===id)??fail('用例不存在。',404);
}
export function changeCases(item,expected,body,id) {
  const previous=versionGuard(item,expected);
  if(previous.frozen) fail('该版本已冻结，请先派生。',409);
  const fields=credentialFree(caseEdit.parse(body));
  const old=id?getCase(previous,id):null;
  const fresh={...old,...fields,case_id:id??'OPS-'+randomUUID(),case_version:randomUUID(),is_golden_seed:false};
  const cases=old?previous.cases.map(c=>c.case_id===id?fresh:c):[...previous.cases,fresh];
  const next=revision(cases,previous.id);
  persist({...item,current:next.id,versions:[next,...item.versions]});
  return {case:fresh,versionId:next.id};
}
export function freezeDataset(item,expected) {
  const version=versionGuard(item,expected);
  if(version.frozen) return datasetDetail(item);
  const frozen={...version,frozen:true,frozenAt:now()};
  return datasetDetail(persist({...item,versions:item.versions.map(v=>v.id===version.id?frozen:v)}));
}
export function deriveDataset(item,id) {
  const previous=datasetVersion(item,id);
  const next=revision(previous.cases,previous.id);
  if(Object.hasOwn(builtIns,item.id)) return datasetDetail(persist({id:randomUUID(),name:item.name+' · 派生',
    purpose:item.purpose,current:next.id,versions:[next],origin:{id:item.id,version:previous.id}}));
  return datasetDetail(persist({...item,current:next.id,versions:[next,...item.versions]}));
}
export function caseOperations(item) {
  return item.allowed_operations??(item.evaluation_mode==='plan'?['read']:['read','write']);
}
export function mockFixture(item) {
  const candidate=item.environment?.mock;
  return candidate?fixture.shape.mock.parse(candidate):undefined;
}
