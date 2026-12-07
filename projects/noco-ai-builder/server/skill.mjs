import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

const name='abs-app-builder';
const directory=new URL('../skills/abs-app-builder/',import.meta.url);
const documents=[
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
];

export function loadBuilderSkill() {
  const text={};
  for(const path of documents) {
    let source;
    try { source=readFileSync(new URL(path,directory),'utf8'); }
    catch { throw Error(`无法加载 ${name} Skill 的 ${path}。`); }
    if(!source.trim()) throw Error(`${name} Skill 的 ${path} 为空。`);
    text[path]=source;
  }
  const revision=createHash('sha256').update(JSON.stringify(text)).digest('hex');
  return {name,revision,text};
}

export function planningInstructions(skill, {modifying, correcting}) {
  const excluded=new Set([
    ...(!modifying?['workflows/modify.md']:[]),
    ...(!correcting?['workflows/correction.md']:[]),
  ]);
  const active=documents.filter(path=>!excluded.has(path));
  return active.map(path=>`## ${skill.name}/${path}\n\n${skill.text[path]}`).join('\n\n');
}
