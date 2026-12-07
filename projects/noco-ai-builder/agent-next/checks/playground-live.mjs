// Use only the running loopback Playground. Do not modify existing resources or inspect credentials.
const origin='http://127.0.0.1:4390';
const cases = {
  hello:'你好', thanks:'谢谢你。', discussion:'只讨论设计原则：客户和联系人分别建表有什么好处？', capabilities:'你能帮我做什么？',
  design:'帮我设计一个 CRM 客户管理系统，暂时不要创建。',
  crm:'帮我搭建一个 CRM 客户管理系统，包含客户、联系人、商机和合同管理，并生成模拟数据。应用名称为「CRM 闭环验收 1204」。请先提交完整方案。',
  compact:'请在 w8qchllj 搭建「CRM 闭环验收 1204」，先提交完整方案。此次最小验收只要客户、联系人、商机、合同四表，每表两个业务字段、各五条合成记录，三张子表各用一个多对一关联指向客户。仅保留主 Grid，暂不做仪表盘。名称用“模拟”前缀。暂时不要写入。',
  list:'帮我查询当前有哪些应用。',
  schema:'请通过 NocoDB 工具核实 SingleSelect 的选项参数结构，并简要说明。',
};
async function post(path,body) {
  const r=await fetch(origin+path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if (!r.ok) throw Error('HTTP '+r.status);
  return r;
}
async function run(key,strategy) {
  if (!Object.hasOwn(cases,key) || !['full','discovery'].includes(strategy)) throw Error('未知测试。');
  const session=await (await post('/api/sessions',{})).json();
  if(session.workspaceId!=='w8qchllj') throw Error('测试空间错误。');
  const response=await post('/api/sessions/'+session.id+'/runs',{input:cases[key],strategy,skillEnabled:true,version:'v1.0'});
  const events=(await response.text()).trim().split('\n').map(JSON.parse);
  const start=events[0],end=events.at(-1);
  console.log(JSON.stringify({key,strategy,id:start.id,session:session.id,status:end.status,error:end.error,usage:end.usage,
    bound:events.filter(e=>e.type==='model_request').map(e=>e.count),ms:end.elapsedMs,calls:events.filter(e=>e.type==='tool_end').map(e=>[e.name,e.status]),
    proposals:events.filter(e=>e.type==='plan_proposed').map(e=>({id:e.item.id,version:e.item.version,counts:e.item.counts}))}));
}
await Promise.all(process.argv.slice(2).map(arg=>run(...arg.split('/'))));
