import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';

const [inventoryPath,output]=process.argv.slice(2);
if(!inventoryPath||!output) throw Error('用法：performance.mjs <覆盖清单 JSON> <输出 JSON>');
const inventory=JSON.parse(readFileSync(inventoryPath,'utf8'));
const peak={hit:0.006,miss:0.30,output:1.20};
const offPeak={hit:0.003,miss:0.15,output:0.60};
const peakHour=(date)=>{
  const day=date.getUTCDay(), hour=date.getUTCHours();
  return day>=1&&day<=5&&(hour>=1&&hour<4||hour>=6&&hour<10);
};
const byRun=inventory.cases.flatMap(c=>c.runs.map(run=>{
  const path=join('evaluation/runs',run.run_id,'events.jsonl');
  const events=readFileSync(path,'utf8').trim().split('\n').map(JSON.parse);
  const models=events.filter(e=>e.type==='model'&&e.phase==='response');
  const billed=models.every(e=>e.model==='deepseek-flash'&&Number.isFinite(e.usage?.prompt_cache_hit_tokens)&&
    Number.isFinite(e.usage.prompt_cache_miss_tokens)&&Number.isFinite(e.usage.completion_tokens));
  const estimatedUsd=billed ? models.reduce((cost,event)=>{
    const rate=peakHour(new Date(event.at))?peak:offPeak;
    const usage=event.usage;
    return cost+(usage.prompt_cache_hit_tokens*rate.hit+usage.prompt_cache_miss_tokens*rate.miss+usage.completion_tokens*rate.output)/1e6;
  },0) : null;
  return {case_id:c.case_id,run_id:run.run_id,stage:run.stage,status:run.status,
    recordedModelResponses:models.length,elapsedMs:events.length?new Date(events.at(-1).at)-new Date(events[0].at):null,
    tokens:models.length&&models.every(e=>Number.isFinite(e.usage?.total_tokens))?models.reduce((n,e)=>n+e.usage.total_tokens,0):null,
    modelCallErrors:events.filter(e=>e.type==='model'&&['transport_error','http_error'].includes(e.phase)).length,
    agentToolCalls:events.filter(e=>e.type==='mcp'&&e.phase==='request'&&(!e.actor||e.actor==='agent')).length,
    estimatedUsd:models.length?estimatedUsd:null};
}));
const plans=byRun.filter(r=>r.stage==='plan');
const totals=plans.reduce((sum,row)=>({tokens:sum.tokens+(row.tokens??0),usd:sum.usd+(row.estimatedUsd??0)}),{tokens:0,usd:0});
const costed=plans.filter(r=>r.estimatedUsd!=null);
const perPlan=costed.length?costed.reduce((cost,r)=>cost+r.estimatedUsd,0)/costed.length:null;
const maxRateEstimate=plans.length?25*plans.reduce((total,r)=>total+(r.tokens??0)*peak.output/1e6,0)/plans.length:null;
const estimate={nominalPlanPhases:25,atPilotAverageUsd:perPlan===null?null:perPlan*25,
  atPilotAverageTokensHighestModelRateUsd:maxRateEstimate,
  notes:'基于试跑的粗估。构建、回读、重试轮次、工作空间费用、Judge 和人工实验另计。实际账单未获取。'};
writeFileSync(output,JSON.stringify({pricingSource:'https://api-docs.deepseek.com/quick_start/pricing/',
  rateObservedAt:'2026-11-27',plansWithCost:costed.length,knownPlanUsage:totals,nextBaselineEstimate:estimate,byRun},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({costed:costed.length,totals,estimate}));
