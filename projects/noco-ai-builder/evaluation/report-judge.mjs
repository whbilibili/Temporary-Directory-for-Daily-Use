import {existsSync,readFileSync,readdirSync,writeFileSync} from 'node:fs';
import {join,dirname,relative} from 'node:path';

const [output,deterministicPath,...runs]=process.argv.slice(2);
if(!output||!deterministicPath||!runs.length) throw Error('用法：report-judge.mjs <输出文件前缀> <BASIC 确定性报告> <评审运行目录>...');
const read=path=>JSON.parse(readFileSync(path,'utf8'));
const deterministic=read(deterministicPath);
const seen=new Set();
const evaluations=runs.map(dir=>{
  const judge=read(join(dir,'judge.json'));
  const source=deterministic.runs.find(row=>row.case_id===judge.case_id);
  const original=judge.evaluator==='plan_judge'?source?.planAttempt:source?.attempt;
  if(!original||original!==judge.run_id||judge.calibrated!==false||
      !['plan_judge','outcome_judge'].includes(judge.evaluator)) throw Error('评审引用与基础冒烟证据不符。');
  const id=judge.case_id+' '+judge.evaluator;
  if(seen.has(id)) throw Error('请明确选择每个用例各评审维度的一次运行。');
  seen.add(id);
  const inputFile=join(dir,'judge-input.json');
  const input=existsSync(inputFile)?read(inputFile):null;
  const responses=readdirSync(dir).filter(name=>/^model-response-\d+\.json$/.test(name)).sort();
  const usage=responses.map(file=>read(join(dir,file)).usage?.total_tokens);
  return {...judge,runDirectory:dir,joinedTo:original,originalCriticalVerdict:source.criticalVerdict,
    submittedCriteria:input?.requested??[],tokens:usage.length&&usage.every(Number.isFinite)?usage.reduce((a,b)=>a+b,0):null,
    modelResponses:responses};
});
const counts={
  eligible:evaluations.filter(j=>j.status!=='NO_OPEN_CRITERIA').length,
  scored:evaluations.filter(j=>j.status==='SCORED').length,
  noOpenCriteria:evaluations.filter(j=>j.status==='NO_OPEN_CRITERIA').length,
  failures:evaluations.filter(j=>j.status==='EVALUATOR_ERROR').length,
  criteria:evaluations.reduce((sum,j)=>sum+j.criteria.length,0),
  observedTokens:evaluations.reduce((sum,j)=>sum+(j.tokens??0),0),
};
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const link=(dir,file)=>esc(relative(dirname(output),join(dir,file)));
const rows=evaluations.map(j=>{
  const items=j.criteria.map(c=>{
    const condition=j.submittedCriteria.find(x=>x.assertion_id===c.criterion_id)?.description;
    return `<tr><td>${esc(c.criterion_id)}<br>${esc(condition)}</td><td>${esc(c.score)}<br>${esc(c.verdict)}</td>
      <td>${esc(c.evidence_summary)}<br><code>${esc(c.evidence_refs.join('、'))}</code></td>
      <td>${esc(c.issue_level)}<br>${esc(c.issue_description)}<br>${esc(c.business_impact)}</td></tr>`;
  }).join('');
  return `<section><h2>${esc(j.case_id)} · ${j.evaluator==='plan_judge'?'首次规划':'交付结果'}</h2>
    <p>评审状态 ${esc(j.status)}　确定性关键交付 ${esc(j.originalCriticalVerdict)}　模型 tokens ${esc(j.tokens??'未调用或未回传')}</p>
    <p><a href="${link(j.runDirectory,'judge.json')}">评分 JSON</a> · <a href="${link(j.runDirectory,'events.jsonl')}">事件记录</a>
    ${j.modelResponses.map(file=>` · <a href="${link(j.runDirectory,file)}">${esc(file)}</a>`).join('')}</p>
    ${j.error?`<p>${esc(j.error.message)}</p>`:''}
    ${items?`<table><thead><tr><th>检查项</th><th>评分</th><th>证据</th><th>问题与影响</th></tr></thead><tbody>${items}</tbody></table>`:''}</section>`;
}).join('');
const html=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BASIC · LLM Judge 评审</title><style>
body{max-width:1100px;margin:auto;padding:30px 5vw;background:#f5f8f7;color:#203433;font:16px/1.6 system-ui,sans-serif}
section{border:1px solid #d6e4de;border-radius:9px;background:#fff;padding:16px 22px;margin:16px 0}table{width:100%;border-collapse:collapse}td,th{text-align:left;vertical-align:top;padding:8px;border-bottom:1px solid #d6e4de}a{color:#086354}code{overflow-wrap:anywhere}
</style></head><body><h1>三个 BASIC 的模型评审</h1><p>人工校准待完成。这里展示辅助评审及对应的确定性结果。</p>
<p>${counts.scored} /${counts.eligible} 项评审获得结构化评分，共 ${counts.criteria} 个检查项，${counts.noOpenCriteria} 项无需调用模型。</p>
${rows}</body></html>`;
writeFileSync(output+'.json',JSON.stringify({createdAt:new Date().toISOString(),calibrated:false,deterministicPath,counts,evaluations},null,2)+'\n',{flag:'wx'});
writeFileSync(output+'.html',html,{flag:'wx'});
console.log(JSON.stringify(counts));
