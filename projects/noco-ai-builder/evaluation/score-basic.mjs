import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { join, relative, resolve } from 'node:path';
import { randomUUID } from 'node:crypto';
import { parseArgs } from 'node:util';
import { validateBasic } from './basic-validator.mjs';
import { readGoldenSeeds } from './dataset.mjs';

const {positionals,values} = parseArgs({allowPositionals:true, options:{finance:{type:'string'},negative:{type:'boolean'}}});
if (!positionals.length) throw Error('请提供本次实验的 build 运行目录。');
const json = path => JSON.parse(readFileSync(path,'utf8'));
const events = dir => readFileSync(join(dir,'events.jsonl'),'utf8').trim().split('\n').map(s=>JSON.parse(s));
const cases=readGoldenSeeds();
const evaluated=[];
const negative=[];
for (const dir of positionals) {
  const report=json(join(dir,'report.json'));
  const seed=cases.get(report.caseId);
  if (!seed || !report.caseId.startsWith('BASIC-') || report.action!=='build' || report.cohort!=='seed') throw Error('需要正式 BASIC 搭建记录。');
  const session=json(join(dir,'session.json'));
  const planDir=join('evaluation/runs',report.planAttempt), plan=json(join(planDir,'report.json'));
  if (plan.sessionId!==session.id || plan.workspaceId!==session.workspaceId || plan.caseId!==seed.case_id ||
      seed.user_input!==json(join(planDir,'input.json')).prompt) throw Error('规划、输入与执行证据不对应。');
  const finance = values.finance && seed.case_id==='BASIC-003' ? json(values.finance) : undefined;
  if (finance && (finance.originalBaseId!==session.run.baseId || finance.workspaceId!==session.workspaceId || finance.sessionId!==session.id)) throw Error('统计校验副本与本次运行不对应。');
  const input={seed,session,planEvents:events(planDir),events:events(dir),before:json(join(dir,'before.json')),after:json(join(dir,'after.json')),finance};
  const result=validateBasic(input);
  evaluated.push({...result,attempt:report.attempt,planAttempt:report.planAttempt,trace:relative('evaluation/reports',join(dir,'events.jsonl'))});
  if (values.negative && seed.case_id==='BASIC-001') {
    const altered=structuredClone(input.after);
    const target=altered.bases.find(b=>b.id===result.base_id);
    const tables=target?.data?.tables;
    if(tables?.length===1){
      tables.push({...structuredClone(tables[0]),id:'offline-negative-control'});
      const check=validateBasic({...input,after:altered}).assertions.find(c=>c.assertion_id==='BASIC-001-K01');
      if(check.score!==0) throw Error('负向对照未发现额外业务表。');
      negative.push({type:'offline_validator_control',sourceAttempt:report.attempt,mutation:'仅在内存复制快照并增加第二张表',actualScore:check.score,expectedScore:0});
    }
  }
}
const esc=x=>String(x??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const sections=evaluated.map(r=>`<section><h2>${esc(r.case_id)} · ${esc(cases.get(r.case_id).case_name)}</h2><p>执行器 ${esc(r.runtimeStatus)}　关键交付条件 ${esc(r.criticalVerdict)}　<a href="${esc(r.trace)}">工具轨迹</a></p><table><thead><tr><th>检查项</th><th>V1.0 通过条件</th><th>得分</th><th>回读证据</th></tr></thead><tbody>${r.assertions.map(a=>`<tr><td>${esc(a.assertion_id)}</td><td>${esc(a.description)}</td><td>${esc(a.score)}</td><td><code>${esc(JSON.stringify(a.evidence))}</code></td></tr>`).join('')}</tbody></table></section>`).join('');
const html=`<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>基础冒烟评测</title><style>body{font:16px/1.5 system-ui;color:#163239;background:#f7faf9;margin:auto;max-width:1100px;padding:32px}section{background:white;border:1px solid #cbd9d6;padding:20px;margin:20px 0}table{border-collapse:collapse;width:100%}td,th{padding:8px;text-align:left;border-bottom:1px solid #dbe4e1}code{overflow-wrap:anywhere}a{color:#05655b}</style><h1>基础冒烟评测</h1><p>实际采集 ${evaluated.length} 次真实执行。U 表示证据不足或待语义评审。关键交付检查与整体业务可用性分别判定。</p>${sections}</html>`;
mkdirSync('evaluation/reports',{recursive:true});
const path=resolve('evaluation/reports','basic-smoke-'+randomUUID());
writeFileSync(path+'.json',JSON.stringify({generatedAt:new Date().toISOString(),runs:evaluated,negativeControls:negative},null,2)+'\n',{flag:'wx'});
writeFileSync(path+'.html',html,{flag:'wx'});
console.log(path);
console.log(evaluated.map(r=>[r.case_id,r.criticalVerdict,r.assertions.map(a=>a.score)]));
