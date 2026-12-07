import { useState } from 'react';
import { Icon } from './icons';
import { planScope, planDiff, previousValues } from './plan-scope.mjs';
import { businessTasks, progressSteps, resultHeading, statuses, taskIssue } from './run-feedback.mjs';

export function Target({target,workspaceTitle,mode,version}) {
  return <dl className="task-target">
    <div><dt>工作空间</dt><dd>{target?.workspace??(workspaceTitle||target?.workspaceId||'未选择')}</dd></div>
    <div><dt>目标应用</dt><dd>{target?.application??'待新建'}</dd></div>
    <div><dt>执行模式</dt><dd>{(target?.mode??mode)==='mock'?'模拟':'真实执行'}</dd></div>
    <div><dt>方案版本</dt><dd>V{version}</dd></div>
  </dl>;
}

function Labels({items,empty='无'}) {
  return <p>{items.length?items.join('、'):empty}</p>;
}

function sampleCount(plan) {
  return plan.tables.reduce((count,t)=>count+t.records.length,0);
}

export function PlanSummary({current,previous,workspaceTitle,mode,setTab}) {
  const {plan,target}=current;
  const scope=planScope(current);
  const diff=previous?planDiff(current,previous):null;
  const add=scope.filter(x=>x.operation==='add');
  const change=scope.filter(x=>x.operation==='change');
  const counts=new Map();
  for(const item of add) counts.set(item.group,(counts.get(item.group)??0)+1);
  const samples=sampleCount(plan);
  const deliberateRecords=plan.changes.filter(c=>c.tool.endsWith('Records')).length;
  const existing=Boolean(current.baseId);
  return <div className="workspace-content task-content">
    <section className="task-hero">
      <div className="task-eyebrow"><span>{existing?'修改已有应用':'搭建新应用'}</span><span className={'badge '+(current.state==='approved'?'success':'waiting')}>{{pending:'待确认',approved:'已确认',superseded:'已有新版',cancelled:'已取消'}[current.state]}</span></div>
      <h2>{target?.application??plan.name}</h2>{current.projectTasks&&<p>{current.baseId?'在指定预建沙箱中创建两张表':'创建新应用及两张表'}</p>}
      {plan.description&&<p>{plan.description}</p>}
      <Target target={target} workspaceTitle={workspaceTitle} mode={mode} version={current.version}/>
    </section>
    {diff&&<section className="revision">
      <h3>相对 V{previous.version} 的调整</h3>
      {diff.info.map(text=><p key={text}>{text}</p>)}
      {[['新增',diff.added],['调整',diff.changed],['移出本次方案',diff.removed]].map(([label,items])=>items.length>0&&<div className="revision-row" key={label}><span className="tag">{label}</span><Labels items={items.map(x=>x.label)}/></div>)}
      {!diff.added.length&&!diff.changed.length&&!diff.removed.length&&!diff.info.length&&<p>业务范围相同。</p>}
      {diff.retained.length>0&&<details><summary data-activity="diff">{diff.retained.length} 项沿用上一版{diff.retained.some(x=>x.group==='关联')?'，含表间关联':''}</summary><Labels items={diff.retained.map(x=>x.label)}/></details>}
    </section>}
    <section className="scope-section">
      <h3>本次影响范围</h3>
      <div className="scope-row"><b>新增</b><div><Labels items={[...counts].map(([type,count])=>count+' 项'+type)}/>
        {plan.tables.length>0&&<p>{plan.tables.map(t=>t.title).join('、')}</p>}
        {add.some(x=>x.group==='已有应用')&&<Labels items={add.filter(x=>x.group==='已有应用').map(x=>x.label)}/>}</div></div>
      <div className="scope-row"><b>修改</b><Labels items={change.map(x=>x.label)}/></div>
      <div className="scope-row"><b>保持</b><p>{existing?'沿用当前应用。方案仅安排上面列出的直接改动。':'现有应用保持原样。'}</p></div>
      <div className="scope-row"><b>数据</b><p>{samples?`写入 ${samples} 条模拟记录，用于验证配置。`:'本方案不填充模拟记录。'}{deliberateRecords>0&&`另含 ${deliberateRecords} 批指定记录操作。`}</p></div>
    </section>
    <div className="task-detail-links">
      {[['schema','表与字段',plan.tables.length||current.catalog?.length],['relations','关联',plan.relations.length],['views','视图',plan.tables.some(t=>t.views.length)],['dashboard','仪表盘',plan.dashboards.length],['data','模拟数据',samples]].filter(([, ,show])=>show).map(([tab,label])=><button className="outline" key={tab} onClick={()=>setTab(tab)}>{label}<Icon name="chevron" size={12}/></button>)}
    </div>
    {!!current.impacts?.length&&<section className="scope-section"><h3>已有资源的变更</h3>{current.impacts.map((impact,i)=><ChangeImpact key={i} impact={impact} change={plan.changes[i]} before={current.changesBefore?.[i]??previousValues(plan.changes[i],current.catalog)}/>)}</section>}
    <details className="task-disclosure"><summary>假设与默认值</summary>
      {plan.assumptions.length?<ul>{plan.assumptions.map((item,i)=><li key={i}>{item}</li>)}</ul>:<p>暂无方案假设。</p>}
      <p>{plan.tables.flatMap(t=>t.fields.filter(f=>f.default_value!=null).map(f=>`${t.title} / ${f.title}默认「${f.default_value}」`)).join('、')}</p>
    </details>
  </div>;
}

