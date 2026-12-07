import { flowPrompts } from './prompt-parts.mjs';
import { observe } from './observe.mjs';
import { plannerPrompt } from './prompt.mjs';
import { renderPrompt } from './prompt-registry.mjs';
import { injectedFiles } from './skill.mjs';
import { channel } from 'node:diagnostics_channel';

const modelEvents=channel('noco-ai-builder.model');
export const modelName=()=>process.env.MODEL_NAME||'deepseek-flash';
export function modelParameters() {
  return {model:modelName(),response_format:{type:'json_object'},temperature:0.2,max_tokens:11000,...(process.env.MODEL_THINKING?{thinking:{type:process.env.MODEL_THINKING}}:{})};
}
export async function requestJson(messages, correctionPrompt, parameters=modelParameters(), strict=false) {
  const base=(process.env.MODEL_BASE_URL||'https://api.deepseek.com').replace(/\/$/,'');
  const apiKey=process.env.MODEL_API_KEY||process.env.DEEPSEEK_API_KEY;
  if(!apiKey) throw Error('服务端未配置大模型 API Key。');
  for(let attempt=0;attempt<(strict?1:2);attempt++) {
    const started=performance.now();
    if(modelEvents.hasSubscribers) modelEvents.publish({phase:'request',model:parameters.model,attempt:attempt+1});
    observe('model',{system:messages[0].content,parameters,attempt:attempt+1,
      repair:messages.some(m=>m.role==='user'&&m.content.startsWith(flowPrompts.repair)),retry:attempt>0});
    const response=await fetch(`${base}/chat/completions`,{
      method:'POST',headers:{'Content-Type':'application/json',Authorization:`Bearer ${apiKey}`},redirect:'error',
      body:JSON.stringify({...parameters,messages}),
      signal:AbortSignal.timeout(95_000),
    }).catch(error=>{
      if(modelEvents.hasSubscribers) modelEvents.publish({phase:'transport_error',code:error.cause?.code??error.name,ms:Math.round(performance.now()-started)});
      throw error;
    });
    if(!response.ok) {
      if(modelEvents.hasSubscribers) modelEvents.publish({phase:'http_error',status:response.status,ms:Math.round(performance.now()-started)});
      throw Error(`大模型请求失败（HTTP ${response.status}）。`);
    }
    const result=await response.json().catch(()=>{
      observe('modelMalformed',{ms:Math.round(performance.now()-started)});
      throw Error('模型服务返回无法读取的响应。');
    });
    const choice=result.choices?.[0];
    if(modelEvents.hasSubscribers) modelEvents.publish({phase:'response',model:result.model,ms:Math.round(performance.now()-started),
      finish:choice?.finish_reason,usage:result.usage,content:choice?.message?.content});
    if(choice?.finish_reason==='length') {
      observe('validation',{status:'failed',error:'模型输出超出长度限制。'});
      throw Error('模型输出超出长度限制，请缩小单次规划范围。');
    }
    try {
      const content=strict?choice?.message?.content:choice?.message?.content?.trim().replace(/^\x60{3}(?:json)?\s*|\s*\x60{3}$/gi,'');
      const result=JSON.parse(content??'');
      if(result&&typeof result==='object'&&!Array.isArray(result)) return result;
    }catch(error){if(!(error instanceof SyntaxError))throw error;}
    observe('validation',{status:'failed',error:'模型输出无法解析为 JSON 对象。'});
    if(!strict&&!attempt) {
      observe('retry',{attempt:attempt+2,reason:'JSON 解析'});
      if(correctionPrompt) messages[0]={role:'system',content:correctionPrompt()};
      messages.push({role:'user',content:flowPrompts.retry});
    }
  }
  throw Error('模型返回的方案格式无法解析，请重试或缩小本次规划范围。');
}

export function plannerMessages(context,skill,correction='',prompt,correcting=Boolean(correction)) {
  const modifying=Boolean(context.target?.selected);
  const variables={workspace_name:context.workspace,target_name:context.target?.title};
  const instructions=prompt ? renderPrompt(prompt,variables) : undefined;
  const options={modifying,correcting};
  const messages=[
    {role:'system',content:plannerPrompt(skill,options,instructions)},
    {role:'user',content:JSON.stringify(context)},
  ];
  if(correction) messages.push({role:'user',content:`${flowPrompts.repair}${correction}`});
  return {messages,files:injectedFiles(options),version:prompt?.id??'mvp-1.0'};
}

export function complete(context,skill,correction='',prompt,parameters) {
  const assemble=(correcting)=>{
    const start=performance.now();
    try {return {...plannerMessages(context,skill,correction,prompt,correcting),ms:Math.round(performance.now()-start)};}
    catch(error) {
      observe('stageFailure',{stage:'prompt',error:error.message,durationMs:Math.round(performance.now()-start)});
      throw error;
    }
  };
  const initial=assemble(Boolean(correction));
  const record=({messages,files,version,ms})=>{
    observe('render',{version,files,ms});
    return messages[0].content;
  };
  record(initial);
  return requestJson(initial.messages,()=>record(assemble(true)),parameters);
}

export function testModel() {
  return requestJson([
    {role:'system',content:'仅输出严格 JSON 对象。'},
    {role:'user',content:'返回 {"kind":"reply","reply":"连接成功"}。这是连接测试。'},
  ]);
}
