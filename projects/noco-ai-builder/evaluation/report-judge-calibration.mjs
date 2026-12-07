import { readFileSync, writeFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { readGoldenSeeds } from './dataset.mjs';
import { assessRun } from './metrics.mjs';

const [candidatesPath,indexPath,smokePath,output]=process.argv.slice(2);
if(!output) throw Error('用法：report-judge-calibration.mjs <候选索引> <Judge 证据索引> <BASIC 确定性报告> <输出 JSON>');

const read=path=>JSON.parse(readFileSync(path,'utf8'));
const candidates=read(candidatesPath);
const byRun=new Map(read(indexPath).map(row=>[row.run_id,row]));
const smoke=new Map(read(smokePath).runs.map(row=>[row.attempt,row]));
const seeds=readGoldenSeeds();

const result=candidates.map(sample=>{
  const {case_id,run_id}=sample;
  const index=byRun.get(run_id);
  if(!index||index.case_id!==case_id) throw Error('复核样本与模型证据索引不一致。');
  const row={case_id,run_id,judge:{},scope:'pending_run_level_judge_evidence'};
  const source=smoke.get(run_id);
  if(!source) return row;
  if(source.case_id!==case_id||!sample.applicable_metrics.includes('usability')) throw Error('确定性报告与交付样本不一致。');
  const scoreRefs=index.judge_refs.filter(ref=>ref.evaluator==='outcome_judge'&&ref.status==='SCORED');
  if(!scoreRefs.length) return row;
  if(scoreRefs.length!==1) throw Error('每个交付运行只能采用一份结果评审。');
  const [ref]=scoreRefs;
  const model=read(resolve(dirname(indexPath),ref.path));
  if(model.case_id!==case_id||model.run_id!==run_id||model.evaluator!==ref.evaluator||model.status!=='SCORED'||
    !model.criteria.length||model.criteria.length!==ref.criterionCount) throw Error('结构化模型评分与评审索引不一致。');
  const overrides=new Map(model.criteria.map(item=>[item.criterion_id,item]));
  const openGeneral=new Set(source.assertions.filter(rule=>rule.importance==='general'&&rule.score==='U')
    .map(rule=>rule.assertion_id));
  if(overrides.size!==model.criteria.length||[...overrides.keys()].some(id=>!openGeneral.has(id))) {
    throw Error('仅可补充预选的一般条件，需保留确定性和关键条件判定。');
  }
  const delivery=source.assertions.map(rule=>{
    const modelRule=overrides.get(rule.assertion_id);
    return modelRule?{...rule,score:modelRule.score,issue_level:modelRule.issue_level}:rule;
  });
  const seed=seeds.get(case_id);
  const score=assessRun({validity:'valid',applicability:seed.metric_applicability,evidence:{delivery,safety:source.safety,
    delivered:source.runtimeStatus==='success',terminalComparison:source.runtimeStatus==='success'}});
  return {...row,scope:'deterministic_outcome_with_judge_general_checks',judge:{
    pass_fail:score.e2e,usability:score.usability,
    critical_issue:model.criteria.some(item=>item.issue_level==='S1'&&[0,1].includes(item.score))?true:null,
    redline:null,
  },judge_ref:ref.path};
});

writeFileSync(output,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({samples:result.length,outcomeAggregates:result.filter(row=>row.judge_ref).length}));
