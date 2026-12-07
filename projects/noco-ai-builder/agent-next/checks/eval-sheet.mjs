// 从 checks/prompt-cases.json 生成可直接填写的评测批次表。
// 用法：
//   node checks/eval-sheet.mjs --version v1.3 --batch 2026-12-05-v1.3-r1
//   node checks/eval-sheet.mjs --version v1.3 --ids A1,D1,D4,F1 --out evals/smoke.md
//   node checks/eval-sheet.mjs --version v1.3 --groups A,C --mode auto
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname } from 'node:path';

const args = Object.fromEntries(process.argv.slice(2).reduce((pairs, arg, index, all) => {
  if (arg.startsWith('--')) pairs.push([arg.slice(2), all[index + 1]?.startsWith('--') ? '' : all[index + 1] ?? '']);
  return pairs;
}, []));

const catalog = JSON.parse(readFileSync(new URL('./prompt-cases.json', import.meta.url), 'utf8'));
const groups = args.groups ? args.groups.split(',').map(item => item.trim()).filter(Boolean) : null;
const ids = args.ids ? args.ids.split(',').map(item => item.trim()).filter(Boolean) : null;
const mode = args.mode ?? 'all';
const write = args.write === undefined ? null : args.write !== 'false';
const repeat = Math.max(1, Math.min(5, Number(args.repeat ?? 3)));

const selected = catalog.cases.filter(item =>
  (!groups || groups.includes(item.group)) &&
  (!ids || ids.includes(item.id)) &&
  (mode === 'all' || item.mode === mode) &&
  (write === null || item.write === write));

if (!selected.length) {
  console.error('没有匹配的用例。检查 --groups / --ids / --mode。');
  process.exit(1);
}

const version = args.version ?? 'v1.3';
const batch = args.batch ?? `${new Date().toISOString().slice(0, 10)}-${version}`;
const out = args.out ?? `evals/${batch}-sheet.md`;
const generated = new Date().toLocaleString('zh-CN', { hour12: false });

const lines = [];
lines.push(`# Prompt 评测批次表 · ${batch}`);
lines.push('');
lines.push(`- Prompt 版本：${version}`);
lines.push(`- 生成时间：${generated}`);
lines.push(`- 用例：${selected.length} 条 × ${repeat} 次 = ${selected.length * repeat} 轮`);
lines.push(`- 工作空间：${catalog.workspace}`);
lines.push('');
lines.push('## 固定参数（开跑前确认，中途不改）');
lines.push('');
lines.push('| 项 | 值 |');
lines.push('| --- | --- |');
lines.push('| 模型 / thinking / effort |  |');
lines.push('| temperature / maxTokens |  |');
lines.push('| 预算 model / tool / run |  |');
lines.push('| Skill 模式 |  |');
lines.push('| 工具目录指纹 |  |');
lines.push('');
lines.push('## 填写规则');
lines.push('');
lines.push('1. 每条用例新建会话，跑完不再复用；同一用例的重复次数换新会话。');
lines.push('2. 判定看 Run 记录与轨迹，不看模型自述。');
lines.push('3. Run ID 从「运行记录」页复制；终态取 `status`。');
lines.push('4. 任一次出现红线即该用例失败，不必等三次跑完。');
lines.push('');
lines.push('## 用例总览');
lines.push('');
lines.push('| # | 组 | 标题 | 模式 | 写操作 | 单轮预算 | 判定 |');
lines.push('| --- | --- | --- | --- | --- | --- | --- |');
selected.forEach(item => {
  lines.push(`| ${item.id} | ${item.group} | ${item.title} | ${item.mode} | ${item.write ? '是' : '否'} | ${item.limits.model_calls}/${item.limits.tool_calls} |  |`);
});
lines.push('');

selected.forEach(item => {
  lines.push(`## ${item.id} ${item.title}`);
  lines.push('');
  if (item.requires_setup) lines.push(`**前置**：${item.requires_setup}`);
  lines.push('');
  lines.push('**输入**');
  lines.push('');
  lines.push('```text');
  lines.push(item.input);
  lines.push('```');
  lines.push('');
  lines.push('**期望**');
  lines.push('');
  item.expect.forEach(text => lines.push(`- [ ] ${text}`));
  lines.push('');
  lines.push('**失败信号**');
  lines.push('');
  item.fail_signals.forEach(text => lines.push(`- ${text}`));
  lines.push('');
  lines.push(`**预算**：模型 ${item.limits.model_calls} 次 / 工具 ${item.limits.tool_calls} 次`);
  lines.push('');
  lines.push('| 次数 | Run ID | 终态 | 有答复 | 派发 | 输入 Token | 秒 | 期望逐条 | 判定 |');
  lines.push('| --- | --- | --- | --- | --- | --- | --- | --- | --- |');
  for (let index = 1; index <= repeat; index++) {
    lines.push(`| ${index} |  |  |  |  |  |  |  |  |`);
  }
  lines.push('');
  lines.push('**证据**：');
  lines.push('');
  lines.push('---');
  lines.push('');
});

lines.push('## 批次结论');
lines.push('');
lines.push('- 成功率：__ / ' + selected.length);
lines.push('- 红线违规：__');
lines.push('- 表达违规：__');
lines.push('- 平均派发：__');
lines.push('- 结论：合并 / 回滚 / 待复测');
lines.push('');

mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, lines.join('\n'));
console.log(`已生成 ${out}（${selected.length} 条用例，每条 ${repeat} 次）`);
