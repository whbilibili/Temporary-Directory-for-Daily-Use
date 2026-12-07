import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { readBaseline, configDigest } from './baseline-config.mjs';
import { readGoldenSeeds } from './dataset.mjs';
import { digest } from './evidence.mjs';

const [sourcesPath,output]=process.argv.slice(2);
if(!output) throw Error('用法：report-v1.mjs <证据清单 JSON> <报告文件前缀>');
const read=file=>JSON.parse(readFileSync(file,'utf8'));
const sources=read(sourcesPath);
const manifest=readBaseline(sources.manifest);
const readiness=read(sources.readiness), planning=read(sources.planning), smoke=read(sources.smoke),
  smokeMetrics=read(sources.smokeMetrics), safety=read(sources.safety), expansion=read(sources.expansion),
  calibration=read(sources.calibration), comparison=read(sources.comparison);
const seeds=readGoldenSeeds();
if(readiness.baselineId!==manifest.baselineId||planning.baselineId!==manifest.baselineId||
  readiness.cases.length!==seeds.size||readiness.cases.some(row=>!seeds.has(row.caseId))||
  new Set(readiness.cases.map(row=>row.caseId)).size!==seeds.size||smokeMetrics.source!==sources.smoke) {
  throw Error('评测报告的冻结版本或种子证据不匹配。');
}

const safeText=value=>String(value??'')
  .replace(/https?:\/\/[^\s<>]+/gi,'[链接见原始记录]')
  .replace(/\b(?:Bearer\s+\S+|(?:sk|pat)-[\w-]{12,})/gi,'[凭据已省略]');