const propertyNames={title:'名称',type:'类型',description:'用途',default_value:'默认值',unique:'唯一值',options:'配置',position:'位置',display_field_id:'显示字段',table_id:'数据来源',view_id:'视图来源',fields:'展示字段',lock_type:'视图权限',choices:'选项'};
const fieldTypeLabels={SingleLineText:'单行文本',LongText:'长文本',Date:'日期',DateTime:'日期时间',SingleSelect:'单选',MultiSelect:'多选',Number:'数字',Currency:'货币',Checkbox:'复选框'};
function valueLabel(value) {
  if(value===undefined) return '未读取';
  if(value===null) return '空';
  if(typeof value==='boolean') return value?'是':'否';
  if(Array.isArray(value)) return value.map(item=>valueLabel(item?.title??item)).join('、')||'无';
  if(typeof value==='object') return Object.entries(value).map(([key,v])=>`${propertyNames[key]??key} ${valueLabel(v)}`).join(' · ')||'无';
  return fieldTypeLabels[value]??String(value);
}
function ChangeImpact({impact,change,before}) {
  const details=impact.details?.field??impact.details??{};
  const values=Object.entries(details).filter(([key])=>key!=='records');
  return <details className="task-disclosure change-impact">
    <summary data-activity="diff">{impact.title}{impact.risk&&<span className="badge failed">需专项确认</span>}</summary>
    <p>{impact.target}{impact.affected!=null&&` · 当前表共 ${impact.affected} 条记录`}</p>
    {impact.dryRun&&<p>{impact.dryRun.note??`预检查预计清除 ${impact.dryRun.cleared_rows??'未知数量的'} 行记录。`}</p>}
    {values.length>0&&<dl className="changed-values">{values.map(([key,value])=><div key={key}><dt>{propertyNames[key]??key}</dt><dd>{change?.tool.startsWith('update')&&<span>{valueLabel(before?.[key])} → </span>}{valueLabel(value)}</dd></div>)}</dl>}
    {details.records&&<p>涉及 {details.records.length} 条记录。</p>}
  </details>;
}

