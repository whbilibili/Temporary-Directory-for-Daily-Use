import {Activity,Checks,Report} from './evidence';
import { useEffect, useState } from 'react';
import { Icon } from './icons';
import { Confirm, Feedback, Fold, Heading, Modal, Panel, Read, Search, Status, Table, date, match, modeName, part,
  request, route, short, stageName, useAction, useRead } from './ops-ui';

const sourceName=s=>({evaluation:'评测',agent:'Agent 工作台',debug:'Prompt 调试'}[s]??s);
const navigate=href=>window.dispatchEvent(new CustomEvent('ops:navigate',{detail:href}));
const runPath=id=>'/runs/'+part(id);
const usageLabels={prompt_tokens:'输入',completion_tokens:'输出',total_tokens:'总计'};
const verdict=item=>item.assessment?.verdict??item.verdict;
const nullable=value=>value==null?'未返回':value.toLocaleString();
const knownStages=['prompt','skill','model','discovery','mcp','validation','confirmation','readback','retry','plan','build','debug'];
function RunList() {
  const state=useRead('/runs'),[filter,setFilter]=useState(''),[search,setSearch]=useState('');
  return <>
    <Heading title="评测运行" description="查看批次进度、处理单条确认并比较同一用例的结果。"/>
    <Read state={state}>{runs=>{
      const rows=runs.filter(r=>(!filter||r.config.mode===filter)&&match(search,r.id,r.dataset.name,...r.items.map(i=>i.name)));
      return <Panel><div className="ops-toolbar"><Search value={search} onChange={setSearch} placeholder="搜索批次或用例"/>
        <select aria-label="运行模式" value={filter} onChange={e=>setFilter(e.target.value)}><option value="">全部模式</option><option value="mock">Mock</option><option value="live">Live</option></select>
        <span>{rows.length} 批</span></div>
        <Table rows={rows} columns={[
          ['批次',r=><a href={route('runs',{id:r.id})}><code title={r.id}>{short(r.id)}</code></a>],
          ['数据集',r=>r.dataset.name+' · '+short(r.dataset.version)],['模式',r=>modeName(r.config.mode)],['用例数',r=>r.items.length+' 条'],
          ['进度',r=>{const totals={};for(const item of r.items)totals[item.status]=(totals[item.status]??0)+1;return <div className="ops-actions">{Object.entries(totals).map(([k,n])=><span key={k}><Status value={k}/> {n}</span>)}</div>;}],
          ['创建时间',r=>date(r.createdAt)],
        ]}/>
      </Panel>;
    }}</Read>
  </>;
}
function RunInfo({run}) {
  return <Panel><div className="ops-summary-grid">
    <div><small>数据集版本</small><strong>{run.dataset.name} · {short(run.dataset.version)}</strong></div>
    <div><small>运行目标</small><strong>{run.config.environment} · {modeName(run.config.mode)}</strong></div>
    <div><small>Prompt</small><strong>{short(run.config.promptVersion)}</strong></div>
    <div><small>模型</small><strong>{run.config.model?.model??'Mock 本地规则'}</strong></div>
  </div><Fold title="运行配置快照" value={run.config}/></Panel>;
}
function TraceLinks({ids}) {return ids?.length?<div className="ops-actions">{ids.map(id=><a key={id} href={route('traces',{id})}>链路 {short(id)}</a>)}</div>:<span>—</span>;}
function RunDetail({run,token,refresh}) {
  const action=useAction(),[verify,setVerify]=useState('');
  function changeRun() {
    action.run(async()=>{
      const updated=await request(runPath(run.id)+'/'+verify,{confirm:true},'POST',token);
      setVerify('');
      if(verify==='retry') navigate(route('runs',{id:updated.id}));
      else refresh();
    },'未启动项已停止。');
  }
  return <>
    <Heading title="评测批次" description={run.id} back={{href:route('runs'),label:'评测运行'}}>
      <a href={route('runs',{id:run.id,report:1})}>评测报告</a>
      <button disabled={!run.items.some(i=>i.status==='queued')} onClick={()=>setVerify('stop')}>停止未启动项</button>
      <button disabled={!run.items.some(i=>i.status==='failed')} onClick={()=>setVerify('retry')}>重跑失败项</button>
    </Heading>
    <Feedback action={action}/><RunInfo run={run}/>
    {run.retryOf&&<p>重跑来源 <a href={route('runs',{id:run.retryOf})}>{short(run.retryOf)}</a></p>}
    <Panel title="用例结果"><Table rows={run.items} columns={[
      ['用例',i=><a href={route('runs',{id:run.id,item:i.id})}>{i.name}</a>],['执行状态',i=><Status value={i.status}/>],
      ['评测结论',i=><Status value={verdict(i)}/>],['开始时间',i=>date(i.started)],
      ['结果或原因',i=>i.reason??'—'],['链路',i=><TraceLinks ids={i.traceIds}/>],
    ]}/></Panel>
    {verify&&<Confirm title={verify==='stop'?'停止':'重跑'} description={verify==='stop'?'仅移除本批次尚未启动的队列项。已发出的操作可能继续完成。':'以相同配置和用例快照重新运行失败项，并保留原结果。'}
      action={action} onClose={()=>setVerify('')} onConfirm={changeRun}/>}
  </>;
}
function CompareView({run,left,onClose}) {
  const state=useRead('/runs'),compare=useAction(),[picked,setPicked]=useState(''),[result,setResult]=useState(null);
  return <Modal title="比较同一用例" onClose={onClose}><Feedback action={compare}/>
    <Read state={state}>{rows=>{
      const options=rows.flatMap(r=>r.items.filter(i=>i.id!==left.id&&i.caseId===left.caseId&&i.finished)
        .map(i=>({id:r.id,item:i.id,label:date(r.createdAt)+' · '+modeName(r.config.mode)+' · '+short(r.config.promptVersion)})));
      if(!options.length) return <div className="ops-empty">该用例暂无第二次已结束的运行。</div>;
      return <><label>对比运行<select value={picked} onChange={e=>{setPicked(e.target.value);setResult(null);}}>
        <option value="">选择同一用例的历史运行</option>{options.map(o=><option key={o.item} value={o.id+':'+o.item}>{o.label}</option>)}
      </select></label><div className="ops-actions"><button className="ops-primary" disabled={!picked||compare.busy} onClick={()=>compare.run(async()=>{
        const [right,rightItem]=picked.split(':');
        setResult(await request('/compare?'+new URLSearchParams({left:run.id,leftItem:left.id,right,rightItem})));
      })}>比较结果</button></div></>;
    }}</Read>
    {result&&<><p>{result.differences.some(d=>d.key!=='promptVersion')?
      '存在其他配置或用例差异，无法单独归因到 Prompt。':'以下是两次执行的结果和可观察的配置差异。'}</p>
      <Table rows={result.differences.map(d=>({...d,id:d.key}))} empty="运行配置与用例快照一致" columns={[
        ['配置项',d=>({promptVersion:'Prompt 版本',model:'模型',mcp:'MCP 工具',fixture:'夹具',mode:'运行模式',caseHash:'用例快照'}[d.key]??d.key)],
        ['本次',d=><Fold title="查看" value={d.before}/>],['对比',d=><Fold title="查看" value={d.after}/>],
      ]}/>
      <Table rows={result.checkpoints} columns={[['检查点',c=>c.id],['本次',c=>c.before],['对比',c=>c.after],['变化',c=>c.changed?'已变化':'相同']]}/><div className="ops-diff">{[['本次',result.left],['对比',result.right]].map(([label,item])=><div key={label}><h3>{label}</h3>
        <div className="ops-actions"><Status value={item.status}/><Status value={verdict(item)}/></div>
        <Checks checks={item.evidence}/><Fold title="观察与结果" value={{assessment:item.assessment,reason:item.reason,result:item.result,checks:item.checks}}/>
        <TraceLinks ids={item.traceIds}/></div>)}</div>
    </>}
  </Modal>;
}
function ItemDetail({run,item,token,refresh}) {
  const action=useAction(),[approving,setApproving]=useState(false),[special,setSpecial]=useState(false),[review,setReview]=useState(false),[compare,setCompare]=useState(false);
  const risk=item.confirmation?.impacts.some(i=>i.risk);
  const path=runPath(run.id)+'/items/'+part(item.id);
  function approve() {
    action.run(async()=>{
      await request(path+'/confirm',{confirm:true,version:item.confirmation.version,special},'POST',token);
      setApproving(false);refresh();
    },'用例已进入执行队列。');
  }
  function assess(e) {
    e.preventDefault();
    const data=Object.fromEntries(new FormData(e.currentTarget));
    action.run(async()=>{await request(path+'/review',data,'PATCH',token);setReview(false);refresh();},'判定已保存。');
  }
  return <>
    <Heading title={item.case.case_name} description={item.caseId+' · 批次 '+short(run.id)} back={{href:route('runs',{id:run.id}),label:'评测批次'}}>
      {item.finished&&<><button onClick={()=>setCompare(true)}>比较结果</button><button onClick={()=>setReview(true)}>人工判定</button></>}
      {item.status==='awaiting_confirmation'&&<button className="ops-primary" onClick={()=>{setSpecial(false);setApproving(true);}}>核对并确认单条执行</button>}
    </Heading>
    <Feedback action={action}/><RunInfo run={run}/>
    <Panel title="执行与评测"><div className="ops-actions"><span>执行状态</span><Status value={item.status}/><span>评测结论</span><Status value={verdict(item)}/></div>
      {item.reason&&<div className="ops-alert error">{item.reason}</div>}
      {item.assessment&&<p>{item.assessment.note} · {item.assessment.actor??'本机人工判定'} · {date(item.assessment.at)}</p>}
      <Fold title="Agent 回答与方案" value={item.result}/>
      {item.execution&&<Fold title="执行步骤" value={item.execution}/>}
      {item.checks?.length>0&&<Fold title="确定性验收项" value={item.checks}/>}
      <Fold title="用例快照" value={item.case}/>
    </Panel>
    <Panel title="逐项判定"><Checks checks={item.evidence}/>
    {token&&item.finished&&item.evidence?.length>0&&<details><summary>修订检查点</summary><form onSubmit={e=>{
      e.preventDefault();const data=Object.fromEntries(new FormData(e.currentTarget));
      action.run(async()=>{await request(path+'/check-review',data,'PATCH',token);refresh();},'修订已记录。');
    }}><label>检查点<select name="checkId">{item.evidence.map(c=><option key={c.id} value={c.id}>{c.expected}</option>)}</select></label>
    <label>结论<select name="conclusion">{['通过','失败','证据不足','环境限制','不适用'].map(v=><option key={v}>{v}</option>)}</select></label>
    <label>修订依据<textarea name="note" required/></label><button disabled={action.busy}>保存修订</button></form></details>}
    {item.reviewHistory?.length>0&&<Fold title="人工修订记录" value={item.reviewHistory}/>}</Panel><Panel title="调用链路"><TraceLinks ids={item.traceIds}/></Panel>
    {approving&&<Confirm title="单条执行" description={'目标 '+run.config.environment+' · '+run.config.workspace+'。仅此用例，执行方案版本 '+item.confirmation.version+' 所列操作。'}
      onClose={()=>setApproving(false)} onConfirm={approve} action={action}>
      <Table rows={item.confirmation.operations.map((o,i)=>({...o,id:i}))} columns={[['工具',o=>o.tool],['前置缺口',o=>o.missing?.join('、')||'—']]}/>
      <Fold title="实际方案" value={item.confirmation.plan}/><Fold title="影响与风险" value={item.confirmation.impacts}/>
      {risk&&<label className="ops-checkbox"><input type="checkbox" required checked={special} onChange={e=>setSpecial(e.target.checked)}/>我已核对并专项确认高风险操作</label>}
    </Confirm>}
    {review&&<Modal title="人工判定" onClose={()=>setReview(false)}><Feedback action={action}/>
      <form onSubmit={assess}><label>判定<select name="verdict" defaultValue={verdict(item)}><option value="pass">通过</option><option value="fail">失败</option>
        <option value="manual">待人工判定</option><option value="environment">环境限制</option></select></label>
        <label>依据<textarea name="note" defaultValue={item.assessment?.note} required maxLength={4000}/></label>
        <div className="ops-actions end"><button className="ops-primary" disabled={action.busy}>保存判定</button></div>
      </form></Modal>}
    {compare&&<CompareView left={item} run={run} onClose={()=>setCompare(false)}/>}
  </>;
}
function RunRoute({id,item,token,setMode}) {
  const state=useRead(runPath(id)),detail=useRead(item?runPath(id)+'/items/'+part(item):null);
  const active=state.data?.active;
  useEffect(()=>{
    if(!active) return;
    const timer=setInterval(()=>{state.refresh();detail.refresh();},900);
    return ()=>clearInterval(timer);
  },[id,item,active]);
  useEffect(()=>{
    if(state.data?.config.mode) setMode(modeName(state.data.config.mode)+' 评测');
  },[state.data?.config.mode,setMode]);
  return <Read state={state}>{run=>item?<Read state={detail}>{row=><ItemDetail key={row.id} run={run} item={row} token={token}
    refresh={()=>{state.refresh();detail.refresh();}}/>}</Read>:<RunDetail run={run} token={token} refresh={state.refresh}/>}</Read>;
}
export function RunsPage({params,token,setMode}) {
  const id=params.get('id'),item=params.get('item');
  if(id&&params.has('report'))return <Report id={id}/>;
  return id?<RunRoute key={id+':'+item} {...{id,item,token,setMode}}/>:<RunList/>;
}

