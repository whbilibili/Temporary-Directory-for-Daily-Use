import { channel } from 'node:diagnostics_channel';
import { observe } from './observe.mjs';
import { all, put, sanitized, safeText } from './desk-storage.mjs';

for (const [name,stage] of [['model','modelResult'],['recovery','recovery']]) {
  channel('noco-ai-builder.'+name).subscribe(fact=>observe(stage,fact));
}
const stamp=()=>new Date().toISOString();
export const usageFields=['prompt_tokens','completion_tokens','total_tokens'];
const validNumber=value=>typeof value==='number'&&Number.isFinite(value)&&value>=0;
export function captureTimeline(trace) {
  trace.steps=[];
  const add=(stage,fact)=>trace.steps.push(sanitized({stepId:trace.steps.length+1,at:stamp(),stage,...fact}));
  return (event,value)=>{
    if(event==='intent')add('intent',value);
    if(event==='reactAction')add('react',value);
    if(event==='reactModel')add('model',value);
    if(event==='render') add('prompt',{status:'success',version:value.version,files:value.files,durationMs:value.ms});
    if(event==='skill') add('skill',{status:'success',revision:value.revision,registered:Object.keys(value.text),durationMs:value.ms});
    if(event==='catalog') add('discovery',{status:'success',tools:value.length});
    if(event==='stageFailure') add(value.stage,{status:'failed',error:value.error,durationMs:value.durationMs});
    if(event==='model') add('model',{status:'running',attempt:value.attempt,model:value.parameters.model});
    if(event==='modelResult'&&value.phase!=='request') {
      const status=value.phase==='response'?'success':'failed';
      add('model',{status,model:value.model,durationMs:value.ms,finish:value.finish,
        ...(status==='failed'?{error:value.status?`HTTP ${value.status}`:value.code}:{}),
        usage:Object.fromEntries(usageFields.map(key=>[key,validNumber(value.usage?.[key])?value.usage[key]:null]))});
    }
    if(event==='modelMalformed') add('model',{status:'failed',durationMs:value.ms,error:'服务响应无法解析。'});
    if(event==='validation') add('validation',{status:value.status,label:value.label,error:value.error,durationMs:value.ms});
    if(event==='retry') add('retry',{status:'running',attempt:value.attempt,label:value.reason});
    if(['delivery','dispatch','writeTask','uncertain','conflict'].includes(event))add(event,value);
    if(event==='confirmation') add('confirmation',value);
    if(event==='mcpCall') add('mcp',value);
    if(event==='readback') add('readback',{status:'success',...value});
    if(event==='recovery') add(value.phase==='plan_validation'?'validation':'retry',
      {status:'failed',error:value.error,tool:value.tool,taskId:value.task,attempt:value.attempt});
  };
}
export function finishTrace(trace, started, error) {
  trace.finished=stamp();
  trace.durationMs=Math.round(performance.now()-started);
  trace.status=error?'failed':trace.status==='running'?'completed':trace.status??'completed';
  if(error) {
    trace.failedStage=trace.steps.findLast(step=>step.status==='failed'&&step.stage!=='retry')?.stage??trace.phase;
    trace.error=safeText(error.message);
  }
  return put('traces',trace.id,sanitized(trace),{trusted:true});
}
export function traceRows(query={}) {
  const {mode='mock',source,version,model,stage,from,to}=query;
  return all('traces').filter(t=>{
    const lane=t.source==='debug'?'debug':t.snapshot.mode;
    return (mode==='all'||mode===lane)&&(!source||source===(t.source??'agent'))&&
      (!version||t.snapshot.promptVersion?.startsWith(version))&&(!model||t.snapshot.model?.model?.includes(model))&&
      (!stage||stage===t.failedStage)&&(!from||t.started>=from)&&(!to||t.started<=to);
  }).sort((a,b)=>b.started.localeCompare(a.started));
}
function aggregate(rows) {
  const models=rows.flatMap(t=>t.steps??[]).filter(s=>s.stage==='model'&&s.status!=='running');
  const calls=rows.flatMap(t=>t.steps??[]).filter(s=>s.stage==='model'&&s.status==='running').length;
  const durations=models.map(s=>s.durationMs).filter(validNumber).sort((a,b)=>a-b);
  const percentile=p=>durations.length?durations[Math.ceil(p*durations.length)-1]:null;
  const failed=rows.filter(t=>t.status==='failed');
  const observed=rows.filter(t=>t.status==='completed'||t.status==='failed');
  return {traces:rows.length,modelCalls:calls,failed:failed.length,failureDenominator:observed.length,
    failureRate:observed.length?failed.length/observed.length:null,
    modelMs:{p50:percentile(.5),p95:percentile(.95),sample:durations.length,missing:Math.max(calls,models.length)-durations.length},
    tokens:Object.fromEntries(usageFields.map(key=>{
      const returned=models.map(s=>s.usage?.[key]).filter(validNumber);
      return [key,{total:returned.length?returned.reduce((a,b)=>a+b,0):null,sample:returned.length,missing:Math.max(calls,models.length)-returned.length}];
    })),
    failures:Object.fromEntries([...new Set(failed.map(t=>t.failedStage))].map(stage=>[stage,failed.filter(t=>t.failedStage===stage).length]))};
}
export function traceSummaryData(query) {
  const rows=traceRows(query);
  return {rows:rows.map(({id,started,sessionId,taskId,source,phase,status,durationMs,failedStage,snapshot})=>({
    id,started,sessionId,taskId,source:source??'agent',phase,status:status??'historical',durationMs,failedStage,
    mode:snapshot.mode,promptVersion:snapshot.promptVersion,model:snapshot.model?.model,
  })),statistics:Object.fromEntries(['mock','live','debug','fixture'].map(lane=>[lane,aggregate(rows.filter(t=>(t.source==='debug'?'debug':t.sampleType==='本地替身'?'fixture':t.snapshot.mode)===lane))]))};
}

for(const trace of all('traces')) {
  if(trace.status!=='running') continue;
  trace.status='stopped';
  trace.finished=stamp();
  trace.error='服务重启，链路保留最后一次落盘的步骤。';
  put('traces',trace.id,trace,{trusted:true});
}
