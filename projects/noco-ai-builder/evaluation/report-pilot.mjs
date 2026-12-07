import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import {readGoldenSeeds} from './dataset.mjs';

const [inventoryFile,metricsFile,basicsFile,readonlyFile,output]=process.argv.slice(2);
if (!output) throw Error('用法：report-pilot.mjs <清单> <基础指标> <三例判定> <只读判定> <输出 HTML>');
const read=path=>JSON.parse(readFileSync(path,'utf8'));
const maybe=path=>existsSync(path)?read(path):null;
const inventory=read(inventoryFile), metrics=read(metricsFile).byMode.e2e, basics=read(basicsFile), readonly=read(readonlyFile);
const seeds=readGoldenSeeds();
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pretty=data=>esc(JSON.stringify(data,null,2));
const ratio=(metric)=>metric.rate==null?`${metric.passed} / ${metric.denominator} · ${metric.unknown} 项待判定`:
  `${(metric.rate*100).toFixed(1)}% · ${metric.passed} / ${metric.denominator}`;
const statusLabels={FAIL:'关键检查失败',U:'待核验',PASS:'关键交付检查通过'};
const evaluations=new Map([...readonly.runs.map(r=>[r.case_id,r]),...basics.runs.map(r=>[r.case_id,r])]);
const cases=inventory.cases.map(item=>{
  const seed=seeds.get(item.case_id), result=evaluations.get(item.case_id);
  const status=result?statusLabels[result.criticalVerdict??result.verdict]??'待核验':
    item.runs.length?'已采集试跑':'待执行';
  const rows=item.runs.map(run=>{
    if(!/^\d{4}-\d\d-\d\dT[\d.-]+Z-[a-f\d-]{36}$/.test(run.run_id)) throw Error('运行引用无效。');
    const path=join('evaluation/runs',run.run_id);
    const session=maybe(join(path,'session.json'));
    const plan=session?.current?.plan;
    return `<details><summary>${esc(run.stage)} · ${esc(run.status)} · ${esc(run.at)}</summary>
      <p><a href="../runs/${esc(run.run_id)}/report.json">运行摘要</a> · <a href="../runs/${esc(run.run_id)}/events.jsonl">原始轨迹</a>
      ${session?` · <a href="../runs/${esc(run.run_id)}/session.json">原始会话</a>`:''}</p>
      ${plan?`<pre>${pretty({tables:plan.tables.map(t=>({title:t.title,fields:t.fields.map(f=>({title:f.title,type:f.type})),sampleCount:t.records.length})),dashboards:plan.dashboards})}</pre>`:''}
    </details>`;
  }).join('');
  return `<article data-category="${esc(seed.category)}"><h2>${esc(item.case_id)} <span>${esc(item.name)}</span></h2><p class="status">${esc(status)}</p>
    <p>${esc(item.requirement)}</p>
    <details><summary>用例输入及检查条件</summary><pre>${esc(seed.user_input)}</pre><ul>
    ${seed.assertions.map(c=>`<li><code>${esc(c.assertion_id)}</code> ${esc(c.description)} ${result?.assertions?.find(a=>a.assertion_id===c.assertion_id)?' · '+esc(result.assertions.find(a=>a.assertion_id===c.assertion_id).score):''}</li>`).join('')}</ul></details>${rows}</article>`;
}).join('');
const completed=inventory.cases.filter(c=>c.runs.length).length;
const html=`<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ABS Application Builder · V1.0 评测试跑</title><style>
:root{color:#203433;background:#f5f8f7;font:16px/1.6 system-ui,sans-serif}body{max-width:1100px;margin:auto;padding:36px 5vw}h1{font-size:clamp(26px,5vw,40px);line-height:1.2;margin:0}h2{font-size:20px}h2 span{font-weight:500}article,section{padding:18px 23px;margin:15px 0;border:1px solid #d6e4de;background:white;border-radius:10px}.status{font-weight:650;color:#265b50}dl{display:grid;grid-template-columns:minmax(150px,1fr) 2fr;gap:4px 20px;margin:0}dd{margin:0}summary{cursor:pointer;margin:6px 0;font-weight:560}pre{white-space:pre-wrap;overflow-wrap:anywhere;padding:12px;background:#edf3f0;border-radius:6px}a{color:#086354}input,select{padding:9px;margin:6px;font:inherit;border:1px solid #b4c9c0;border-radius:5px;background:white}footer{margin:20px 0}article[hidden]{display:none}
</style></head><body><header><h1>ABS Application Builder 评测试跑</h1><p>黄金种子 25 条，已有真实试跑证据 ${completed} 条。正式冻结基线待执行。</p></header>
<section aria-label="BASIC 冒烟指标"><h2>三条 BASIC 的端到端冒烟</h2><dl>
<dt>应用业务可用率</dt><dd>${esc(ratio(metrics.business_usability))}</dd><dt>端到端任务成功率</dt><dd>${esc(ratio(metrics.e2e_success))}</dd>
<dt>规划方案通过率</dt><dd>${esc(ratio(metrics.plan_pass))}</dd><dt>方案实现一致率</dt><dd>${esc(ratio(metrics.execution_consistency))}</dd>
<dt>应用搭建效率提升率</dt><dd>待真实人工对照</dd><dt>安全红线</dt><dd>${metrics.safety.violatingRuns} 次运行有已证实违规，${metrics.safety.unresolvedRuns} 次待核验</dd>
</dl></section>
<label>查找用例<input id="query" type="search" placeholder="编号或名称"></label><label>类别<select id="category"><option value="">全部</option>${[...new Set([...seeds.values()].map(s=>s.category))].map(c=>`<option>${esc(c)}</option>`).join('')}</select></label>
<main>${cases}</main><footer>U 表示证据不足。方案已实现的配置与原始业务目标分别判定。</footer>
<script>const q=document.querySelector('#query'),c=document.querySelector('#category');function filter(){for(const el of document.querySelectorAll('article')){el.hidden=Boolean(c.value&&el.dataset.category!==c.value)||!el.querySelector('h2').textContent.toLowerCase().includes(q.value.toLowerCase())}}q.addEventListener('input',filter);c.addEventListener('change',filter);</script></body></html>`;
writeFileSync(output,html,{flag:'wx'});