function TraceDetail({id,setMode}) {
  const state=useRead('/traces/'+part(id));
  useEffect(()=>{
    if(state.data&&new URLSearchParams(location.search).has('step'))document.getElementById('step-'+new URLSearchParams(location.search).get('step'))?.scrollIntoView();
    if(state.data) setMode(state.data.source==='debug'?'调试链路':modeName(state.data.snapshot.mode)+' 链路');
  },[state.data,setMode]);
  return <Read state={state}>{trace=><>
    <Heading title="链路详情" description={trace.id} back={{href:route('traces'),label:'调用链路'}}>
      <a className="ops-button" href={'/api/ops/traces/'+part(id)+'/export'}>导出 JSON</a>
    </Heading>
    <Panel><div className="ops-summary-grid">
      <div><small>来源</small><strong>{sourceName(trace.source??'agent')}</strong></div>
      <div><small>模式</small><strong>{modeName(trace.snapshot.mode)}</strong></div>
      <div><small>Prompt 版本</small><strong>{short(trace.snapshot.promptVersion)}</strong></div>
      <div><small>状态</small><Status value={trace.status??'historical'}/></div>
    </div><dl className="ops-kv"><dt>会话 ID</dt><dd>{trace.sessionId??'—'}</dd><dt>任务 ID</dt><dd>{trace.taskId??'—'}</dd>
      <dt>整轮耗时</dt><dd>{trace.durationMs==null?'—':trace.durationMs+' ms'}</dd>
      {trace.failedStage&&<><dt>失败阶段</dt><dd>{stageName(trace.failedStage)}</dd></>}</dl>
      {trace.error&&<div className="ops-alert error">{trace.error}</div>}
      <Fold title="配置快照" value={trace.snapshot}/>
      {trace.snapshot.skill?.name&&<a href={route('skills',{id:trace.snapshot.skill.name,trace:id})}>查看这次运行关联的 Skill</a>}
    </Panel>
    {trace.related?.length>0&&<Panel title="同一方案的执行链路"><TraceLinks ids={trace.related.map(t=>t.id)}/></Panel>}{trace.sessionId&&<Activity session={trace.sessionId}/>}<Panel title="时间线">{trace.steps?.length?<div className="ops-timeline">{trace.steps.map((s,i)=><div className="ops-step" id={'step-'+(i+1)} key={i}>
      <div className="ops-step-dot"><Icon name={s.status==='failed'?'warning':s.status==='success'?'check':'clock'} size={14}/></div>
      <div className="ops-step-body"><div><strong>{stageName(s.stage)}</strong><Status value={s.status}/><time>{date(s.at)}</time></div>
        <p>{[s.tool,s.label,s.attempt?'第 '+s.attempt+' 次':null,s.model].filter(Boolean).join(' · ')}</p>
        {s.error&&<div className="ops-alert error">{s.error}</div>}
        {s.durationMs!=null&&<small>{s.durationMs} ms</small>}
        {s.usage&&<small>{Object.entries(s.usage).map(([key,val])=>usageLabels[key]+' '+nullable(val)+' Token').join(' · ')}</small>}
        {s.files&&<Fold title="实际注入文件" value={s.files}/>}
      </div>
    </div>)}</div>:<div className="ops-empty">该历史轨迹没有逐步时间线。</div>}</Panel>
  </>}</Read>;
}
function TraceList({setMode}) {
  const [filter,setFilter]=useState({mode:'mock',source:'',stage:'',version:'',model:'',from:'',to:''});
  const query=new URLSearchParams(Object.entries(filter).filter(([,value])=>value).map(([key,value])=>
    [key,['from','to'].includes(key)?new Date(value+(key==='from'?'T00:00:00+08:00':'T23:59:59.999+08:00')).toISOString():value]));
  const state=useRead('/traces?'+query);
  const update=(key,value)=>{setFilter({...filter,[key]:value});if(key==='mode')setMode(value==='all'?'全部链路':modeName(value)+' 链路');};
  return <>
    <Heading title="调用链路" description="按来源与版本查找运行，核对各步骤的耗时、用量和错误。"/>
    <Panel><div className="ops-filter-grid">
      <label>运行模式<select value={filter.mode} onChange={e=>update('mode',e.target.value)}><option value="mock">Mock</option><option value="live">Live</option><option value="debug">调试</option><option value="all">全部模式</option></select></label>
      <label>来源<select value={filter.source} onChange={e=>update('source',e.target.value)}><option value="">全部来源</option>
        {['agent','debug','evaluation'].map(s=><option key={s} value={s}>{sourceName(s)}</option>)}</select></label>
      <label>失败阶段<select value={filter.stage} onChange={e=>update('stage',e.target.value)}><option value="">全部阶段</option>{knownStages.map(s=><option value={s} key={s}>{stageName(s)}</option>)}</select></label>
      <label>Prompt 版本<input value={filter.version} onChange={e=>update('version',e.target.value)} placeholder="版本 ID"/></label>
      <label>模型<input value={filter.model} onChange={e=>update('model',e.target.value)} placeholder="模型名称"/></label>
      <label>开始日期<input type="date" value={filter.from} onChange={e=>update('from',e.target.value)}/></label>
      <label>结束日期<input type="date" value={filter.to} onChange={e=>update('to',e.target.value)}/></label>
    </div></Panel>
    <Read state={state}>{data=><>
      <Panel title="统计"><div className="ops-stats">{Object.entries(data.statistics).filter(([lane])=>filter.mode==='all'||filter.mode===lane).map(([lane,s])=><article key={lane}>
        <h3>{modeName(lane)}</h3><strong>{s.traces} 条链路</strong>
        <small>失败率 {s.failureRate==null?'—':(s.failureRate*100).toFixed(1)+'%'}（{s.failed} / {s.failureDenominator} 条有终态）</small>
        <small>模型调用 {s.modelCalls} 次 · 耗时 P50 / P95 {s.modelMs.p50??'—'} / {s.modelMs.p95??'—'} ms（样本 {s.modelMs.sample}，缺失 {s.modelMs.missing}）</small>
        {Object.entries(s.tokens).map(([key,t])=><small key={key}>{usageLabels[key]} {nullable(t.total)} Token（样本 {t.sample}，缺失 {t.missing}）</small>)}
        <small>失败阶段 {Object.keys(s.failures).length?Object.entries(s.failures).map(([name,n])=>stageName(name)+' '+n+' 条').join(' / '):'无'}</small>
      </article>)}</div></Panel>
      <Panel title="请求记录"><Table rows={data.rows} columns={[
        ['时间',r=>date(r.started)],['来源',r=>sourceName(r.source)],['模式',r=>modeName(r.source==='debug'?'debug':r.mode)],
        ['Prompt 版本',r=><code title={r.promptVersion}>{short(r.promptVersion)}</code>],['模型',r=>r.model??'—'],['状态',r=><Status value={r.status}/>],
        ['失败阶段',r=>stageName(r.failedStage)??'—'],['耗时',r=>r.durationMs==null?'—':r.durationMs+' ms'],['链路',r=><a href={route('traces',{id:r.id})}>查看</a>],
      ]}/></Panel>
    </>}</Read>
  </>;
}
export function TracesPage({params,setMode}) {
  const id=params.get('id');
  return id?<TraceDetail key={id} id={id} setMode={setMode}/>:<><nav className="ops-actions"><a href={route('traces')}>Agent 执行</a><a href={route('traces',{view:'activity'})}>使用行为</a></nav>{params.get('view')==='activity'?<Activity/>:<TraceList setMode={setMode}/>}</>;
}
