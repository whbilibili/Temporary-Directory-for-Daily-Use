import { mkdirSync, readFileSync, readdirSync, renameSync, writeFileSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { randomUUID } from 'node:crypto';
import { config } from './mcp.mjs';

const root = join(process.env.DATA_DIR || '.data', 'config-evaluation');
export const unknown = '未知';
export function fail(message, status = 400) {
  throw Object.assign(new Error(message), {status});
}
function secrets() {
  const connection=config();
  return [connection.token,connection.url,process.env.NOCODB_MCP_TOKEN,
    process.env.MODEL_API_KEY,process.env.DEEPSEEK_API_KEY,process.env.OPS_PUBLISH_TOKEN,
    process.env.MODEL_BASE_URL].filter(x=>x && x.length>=4);
}
const sensitiveKey = /^(?:authorization|(?:xc[-_])?(?:mcp[-_])?token|access[_-]?token|api[_-]?key|password|secret|cookie|headers)$/i;
export function safeText(value) {
  let clean=String(value);
  for (const secret of secrets()) clean=clean.replaceAll(secret,'[已隐藏]');
  return clean.replace(/https?:\/\/[^\s<>"']*(?:@|\?)[^\s<>"']*/gi,'[地址已隐藏]')
    .replace(/(?:Bearer|Basic)\s+[a-z\d._~+/=-]+|\b(?:sk-|ghp_|github_pat_|xox[bpas]-)[a-z\d_-]+|\beyJ[\w-]+\.[\w-]+\.[\w-]+/gi,'[凭据已隐藏]')
    .replace(/(?:api[_-]?key|authorization|(?:xc[-_])?(?:mcp[-_])?token|password|secret|cookie|密码|密钥)["']?\s*[:=：]\s*[^\s,;，。}]+/gi,'[凭据已隐藏]')
    .replace(/[\w.+-]+@[\w.-]+\.[a-z]{2,}/gi,'[邮箱已隐藏]')
    .replace(/(?<!\d)1[3-9]\d{9}(?!\d)/g,'[手机号已隐藏]');
}
export function sanitized(value) {
  if (typeof value==='string') return safeText(value);
  if (Array.isArray(value)) return value.map(sanitized);
  if (value && typeof value==='object') return Object.fromEntries(Object.entries(value)
    .filter(([key])=>!sensitiveKey.test(key)).map(([key,val])=>[safeText(key),sanitized(val)]));
  return value;
}
// Only allowlisted application fields reach here. Reject common paste mistakes before persistence.
export function credentialFree(value) {
  const known = secrets();
  const suspect = /(?:Bearer|Basic)\s+[a-z\d._~+/=-]{5,}|\b(?:sk-|ghp_|github_pat_|xox[bpas]-)[a-z\d_-]{6,}|\beyJ[\w-]+\.[\w-]+\.[\w-]+|-----BEGIN .*PRIVATE KEY|(?:api[_-]?key|authorization|(?:xc[-_])?(?:mcp[-_])?token|password|secret|cookie|密码|密钥)["']?\s*[:=：]\s*\S|https?:\/\/[^\s<>"']*(?:@|\?)[^\s<>"']*/i;
  function visit(item) {
    if (typeof item === 'string' && (suspect.test(item) || known.some(secret => item.includes(secret)))) {
      fail('检测到疑似凭据或带参数的地址，请仅保留脱敏内容或本地证据编号。');
    }
    if (item && typeof item === 'object') Object.entries(item).forEach(([key, val]) => { visit(key); visit(val); });
  }
  visit(value);
  return value;
}
function file(bucket, id) {
  if (!/^[\w-]{1,100}$/.test(id)) fail('记录编号无效。');
  return join(root, bucket, id + '.json');
}
export function get(bucket, id) {
  try { return JSON.parse(readFileSync(file(bucket,id),'utf8')); }
  catch (e) { if (e.code === 'ENOENT') fail('记录不存在。',404); throw e; }
}
export function all(bucket) {
  let files;
  try { files = readdirSync(join(root,bucket)); }
  catch(e) { if (e.code === 'ENOENT') return []; throw e; }
  return files.filter(f => f.endsWith('.json')).map(f => get(bucket,f.slice(0,-5)));
}
export function put(bucket, id, value, {trusted=false}={}) {
  if(!trusted) credentialFree(value);
  mkdirSync(join(root,bucket),{recursive:true,mode:0o700});
  const dest = file(bucket,id);
  const temp = dest + '.' + randomUUID() + '.tmp';
  try {
    writeFileSync(temp,JSON.stringify(value),{flag:'wx',mode:0o600});
    renameSync(temp,dest);
  } finally { rmSync(temp,{force:true}); }
  return value;
}
