import { createHash } from 'node:crypto';
import { closeSync, constants, fstatSync, lstatSync, openSync, readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const name='abs-app-builder';
const directory=new URL('../skills/abs-app-builder/',import.meta.url);
export const documents=Object.freeze([
  'SKILL.md',
  'references/nocodb-runtime.md',
  'workflows/plan.md',
  'workflows/build.md',
  'workflows/modify.md',
  'workflows/correction.md',
  'references/abs-app-model.md',
  'references/application-design.md',
  'references/table-modeling.md',
  'references/dashboard-design.md',
  'references/operation-rules.md',
]);

export function readSkillFile(path) {
  if (!documents.includes(path)) throw Object.assign(Error('该文件不在 Skill 登记范围内。'),{status:404});
  const root=fileURLToPath(directory);
  const parent=dirname(root.slice(0,-1));
  const parts=path.split('/');
  const filename=join(root,path);
  for (const location of [parent,root,...parts.slice(0,-1).map((_,i)=>join(root,...parts.slice(0,i+1)))]) {
    const info=lstatSync(location.replace(/\/$/,''));
    if (!info.isDirectory() || info.isSymbolicLink()) throw Error('Skill 目录不可读取。');
  }
  const fd=openSync(filename,constants.O_RDONLY|constants.O_NOFOLLOW|constants.O_NONBLOCK);
  try {
    if (!fstatSync(fd).isFile()) throw Error('Skill 文档必须是普通文件。');
    return readFileSync(fd,'utf8');
  } finally { closeSync(fd); }
}
export function loadBuilderSkill() {
  const text={};
  for(const path of documents) {
    let source;
    try { source=readSkillFile(path); }
    catch { throw Error(`无法加载 ${name} Skill 的 ${path}。`); }
    if(!source.trim()) throw Error(`${name} Skill 的 ${path} 为空。`);
    text[path]=source;
  }
  const revision=createHash('sha256').update(JSON.stringify(text)).digest('hex');
  return {name,revision,text};
}

export function injectedFiles({modifying, correcting}) {
  const excluded=new Set([
    ...(!modifying?['workflows/modify.md']:[]),
    ...(!correcting?['workflows/correction.md']:[]),
  ]);
  return documents.filter(path=>!excluded.has(path));
}
export function planningInstructions(skill, options) {
  return injectedFiles(options).map(path=>`## ${skill.name}/${path}\n\n${skill.text[path]}`).join('\n\n');
}
