import { plannerPrompt } from './prompt.mjs';
import { channel } from 'node:diagnostics_channel';

const modelEvents=channel('noco-ai-builder.model');
export const modelName=()=>process.env.MODEL_NAME||'deepseek-flash';
async function requestJson(messages, correctionPrompt) {
  const base=(process.env.MODEL_BASE_URL||'https://api.deepseek.com').replace(/\/$/,'');
  const apiKey=process.env.MODEL_API_KEY||process.env.DEEPSEEK_API_KEY;
  if(!apiKey) throw Error('服务端未配置大模型 API Key。');
  for(let attempt=0;attempt<2;attempt++) {
    const started=performance.now();
    if(modelEvents.hasSubscribers) modelEvents.publish({phase:'request',model:modelName(),attempt:attempt+1});
    const response=await fetch(`${base}/chat/completions`,{
      method:'POST',headers:{'Content-Type':'application/json',Authorization:`Bearer ${apiKey}`},redirect:'error',
      body:JSON.stringify({model:modelName(),messages,response_format:{type:'json_object'},temperature:0.2,max_tokens:11000,...(process.env.MODEL_THINKING?{thinking:{type:process.env.MODEL_THINKING}}:{})}),
      signal:AbortSignal.timeout(95_000),
    }).catch(error=>{
      if(modelEvents.hasSubscribers) modelEvents.publish({phase:'transport_error',code:error.cause?.code??error.name,ms:Math.round(performance.now()-started)});
      throw error;
    });
    if(!response.ok) {
      if(modelEvents.hasSubscribers) modelEvents.publish({phase:'http_error',status:response.status,ms:Math.round(performance.now()-started)});
      throw Error(`大模型请求失败（HTTP ${response.status}）。`);
    }
    const result=await response.json();
    const choice=result.choices?.[0];
    if(modelEvents.hasSubscribers) modelEvents.publish({phase:'response',model:result.model,ms:Math.round(performance.now()-started),
      finish:choice?.finish_reason,usage:result.usage,content:choice?.message?.content});
    if(choice?.finish_reason==='length') throw Error('模型输出超出长度限制，请缩小单次规划范围。');
    try {
      const content=choice?.message?.content?.trim().replace(/^\x60{3}(?:json)?\s*|\s*\x60{3}$/gi,'');
      const result=JSON.parse(content??'');
      if(result&&typeof result==='object'&&!Array.isArray(result)) return result;
    }catch(error){if(!(error instanceof SyntaxError))throw error;}
    if(!attempt) {
      if(correctionPrompt) messages[0]={role:'system',content:correctionPrompt()};
      messages.push({role:'user',content:'上次响应未能解析。重新生成严格 JSON，仅使用英文双引号和半角标点。不要包含尾随逗号、注释或 Markdown。保留当前的模拟数据要求。'});
    }
  }
  throw Error('模型返回的方案格式无法解析，请重试或缩小本次规划范围。');
}

export function complete(context,skill,correction='') {
  const modifying=Boolean(context.target?.selected);
  const messages=[
    {role:'system',content:plannerPrompt(skill,{modifying,correcting:Boolean(correction)})},
    {role:'user',content:JSON.stringify(context)},
  ];
  if(correction) messages.push({role:'user',content:`修正上一份输出的结构或引用，再从头输出完整 JSON。校验问题：${correction}`});
  return requestJson(messages,()=>plannerPrompt(skill,{modifying,correcting:true}));
}

export function testModel() {
  return requestJson([
    {role:'system',content:'仅输出严格 JSON 对象。'},
    {role:'user',content:'返回 {"kind":"reply","reply":"连接成功"}。这是连接测试。'},
  ]);
}
