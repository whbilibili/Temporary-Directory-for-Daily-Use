import { createHash } from 'node:crypto';
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';

const promptDir = new URL('../prompts/', import.meta.url);
const skillDir = new URL('../skills/application-builder/', import.meta.url);
const digest = value => createHash('sha256').update(value).digest('hex');
const filename = version => {
  if (typeof version !== 'string' || !/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/.test(version)) {
    throw Object.assign(Error('版本仅支持字母、数字、点、下划线和短横线。'), { status: 400 });
  }
  return `system-${version}.md`;
};

export function promptCatalog(directory = promptDir) {
  return readdirSync(directory, { withFileTypes: true }).filter(entry => entry.isFile())
    .map(entry => /^system-([A-Za-z0-9][A-Za-z0-9._-]{0,63})\.md$/.exec(entry.name)?.[1])
    .filter(Boolean).sort();
}

export function loadPrompt(version, directory = promptDir) {
  if (!promptCatalog(directory).includes(version)) throw Object.assign(Error('找不到指定 Prompt 版本。'), { status: 404 });
  const content = readFileSync(new URL(filename(version), directory), 'utf8');
  return { version, content, sha256: digest(content), ready: Boolean(content.trim()) };
}

export function savePrompt(version, content, directory = promptDir) {
  const file = filename(version);
  if (typeof content !== 'string' || !content.trim() || Buffer.byteLength(content) > 256 * 1024) {
    throw Object.assign(Error('请输入完整 Prompt，大小上限为 256 KiB。'), { status: 400 });
  }
  try {
    writeFileSync(new URL(file, directory), content, { flag: 'wx', mode: 0o600 });
  } catch (error) {
    if (error.code === 'EEXIST') throw Object.assign(Error('该版本已存在，请使用新版本号。'), { status: 409 });
    throw error;
  }
  return loadPrompt(version, directory);
}

// Preserve the original loader's file order and revision calculation.
const documents = [
  'SKILL.md', 'references/nocodb-runtime.md', 'workflows/plan.md', 'workflows/build.md',
  'workflows/modify.md', 'workflows/correction.md', 'references/abs-app-model.md',
  'references/application-design.md', 'references/table-modeling.md',
  'references/dashboard-design.md', 'references/operation-rules.md',
];

// 按轮次切片：流程文件互斥，只注入本轮确实会用到的部分。
// 顺序沿用 documents 的相对顺序，保证同一 pack 的 system 前缀稳定、可复用缓存。
const coreDocs = ['SKILL.md', 'references/nocodb-runtime.md'];
const writeDocs = ['references/abs-app-model.md', 'references/operation-rules.md'];
export const skillPacks = {
  core: coreDocs,
  plan: [...coreDocs, 'workflows/plan.md'],
  build: [...coreDocs, 'workflows/build.md', ...writeDocs],
  modify: [...coreDocs, 'workflows/modify.md', ...writeDocs],
  correction: [...coreDocs, 'workflows/correction.md', 'references/abs-app-model.md'],
  operate: [...coreDocs, 'workflows/build.md', 'workflows/modify.md', 'workflows/correction.md', ...writeDocs],
  full: documents,
};

// 只有确认后执行和续建才确定是 Build；其余 operate 轮先给修改与恢复流程。
export function resolveSkillPack(route, { confirmed = false, resume = false, planConfirmed = false } = {}) {
  if (route === 'plan' || route === 'plan_read') return 'plan';
  if (route === 'operate') return confirmed || resume || planConfirmed ? 'build' : 'operate';
  if (route === 'execute') return 'build';
  return 'core';
}

export function promptOnly(prompt) {
  return {prompt, skill:{enabled:false,name:'abs-app-builder',mode:'disabled',pack:null,docs:[]}, runtimeContext:null, protocol:null,
    frameworkInstructions:[], system:prompt.content, systemSha256:digest(prompt.content)};
}

export function loadContext(version, skillEnabled, directory, workspaceId = '', state = null, business = true, pack = 'full') {
  const prompt = loadPrompt(version, directory);
  if (!business) return promptOnly(prompt);
  const docs = skillPacks[pack] ?? documents;
  const skill = {
    enabled: skillEnabled, name: 'abs-app-builder',
    mode: skillEnabled ? (pack === 'full' ? 'full-system-injection' : 'routed-injection') : 'disabled',
    pack: skillEnabled ? pack : null, docs: skillEnabled ? docs : [],
  };
  let system = prompt.content;
  if (skillEnabled) {
    skill.files = Object.fromEntries(docs.map(path => [path, readFileSync(new URL(path, skillDir), 'utf8')]));
    skill.chars = docs.reduce((sum, path) => sum + skill.files[path].length, 0);
    skill.revision = digest(JSON.stringify(skill.files));
    const header = pack === 'full' ? '' :
      `## ${skill.name}/本轮注入\n\n本轮只提供以下文件：${docs.join('、')}。未列出的流程或参考文件不在本轮上下文中，不要臆测其内容或引用其中步骤。\n\n`;
    system += '\n\n' + header + docs.map(path => `## ${skill.name}/${path}\n\n${skill.files[path]}`).join('\n\n');
  }
  const runtimeContext = workspaceId ? { workspaceId, text: `当前会话绑定的 NocoDB 工作空间 ID：${workspaceId}。` } : null;
  if (runtimeContext) system += '\n\n## 会话环境\n\n' + runtimeContext.text;
  const protocol = { version: 'v1', content: readFileSync(new URL('../protocol/playground-v1.md', import.meta.url), 'utf8'), state };
  system += '\n\n' + protocol.content;
  if (state) system += '\n当前任务状态（服务端）\n' + JSON.stringify(state);
  return { prompt, skill, protocol, runtimeContext, frameworkInstructions: [], system, systemSha256: digest(system) };
}
