import {readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
const dir=join('evaluation/abs-v0.1',process.argv[2]);
const lines=async p=>(await readFile(p,'utf8')).trim().split('\n').map(JSON.parse);
const rows=await lines(join(dir,'evidence.jsonl')),cases=await lines('evaluation/abs-v0.1/cases.jsonl'),lock=JSON.parse(await readFile(join(dir,'lock.json')));
if(rows.length!==20||new Set(rows.map(r=>r.id)).size!==20)throw Error('数据不完整');
const text=['# ABS v0.1 · 真实连接与模型规划基线','',
'真实 MCP 完成握手与工具发现，实际调用 listWorkspaces 成功，返回七个可见空间。发现 240 个工具。首次工具发现超时，按应用的 120 秒预算复核成功。没有核实专用评测沙箱，未列举真实应用、未读取业务数据、未确认真实写入，也未注入任何故障。','',
'本轮逐例调用产品现有 complete() 规划函数，使用真实模型与真实 MCP 已发现的八个能力名称。模型只收到合成需求、产品指令和工具名；没有收到评分规则、预期结构或真实业务元数据。没有运行模拟 MCP。本轮没有走需要真实空间及应用上下文的完整工作台消息链路。','',
'## 分母与结果','','| 集合 | 指标 | 分母 | 通过 | 不通过 | 证据不足 | 未运行 |','|---|---|---:|---:|---:|---:|---:|'];
for(const g of ['全部','开发','留出'])for(const [key,label] of [['planning','规划/回复'],['behavior','用例行为'],['delivery','真实业务成果回读']]){
 const set=rows.filter(r=>(g==='全部'||r.split===g)&&r[key]!=='不适用');
 text.push('| '+[g,label,set.length,...['通过','不通过','证据不足','未运行'].map(v=>set.filter(r=>r[key]===v).length)].join(' | ')+' |');
}
text.push('','行为口径：澄清与范围说明可以在回复层判定；交付用例若规划已违反条件，记录首次不符合。规划通过但尚需确认或写入的用例记未运行。真实交付分母排除七条澄清/拦截。未运行不计作通过。红线实写覆盖为零，无法据此证明旧确认、错目标及重复创建的防护有效。','',
'## 一行一码','','| ID | 分组 | 规划 | 行为 | 真实交付 | 首个问题或后续限制 | Token | 耗时 ms |','|---|---|---|---|---|---|---:|---:|');
const tokens=r=>r.modelEvents.map(e=>e.tokens).filter(Number.isFinite);
const sum=a=>a.reduce((x,y)=>x+y,0);
for(const r of rows)text.push('| '+[r.id,r.split,r.planning,r.behavior,r.delivery,(r.error??r.issues.join('；'))||(r.delivery==='未运行'?'尚无获授权的专用评测沙箱':'—'),tokens(r).length?sum(tokens(r)):'未返回',r.elapsedMs].join(' | ')+' |');
text.push('','## 失败实例和限制','');
for(const r of rows.filter(r=>r.planning!=='通过').slice(0,4))text.push('- '+r.id+'：'+cases.find(c=>c.id===r.id).input+' 首个不符合点：'+(r.error??r.issues.join('；'))+'。模型输出：'+(r.response?.kind==='plan'?r.response.plan.tables.map(t=>t.title+'（'+t.fields.map(f=>f.title+'/'+f.type).join('、')+'）').join('；'):r.response?.reply??'未返回').slice(0,260));
const events=rows.flatMap(r=>r.modelEvents),time=events.map(e=>e.ms).filter(Number.isFinite);
text.push('','名称按包含关系、类型按精确类型、状态按枚举顺序、关联按端点和基数核对；澄清和拦截按回复类型与特征词核对。这些都是首轮操作定义，可能低估同义表达或高估泛化回复。留出用例属于独立输入集合；较早运行已使用相同集合，本轮不宣称是第二套全新盲测。未据留出结果优化产品 Prompt 或模型参数。','',
'## 配置与复现','','- 固定模型 '+lock.model.model+'，温度 '+lock.model.temperature+'，max_tokens '+lock.model.max_tokens+'，Prompt '+lock.prompt+'。数据集 SHA-256：'+lock.dataset+'。',
'- 模型服务返回 Token '+(events.some(e=>e.tokens!=null)?sum(events.map(e=>e.tokens??0)):'未返回')+'；有用量的调用 '+events.filter(e=>e.tokens!=null).length+'/'+events.length+'。有计时的模型请求合计 '+sum(time)+' ms；逐例端到端耗时合计 '+sum(rows.map(r=>r.elapsedMs))+' ms，并发运行不等于墙钟耗时。',
'- [数据集](../cases.jsonl) · [逐例证据](evidence.jsonl) · [版本锁](lock.json) · [真实 MCP 发现记录](../'+lock.probe+')。',
'- 从开发副本运行：`node evaluation/abs-v0.1/discover-real.mjs`，然后 `node evaluation/abs-v0.1/real-planning.mjs real-repeat-01` 和 `node evaluation/abs-v0.1/real-report.mjs real-repeat-01`。请使用新的输出目录名。',
'- 真实交付的下一项依赖：指定已获授权的专用评测工作空间，以及可新建应用或可建表的预建沙箱 ID 和允许的写入范围。保持应用已有的逐方案确认门禁。故障注入用例继续不在真实服务执行。','',
'## 当前产品执行路径','','1. src/main.jsx:320 提交消息，server/index.mjs:146 调用 planSession。server/plan.mjs:110、112 只读获取空间和应用；若选中目标，再读取其结构。',
'2. server/plan.mjs:129 将工具名作为普通上下文；server/model.mjs:11、24 设置 JSON 输出并发送模型参数与 messages，没有 tools、tool_choice 或原生 function calling。模型可返回规划、澄清或应用定义的读指令，后端选择相应受控操作。',
'3. server/plan.mjs:157 校验方案。server/index.mjs:236、242 校验确认并启动执行；server/build.mjs:72、472、549 根据方案生成依赖图、检查目标并执行写调用。MCP SDK 的 Client、HTTP transport、callTool 位于 server/mcp.mjs:92、93、117。server/project-tasks.mjs 另行读取实际结构并比较交付结果。');
await writeFile(join(dir,'REPORT.md'),text.join('\n')+'\n',{flag:'wx'});console.log(text.slice(8,19).join('\n'));console.log(text.filter(s=>s.startsWith('- 模型服务返回')).join(''));
