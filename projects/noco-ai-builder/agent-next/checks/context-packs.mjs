import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadContext, resolveSkillPack, skillPacks } from '../core/context.mjs';

const contextOf = (pack, enabled = true) => loadContext('v1.3', enabled, undefined, '', null, true, pack);

// SKILL.md 索引本来就会列出全部四份流程文件，这里只断言正文段落是否注入。
const injected = (system, path) => system.includes(`## abs-app-builder/${path}\n\n`);

test('切片只注入本轮需要的流程文件', () => {
  const plan = contextOf('plan').system;
  assert.ok(injected(plan, 'SKILL.md'));
  assert.ok(injected(plan, 'workflows/plan.md'));
  assert.ok(!injected(plan, 'workflows/build.md'));
  assert.ok(!injected(plan, 'workflows/correction.md'));
  assert.match(plan, /本轮只提供以下文件/);

  const build = contextOf('build').system;
  assert.ok(injected(build, 'workflows/build.md'));
  assert.ok(!injected(build, 'workflows/modify.md'));
  assert.ok(injected(build, 'references/operation-rules.md'));
});

test('切片体积明显小于全量注入', () => {
  const full = contextOf('full').skill;
  for (const pack of ['plan', 'build', 'modify', 'correction', 'operate']) {
    const skill = contextOf(pack).skill;
    assert.equal(skill.pack, pack);
    assert.equal(skill.docs.length, skillPacks[pack].length);
    assert.equal(skill.mode, 'routed-injection');
    assert.ok(skill.chars < full.chars * 0.7, `${pack} 应小于全量的 70%`);
  }
});

test('全量模式保持原有 11 份文件及顺序', () => {
  const skill = contextOf('full').skill;
  assert.equal(skill.mode, 'full-system-injection');
  assert.equal(skill.docs.length, 11);
  assert.equal(skill.docs[0], 'SKILL.md');
  assert.equal(skill.docs.at(-1), 'references/operation-rules.md');
});

test('route 到切片的映射', () => {
  assert.equal(resolveSkillPack('plan'), 'plan');
  assert.equal(resolveSkillPack('plan_read'), 'plan');
  assert.equal(resolveSkillPack('operate', { confirmed: true }), 'build');
  assert.equal(resolveSkillPack('operate', { resume: true }), 'build');
  assert.equal(resolveSkillPack('operate', { planConfirmed: true }), 'build');
  assert.equal(resolveSkillPack('operate'), 'operate');
  assert.equal(resolveSkillPack('read'), 'core');
});

test('关闭 Skill 时不注入任何文件', () => {
  const skill = contextOf('plan', false).skill;
  assert.equal(skill.enabled, false);
  assert.equal(skill.pack, null);
  assert.deepEqual(skill.docs, []);
  assert.equal(skill.files, undefined);
});
