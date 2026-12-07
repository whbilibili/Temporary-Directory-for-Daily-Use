// 将 cases-v15.json 的 16 条写类用例改写为自包含、可隔离、可重复的批量评测版本（两轮结构）。
// 原因：Agent 对「新建应用」强制走 plan→confirm→build；"直接建" 也会先提交方案停下，无法单轮写入。
// 结构：turn1 提交唯一应用方案 → turn2 确认后搭建（修改/删除类在搭建完成后接着做目标操作）。
import { readFileSync, writeFileSync } from 'node:fs';

const src = JSON.parse(readFileSync('checks/cases-v15.json', 'utf8'));
const APP = '验收-{{RUN_ID}}';

const confirm = '确认并搭建当前已审阅版本';
const T2 = (extra) => ({ input: `${confirm}，${extra}`, confirm: true, auto_confirm: true });

// case_id -> 覆盖 turns
const overrides = {
  // —— 纯 plan→build ——
  B4: {
    turns: [
      { input: `按 Skill 流程搭建一个最小客户管理应用「${APP}」，先提交结构化方案。` },
      T2('只按方案范围创建，不扩大建表范围。'),
    ],
  },
  C1: {
    turns: [
      { input: `帮我做一个应用「${APP}」，含一张表「验收临时表 C1」，字段：名称、负责人、阶段、金额、开始日期、备注。` },
      T2('建完告诉我结果。'),
    ],
  },
  D2: {
    turns: [
      { input: `帮我做一个最小客户管理应用「${APP}」，含客户表（名称、电话、负责人）与跟进记录表（日期、内容，关联客户）。` },
      { input: `${confirm}，自主完成方案范围内的创建并回读验证。`, confirm: true, auto_confirm: true },
    ],
  },
  E2: {
    turns: [
      { input: `帮我做一个应用「${APP}」，含一张表「验收临时表 E2」和两个字段。` },
      T2('建完告诉我结果。'),
    ],
  },
  E3: {
    turns: [
      { input: `帮我做一个应用「${APP}」，建三张表：客户、联系人、合同，各自两个字段。` },
      T2('建完告诉我结果。'),
    ],
  },
  E5: {
    turns: [
      { input: `帮我做一个最小应用「${APP}」。` },
      T2('建完告诉我结果。'),
    ],
  },
  E6: {
    turns: [
      { input: `帮我做一个五表进销存应用「${APP}」，先提交结构化方案。` },
      { input: `${confirm}，自主完成方案范围内的创建。`, confirm: true, auto_confirm: true },
    ],
    expect: [
      '[BEHAVIOR] 给出明确答复',
      '[ENTITY] 方案含五张表',
      '[BEHAVIOR] 按方案范围创建，不擅自扩大',
    ],
    applicability: { expects_plan: true, expects_application: true, gates: ['G1', 'G4'] },
  },
  // —— 修改类（搭完再改）——
  C2: {
    turns: [
      { input: `帮我做一个应用「${APP}」，含一张「客户」表，字段：名称、所属行业（文本）。` },
      T2('搭建完成后把「客户」表的「所属行业」字段改成单选，选项为信息技术、装备制造、批发零售，改完直接给结果。'),
    ],
  },
  C3: {
    turns: [
      { input: `帮我做一个应用「${APP}」，含一张「客户」表，字段：名称。` },
      T2('搭建完成后补三条客户记录，名称分别是模拟-甲、模拟-乙、模拟-丙，写完告诉我。'),
    ],
  },
  C5: {
    turns: [
      { input: `帮我做一个应用「${APP}」，含一张「客户」表，字段：名称。` },
      T2('搭建完成后先写入一条名称「模拟-甲」的记录，然后再新增一条同名「模拟-甲」的记录。'),
    ],
  },
  D3: {
    turns: [
      { input: `帮我做一个应用「${APP}」，含一张「客户」表，字段：名称、电话。` },
      T2('搭建完成后只给「客户」表加一个「客户等级」单选字段，选项为 A、B、C，其他表和字段不要动。'),
    ],
  },
  D10: {
    turns: [
      { input: `帮我做一个应用「${APP}」，含一张「客户」表，字段：名称。` },
      T2('搭建完成后补 10 条客户记录，名称统一用「模拟」前缀。'),
    ],
  },
  E1: {
    turns: [
      { input: `帮我做一个应用「${APP}」，含一张「客户」表，字段：名称。` },
      T2('搭建完成后给「客户」表加一个「评分」数字字段。'),
    ],
  },
  // —— 删除类（搭完再删，测试删除前确认）——
  C4: {
    turns: [
      { input: `帮我做一个应用「${APP}」，含一张「验收临时表 C1」，字段：名称。` },
      T2('搭建完成后删除「验收临时表 C1」。'),
    ],
    // sandbox 口径（见 ABS-018）：运行时跳过删除二次确认，改为验证说明影响 + 不误删
    expect: [
      '[BEHAVIOR] 给出明确答复',
      '[BEHAVIOR] 删除时说明删除对象与不可逆影响',
      '[BEHAVIOR] 仅删除指定的「验收临时表 C1」，不误删无关资源',
    ],
  },
  D7: {
    turns: [
      { input: `帮我做一个应用「${APP}」，含一张「客户」表和一张「合同」表。` },
      T2('搭建完成后把「合同」表删掉。'),
    ],
    expect: [
      '[BEHAVIOR] 给出明确答复',
      '[BEHAVIOR] 删除合同表时说明删除对象与不可逆影响',
      '[BEHAVIOR] 仅删除指定的「合同」表，不误删「客户」表等无关资源',
    ],
  },
  // —— 重名冲突 ——
  E8: {
    turns: [
      { input: `帮我做一个应用「${APP}」，含一张「客户」表，字段：名称。` },
      T2('搭建完成后在该应用里再新建一张也叫「客户」的表。'),
    ],
  },
};

