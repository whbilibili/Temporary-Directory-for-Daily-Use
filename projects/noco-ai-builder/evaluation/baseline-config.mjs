import { readFileSync, readdirSync } from 'node:fs';
import { release } from 'node:os';
import { join } from 'node:path';
import { isDeepStrictEqual } from 'node:util';
import { digest, inspectMaterials } from './evidence.mjs';

export const baselineVersion=2;
const fileHash=path=>digest(readFileSync(path));
function sourceHashes(directory,{recursive=true,extensions=/\.(mjs|md|json)$/}={}) {
  return Object.fromEntries(readdirSync(directory,{recursive,withFileTypes:true})
    .filter(file=>file.isFile()&&extensions.test(file.name))
    .map(file=>join(file.parentPath??file.path,file.name)).sort().map(file=>[file,fileHash(file)]));
}
function canonical(value) {
  if(Array.isArray(value)) return value.map(canonical);
  if(!value||typeof value!=='object') return value;
  return Object.fromEntries(Object.keys(value).sort().map(key=>[key,canonical(value[key])]));
}
export const configDigest=value=>digest(JSON.stringify(canonical(value)));

function endpointIdentity(endpoint) {
  const {origin,pathname}=new URL(endpoint);
  return configDigest([origin,pathname.replace(/\/$/,'')]);
}

export function modelSettings() {
  const model=process.env.MODEL_NAME||'deepseek-flash';
  const endpoint=process.env.MODEL_BASE_URL||'https://api.deepseek.com';
  const thinking=process.env.MODEL_THINKING||null;
  return {
    agent:{model,endpoint:endpointIdentity(endpoint),thinking,format:'json_object',temperature:0.2,maxOutputTokens:11000},
    judge:{model:process.env.EVAL_JUDGE_MODEL||model,endpoint:endpointIdentity(process.env.EVAL_JUDGE_URL||endpoint),
      thinking,format:'json_object',temperature:0,maxOutputTokens:2500},
  };
}

export function localBaselineState(sources=inspectMaterials()) {
  if(sources.some(item=>item.status!=='present')) throw Error('评测规范缺失或为空，无法登记正式基线。');
  return {
    runtime:sourceHashes('server'),workbench:sourceHashes('src',{extensions:/\.(mjs|jsx|css|html)$/}),
    skill:sourceHashes('skills'),dependencyLock:fileHash('package-lock.json'),
    runner:{...sourceHashes('evaluation',{recursive:false,extensions:/\.mjs$/}),...sourceHashes('evaluation/fixtures'),
      ...sourceHashes('evaluation/prompts'),...sourceHashes('evaluation/schemas')},
    sources,dataset:fileHash('evaluation/datasets/golden_seeds.jsonl'),models:modelSettings(),
    runtimeEnvironment:{node:process.version,platform:process.platform,arch:process.arch,osRelease:release()},
  };
}

export async function observeBaselineEnvironment(mcp,workspaceId) {
  const {config,list,idOf}=await import('../server/mcp.mjs');
  const connection=config();
  const workspaces=list(await mcp.call('listWorkspaces',{}),'workspaces');
  if(!workspaces.some(workspace=>idOf(workspace)===workspaceId)) throw Error('未在当前 Live 连接中读到指定测试空间。');
  const tools=[...mcp.tools].sort((a,b)=>a.name.localeCompare(b.name));
  if(!tools.length||tools.some(tool=>!tool.name||!tool.inputSchema)) throw Error('Live 工具契约不完整。');
  const identity=tools.some(tool=>tool.name==='whoami') ? await mcp.call('whoami',{}) : null;
  return {
    workspaceId,endpoint:endpointIdentity(connection.url),authHeader:connection.auth,
    server:mcp.serverVersion??null,toolCount:tools.length,toolContractSha256:configDigest(tools),
    identitySha256:identity?configDigest(identity):null,
  };
}

export function readBaseline(file) {
  const config=JSON.parse(readFileSync(file,'utf8'));
  const {baselineId,...payload}=config;
  if(config.version!==baselineVersion||baselineId!==configDigest(payload)||!Array.isArray(config.cases)||
    !config.local||!config.environments) throw Error('基线清单格式或摘要无效。');
  return config;
}

export function checkBaselineLocal(config,actual) {
  const different=Object.keys(actual).filter(key=>!isDeepStrictEqual(config.local[key],actual[key]));
  if(different.length) throw Error('冻结版本与当前配置不符：'+different.join('、'));
}

export function checkBaselineEnvironment(config,environment,actual) {
  if(!Object.hasOwn(config.environments,environment)||!isDeepStrictEqual(config.environments[environment],actual)) {
    throw Error('Live 工作空间、连接身份或工具契约与冻结记录不符。');
  }
}
