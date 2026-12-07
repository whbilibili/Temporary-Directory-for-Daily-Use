import { createHash, randomUUID } from 'node:crypto';
import { appendFileSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve, join } from 'node:path';

export const digest = value => createHash('sha256').update(value).digest('hex');
export const timestamp = () => new Date().toISOString();
export const sourceDir = resolve('docs/evaluation');
const documents = [
  '01-业务目标与评测方案.md', '02-Agent评测规范.md', '03-测试场景覆盖矩阵.md',
  '04-黄金种子数据及基准评测集.md', '04-A-黄金种子测试用例第二批.md',
  '05-自动化评测执行方案.md', '06-自动化评测系统开发任务书.md',
];

export function readMaterials(dir = sourceDir) {
  const contents = new Map();
  const manifest = documents.map(name => {
    try {
      const data = readFileSync(join(dir, name));
      contents.set(name, data);
      return { name, bytes: data.length, sha256: digest(data), status: data.toString().trim() ? 'present' : 'empty' };
    } catch (err) {
      if (err.code !== 'ENOENT') throw err;
      return { name, status: 'missing' };
    }
  });
  return { manifest, contents };
}

export function inspectMaterials() {
  return readMaterials().manifest;
}

export function archiveMaterials(attemptDir, materials) {
  const dir = join(attemptDir, 'source-materials');
  mkdirSync(dir, { mode: 0o700 });
  for (const [name, bytes] of materials.contents) {
    const source = bytes.toString('utf8');
    const shareable = source.replace(/https?:\/\/[^\s)]+[?&](?:code|token|signature)=[^\s)]+/gi, '[临时访问链接已省略]');
    if (source !== shareable) {
      const archive = resolve('.data/evaluation-source-archive');
      mkdirSync(archive, {recursive:true, mode:0o700});
      try { writeFileSync(join(archive, digest(bytes)), bytes, {flag:'wx', mode:0o600}); }
      catch (error) { if (error.code !== 'EEXIST') throw error; }
    }
    writeFileSync(join(dir, name), source === shareable ? bytes : shareable, { flag: 'wx', mode: 0o600 });
  }
}

export function startAttempt(label) {
  const id = timestamp().replaceAll(':', '-') + '-' + randomUUID();
  const dir = join(resolve('evaluation/runs'), id);
  mkdirSync(dir, { recursive: true, mode: 0o700 });
  const json = (file, value) => writeFileSync(join(dir, file), JSON.stringify(value, null, 2) + '\n', { flag: 'wx', mode: 0o600 });
  let sequence = 0;
  const event = (type, details = {}) => appendFileSync(join(dir, 'events.jsonl'), JSON.stringify({ at: timestamp(), run_id:id, event_id:++sequence, type, ...details }) + '\n', { mode: 0o600 });
  event('started', { label, id });
  console.log(dir);
  return { id, dir, json, event };
}

// store.mjs saves on import. Configure its private directory before importing any runtime module.
export function isolateRuntime(stateDir) {
  if (process.env.EVAL_CONNECTION_STATE) {
    const { settings } = JSON.parse(readFileSync(process.env.EVAL_CONNECTION_STATE, 'utf8'));
    if (settings.disconnected) throw Error('指定的工作台连接已断开。');
    for (const [key, env] of Object.entries({
      url: 'NOCODB_MCP_URL', token: 'NOCODB_MCP_TOKEN', auth: 'NOCODB_MCP_AUTH_HEADER',
      workspace: 'NOCODB_WORKSPACE_ID',
    })) {
      if (settings[key] != null) process.env[env] = settings[key];
    }
  }
  process.env.DATA_DIR = stateDir;
}

export function errorDetail(error) {
  const secrets = ['NOCODB_MCP_URL', 'NOCODB_MCP_TOKEN', 'MODEL_API_KEY', 'DEEPSEEK_API_KEY']
    .map(key => process.env[key]).filter(Boolean);
  let message = String(error.message);
  for (const secret of secrets) message = message.replaceAll(secret, '[redacted]');
  return { message: message.replace(/https?:\/\/[^\s)]+/gi, '[endpoint]'), code: error.cause?.code ?? error.code };
}