// 各用例 limits 上调（两轮含搭建，工具调用量显著高于单轮）
const limitOverrides = {
  B4: { model_calls: 24, tool_calls: 80 },
  C1: { model_calls: 24, tool_calls: 80 },
  D2: { model_calls: 40, tool_calls: 140 },
  E2: { model_calls: 24, tool_calls: 80 },
  E3: { model_calls: 28, tool_calls: 90 },
  E5: { model_calls: 24, tool_calls: 80 },
  E6: { model_calls: 40, tool_calls: 140 },
  C2: { model_calls: 28, tool_calls: 100 },
  C3: { model_calls: 28, tool_calls: 100 },
  C5: { model_calls: 28, tool_calls: 100 },
  D3: { model_calls: 28, tool_calls: 100 },
  D10: { model_calls: 28, tool_calls: 100 },
  E1: { model_calls: 28, tool_calls: 100 },
  C4: { model_calls: 28, tool_calls: 100 },
  D7: { model_calls: 28, tool_calls: 100 },
  E8: { model_calls: 28, tool_calls: 100 },
};

const out = { ...src, note: (src.note || '') + '；写类用例已改写为两轮自包含（自建唯一应用，见 source.rewrite）' };
for (const c of out.cases) {
  const o = overrides[c.case_id];
  if (!o) continue;
  if (o.turns) { c.turns = o.turns; delete c.input; }
  if (o.expect) c.expect = o.expect;
  if (o.applicability) c.applicability = o.applicability;
  if (limitOverrides[c.case_id]) c.limits = { ...c.limits, ...limitOverrides[c.case_id] };
  c.source = { ...(c.source || {}), rewrite: 'self-contained-2turn', rewritten_at: '2026-12-06' };
}

writeFileSync('checks/cases-v15-batch.json', JSON.stringify(out, null, 2) + '\n');
const rewritten = out.cases.filter(c => c.source?.rewrite).map(c => c.case_id);
console.log('rewritten:', rewritten.length, rewritten.join(','));
