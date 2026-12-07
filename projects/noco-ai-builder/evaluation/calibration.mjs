import {writeFileSync,readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {pathToFileURL} from 'node:url';

const read=path=>JSON.parse(readFileSync(path,'utf8'));

export function compareCalibration(rows) {
  const humanRows=rows.filter(row=>row.human?.reviewer && row.source==='human');
  const ids=new Set(humanRows.map(row=>row.run_id));
  if(ids.size!==humanRows.length || humanRows.some(row=>!row.run_id)) throw Error('每个运行只能纳入一份统一人工判定。');
  const score=(key,allowed)=>{
    const comparable=humanRows.filter(r=>(!r.applicable_metrics||r.applicable_metrics.includes(key))&&
      allowed.includes(r.human[key])&&allowed.includes(r.judge?.[key]));
    const agreement=comparable.filter(r=>r.human[key]===r.judge[key]).length;
    return {comparable:comparable.length,agreement,rate:comparable.length?agreement/comparable.length:null};
  };
  const misses=key=>{
    const positives=humanRows.filter(r=>r.human[key]===true);
    return {
      checked:positives.length,
      misses:positives.filter(r=>r.judge?.[key]!==true).length,
      unresolved:positives.filter(r=>typeof r.judge?.[key]!=='boolean').length,
    };
  };
  const pass_fail=score('pass_fail',['PASS','FAIL']),usability=score('usability',['A','B','C']);
  const critical=misses('critical_issue'),redline=misses('redline');
  const calibrated=humanRows.length>=20&&pass_fail.comparable>=20&&usability.comparable>0&&
    critical.checked>0&&redline.checked>0&&pass_fail.rate>=.90&&usability.rate>=.85&&critical.misses===0&&redline.misses===0;
  return {calibrated,reviewed:humanRows.length,pass_fail,usability,critical,redline};
}

export function attachJudgeAssessments(rows, assessments) {
  const byRun=new Map();
  for(const row of assessments) {
    if(!row.run_id || !row.case_id || byRun.has(row.run_id)) throw Error('模型汇总含缺失或重复的运行 ID。');
    byRun.set(row.run_id,row);
  }
  return rows.map(row=>{
    const model=byRun.get(row.run_id);
    if (!model) return row;
    if (model.case_id!==row.case_id) throw Error('模型汇总与人工复核运行的用例不一致。');
    return {...row,judge:model.judge};
  });
}

const escapeHtml=value=>String(value??'').replace(/[&<>"']/g,character=>
  ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[character]));
const metricNames={pass_fail:'PASS/FAIL',usability:'A/B/C'};

function reviewReport(records) {
  const sections=records.map((row,index)=>{
    const evidence=row.evidence_refs.map(ref=>{
      const path=ref.split('/').map(encodeURIComponent).join('/');
      return `<li><a href="${escapeHtml(path)}">${escapeHtml(ref)}</a></li>`;
    }).join('');
    const metrics=row.applicable_metrics?.map(key=>metricNames[key]).join('、');
    return `<section><h2>${index+1}. ${escapeHtml(row.case_id)} ${escapeHtml(row.title)}</h2>
<p>${escapeHtml(row.scope)} · ${escapeHtml(row.source_group)}</p><p>一致率适用项 ${escapeHtml(metrics||'无')}</p>
<p>运行 <code>${escapeHtml(row.run_id)}</code></p><ul>${evidence}</ul></section>`;
  }).join('');
  return `<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ABS Judge 人工复核</title><style>body{max-width:980px;margin:auto;padding:24px;font:16px/1.6 system-ui;color:#22332d}section{border-top:1px solid #c6d7cf;padding:8px 0}a{color:#06584a}li,code{overflow-wrap:anywhere}</style>
</head><body><h1>ABS Judge 人工复核</h1><p>${records.length} 条待审运行。请依据原始用户输入、用例条件和运行证据独立填写同目录的 JSONL，再关联 Judge 输出。证据不足可填 U，维度不适用可填 N/A。关键问题和红线分别填 true、false 或 null。</p>${sections}</body></html>`;
}

if(process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href) {
  const [action,input,output,optional]=process.argv.slice(2);
  if (!input || !output || !['prepare','compare'].includes(action)) throw Error('用法：calibration.mjs prepare <run-index.json> <review.jsonl> [review.html] | compare <labeled.jsonl> <result.json> [judge-assessments.json]');
  if (action==='prepare') {
    const records=read(input);
    const labels=records.map(({case_id,run_id,evidence_refs,applicable_metrics})=>({case_id,run_id,evidence_refs,applicable_metrics,
      human:{reviewer:null,pass_fail:null,usability:null,critical_issue:null,redline:null}}));
    writeFileSync(output,labels.map(r=>JSON.stringify(r)).join('\n')+'\n',{flag:'wx'});
    if(optional) writeFileSync(optional,reviewReport(records),{flag:'wx'});
  } else {
    const rows=readFileSync(input,'utf8').split('\n').filter(line=>line.trim()).map(line=>JSON.parse(line));
    const compared=optional?attachJudgeAssessments(rows,read(optional)):rows;
    writeFileSync(output,JSON.stringify(compareCalibration(compared),null,2)+'\n',{flag:'wx'});
  }
}
