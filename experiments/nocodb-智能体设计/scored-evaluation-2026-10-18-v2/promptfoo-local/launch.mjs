import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { fileURLToPath } from 'node:url';
import { spawn, spawnSync } from 'node:child_process';

const here = path.dirname(fileURLToPath(import.meta.url));
const workspace = path.resolve(here, '../../../..');
const pinnedVersion = '0.124.1';
const state = path.join(here, '.state');
fs.mkdirSync(state, { recursive: true });
function supported(bin) {
  const p = spawnSync(bin, ['--version'], { encoding: 'utf8' });
  const v = /^v(\d+)\.(\d+)\.(\d+)/.exec(p.stdout || '');
  return p.status === 0 && v && (Number(v[1]) > 22 || Number(v[1]) === 22 && Number(v[2]) >= 22);
}
const node = [process.env.NOCO_EVAL_NODE_BIN, process.execPath,
  path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/bin/node')]
  .filter(Boolean).find(supported);
if (!node) throw new Error('需要Node >=22.22；可通过NOCO_EVAL_NODE_BIN指定。');
const candidates = [process.env.NOCO_PROMPTFOO_PACKAGE_DIR, path.join(here, 'node_modules/promptfoo'),
  path.join(workspace, 'inbox/2026-10-17-nocodb-agent-evaluation/fixed-test-pack/node_modules/promptfoo')].filter(Boolean);
const pkgDir = candidates.find(dir => {
  try { return JSON.parse(fs.readFileSync(path.join(dir, 'package.json'), 'utf8')).version === pinnedVersion; }
  catch { return false; }
});
if (!pkgDir) throw new Error('缺少固定版本Promptfoo 0.124.1；请按README在本目录安装。');
const cli = path.join(pkgDir, 'dist/src/entrypoint.js');
const env = { ...process.env, PROMPTFOO_CONFIG_DIR: state, PROMPTFOO_CACHE_PATH: path.join(here, '.cache'),
  PROMPTFOO_LOG_DIR: path.join(here, '.logs'), PROMPTFOO_DISABLE_TELEMETRY: '1', PROMPTFOO_DISABLE_UPDATE: '1',
  PROMPTFOO_DISABLE_SHARING: '1', PROMPTFOO_DISABLE_REMOTE_GENERATION: 'true', NOCO_VIEW_PORT: process.env.NOCO_VIEW_PORT || '15501' };
function sync(bin, args) {
  const p = spawnSync(bin, args, { cwd: here, env, stdio: 'inherit' });
  if (p.status !== 0) throw new Error(`子命令未完成，退出码${p.status}`);
}
function importResults() {
  sync('python3.12', [path.join(here, 'build_exports.py')]);
  const manifest = JSON.parse(fs.readFileSync(path.join(here, 'exports/import-manifest.json')));
  const ledgerFile = path.join(state, 'imported.json');
  const ledger = fs.existsSync(ledgerFile) ? JSON.parse(fs.readFileSync(ledgerFile)) : {};
  for (const item of manifest.evaluations) {
    if (ledger[item.evalId]) { console.log(`保留已有记录及人工批注：${item.title}`); continue; }
    sync(node, [cli, 'import', path.join(here, item.file)]);
    ledger[item.evalId] = { source_sha256: item.source_sha256, file: item.file };
    fs.writeFileSync(ledgerFile, JSON.stringify(ledger, null, 2) + '\n');
  }
}
const mode = process.argv[2] || 'view';
if (mode === 'runtime') {
  console.log(JSON.stringify({ node, promptfoo: pkgDir, version: pinnedVersion, state, port: env.NOCO_VIEW_PORT }, null, 2));
} else if (mode === 'import-results') { importResults(); }
else if (mode === 'cli') { sync(node, [cli, ...process.argv.slice(3)]); }
else if (mode === 'view') {
  importResults();
  const child = spawn(node, ['--require', path.join(here, 'localhost-only.cjs'), cli, 'view', state, '--port', env.NOCO_VIEW_PORT, '--no'], { cwd: here, env, stdio: 'inherit' });
  for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => child.kill(signal));
  child.on('exit', code => { process.exitCode = code ?? 1; });
} else throw new Error('可用命令：view / import-results / runtime / cli');
