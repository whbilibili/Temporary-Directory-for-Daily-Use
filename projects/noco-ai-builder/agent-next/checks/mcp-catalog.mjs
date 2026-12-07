import { mkdirSync, writeFileSync, renameSync } from 'node:fs';
import { HumanMessage, SystemMessage } from '@langchain/core/messages';
import { readConfig, sanitize } from '../core/config.mjs';
import { loadContext } from '../core/context.mjs';
import { makeModel } from '../core/runtime.mjs';
import { connectMcp, registerMcpTools } from '../core/tools.mjs';
import { catalogAudit } from '../core/tool-audit.mjs';

const config = readConfig();
const clean = sanitize(config);
const context = loadContext(config.promptVersion, config.skillEnabled, undefined, config.mcp.workspaceId);
const signal = AbortSignal.timeout(config.limits.runMs);
const path = new URL('../storage/verification/', import.meta.url);
const output = new URL('mcp-catalog.json', path);
const temp = new URL('mcp-catalog.tmp', path);
const evidence = { at: new Date().toISOString(), model: config.model.id, promptVersion: context.prompt.version,
  skill: { enabled: context.skill.enabled, revision: context.skill.revision } };
let connection;
try {
  if (!config.apiKey || !context.prompt.ready) throw Error('当前模型凭据或 Prompt 未配置。');
  connection = await connectMcp(config.mcp, { signal, timeout: config.limits.requestMs });
  const definitions = connection.tools;
  evidence.server = connection.server;
  evidence.catalog = definitions;
  const registry = registerMcpTools(definitions);
  evidence.registration = catalogAudit(definitions, registry);
  if (registry.issues.length) throw Error('工具注册有差异。详见注册结果。');
  if (!definitions.length) throw Error('MCP Server 未返回工具。');
  if (JSON.stringify(clean(definitions)) !== JSON.stringify(definitions) || clean(context.system) !== context.system) {
    throw Error('工具目录或 Prompt 中包含本地已配置凭据。');
  }
  const model = makeModel(config, {
    definitions,
    onRequest(proof) {
      evidence.request = { ...proof, providerStatus: null };
      if (proof.toolChoice !== 'none') throw Error('目录探针要求 tool_choice=none。');
    },
    onResponse(proof, providerStatus) { evidence.request.providerStatus = providerStatus; },
  });
  // Use the same SDK/tool registration path as the Agent. This single request
  // deliberately leaves out any call loop, business records, and tool results.
  await model.bindTools(registry.tools, { tool_choice: 'none' }).invoke([
    new SystemMessage(context.system), new HumanMessage('这是工具目录兼容性检查。请只回复 OK。'),
  ], { signal });
  evidence.status = 'accepted';
} catch (error) {
  evidence.status = 'failed';
  evidence.error = clean(error.message);
  process.exitCode = 1;
} finally {
  await connection?.close();
  mkdirSync(path, { recursive: true, mode: 0o700 });
  writeFileSync(temp, JSON.stringify(clean(evidence), null, 2) + '\n', { mode: 0o600 });
  renameSync(temp, output);
  console.log(JSON.stringify({
    status: evidence.status,
    discovered: evidence.registration?.discovered,
    registered: evidence.registration?.registered,
    requested: evidence.request?.count,
    exactMatch: evidence.request?.match,
    providerStatus: evidence.request?.providerStatus,
    issues: evidence.registration?.issues ?? [],
    ...(evidence.status === 'failed' ? { error: evidence.error?.slice(0, 320), changed: evidence.request?.changed } : {}),
  }));
}
