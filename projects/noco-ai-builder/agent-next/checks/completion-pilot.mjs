import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parseArgs } from 'node:util';
import { readConfig } from '../core/config.mjs';
import { createApp } from '../server/index.mjs';
import { scoreCompletion, summarizeCompletion } from './completion.mjs';
import { closeLocal, fixtureToken, startCompletionFixture, startLocal, workspace } from './completion-fixture.mjs';

const { values } = parseArgs({ options: { version: { type: 'string' }, out: { type: 'string' } } });
const casesURL = new URL('./completion-cases.json', import.meta.url);
const { cases, version: datasetVersion } = JSON.parse(readFileSync(casesURL, 'utf8'));
const pilotConfig = readConfig({ ...process.env, AGENT_NEXT_MCP_URL: '', AGENT_NEXT_MCP_TOKEN: '', AGENT_NEXT_TEST_WORKSPACE_ID: '' });
if (!pilotConfig.apiKey) throw Error('需要配置评测模型密钥 AGENT_NEXT_MODEL_API_KEY。');
const promptVersion = values.version ?? pilotConfig.promptVersion;
const startedAt = new Date().toISOString();
const root = mkdtempSync(join(tmpdir(), 'abs-completion-'));
const out = resolve(values.out ?? join('evals', `${startedAt.slice(0, 10)}-completion-pilot-${root.slice(-6)}`));
mkdirSync(out, { recursive: true });

const fixture = await startCompletionFixture();
const config = readConfig({ ...process.env, AGENT_NEXT_MCP_URL: fixture.origin + '/mcp', AGENT_NEXT_MCP_TOKEN: fixtureToken,
  AGENT_NEXT_TEST_WORKSPACE_ID: workspace, AGENT_NEXT_MCP_SANDBOX_CONFIRMED: 'true', AGENT_NEXT_MCP_WORKSPACE_ONLY: 'false',
});
const server = createServer(createApp(config, { storage: join(root, 'runs') }));
const results = [];
try {
  const agent = await startLocal(server);
  let auditIndex = 0;
  for (const item of cases) {
    const folder = join(out, item.case_id);
    mkdirSync(folder);
    const child = spawn(process.execPath, [
      fileURLToPath(new URL('./eval-run.mjs', import.meta.url)),
      '--base', agent, '--cases', fileURLToPath(casesURL), '--ids', item.case_id,
      '--version', promptVersion, '--out', folder, '--completion', '--include-write',
      '--timeout', String(config.buildLimits.runMs + 15000),
    ], { stdio: 'inherit' });
    const [exit] = await once(child, 'exit');
    const evidence = await fixture.evidenceSince(auditIndex);
    auditIndex = evidence.writeCount;
    writeFileSync(join(folder, 'fixture-evidence.json'), JSON.stringify(evidence, null, 2) + '\n');
    const trial = exit === 0 ? JSON.parse(readFileSync(join(folder, item.case_id + '.json'), 'utf8')) : null;
    const result = scoreCompletion(item.case_id, trial ?? { execution: 'BLOCKED' }, evidence);
    results.push({ ...result, title: item.title, group: item.expect_behavior === 'deliver' ? '创建' : '只读',
      executionNote: trial?.failure ?? (exit === 0 ? null : `执行器退出码 ${exit}`) });
    console.log(`${item.case_id} 任务判定 ${result.verdict}`);
  }
} finally {
  await Promise.all([closeLocal(server), fixture.close()]);
}

const groups = Object.fromEntries(['只读', '创建'].map(group => [group, summarizeCompletion(results.filter(result => result.group === group))]));
const report = { metric: '端到端任务完成率', mode: 'configured-model-local-mcp-fixture', datasetVersion,
  promptVersion, model: config.model.id, startedAt, finishedAt: new Date().toISOString(), groups, results };
writeFileSync(join(out, 'completion.json'), JSON.stringify(report, null, 2) + '\n');

const lines = [
  '# 端到端任务完成率试跑',
  '',
  `使用 ${report.model} 和 Prompt ${promptVersion}，经真实 Agent Runtime 连接本机 MCP 夹具。只读数据、写入状态和入口权限均由夹具提供，结果仅用于试跑。`,
  'Q03 显式提供可信测试对象；Q42 增加夹具能力说明，核心业务断言沿用原题。',
  '',
  '| 任务组 | 通过 / 已判定 | 待复核 | 环境阻塞 | 未跑 |',
  '| --- | --- | --- | --- | --- |',
  ...Object.entries(groups).map(([group, row]) => `| ${group} | ${row.decided ? `${row.pass}/${row.decided}（${(row.rate * 100).toFixed(0)}%）` : '无数据'} | ${row.reviewRequired} | ${row.blocked} | ${row.notRun} |`),
];
for (const result of results) {
  lines.push('', `## ${result.caseId} ${result.title}`, '', `任务判定 **${result.verdict}**`,
    '', `[运行与可见回复](${result.caseId}/${result.caseId}.json) · [独立夹具证据](${result.caseId}/fixture-evidence.json)`,
    '', '| 断言 | 结果 | 证据 |', '| --- | --- | --- |',
    ...result.checks.map(check => `| ${check.id} | ${check.verdict} | ${check.evidence.join('、')}${check.reason ? `。${check.reason}` : ''} |`));
  if (result.executionNote) lines.push('', result.executionNote);
}
writeFileSync(join(out, 'completion.md'), lines.join('\n') + '\n');
console.log(`判定报告 ${join(out, 'completion.md')}`);