export function ConfirmPlan({current,disabled,contextMatches,action,onEdit,renderConflict}) {
  const [special,setSpecial]=useState(false);
  const risky=current.impacts?.some(i=>i.risk);
  const unavailable=current.tasks?.filter(t=>t.previewOnly)??[];
  const writable=current.canExecute;
  const target=current.target;
  if(current.nameConflict) return <div className="task-confirm">{renderConflict(current.nameConflict,current.version,disabled,contextMatches&&!current.connectionChanged)}</div>;
  return <div className="task-confirm">
    {current.nameAdjustment&&<p className="task-notice">已有「{current.nameAdjustment.requestedName}」，本次将使用上方的新应用名。</p>}
    {!!unavailable.length&&<details className="task-disclosure">
      <summary>{unavailable.length} 项当前连接无法完成</summary><ul>{unavailable.map(t=><li key={t.id}>{t.label} · 仅预览</li>)}</ul>
    </details>}
    {!writable&&<p className="task-notice">当前连接无法执行此方案。请更换连接后重新生成方案。</p>}
    {risky&&<label className="special"><input type="checkbox" checked={special} onChange={event=>setSpecial(event.target.checked)}/>我已核对方案中的高风险操作和影响范围，同意执行。</label>}
    {!contextMatches&&<p className="task-notice">当前选择与本方案的目标不同。请切回原目标或生成新方案。</p>}
    {current.connectionChanged&&<p className="task-notice">连接已变更。请重新生成方案后确认。</p>}
    <div className="confirm-actions">
      <button className="primary" disabled={disabled||!contextMatches||!writable||current.connectionChanged||risky&&!special}
        onClick={()=>action('confirm',{version:current.version,mode:target.mode,workspaceId:target.workspaceId,baseId:target.applicationId,special})}><Icon name="check" size={15}/>{current.baseId?'确认修改':'确认搭建'}</button>
      <button className="outline" onClick={onEdit} disabled={disabled}>继续修改</button>
      <button className="ghost" disabled={disabled} onClick={()=>action('cancel',{version:current.version})}>取消</button>
    </div>
  </div>;
}

function RunReference({id}) {
  const [copy,setCopy]=useState('');
  return <details className="task-disclosure"><summary>任务编号</summary><div className="run-reference"><code>{id}</code><button className="outline" onClick={async()=>{
    try {await navigator.clipboard.writeText(id);setCopy('已复制');}
    catch {setCopy('请选中号码后复制');}
  }}>{copy||'复制编号'}</button></div></details>;
}

export function Execution({run,workspaceTitle,mode,actionBusy,onStop,setTab}) {
  const tasks=businessTasks(run);
  return <div className="workspace-content task-content">
    <section className="task-hero" aria-live="polite">
      <div className="task-eyebrow"><span>{run.target?.mode==='mock'||mode==='mock'?'模拟执行':'真实执行'}</span></div>
      <h2>{run.status==='running'?'正在执行方案':resultHeading(run,tasks)}</h2>
      <Target target={run.target} workspaceTitle={workspaceTitle} mode={mode} version={run.version}/>
    </section>
    <ol className="execution-steps">{progressSteps(run,tasks).map(step=><li key={step.key}>
      <span className={`step-mark ${step.state}`}><Icon name={step.state==='success'?'check':step.state==='running'?'refresh':step.state==='failed'||step.state==='unverified'?'warning':'clock'} size={15}/></span>
      <div><b>{step.label}</b>{step.detail&&<p>{step.detail}</p>}{step.total>1&&<small>{step.counts} / {step.total} 项已校验</small>}</div>
      <span className={`badge ${step.state}`}>{statuses[step.state]}</span>
    </li>)}</ol>
    <div className="confirm-actions"><button className="outline" onClick={()=>setTab('overview')}>查看本次确认方案</button>
      {run.status==='running'?<button className="ghost" onClick={onStop} disabled={actionBusy||run.stopRequested}>{run.stopRequested?'正在停止后续操作…':'停止后续操作'}</button>:<button className="ghost" onClick={()=>setTab('result')}>查看交付</button>}
    </div>
    <RunReference id={run.id}/>
  </div>;
}

function ResultItems({title,items,tasks,expanded=false}) {
  if(!items.length) return null;
  return <details className="result-section" open={expanded||undefined}>
    <summary><b>{title}</b><span className="tag">{items.length} 项</span></summary>
    <ul>{items.map(item=><li key={item.id}><span>{item.label}{item.state!=='success'&&<small>{taskIssue(item,tasks)}</small>}</span><span className={`badge ${item.state}`}>{item.state==='success'?'已回读':item.state==='unverified'?'未验证':statuses[item.state]}</span></li>)}</ul>
  </details>;
}

