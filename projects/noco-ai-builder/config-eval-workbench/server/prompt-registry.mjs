import { randomUUID, timingSafeEqual } from 'node:crypto';
import { z } from 'zod';
import { systemInstructions } from './prompt.mjs';
import { credentialFree, fail, get, put } from './desk-storage.mjs';
import { inspectTemplate, promptVariables } from './prompt-variables.mjs';

export const originalPrompt = Object.freeze({id:'mvp-1.0', content:systemInstructions, actor:'MVP 1.0', note:'内置系统指令'});
const empty = {activeId:originalPrompt.id, versions:[originalPrompt], drafts:[], history:[]};
const persist = value => put('operations','prompts',value);
export function promptRegistry() {
  try { return get('operations','prompts'); }
  catch (error) { if (error.status===404) return structuredClone(empty); throw error; }
}
export function resolvePrompt(id) {
  const registry = promptRegistry();
  return registry.versions.find(v=>v.id===(id??registry.activeId)) ?? fail('发布版本不存在。',404);
}
export function selectPrompt(id) {
  const registry = promptRegistry();
  return [...registry.versions,...registry.drafts].find(v=>v.id===id) ?? fail('Prompt 版本不存在。',404);
}
export function renderPrompt(prompt, values) {
  if(prompt.id===originalPrompt.id) return prompt.content;
  const inspected = inspectTemplate(prompt.content,values);
  if (inspected.errors.length) fail(inspected.errors.map(e=>e.message).join('。'));
  return inspected.rendered;
}
const content = z.string().max(16000).refine(s=>s.trim().length>0,'请输入系统 Prompt。');
const id = z.string().min(1).max(100);
export const variableValues = z.object(Object.fromEntries(Object.keys(promptVariables).map(name=>[name,z.string().max(240).optional()]))).strict().default({});
const confirmation = {confirm:z.literal(true), activeId:id, note:z.string().trim().min(1).max(500)};
export function saveDraft(body) {
  const input = credentialFree(z.object({content,baseId:id}).strict().parse(body));
  const registry = promptRegistry();
  resolvePrompt(input.baseId);
  const draft = { ...input,id:randomUUID(),createdAt:new Date().toISOString() };
  registry.drafts.unshift(draft);
  persist(registry);
  return draft;
}
export function operator(req, required=false) {
  const key = process.env.OPS_PUBLISH_TOKEN;
  const actor = process.env.OPS_OPERATOR_NAME?.trim();
  const supplied = req.get('x-ops-token')??'';
  if (key && actor) {
    const expected = Buffer.from(key), actual = Buffer.from(supplied);
    if (actual.length===expected.length && timingSafeEqual(actual,expected)) return actor;
  }
  if (required) fail('需要服务端配置的运营授权和有效令牌。',403);
  return null;
}
export function activatePrompt(body,actor,action) {
  const {versionId,activeId,note} = credentialFree(z.object({versionId:id,...confirmation}).strict().parse(body));
  const registry = promptRegistry();
  if (registry.activeId!==activeId) fail('生效版本已变化，请刷新后重新确认。',409);
  const candidate = (action==='publish'?registry.drafts:registry.versions).find(v=>v.id===versionId);
  if (!candidate) fail('待确认版本不存在。',404);
  const errors = candidate.id===originalPrompt.id?[]:inspectTemplate(candidate.content).errors;
  if (errors.length) fail(errors.map(e=>e.message).join('。'));
  const at = new Date().toISOString();
  const version = action==='publish' ? {
    id:randomUUID(),content:candidate.content,baseId:candidate.baseId,draftId:candidate.id,actor,note,createdAt:at,
  } : candidate;
  if (action==='publish') registry.versions.unshift(version);
  registry.history.unshift({id:randomUUID(),action,actor,note,at,from:activeId,to:version.id});
  registry.activeId=version.id;
  persist(registry);
  return version;
}
