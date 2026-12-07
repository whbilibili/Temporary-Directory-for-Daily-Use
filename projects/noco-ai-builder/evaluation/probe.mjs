import { join } from 'node:path';
import { parseArgs } from 'node:util';
import { startAttempt, isolateRuntime, inspectMaterials, errorDetail } from './evidence.mjs';
import { localBaselineState, observeBaselineEnvironment } from './baseline-config.mjs';

const {values}=parseArgs({options:{workspace:{type:'string'},environment:{type:'string'},'catalog-only':{type:'boolean'}}});
const environment=values.environment??'default';
if(!/^[a-zA-Z0-9_-]{1,40}$/.test(environment)||values.environment&&!values.workspace) throw Error('环境名称或工作空间参数无效。');
const attempt = startAttempt('preflight');
const results = {};
let mcp;
async function check(name, fn) {
  try {
    results[name] = { status: 'observed', value: await fn() };
  } catch (err) {
    results[name] = { status: 'failed', error: errorDetail(err) };
  }
  attempt.event(name, { status: results[name].status, error: results[name].error });
}
try {
  results.materials = inspectMaterials();
  isolateRuntime(join('.data/evaluation', attempt.id));
  const { connect, list } = await import('../server/mcp.mjs');
  const { modelName, testModel } = await import('../server/model.mjs');
  const { loadBuilderSkill } = await import('../server/skill.mjs');
  const { revision, name } = loadBuilderSkill();
  results.runtime = { mode: 'live', node: process.version, skill: name, revision, model: modelName() };
  // No base selection, business records, or mutations required for these contract probes.
  await Promise.all([
    !values['catalog-only']&&check('model', async () => {
      const response = await testModel();
      if (typeof response.reply !== 'string' || !response.reply.trim()) throw Error('连接测试回复缺失。');
      return { model: modelName(), reply: response.reply };
    }),
    check('discovery', async () => {
      mcp = await connect('live', { refreshTools: true });
      return mcp.tools.map(({ name }) => name).sort();
    }),
  ]);
  if (mcp) {
    if(values.workspace) await check('baselineEnvironment',async()=>({
      environment,observation:await observeBaselineEnvironment(mcp,values.workspace),
      local:localBaselineState(results.materials),
    }));
    await check('workspaces', async () => ({ count: list(await mcp.call('listWorkspaces', {}), 'workspaces').length }));
    await check('relationSchema', () => mcp.call('getFieldOptionsSchema', { type: 'LinkToAnotherRecord' }));
    await check('metricSchema', () => mcp.call('getWidgetConfigSchema', { type: 'metric' }));
  }
} catch (err) {
  results.setup = { status: 'failed', error: errorDetail(err) };
} finally {
  await mcp?.close().catch(err => { results.close = { status: 'failed', error: errorDetail(err) }; });
  attempt.json('preflight.json', results);
  const checksFailed = Object.values(results).some(result => result.status === 'failed');
  const inputsMissing = results.materials?.some(item => item.status !== 'present');
  attempt.event('finished', { checksFailed, inputsMissing });
  console.log(JSON.stringify({ checksFailed, inputsMissing, discovery: results.discovery?.status, model: results.model?.status }));
  process.exitCode = checksFailed ? 1 : inputsMissing ? 2 : 0;
}