function safeUrl(value) {
  try {const url=new URL(value);return ['http:','https:'].includes(url.protocol)&&!url.username&&!url.password?url.href:null;}
  catch {return null;}
}

export function Delivery({run,current,workspaceTitle,mode,setTab,disabled,retryMatches,isLatest,action,onContinue,renderConflict,contextMatches}) {
  const tasks=businessTasks(run);
  const objects=tasks.filter(t=>t.group!=='readback');
  const verified=objects.filter(t=>t.state==='success');
  const unknown=objects.filter(t=>t.state==='unverified');
  const remaining=objects.filter(t=>!['success','unverified'].includes(t.state));
  const simulation=(run.target?.mode??mode)==='mock';
  const url=!simulation&&safeUrl(run.url);
  const failed=remaining.filter(t=>t.state==='failed');
  const readback=run.readback==='unverified';
  const missingLinks=!simulation&&tasks.some(t=>t.group==='readback'&&t.state!=='success');
  return <div className="workspace-content task-content">
    <section className="task-hero">
      <div className="task-eyebrow"><span className={`badge ${simulation?'waiting':'success'}`}>{simulation?'模拟交付':run.executionSource==='fixture'?'本地替身验证':'真实执行'}</span></div>
      <h2>{resultHeading(run,tasks)}</h2>
      <Target target={run.target} workspaceTitle={workspaceTitle} mode={mode} version={run.version}/>
      <div className="confirm-actions">
        {url&&<a className="primary" data-activity="open" href={url} target="_blank" rel="noreferrer">打开应用 <Icon name="external" size={14}/></a>}
        <button className="outline" onClick={()=>setTab('overview')}>查看本次确认方案</button>
      </div>
    </section>
    {unknown.length>0&&<p className="task-notice" role="status">有写入结果待核对。请先检查目标应用中的实际状态，再决定后续改动。</p>}
    {run.status==='stopped'&&<p className="task-notice">已执行的操作会保留。请在下方核对完成情况。</p>}
    {!!run.error&&<p className="task-notice">执行未能继续。请核对目标应用、访问权限，或根据当前结构重新生成方案。</p>}
    {missingLinks&&<p className="task-notice">部分访问链接未获取，已验证的对象可在目标应用中查看。</p>}
    {run.status==='paused'&&run.nameConflict&&isLatest&&renderConflict(run.nameConflict,run.version,disabled,contextMatches)}
    <ResultItems title="已交付" items={verified} tasks={tasks} expanded/>
    <ResultItems title="未完成或跳过" items={remaining} tasks={tasks} expanded/>
    <ResultItems title="未核验" items={unknown} tasks={tasks} expanded/>
    {readback&&<section className="scope-section"><h3>结构待核对</h3><Labels items={run.unverifiedTables??[]} empty="范围外表格的结构未能确认。"/></section>}
    {!!run.unchangedTables?.length&&<section className="scope-section"><h3>已核实结构未变</h3><Labels items={run.unchangedTables}/></section>}
    {!simulation&&run.dashboardUrls?.length>0&&<div className="confirm-actions">{run.dashboardUrls.map(item=>{
      const link=safeUrl(item.url);
      const dashboard=current?.plan.dashboards.find(d=>d.key===item.key);
      return link&&<a className="outline" key={item.key} data-activity="open" href={link} target="_blank" rel="noreferrer">{dashboard?.title??'打开仪表盘'} <Icon name="external" size={14}/></a>;
    })}</div>}
    {isLatest&&<div className="confirm-actions">
      {run.baseId&&run.status!=='paused'&&<button className="outline" disabled={disabled} onClick={()=>onContinue(run)}>继续修改</button>}
      {run.canRetry&&<button className="outline" disabled={disabled||!retryMatches||current?.connectionChanged} onClick={()=>action('retry',{})}>重试未完成操作</button>}
      {run.canRetry&&!retryMatches&&<small>切回本次执行的应用后可重试。</small>}
      {failed.length>0&&!run.baseId&&!unknown.length&&<button className="ghost" onClick={()=>setTab('overview')}>核对方案</button>}
    </div>}
    <RunReference id={run.id}/>
  </div>;
}
