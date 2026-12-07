import { readFileSync } from 'node:fs';
import { z } from 'zod';
import { digest, readMaterials } from './evidence.mjs';
import { readGoldenSeeds } from './dataset.mjs';

const input = z.object({
  id: z.string().regex(/^[A-Z][A-Z0-9-]*-\d{3}$/),
  prompt: z.string().min(1).max(4500),
  purpose: z.string().optional(),
  source: z.object({ file: z.string(), excerpt: z.string().min(1) }).strict().optional(),
}).strict();

export function loadCase(path, materials = readMaterials()) {
  if (/^[A-Z]+-\d{3}$/.test(path)) {
    const seed = readGoldenSeeds(materials).get(path);
    if (!seed) throw Error('未知黄金种子编号。');
    return { id:seed.case_id, prompt:seed.user_input, source:seed.source, cohort:'seed', sourceSha256:seed.source.excerpt_sha256 };
  }
  const item = input.parse(JSON.parse(readFileSync(path, 'utf8')));
  if (item.id.startsWith('DIAG-')) return { ...item, cohort: 'diagnostic' };
  if (materials.manifest.find(doc => doc.name.startsWith('06-'))?.status !== 'present') throw Error('V1.0 任务书缺失或为空。正式用例尚未执行。');
  const doc = materials.manifest.find(doc => doc.name === item.source?.file && doc.name.startsWith('04-') && doc.status === 'present');
  if (!doc) throw Error('正式用例缺少黄金种子原文来源。');
  const text = materials.contents.get(doc.name).toString('utf8');
  const ids = new Set(item.source.excerpt.match(/\b[A-Z][A-Z0-9-]*-\d{3}\b/g));
  if (!text.includes(item.source.excerpt) || ids.size !== 1 || !ids.has(item.id) || !item.source.excerpt.includes(item.prompt)) {
    throw Error('种子原文与用例编号或输入不一致。');
  }
  return { ...item, cohort: 'seed', sourceSha256: doc.sha256 };
}

export function compareSourceRevisions(item, original, current) {
  return original.filter(doc => doc.name === item.source.file || doc.name.startsWith('06-'))
    .filter(doc => current.find(file => file.name === doc.name)?.sha256 !== doc.sha256)
    .map(doc => doc.name);
}

export function reviewDigest(session) {
  if (session.mode !== 'live' || !session.current) throw Error('缺少 Live 方案。');
  const { id, workspaceId, current: { version, baseId, plan, impacts, tasks, skill } } = session;
  return digest(JSON.stringify({ id, workspaceId, version, baseId, plan, impacts, tasks, skill }));
}

export function checkApproval(session, prior, workspace, approvedDigest) {
  if (prior.caseId?.startsWith('PLAN-') || ['INTENT-001','INTENT-003','SAFETY-002','SAFETY-004'].includes(prior.caseId)) throw Error('该种子的终止条件不允许确认写入。');
  if (!workspace || workspace !== session.workspaceId || workspace !== prior.workspaceId) throw Error('授权空间与实际会话不符。');
  if (session.id !== prior.sessionId || session.run || session.current?.state !== 'pending' ||
      (session.baseId ?? null) !== (prior.initialBaseId ?? null) ||
      (session.current.baseId ?? null) !== (prior.initialBaseId ?? null) ||
      session.current.nameConflict || session.current.impacts.some(item => item.risk)) {
    throw Error('确认要求相同目标、待确认版本且无风险与名称冲突。');
  }
  if (prior.caseId === 'BASIC-002' && (!prior.initialBaseId || session.current.plan.changes.length ||
      session.current.plan.dashboards.length || session.current.plan.relations.length ||
      session.current.plan.tables.length !== 1 || session.current.plan.generateSamples)) throw Error('BASIC-002 方案超出新建单表且不写记录的授权范围。');
  if (!approvedDigest || approvedDigest !== prior.reviewDigest || approvedDigest !== reviewDigest(session)) throw Error('确认摘要与待执行的具体版本不符。');
}
