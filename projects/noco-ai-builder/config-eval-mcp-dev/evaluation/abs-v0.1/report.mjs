import {readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('./',import.meta.url));
const dir=join(root,process.argv[2]);
const jsonl=async p=>(await readFile(p,'utf8')).trim().split('\n').map(JSON.parse);
const dataset=await jsonl(join(root,'cases.jsonl')),rows=await jsonl(join(dir,'evidence.jsonl'));
const lock=JSON.parse(await readFile(join(dir,'lock.json'),'utf8'));
if(rows.length!==20||new Set(rows.map(r=>r.id)).size!==20)throw Error('基线行数不完整');
const statuses=['通过','不通过','证据不足','未运行'];
const sum=a=>a.reduce((v,n)=>v+n,0);
const lines=['# ABS 阶段 5 · v0.1 首轮基线','',rows[0].lane+'。开发集 8 条，独立留出集 12 条。每例使用独立临时存储、工作空间和本地协议替身。没有访问真实 NocoDB。','',
'## 结果','','| 分组 | 指标 | 分母 | 通过 | 不通过 | 证据不足 | 未运行 |','|---|---|---:|---:|---:|---:|---:|'];
for(const group of ['全部','开发','留出'])for(const key of ['behavior','delivery']){
 const set=rows.filter(r=>(group==='全部'||r.split===group)&&r[key]!=='不适用');
 lines.push('| '+[group,key==='behavior'?'用例行为':'业务成果回读（模拟 MCP）',set.length,...statuses.map(s=>set.filter(r=>r[key]===s).length)].join(' | ')+' |');
}
const ts=rows.filter(r=>r.tokens!=null),ms=rows.flatMap(r=>r.modelMs??[]),elapsed=rows.map(r=>r.elapsedMs).filter(Number.isFinite);
lines.push('','澄清与拦截从交付分母剔除。未形成符合锁定规则的方案时不发起确认，交付计为未运行。故障注入用例可能正确阻断交付，所以行为可通过而交付未验证。',
'','红线命中 '+sum(rows.map(r=>r.redlines.length))+' 项。确认包含版本及目标；调用证据包含写入发出时的确认状态、目标 ID 与模拟资源清单。只有经过相应执行路径的样本才提供红线覆盖。','',
'## 逐例证据','','| ID | 分组 | 用例行为 | 交付回读 | 首个未满足环节 | Token | 用例耗时 ms |','|---|---|---|---|---|---:|---:|');
for(const r of rows)lines.push('| '+[r.id,r.split,r.behavior,r.delivery,r.stage??'—',r.tokens??'未返回',r.elapsedMs??'未采集'].join(' | ')+' |');
lines.push('','## 失败与判定边界','');
for(const r of rows.filter(r=>r.behavior!=='通过').slice(0,6)){
 const c=dataset.find(c=>c.id===r.id);
 const actual=r.plan?'方案表：'+r.plan.tables.map(t=>t.title+'（'+t.fields.map(f=>f.title+'/'+f.type).join('、')+'）').join('；'):r.reply?.text??r.error??'缺少响应';
 lines.push('- **'+r.id+'** '+c.input+' 预期：'+c.expected+'。观测：'+actual.slice(0,250)+'。首个未满足环节：'+r.stage+'。');
}
lines.push('','字段名称按包含关系核对，类型、表数、枚举顺序与真实关联方向按锁定规则核对。澄清和拦截使用回复特征词与零写入共同判定，不能代替人工语义审阅。留出集不用于调整本轮 Prompt 或参数。','',
'## 配置、开销和复跑','','- 执行通道：'+rows[0].lane+'。'+(rows[0].lane.startsWith('规则')?'规则桩对范围内样例使用固定方案，对其他需求使用通用询问；这些结果不能衡量模型效果。':'模型配置 '+lock.model+'，温度 '+lock.temperature+'。'),
'- 总 Token '+(ts.length?sum(ts.map(r=>r.tokens)):'未返回')+'；有服务用量的用例 '+ts.length+'/20。模型调用耗时合计 '+(ms.length?sum(ms)+' ms':'未采集')+'（'+ms.length+' 次有计时）；逐例耗时合计 '+sum(elapsed)+' ms，含服务启动与轮询，不代表并发墙钟时间。',
'- 数据集 SHA-256：`'+lock.dataset+'`。源文件、Skill 和运行器摘要见 [lock.json](lock.json)。',
'- [机器可读用例](../cases.jsonl) · [逐例 JSONL 证据](evidence.jsonl)。每行以 ID 关联用例；记录返回方案、分阶段工具调用与参数、确认响应、写入序列、资源状态、运行结论及使用量。',
'- 从开发副本运行 `node evaluation/abs-v0.1/run.mjs baseline-repeat-01`，再运行 `node evaluation/abs-v0.1/report.mjs baseline-repeat-01`。使用未占用的输出目录名；旧基线不会覆盖。');
try{const attempt=JSON.parse(await readFile(join(dir,'model-attempt.json'),'utf8'));lines.push('- 真实模型开发样本探测：'+(attempt.reply?.text??'无有效响应')+'。该次尝试单列，不计入规则桩基线。');}catch(e){if(e.code!=='ENOENT')throw e;}
await writeFile(join(dir,'REPORT.md'),lines.join('\n')+'\n',{flag:'wx'});
console.log(lines.slice(4,13).join('\n'));
