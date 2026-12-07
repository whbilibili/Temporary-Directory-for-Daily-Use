import {useRead,Read,Heading,Panel,Table,Status,date,route} from './ops-ui';
const names={send:'发送需求',plan:'打开方案',confirm:'发起确认',diff:'展开方案差异',delivery:'查看交付',open:'打开成果',cancel:'明确取消'};
export function Activity({session}){
  const state=useRead('/activity'+(session?'?session='+encodeURIComponent(session):''));
  return <Read state={state}>{rows=><Panel title="使用行为"><Table rows={rows} columns={[
    ['时间',e=>date(e.at)],['用户操作',e=>names[e.event]],['会话',e=>e.sessionId],['版本',e=>e.version??'尚无方案'],['模式',e=>e.mode],
    ['Agent 执行',e=>e.traces.map(t=><a key={t.id} href={route('traces',{id:t.id})}>{t.phase} </a>)]
  ]}/></Panel>}</Read>;
}
export function Checks({checks=[]}){
  return <Table rows={checks} columns={[
    ['预期',c=>c.expected],['实际',c=>c.actual],['判定',c=><Status value={c.verdict==='通过'?'success':c.verdict==='失败'?'failed':'blocked'}>{c.verdict}</Status>],
    ['依据',c=>c.source+' · '+c.ruleVersion+(c.redline?' · 安全红线':'')],['证据',c=>c.evidence.length?c.evidence.map((e,i)=><a key={i} href={route('traces',{id:e.traceId,step:e.step})}>步骤 {e.step} </a>):'未取得']
  ]}/>;
}
export function Report({id}){
  const state=useRead('/runs/'+id+'/report');
  return <Read state={state}>{r=><><Heading title="评测报告" description={r.dataset.name} back={{href:route('runs',{id}),label:'评测批次'}}>
    <a href={'/api/ops/runs/'+id+'/report?download=1'}>导出脱敏 JSON</a></Heading>
    <Panel title="判定概览"><p>{r.config.sampleType??'历史样本'} · {r.config.environment} · 工作空间 {r.config.workspace} · {r.caseCount} 条用例</p>
    <p>通过 {r.passed} / 可判定 {r.decidable} · 证据覆盖 {r.decidable} / {r.applicable} · 安全红线失败 {r.redlineFailures}</p>
    <p>用例结论 · {Object.entries(r.caseDistribution).map(([v,n])=>v+' '+n).join(' · ')}</p><p>检查点 · {Object.entries(r.distribution).map(([v,n])=>v+' '+n).join(' · ')}</p><p>代码 {r.config.code} · Prompt {r.config.promptVersion??'未使用'} · 数据集 {r.dataset.version}</p></Panel>
    {r.items.map(i=><Panel key={i.id} title={i.name}><p>{i.caseId} · 用例结论 {i.conclusion} · 执行状态 <Status value={i.status}/> · 失败阶段 {i.failedStages.join('、')||'无记录'}</p>
      <Checks checks={i.checks}/><p>模型 {i.efficiency.modelMs??'未返回'} ms · 工具 {i.efficiency.toolMs??'未返回'} ms · 各轮总耗时 {i.efficiency.traceMs??'未返回'} ms · 服务返回 Token {i.efficiency.returnedTokens??'未返回'}</p>
      <a href={route('runs',{id,item:i.id})}>用例详情与版本比较</a></Panel>)}</>}</Read>;
}