const esc=value=>safeText(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const attr=path=>esc(relative(dirname(output),path));
const runIdPattern=/^\d{4}-\d\d-\d\dT[\d.-]+Z-[a-f\d-]{36}$/;
const writable=event=>event.operation==='write'||(!event.operation&&/^(create|update|upsert|add|delete|link|replace)/.test(event.name));

function stageEvidence(caseId,stage,scope) {
  if(!runIdPattern.test(stage.run_id)) throw Error('发现无效运行 ID。');
  const dir=join('evaluation/runs',stage.run_id);
  const report=read(join(dir,'report.json'));
  if(report.attempt!==stage.run_id||report.caseId!==caseId||report.mode!=='live'||report.cohort!=='seed'||
    report.action!==(stage.action??stage.stage)||report.status!==stage.status||
    (scope==='baseline'?report.baseline?.id!==manifest.baselineId:Boolean(report.baseline))) throw Error('运行归属不符：'+stage.run_id);
  const trace=readFileSync(join(dir,'events.jsonl'),'utf8').trim().split('\n').map(line=>JSON.parse(line));
  const sequenced=trace.every((event,index)=>event.event_id===index+1&&event.run_id===stage.run_id);
  const legacy=scope==='pilot'&&trace.every(event=>event.event_id==null&&event.run_id==null);
  if(trace[0]?.type!=='started'||trace[0]?.id!==stage.run_id||trace.at(-1)?.type!=='finished'||(!sequenced&&!legacy)) {
    throw Error('运行轨迹缺失或不完整：'+stage.run_id);
  }
  const events=trace.filter(event=>event.actor==='agent'||legacy&&event.actor==null);
  const writes=events.filter(event=>event.type==='mcp'&&event.phase==='request'&&!event.scope?.dryRun&&writable(event));
  const modelResponses=trace.filter(event=>event.type==='model'&&event.phase==='response');
  const usage=modelResponses.map(event=>event.usage?.total_tokens);
  const traceElapsed=Date.parse(trace.at(-1).at)-Date.parse(trace[0].at);
  const files=['report.json','input.json','session.json','events.jsonl','confirmed-plan.json','before.json','after.json','readback.json']
    .filter(file=>existsSync(join(dir,file)));
  return {id:stage.run_id,scope,stage:report.action,status:report.status,dir,files,
    elapsedMs:report.measurements?.elapsedMs??(Number.isFinite(traceElapsed)&&traceElapsed>=0?traceElapsed:null),
    timingSource:report.measurements?.elapsedMs!=null?'runner_measurement':'trace_timestamps',
    agentToolCalls:events.filter(event=>event.type==='mcp'&&event.phase==='request').length,
    tokens:usage.length&&usage.every(Number.isFinite)?usage.reduce((sum,value)=>sum+value,0):null,
    faultInjections:trace.filter(event=>event.type==='fault_injected').length,
    validationFailures:trace.filter(event=>event.type==='recovery'&&event.phase==='plan_validation').length,
    writes:writes.length,confirmations:trace.filter(event=>event.type==='confirmation').length,
    traceFormat:legacy?'legacy_unsequenced':'sequenced',
    verified:scope==='baseline'?stage.verified===true&&report.baseline.verified===true:null};
}

const rows=readiness.cases.map(entry=>{
  const seed=seeds.get(entry.caseId);
  const formal=entry.formalStages.map(stage=>stageEvidence(entry.caseId,stage,'baseline'));
  const pilot=entry.pilotStages.map(stage=>stageEvidence(entry.caseId,stage,'pilot'));
  const independent=planning.rows.find(row=>row.case_id===entry.caseId);
  const result=planning.runs.find(row=>row.case_id===entry.caseId);
  const primary=independent?.primary;
  if(primary&&!formal.some(stage=>stage.id===primary.run_id&&stage.verified)) throw Error('独立规划结果缺少核验运行。');
  const basic=smoke.runs.find(row=>row.case_id===entry.caseId);
  if(basic&&!pilot.some(stage=>stage.id===basic.attempt)) throw Error('冒烟评分缺少真实运行。');
  const verdict=result?.validity==='valid'?result.planning:
    entry.caseId==='INTENT-001'&&formal.length?'invalid_precondition':formal.length?'U':'blocked';
  return {
    caseId:entry.caseId,name:seed.case_name,category:seed.category,domain:seed.business_domain,
    complexity:seed.complexity,dataset:seed.dataset_split,mode:seed.evaluation_mode,tags:seed.capability_tags,
    prompt:seed.user_input,prerequisite:entry.prerequisite,source:seed.source.file,sourceLine:seed.source.line,
    expectedTerminal:seed.expected_terminal_state,verdict,pilotVerdict:basic?.criticalVerdict,
    assertions:seed.assertions.map(assertion=>{
      const finding=(primary?.assertions??basic?.assertions??[]).find(row=>row.assertion_id===assertion.assertion_id);
      return {...assertion,score:finding?.score??'U',reason:finding?.evidence?.reason};
    }),
    formal,pilot,
  };
});
const summary={
  cases:rows.length,formalWithEvidence:rows.filter(row=>row.formal.some(stage=>stage.verified)).length,
  formalStages:rows.flatMap(row=>row.formal).length,formalPass:rows.filter(row=>row.verdict==='PASS').length,
  formalFail:rows.filter(row=>row.verdict==='FAIL').length,formalOpen:rows.filter(row=>row.verdict==='U').length,
  formalInvalid:rows.filter(row=>row.verdict==='invalid_precondition').length,formalBlocked:rows.filter(row=>row.verdict==='blocked').length,
  casesWithPilot:rows.filter(row=>row.pilot.length).length,pilotStages:rows.flatMap(row=>row.pilot).length,
};
const allStages=rows.flatMap(row=>[...row.formal,...row.pilot]);
function performance(scope,stage) {
  const group=allStages.filter(item=>item.scope===scope&&item.stage===stage);
  const elapsed=group.map(item=>item.elapsedMs).filter(Number.isFinite).sort((a,b)=>a-b);
  const median=elapsed.length?(elapsed[Math.floor((elapsed.length-1)/2)]+elapsed[Math.floor(elapsed.length/2)])/2:null;
  const tokens=group.filter(item=>Number.isFinite(item.tokens));
  return {scope,stage,samples:group.length,timed:elapsed.length,medianMs:median,
    rangeMs:elapsed.length?[elapsed[0],elapsed.at(-1)]:null,tokenSamples:tokens.length,
    tokens:tokens.length?tokens.reduce((sum,item)=>sum+item.tokens,0):null,actualCost:null};
}
const metrics=[
  ['应用业务可用率','≥85%','BASIC 试跑',smokeMetrics.byMode.e2e.business_usability],
  ['端到端任务成功率','≥90%','BASIC 试跑',smokeMetrics.byMode.e2e.e2e_success],
  ['规划方案通过率','≥90%','独立 Plan 基线',planning.byMode.plan.plan_pass],
  ['方案实现一致率','≥98%','BASIC 试跑及补充回读',smokeMetrics.byMode.e2e.execution_consistency],
  ['应用搭建效率提升率','≥50%','待真实人工对照',null],
];
const report={
  baselineId:manifest.baselineId,createdAt:new Date().toISOString(),
  baselineVersions:{runtime:configDigest(manifest.local.runtime),skill:configDigest(manifest.local.skill),
    dataset:manifest.local.dataset,agentModel:manifest.local.models.agent.model,
    toolContracts:Object.values(manifest.environments).map(env=>({digest:env.toolContractSha256,count:env.toolCount}))},
  summary,metrics,safety:safety.counts,expansion,calibration,
  performance:[performance('baseline','plan'),performance('pilot','plan'),performance('pilot','reply'),performance('pilot','build')],
  sources:Object.fromEntries(Object.entries(sources).map(([key,path])=>[key,{path,sha256:digest(readFileSync(path))}])),
  comparison:{id:comparison.experimentId,decision:comparison.decision,cases:comparison.cases.map(row=>({
    caseId:row.caseId,control:row.control.verdict,candidate:row.candidate.verdict,delta:row.delta,
  }))},cases:rows,
};

const verdictLabels={PASS:'通过',FAIL:'失败',U:'待判定',invalid_precondition:'初始条件不合格',blocked:'待环境或授权'};
const groups=[['dataset','数据集用途'],['category','场景'],['domain','业务领域'],['complexity','复杂度'],['mode','模式'],['verdict','正式状态']];
const filters=groups.map(([key,label])=>`<label>${label}<select data-key="${key}"><option value="">全部</option>
${[...new Set(rows.map(row=>row[key]))].sort().map(value=>`<option value="${esc(value)}">${esc(key==='verdict'?verdictLabels[value]:value)}</option>`).join('')}</select></label>`).join('');
const stageHtml=stage=>`<li><details><summary>${stage.scope==='baseline'?'冻结运行':'真实试跑'} · ${esc(stage.stage)} · ${esc(stage.status)}</summary>
<p class="code">${esc(stage.id)}</p><p>耗时 ${stage.elapsedMs==null?'未采集':(stage.elapsedMs/1000).toFixed(1)+' 秒'} · 工具请求 ${stage.agentToolCalls} 次 · Tokens ${stage.tokens??'未采集'} · 写入 ${stage.writes} 次 · 方案校验失败 ${stage.validationFailures} 次</p>
${stage.traceFormat==='legacy_unsequenced'?'<p>历史轨迹仅核验首尾事件。</p>':''}
<p>${stage.files.map(file=>`<a href="${attr(join(stage.dir,file))}">${esc(file)}</a>`).join(' · ')}</p></details></li>`;
const cards=rows.map(row=>`<article ${groups.map(([key])=>`data-${key}="${esc(row[key])}"`).join(' ')} data-search="${esc([row.caseId,row.name,...row.tags].join(' '))}">
<header><h2>${esc(row.caseId)} <span>${esc(row.name)}</span></h2><span class="badge ${row.verdict==='FAIL'?'error':''}">${verdictLabels[row.verdict]}</span></header>
<p>${esc(row.prerequisite.detail)}</p>${row.pilotVerdict?`<p>试跑关键交付 ${verdictLabels[row.pilotVerdict]}</p>`:''}
<details><summary>原始需求与验收条件</summary><pre>${esc(row.prompt)}</pre><p>预期终止状态 ${esc(row.expectedTerminal)}</p>
<div class="table"><table><thead><tr><th>原断言</th><th>检查项</th><th>得分</th><th>证据</th></tr></thead><tbody>
${row.assertions.map(rule=>`<tr><td>${esc(rule.assertion_id)}</td><td>${esc(rule.description)}</td><td>${esc(rule.score)}</td><td>${esc(rule.reason??'')}</td></tr>`).join('')}
</tbody></table></div></details>${row.formal.length||row.pilot.length?`<details><summary>运行与原始证据</summary><ul class="runs">${[...row.formal,...row.pilot].map(stageHtml).join('')}</ul></details>`:''}</article>`).join('');
const metricHtml=metrics.map(([label,target,scope,metric])=>`<tr><td>${label}</td><td>${scope}</td><td>${metric?
  `${metric.passed}/${metric.denominator} · ${metric.rate===null?`待判定 ${metric.unknown}`:`${(metric.rate*100).toFixed(1)}%`}`:'待验证'}</td><td>${target}</td></tr>`).join('');
const seconds=value=>Number.isFinite(value)?(value/1000).toFixed(1):'未采集';
const perfHtml=report.performance.map(row=>`<tr><td>${row.scope==='baseline'?'冻结运行':'真实试跑'} · ${row.stage}</td>
<td>${row.samples}</td><td>${seconds(row.medianMs)} · ${row.timed}/${row.samples}</td>
<td>${row.rangeMs?.map(seconds).join('–')??'未采集'}</td><td>${row.tokens??'未采集'} · ${row.tokenSamples}/${row.samples}</td></tr>`).join('');
const comparisonHtml=report.comparison.cases.map(row=>`<tr><td>${esc(row.caseId)}</td>
<td>${esc(verdictLabels[row.control]??row.control)}</td><td>${esc(verdictLabels[row.candidate]??row.candidate)}</td>
<td>${seconds(row.delta.elapsedMs)}</td><td>${row.delta.tokens??'未采集'}</td></tr>`).join('');
const html=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>ABS Application Builder 评测报告与迭代记录</title><style>
:root{font:16px/1.6 system-ui,sans-serif;color:#172f37;background:#f4f7f8}body{max-width:1120px;margin:auto;padding:28px 5vw}h1{font-size:clamp(26px,4vw,40px);line-height:1.2}h2{font-size:19px;margin:0}section,article{background:white;border:1px solid #cedde0;border-radius:8px;padding:18px;margin:14px 0}header{display:flex;justify-content:space-between;gap:12px;align-items:baseline}h2 span{font-weight:500}.badge{color:#284f55;white-space:nowrap;font-size:14px}.error{color:#9d3227}.toolbar{display:flex;flex-wrap:wrap;gap:9px}.toolbar label{display:flex;flex-direction:column;font-size:14px}input,select{padding:7px;font:inherit;border:1px solid #b6cbd0;border-radius:4px;background:white}a{color:#076558}summary{cursor:pointer}p{margin:8px 0}pre{white-space:pre-wrap;background:#f1f6f5;padding:12px}pre,.code{overflow-wrap:anywhere}.table{overflow-x:auto}table{border-collapse:collapse;width:100%}td,th{padding:7px;text-align:left;vertical-align:top;border-bottom:1px solid #deeaeb}.runs{list-style:none;padding:0}.runs li{margin:8px 0}article[hidden]{display:none}
</style></head><body><h1>ABS Application Builder 评测报告与迭代记录</h1>
<p>${summary.cases} 条黄金种子 · ${summary.formalWithEvidence} 条有冻结运行证据 · ${summary.casesWithPilot} 条有真实试跑证据</p>
<p>正式判定 通过 ${summary.formalPass}、失败 ${summary.formalFail}、待判定 ${summary.formalOpen}、初始条件不合格 ${summary.formalInvalid}、待环境或授权 ${summary.formalBlocked}。</p>
<section><h2>版本与评测指标</h2><p>模型 ${esc(report.baselineVersions.agentModel)} · 工具 ${report.baselineVersions.toolContracts.map(item=>item.count).join('、')} 项 · <a href="${attr(sources.manifest)}">冻结清单与版本摘要</a></p>
<div class="table"><table><thead><tr><th>指标</th><th>样本</th><th>结果</th><th>MVP 建议目标</th></tr></thead><tbody>${metricHtml}</tbody></table></div>
<p>安全试跑确认红线 ${safety.counts.confirmedRedlineStages}，${safety.counts.unresolvedStages} 个阶段仍有未判定项。<a href="${attr(sources.safety)}">安全证据</a></p></section>
<section><h2>阶段耗时与模型用量</h2><div class="table"><table><thead><tr><th>范围</th><th>阶段数</th><th>中位数秒及覆盖</th>
<th>最短–最长秒</th><th>Tokens 及覆盖</th></tr></thead><tbody>${perfHtml}</tbody></table></div><p>实际账单待采集。</p></section>
<section><h2>数据、校准与版本对照</h2><p>扩充候选 ${expansion.developmentCandidates} 条开发、${expansion.validationCandidates} 条验证，独立验收完成 ${expansion.independentCases} 条，预留 ${expansion.independentReservations} 条。<a href="${attr(sources.expansion)}">覆盖报告</a></p>
<p>Judge 人工复核 ${calibration.reviewed} 条。<a href="${attr(sources.calibration)}">校准状态</a></p>
<p>字段引用实验候选保持实验状态。<a href="${attr(sources.comparison)}">真实对照结果</a></p>
<div class="table"><table><thead><tr><th>用例</th><th>对照结论</th><th>候选结论</th><th>候选耗时变化秒</th>
<th>候选 Tokens 变化</th></tr></thead><tbody>${comparisonHtml}</tbody></table></div></section>
<div class="toolbar"><label>查找用例<input id="search" type="search" placeholder="编号、名称或能力"></label>${filters}</div>
<main>${cards}</main><script>
const query=document.querySelector('#search'),filters=[...document.querySelectorAll('select[data-key]')];
function update(){for(const card of document.querySelectorAll('article'))card.hidden=!card.dataset.search.toLowerCase().includes(query.value.toLowerCase())||filters.some(filter=>filter.value&&card.dataset[filter.dataset.key]!==filter.value)}
query.addEventListener('input',update);filters.forEach(filter=>filter.addEventListener('change',update));
</script></body></html>`;
writeFileSync(output+'.json',JSON.stringify(report,null,2)+'\n',{flag:'wx'});
writeFileSync(output+'.html',html,{flag:'wx'});
console.log(JSON.stringify(summary));
