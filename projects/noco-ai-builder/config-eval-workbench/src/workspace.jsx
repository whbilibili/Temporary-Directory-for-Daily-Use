import { useEffect, useState } from 'react';
import { Icon } from './icons';
import { totals } from '../server/schema.mjs';
import { ConfirmPlan, Delivery, Execution, PlanSummary } from './task-workspace';

const fieldTypes={SingleLineText:'单行文本',LongText:'长文本',Time:'时间',Year:'年份',Rating:'评分',JSON:'JSON',Links:'关联记录',LinkToAnotherRecord:'关联记录',Number:'数字',Decimal:'小数',Currency:'货币',Percent:'百分比',Date:'日期',DateTime:'日期时间',SingleSelect:'单选',MultiSelect:'多选',Email:'邮箱',PhoneNumber:'电话',URL:'链接',Lookup:'查找引用',Rollup:'汇总',Formula:'公式',Checkbox:'复选框',Attachment:'附件',User:'用户'};
const viewTypes={grid:'表格',kanban:'看板',calendar:'日历',gallery:'画廊',form:'表单',gantt:'甘特图',timeline:'时间线',list:'列表'};
const tableIcons=['table','users','trend','calendar','boxes'];
const plural={tables:'业务表',fields:'字段',records:'记录',views:'视图',relations:'关联',dashboards:'仪表盘'};
const colors=['#2c7355','#73a582','#b4c9a8','#d6be83','#8c9fb9','#b48595','#8d8d78','#9faf6d'];
const text=(v)=>v==null?'—':Array.isArray(v)?v.join('、'):typeof v==='object'?JSON.stringify(v):String(v);
const detailsTabs=[['schema','表和字段'],['relations','关联'],['data','模拟数据'],['views','视图'],['dashboard','仪表盘']];
function Stats({counts}) {
  return <div className="stats">{['tables','fields','relations','dashboards'].map(k=><div key={k}><strong>{counts[k]??0}</strong><span>{plural[k]}</span></div>)}</div>;
}
function SectionTitle({icon,title,action}) {return <div className="section-title"><h3><Icon name={icon} size={16}/>{title}</h3>{action}</div>;}
function Overview({p,setTab,example,current,onTable}){
  const count=totals(p);
  return <div className="workspace-content">
    <div className="overview-hero">
      <div className="overview-head"><span className="base-icon"><Icon name="database" size={23}/></span><span className="chip"><i/>{example?'示例方案':current?.state==='approved'?'已确认版本':current?.state==='cancelled'?'已取消':'方案预览'}</span></div>
      <h2>{p.name}</h2><p>{p.description}</p>{!example&&p.goals.length>0&&<ul className="plan-goals">{p.goals.map((goal,i)=><li key={i}>{goal}</li>)}</ul>}
      <Stats counts={count}/>
    </div>
    <div className="work-section">
      <SectionTitle icon="table" title="业务表格" action={<button className="text-button" onClick={()=>setTab('schema')}>查看结构 <Icon name="arrowRight" size={14}/></button>}/>
      {p.tables.length?<div className="table-list">{p.tables.map((t,i)=><button key={t.key} onClick={()=>onTable(t.key)}><span className={'object-icon tone-'+i%4}><Icon name={tableIcons[i%tableIcons.length]} size={16}/></span><span><b>{t.title}</b><small>{t.description}</small></span><em>{t.fields.length+(p.relations.filter(r=>r.from===t.key).length)} 个字段</em><Icon name="chevron" size={14}/></button>)}</div>:<div className="empty-note">本轮方案使用已有业务表。</div>}
    </div>
    <div className="work-section relation-section">
      <SectionTitle icon="link" title="表间关联" action={<button className="text-button" onClick={()=>setTab('relations')}>查看关系 <Icon name="arrowRight" size={14}/></button>}/>
      <RelationDiagram p={p} compact/>
    </div>
    <div className="work-section"><SectionTitle icon="chart" title="仪表盘" action={<button className="text-button" onClick={()=>setTab('dashboard')}>查看预览 <Icon name="arrowRight" size={14}/></button>}/>
      {p.dashboards.map(d=><div className="dashboard-entry" key={d.key}><Icon name="chart"/><span>{d.title}</span><small>{d.widgets.length} 个组件</small></div>)}
    </div>
    {p.assumptions.length>0&&<div className="work-section"><SectionTitle icon="help" title="设计假设"/>{p.assumptions.map((a,i)=><p className="muted" key={i}>{a}</p>)}</div>}
  </div>;
}
function RelationDiagram({p,compact=false}){
  if(!p.relations.length) return <div className="empty-note">本轮方案没有新增关联。</div>;
  const tables=p.tables.length?p.tables:p.catalog??[];
  const relationTables=[...new Set(p.relations.flatMap(r=>[r.from,r.to]))];
  const used=relationTables.map(key=>tables.find(t=>t.key===key)??p.catalog?.find(t=>t.key===key)??{key,title:key});
  const positions=used.map((t,i)=>({t,x:26+(i%2)*224,y:24+Math.floor(i/2)*92}));
  const height=Math.max(130,Math.ceil(used.length/2)*92+12), width=466;
  const types={mo:'N : 1',om:'1 : N',mm:'N : N',oo:'1 : 1'};
  const describe=(r,from,to)=>({
    mo:`一个「${to}」可包含多条「${from}」`,om:`一个「${from}」可包含多条「${to}」`,
    mm:`「${from}」与「${to}」可互相关联多条记录`,oo:`「${from}」与「${to}」一一对应`,
  })[r.type];
  return <><div className={'relation-map '+(compact?'compact-map':'')}>
    <svg viewBox={`0 0 ${width} ${height}`} role="img" aria-label="业务表实体关系图">
      {p.relations.map(r=>{
        const a=positions.find(x=>x.t.key===r.from),b=positions.find(x=>x.t.key===r.to);
        if(!a||!b) return null;
        const sameCol=a.x===b.x, sameRow=a.y===b.y, left=a.x<b.x;
        const x1=sameCol?a.x+83:left?a.x+166:a.x, x2=sameCol?b.x+83:left?b.x:b.x+166;
        const y1=sameCol?a.y+(a.y<b.y?36:0):a.y+18, y2=sameCol?b.y+(a.y<b.y?0:36):b.y+18;
        const xmid=(x1+x2)/2,ymid=(y1+y2)/2;
        return <g key={r.key}><title>{r.title} · {types[r.type]}</title><path d={sameCol?`M${x1},${y1} V${y2}`:sameRow?`M${x1},${y1} H${x2}`:`M${x1},${y1} H${xmid} V${y2} H${x2}`} stroke="#9bb6a4" strokeWidth="1.5" fill="none"/><rect x={xmid-18} y={ymid-7} width="36" height="14" rx="4" fill="#f6faf5"/><text x={xmid} y={ymid+3} textAnchor="middle" fill="#557662" fontSize="9">{types[r.type]}</text></g>;
      })}
      {positions.map(({t,x,y})=><g key={t.key}><rect x={x} y={y} width="166" height="36" rx="6" fill="white" stroke="#ceddd0"/><rect x={x+11} y={y+10} width="16" height="16" rx="4" fill="#e6f0e6"/><path d={`M${x+15} ${y+15}h8m-8 3h8m-5-4v8`} stroke="#508165" fill="none"/><text x={x+34} y={y+23} fill="#344d3f" fontSize="12">{t.title.length>13?t.title.slice(0,12)+'…':t.title}</text></g>)}
    </svg>
  </div>{!compact&&<div className="relation-details">{p.relations.map(r=><div key={r.key}><Icon name="link"/><b>{r.title}</b><span>{describe(r,used.find(t=>t.key===r.from)?.title,used.find(t=>t.key===r.to)?.title)}</span><span className="tag">{types[r.type]}</span></div>)}</div>}</>;
}
function TableDesign({p,active,choose,data=false}) {
  const t=p.tables.find(t=>t.key===active)??p.tables[0];
  if(!t) return <div className="empty-note">本轮方案没有新增业务表。</div>;
  const rel=p.relations.filter(x=>x.from===t.key);
  const fields=[...t.fields,...rel.map(r=>({key:r.key,title:r.title,type:'关联记录',description:`关联表 · ${[...p.tables,...(p.catalog??[])].find(t=>t.key===r.to)?.title??r.to}`}))];
  return <>
    <div className="selector-row">{p.tables.map(t2=><button key={t2.key} onClick={()=>choose(t2.key)} className={t2.key===t.key?'selected':''}>{t2.title}</button>)}</div>
    <div className="subhead"><h2>{t.title}</h2><p>{data?(p.generateSamples?'模拟记录用于验证字段、关联和指标。写入时会附加批次标识。':'本次方案不生成模拟数据。'):t.description}</p></div>
    {data?<div className="scroller"><table><thead><tr><th>#</th>{fields.map(f=><th key={f.key}>{f.title}</th>)}</tr></thead><tbody>{t.records.map((r,i)=><tr key={r.key}><td>{i+1}</td>{fields.map(f=>{
      const relation=rel.find(x=>x.key===f.key), links=relation?.links.find(x=>x.from===r.key)?.to;
      const dest=relation?p.tables.find(x=>x.key===relation.to):null;
      const v=links&&dest?links.map(k=>dest.records.find(row=>row.key===k)?.values[dest.fields[0].key]).filter(Boolean):r.values[f.key];
      return <td key={f.key}>{['SingleSelect','MultiSelect'].includes(f.type)&&v!=null?<span className="tag">{text(v)}</span>:text(v)}</td>;
    })}</tr>)}</tbody></table>{!t.records.length&&<div className="empty-note">暂无模拟数据。</div>}</div>:<div className="scroller"><table><thead><tr><th>字段名称</th><th>字段类型</th><th>配置与用途</th></tr></thead><tbody>{fields.map(f=><tr key={f.key}><td><b>{f.title}</b></td><td><span className="tag">{fieldTypes[f.type]??f.type}</span></td><td>{f.description??'—'}{f.choices&&<small>{f.choices.join(' / ')}</small>}{f.default_value!=null&&<small>默认值 · {text(f.default_value)}</small>}{f.formula&&<code>{f.formula}</code>}{f.aggregate&&<small>计算 · {f.aggregate}({f.sourceField})</small>}</td></tr>)}</tbody></table></div>}
  </>;
}
function ViewDesign({p}){
  return <>{p.tables.map(t=><div key={t.key} className="view-group"><SectionTitle title={t.title} icon="table"/>{t.views.map(v=><div key={v.key} className="view-card"><Icon name={v.type==='calendar'?'calendar':'table'}/><div><b>{v.title}</b>{v.field&&<small>配置字段 · {t.fields.find(f=>f.key===v.field)?.title}</small>}{v.sort&&<small>排序 · {t.fields.find(f=>f.key===v.sort.field)?.title} {v.sort.direction==='asc'?'升序':'降序'}</small>}{v.filters?.map((f,i)=><small key={i}>{t.fields.find(x=>x.key===f.field)?.title} {f.operator} {text(f.value)}</small>)}</div><span className="tag">{viewTypes[v.type]??v.type}</span></div>)}</div>)}</>;
}
const aggregate=(rows,w)=>w.aggregate==='count'?rows.length:!rows.length?0:rows.reduce((total,r,i)=>{const value=Number(r.values[w.field]??0);if(w.aggregate==='min')return i?Math.min(total,value):value;if(w.aggregate==='max')return i?Math.max(total,value):value;return total+value/(w.aggregate==='avg'?rows.length:1);},0);
function Chart({w,t}){
  const v=t?.views?.find(x=>x.key===w.view);
  const compare=(a,op,b)=>({eq:a===b,neq:a!==b,gt:a>b,lt:a<b,gte:a>=b,lte:a<=b,like:String(a).includes(String(b))})[op];
  const rows=(t?.records??[]).filter(r=>(v?.filters??[]).every(f=>compare(r.values[f.field],f.operator,f.value)));
  const group=new Map();
  for(const row of rows){
    const k=text(row.values[w.group]);
    if(!group.has(k))group.set(k,[]);
    group.get(k).push(row);
  }
  const series=[...group].map(([k,r])=>[k,aggregate(r,w)]);
  if(['line','bar'].includes(w.type)&&['Date','DateTime'].includes(t?.fields.find(f=>f.key===w.group)?.type)) series.sort(([a],[b])=>a.localeCompare(b));
  const fmt=new Intl.NumberFormat('zh-CN',{maximumFractionDigits:2});
  const denominator=Math.max(1,...series.map(([,v])=>Math.abs(v)));
  const sum=series.reduce((n,[,v])=>n+Math.max(0,v),0);
  let start=0;
  const segments=series.map(([,v],i)=>{const from=start;start+=Math.max(0,v)/Math.max(1,sum)*100;return `${colors[i%colors.length]} ${from}% ${start}%`;});
  const point=(v,i)=>[16+i*(260/Math.max(1,series.length-1)),83-v/denominator*65];
  return <article className={'chart-card '+(w.type==='metric'?'metric':'')}><h4>{w.title}</h4>
    {!rows.length?<div className="empty-note chart-empty">暂无模拟数据</div>:w.type==='metric'?<strong>{fmt.format(aggregate(rows,w))}</strong>:['pie','donut'].includes(w.type)?<div className="pie-layout"><div className={'pie '+w.type} style={{background:sum?`conic-gradient(${segments.join(',')})`:undefined}}/>{<div className="legend">{series.map(([k,v],i)=><span key={k}><i style={{background:colors[i%colors.length]}}/>{k}<b>{fmt.format(v)}</b></span>)}</div>}</div>:w.type==='line'?<><svg className="line-chart" role="img" aria-label={w.title} viewBox="0 0 300 105"><path d="M12 19h277M12 51h277M12 83h277" stroke="#e7ede8"/><polyline points={series.map(([,v],i)=>point(v,i).join(',')).join(' ')} fill="none" stroke="#3b8863" strokeWidth="2.5"/>{series.map(([k,v],i)=>{const [x,y]=point(v,i);return <circle key={k} cx={x} cy={y} r="3.5" fill="#3b8863"><title>{k} · {fmt.format(v)}</title></circle>;})}</svg><div className="axis-labels">{series.map(([k])=><span key={k}>{k}</span>)}</div></>:<div className="bars">{series.map(([k,v],i)=><div key={k}><span>{k}</span><i style={{width:`${Math.abs(v)/denominator*100}%`,background:colors[i%colors.length]}}/><b>{fmt.format(v)}</b></div>)}</div>}
    <small>{t?.title??'已有业务表'} · {{count:'记录数',sum:'求和',avg:'平均值',min:'最小值',max:'最大值'}[w.aggregate]}{v?` · ${v.title}`:''}</small></article>;
}
function Dashboards({p}) {
  return p.dashboards.length?p.dashboards.map(d=><div key={d.key} className="dashboard-group"><div className="subhead"><h2>{d.title}</h2><p>{d.description} · {d.targetId?'新增组件预览':'模拟数据预览'}</p></div><div className="charts">{[...d.widgets].sort((a,b)=>Number(b.type==='metric')-Number(a.type==='metric')).map(w=><Chart key={w.key} w={w} t={[...p.tables,...(p.catalog??[])].find(t=>t.key===w.table)}/>)}</div></div>):<div className="empty-note">本轮方案没有新增仪表盘。</div>;
}
export function Workspace({plan,current,run,example,tab,setTab,expanded,onExpand,onHide,catalog,versions,version,onVersion,...props}) {
  const [selected,choose]=useState('');
  useEffect(()=>choose(''),[current?.version,plan?.name]);
  const p=plan?{...plan,catalog}:null;
  const previous=versions?.find(v=>v.version===current?.previousVersion);
  const tabs=[['overview',current?.state==='approved'?'本次方案':'方案与确认'],...detailsTabs];
  if(run) tabs.splice(1,0,['execution','执行进度'],...(run.status!=='running'?[['result','交付结果']]:[]));
  const page=tabs.some(([key])=>tab===key)?tab:'overview';
  const confirm=page==='overview'&&current?.state==='pending'&&props.isLatest;
  return <aside className={'workspace '+(expanded?'expanded':'')} aria-label="应用工作区">
    <header className="workspace-header"><div><span className="workspace-icon"><Icon name="panel" size={16}/></span><b>应用工作区</b></div><div>
      {versions?.length>1&&<select className="version-select" aria-label="选择方案版本" value={version??''} onChange={e=>onVersion(e.target.value?Number(e.target.value):null)}><option value="">V{versions.at(-1).version} · 当前</option>{versions.slice(0,-1).reverse().map(v=><option key={v.version} value={v.version}>V{v.version}{v.state==='approved'?' · 已确认':''}</option>)}</select>}
      <button className="icon-button workspace-expand" onClick={onExpand} aria-label={expanded?'退出全屏':'全屏工作区'} title={expanded?'退出全屏':'全屏工作区'}><Icon name="expand" size={16}/></button>
      <button className="icon-button" onClick={onHide} aria-label="收起工作区" title="收起工作区"><Icon name="close" size={17}/></button>
    </div></header>
    {p&&<nav className="work-tabs" aria-label="工作区视图">{tabs.map(([key,label])=><button key={key} className={key===page?'active':''} aria-pressed={key===page} onClick={()=>setTab(key)}>{label}</button>)}</nav>}
    {props.error&&<div className="workspace-error inline-error" role="alert"><Icon name="warning" size={16}/>{props.error}<button className="icon-button" aria-label="关闭错误" onClick={props.onDismissError}><Icon name="close" size={14}/></button></div>}
    <div className="workspace-scroll" key={page}>
      {!p?<div className="empty-note">{props.ongoing?'正在生成方案…':'描述业务需求后，方案和确认入口会在这里显示。'}</div>
        :page==='overview'?(current?<PlanSummary current={{...current,catalog}} previous={previous} setTab={setTab} {...props}/>:<Overview p={p} setTab={setTab} example={example} onTable={id=>{choose(id);setTab('schema');}}/>)
        :page==='execution'?<Execution run={run} setTab={setTab} {...props}/>
        :page==='result'?<Delivery run={run} current={current} setTab={setTab} {...props}/>
        :<div className="workspace-content">
          {page==='schema'&&<TableDesign p={{...p,tables:[...p.tables,...(catalog??[]).filter(t=>!p.tables.some(x=>x.key===t.key))]}} active={selected} choose={choose}/>}
          {page==='relations'&&<><div className="subhead"><h2>表间关联</h2></div><RelationDiagram p={p}/></>}
          {page==='data'&&<TableDesign p={p} active={selected} choose={choose} data/>}
          {page==='views'&&<ViewDesign p={p}/>}
          {page==='dashboard'&&<Dashboards p={p}/>}
        </div>}
    </div>
    {confirm&&<ConfirmPlan key={current.version} current={current} {...props}/>}
  </aside>;
}
