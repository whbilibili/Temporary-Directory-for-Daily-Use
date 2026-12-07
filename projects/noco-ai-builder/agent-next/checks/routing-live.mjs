// Read-only acceptance. Console output contains only measurements and tool names.
import { readConfig } from '../core/config.mjs';
import { loadContext } from '../core/context.mjs';
import { runAgent } from '../core/runtime.mjs';

const config = readConfig();
if (!config.mcp.ready || !config.mcp.workspaceOnly || config.mcp.workspaceId !== 'w8qchllj' ||
    config.model.baseURL !== 'https://api.deepseek.com') throw Error('需要指定评测空间及官方模型连接。');
const base = loadContext(config.promptVersion, false, undefined, '', null, false);
const inputs = {
  hello:'你好', joke:'你能给我讲个笑话吗？',
  select:'请在当前工作空间中只读定位「CRM 闭环验收 1204」，返回其应用 ID 并将其作为后续讨论对象。暂时不查询表。',
  tables:'只读查询「CRM 闭环验收 1204」的表，作为当前应用。请保留应用 ID 供下一轮查询。',
  current:'当前应用有哪些表？',
  discovery:'请通过 NocoDB 工具核实 SingleSelect 的选项参数结构，并简要说明。',
};
let history = [];
for (const key of process.argv.slice(2)) {
  if (!Object.hasOwn(inputs, key)) throw Error('未知用例。');
  const start = performance.now(), events = [];
  const result = await runAgent({config, input:inputs[key], context:base, history:key==='current' ? history : [],
    prepareContext:route=>route==='read' ? loadContext(config.promptVersion,false,undefined,config.mcp.workspaceId) : base,
    emit(type, row) {
      events.push({type, step:row.step, route:row.route, ms:row.ms, name:row.name, count:row.count,
        wire:row.wireName, status:row.status, initializeMs:row.initializeMs, enumerateMs:row.enumerateMs,
        category:row.name==='listTools' ? row.args?.category : undefined});
    }
  });
  history = result.history;
  console.log(JSON.stringify({key,model:config.model.id,status:result.status,answerReceived:Boolean(result.answer),
    ms:Math.round(performance.now()-start),inputTokens:result.usage?.input,route:events.find(e=>e.type==='intent_routed')?.route,
    preparation:events.filter(e=>e.type==='mcp_discovery_end'),bindings:events.filter(e=>e.type==='model_request').map(e=>e.count),
    dispatch:events.filter(e=>e.type==='tool_dispatch').map(e=>[e.name,e.wire]), categories:events.filter(e=>e.category).map(e=>e.category),
    hasError:Boolean(result.error), ...(result.error ? {errorKind:result.error.match(/分流结果无效|fetch failed|Connection error|工具与 MCP 原始定义不一致|预算|时限|401|403|429|500/i)?.[0] ?? '运行错误'} : {})}));
}
