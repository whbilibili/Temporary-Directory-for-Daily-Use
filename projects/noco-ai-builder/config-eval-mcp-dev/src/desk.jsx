import { useEffect, useState } from 'react';
import { Icon } from './icons';
import './desk.css';

const parts={system:'系统指令',repair:'方案校验纠错',retry:'JSON 解析重试'};
const variants={create:'新建',modify:'已有应用',createRepair:'新建 · 纠错',modifyRepair:'已有应用 · 纠错'};
const modes={mock:'Mock',live:'Live'};
const date=value=>new Date(value).toLocaleString('zh-CN',{hour12:false});
const short=value=>value.slice(0,12);
const pretty=value=>typeof value==='string'?value:JSON.stringify(value,null,2);
function fold(title, value) { return <details><summary>{title}</summary><pre>{pretty(value)}</pre></details>; }
function Options({items}) { return Object.entries(items).map(([k,v])=><option key={k} value={k}>{v}</option>); }
function useRead(api,path,rev=0) {
  const [state,set]=useState({});
  useEffect(()=>{
    let active=true;
    if(path) api('/desk'+path).then(value=>active&&set({path,rev,value})).catch(e=>active&&set({path,rev,error:e.message}));
    return ()=>{active=false;};
  },[api,path,rev]);
  return state.path===path?state:{};
}
function Pending({state}) {return <p role="status">{state.error||'正在读取…'}</p>;}
function TraceSelect({rows,id,set}) {
  return <select aria-label="配置来源" value={id} onChange={e=>set(e.target.value)}>
    <option value="">当前配置 · 未观测运行</option>
    {rows.map(t=><option key={t.id} value={t.id}>{modes[t.mode]} · {t.workspace} · {t.phase} · {date(t.started)} · {short(t.id)}</option>)}
  </select>;
}
function InlineDiff({before,after}) {
  const a=pretty(before)??'（无）', b=pretty(after)??'（无）';
  if(a===b)return <p className="muted">内容相同</p>;
  const left=a.split('\n'),right=b.split('\n');
  let i=0,j=0;
  while(i<left.length && i<right.length && left[i]===right[i])i++;
  while(j<left.length-i && j<right.length-i && left[left.length-j-1]===right[right.length-j-1])j++;
  return <div className="desk-diff"><pre aria-label="改动前">− {left.slice(i,left.length-j).join('\n')||'（空）'}</pre><pre aria-label="改动后">+ {right.slice(i,right.length-j).join('\n')||'（空）'}</pre></div>;
}
function Config({api,index,config,refresh,act,busy}) {
  const [tab,setTab]=useState('Prompt'),[part,setPart]=useState('system'),[branch,setBranch]=useState('create');
  const [editing,setEditing]=useState(null),[draftId,setDraftId]=useState(''),[traceId,setTraceId]=useState('');
  const trace=useRead(api,traceId?'/traces/'+traceId:null);
  const ds=config.drafts.filter(d=>d.part===part);
  const selected=ds.find(d=>d.id===draftId);
  const base=selected?.base??config.parts[part],content=editing??selected?.content??base;
  const switchPart=value=>{setPart(value);setDraftId('');setEditing(null);};
  const catalog=traceId?trace.value?.snapshot.catalog:{source:'server/mcp.mjs · 适配器目录',tools:config.directory,observations:[]};
  return <>
    <header className="desk-title"><h1>配置版本</h1><small>代码 SHA-256 <code>{short(config.code)}</code></small></header>
    <div className="desk-tabs">{['Prompt','Skill','MCP'].map(t=><button key={t} aria-pressed={tab===t} onClick={()=>setTab(t)}>{t}</button>)}</div>
    {tab==='Prompt'&&<>
      <section><h2>生效内容</h2><p>Live 调用由系统指令、方案 Schema 和当前分支的 Skill 组成。结构校验与 JSON 解析失败时会追加流程提示。Mock 使用本地规则。</p>
      <div className="desk-fields"><label>提示片段<select value={part} onChange={e=>switchPart(e.target.value)}><Options items={parts}/></select></label>
      <small>{part==='system'?'system · server/prompt.mjs':'user · server/model.mjs'}{part==='repair'?' · 运行时追加校验问题':''}</small></div><pre>{config.parts[part]}</pre>
      <div className="desk-fields"><label>完整系统提示<select value={branch} onChange={e=>setBranch(e.target.value)}><Options items={variants}/></select></label></div>
      {fold('展开此分支实际组装的 system 消息',config.variants[branch])}
      {fold('Live 模型请求参数',config.model)}</section>
      <section><h2>Prompt 草稿</h2><p>草稿单独保存。Agent 始终读取运行时代码中的提示。</p>
      <label>草稿版本<select value={draftId} onChange={e=>{setDraftId(e.target.value);setEditing(null);}}>
        <option value="">从当前生效内容起草</option>{ds.map(d=><option key={d.id} value={d.id}>{date(d.createdAt)} · {short(d.id)}</option>)}
      </select></label>
      <label>草稿内容<textarea rows="7" value={content} onChange={e=>setEditing(e.target.value)} maxLength={16000}/></label>
      <h3>与生效内容的差异</h3><InlineDiff before={config.parts[part]} after={content}/>
      <button className="primary" disabled={busy||!content.trim()||editing===null} onClick={()=>act(async()=>{
        const d=await api('/desk/drafts',{part,content});setDraftId(d.id);setEditing(null);refresh();
      },'草稿已保存。')}>保存新草稿</button></section>
    </>}
    {tab==='Skill'&&<section><h2>{config.skill.name}</h2><p>入口与参考文件由 server/skill.mjs 加载。Modify 和 Correction 按请求分支进入系统提示。</p>
      <div className="desk-meta">内容版本 <code>{config.skill.revision}</code></div>
      <table><thead><tr><th>实际加载文件</th><th>用途</th><th>SHA-256 摘要</th></tr></thead><tbody>{config.skill.files.map(f=>
        <tr key={f.path}><td>{f.path}</td><td>{f.path===config.skill.entry?'入口':f.path.startsWith('workflows/')?'流程':'参考'}</td><td><code title={f.sha256}>{short(f.sha256)}</code></td></tr>)}</tbody></table></section>}
    {tab==='MCP'&&<section><h2>工具目录与权限证据</h2><p>静态目录列出适配器认识的工具。选择一次 Live 轨迹可查看服务端发现目录和该次目标空间的成功调用证据。</p>
      <TraceSelect rows={index.traces} id={traceId} set={setTraceId}/>
      {catalog?<><div className="desk-meta">{catalog.source} · {catalog.tools.length} 项 {trace.value&&' · 空间 '+trace.value.workspace}</div>
      <table><thead><tr><th>工具</th><th>属性</th><th>目标空间权限证据</th></tr></thead><tbody>{catalog.tools.map(t=><tr key={t.name}><td><code>{t.name}</code></td><td>{t.access}</td><td>{catalog.observations.find(o=>o.name===t.name)?.evidence??'未确认'}</td></tr>)}</tbody></table></>:<Pending state={trace}/>}</section>}
  </>;
}
function FieldDiff({before,after}) {
  const object=x=>x!==null&&typeof x==='object';
  if(object(before)&&object(after)&&!Array.isArray(before)&&!Array.isArray(after)){
    const keys=[...new Set([...Object.keys(before),...Object.keys(after)])];
    return keys.filter(k=>pretty(before[k])!==pretty(after[k])).map(k=>
      <div key={k}><h3><code>{k}</code></h3><FieldDiff before={before[k]} after={after[k]}/></div>);
  }
  if(Array.isArray(before)&&Array.isArray(after)&&before.length===after.length&&before.every(v=>typeof v==='string')){
    return before.map((v,i)=>v!==after[i]?<InlineDiff key={i} before={v} after={after[i]}/>:null);
  }
  return <InlineDiff before={before} after={after}/>;
}
function Comparison({api,record,index}) {
  const [otherId,setOther]=useState('');
  const state=useRead(api,otherId?'/records/'+otherId:null);
  const other=state.value,options=index.records.filter(r=>r.caseId===record.caseId&&r.id!==record.id);
  const fields={code:'代码版本',mode:'运行模式',branch:'分支',source:'快照来源',model:'模型及参数',prompt:'生效 Prompt',skill:'Skill',catalog:'MCP 工具及证据',target:'测试目标',caseVersion:'用例版本',caseHash:'用例内容摘要'};
  const changed=other?Object.keys(fields).filter(k=>pretty(other.snapshot[k])!==pretty(record.snapshot[k])):[];
  return <section><h2>同用例对比</h2>{options.length?<label>对照记录<select value={otherId} onChange={e=>setOther(e.target.value)}><option value="">选择同一用例的另一次记录</option>{options.map(r=><option key={r.id} value={r.id}>{date(r.createdAt)} · {modes[r.mode]} · {r.status} · {short(r.id)}</option>)}</select></label>:<p>此用例已有一条记录。创建第二条后即可比较。</p>}
    {otherId&&!other&&<Pending state={state}/>}
    {other&&<><table><thead><tr><th>人工结果</th><th>对照记录 · {modes[other.snapshot.mode]}</th><th>当前记录 · {modes[record.snapshot.mode]}</th></tr></thead><tbody>{Object.entries({status:'结论',observation:'观察',stage:'责任环节',evidence:'证据'}).map(([k,v])=><tr key={k}><th>{v}</th><td>{other.assessment[k]||'—'}</td><td>{record.assessment[k]||'—'}</td></tr>)}</tbody></table>
    {other.snapshot.mode!==record.snapshot.mode&&<p>本次跨 Mock / Live 比较，执行环境不同。</p>}
    <h3>{changed.length?'配置差异 · '+changed.length+' 项':'配置快照相同'}</h3>
    {changed.map(k=><details key={k} open={changed.length===1}><summary>{fields[k]}</summary><FieldDiff before={other.snapshot[k]} after={record.snapshot[k]}/></details>)}</>}
  </section>;
}
function Detail({api,record,index,refresh,act,busy}) {
  const [review,setReview]=useState(record.assessment);
  const change=(key,value)=>setReview(r=>({...r,[key]:value}));
  return <>
    <section><header className="desk-title"><h2>{record.case.case_name}</h2><a href={'/api/desk/records/'+record.id+'/export'} download>导出 JSON ↓</a></header>
      <div className="desk-meta">{record.caseId} · {modes[record.snapshot.mode]} · {date(record.createdAt)} · {record.snapshot.source}</div>
      {fold('不可变配置快照',record.snapshot)}{record.trace&&fold('关联运行轨迹',record.trace)}{fold('冻结的用例与验收项',record.case)}
      <div className="desk-fields"><label>结果<select value={review.status} onChange={e=>change('status',e.target.value)}>{['未执行','通过','失败','环境限制'].map(x=><option key={x}>{x}</option>)}</select></label>
      <label>责任环节<input value={review.stage} placeholder="如：方案校验、工具调用" maxLength={120} onChange={e=>change('stage',e.target.value)}/></label></div>
      <label>实际观察<textarea rows="3" value={review.observation} onChange={e=>change('observation',e.target.value)} maxLength={4000}/></label>
      <label>证据引用<input value={review.evidence} placeholder="会话 ID / 方案版本 / 脱敏证据文件位置" onChange={e=>change('evidence',e.target.value)} maxLength={2000}/></label>
      <button className="primary" disabled={busy||pretty(record.assessment)===pretty(review)} onClick={()=>act(async()=>{await api('/desk/records/'+record.id,review,'PATCH');refresh();},'人工结果已保存。')}>保存人工结果</button>
    </section><Comparison api={api} record={record} index={index}/></>;
}
function Records({api,index,refresh,rev,act,busy}) {
  const [caseId,setCase]=useState(index.cases[0].id),[mode,setMode]=useState('mock'),[branch,setBranch]=useState('create');
  const [workspace,setWorkspace]=useState(''),[base,setBase]=useState(''),[objective,setObjective]=useState('');
  const [traceId,setTrace]=useState(''),[id,setId]=useState(''),[filter,setFilter]=useState('');
  const state=useRead(api,id?'/records/'+id:null,rev),caseState=useRead(api,'/cases/'+caseId);
  const trace=index.traces.find(t=>t.id===traceId);
  const records=index.records.filter(r=>!filter||r.mode===filter);
  return <>
    <header className="desk-title"><h1>评测记录</h1><small>{index.records.length} 条手工记录</small></header>
    <section><h2>创建记录</h2><div className="desk-fields"><label>评测用例<select value={caseId} onChange={e=>setCase(e.target.value)}>{[false,true].map(g=><optgroup key={String(g)} label={g?'原黄金种子':'首批开发用例'}>{index.cases.filter(c=>c.golden===g).map(c=><option value={c.id} key={c.id}>{c.id} · {c.name} · v{c.version}</option>)}</optgroup>)}</select></label>
      <label>运行模式<select value={mode} onChange={e=>{setMode(e.target.value);setTrace('');}}><Options items={modes}/></select></label></div>
      {caseState.value&&<details><summary>用例原文与验收项</summary><p>{caseState.value.user_input}</p><ul>{caseState.value.assertions.map(a=><li key={a.assertion_id}>{a.description}</li>)}</ul></details>}
      <label>配置来源<TraceSelect rows={index.traces.filter(t=>t.mode===mode)} id={traceId} set={setTrace}/></label>
      {trace?<p>取自 {trace.workspace} / {trace.base} · 会话 {trace.sessionId} · 方案 {trace.planVersion}</p>:<div className="desk-fields">
        <label>测试空间<input value={workspace} onChange={e=>setWorkspace(e.target.value)} maxLength={160} placeholder="空间标识（可留空）"/></label>
        <label>目标应用<input value={base} onChange={e=>setBase(e.target.value)} maxLength={160} placeholder="应用标识或新建应用"/></label>
        <label>提示分支<select value={branch} onChange={e=>setBranch(e.target.value)}><option value="create">新建</option><option value="modify">已有应用</option></select></label></div>}
      <label>测试目标<input value={objective} onChange={e=>setObjective(e.target.value)} maxLength={500} placeholder="例如：核对确认前的写入行为"/></label>
      <button className="primary" disabled={busy} onClick={()=>act(async()=>{
        const r=await api('/desk/records',{caseId,mode,branch,workspace,base,objective,...(traceId?{traceId}:{})});
        setId(r.id);setFilter('');refresh();
      },'已创建未执行记录并冻结配置。')}>创建并冻结快照</button>
    </section>
    <section><header className="desk-title"><h2>记录列表</h2><select aria-label="筛选模式" value={filter} onChange={e=>{setFilter(e.target.value);setId('');}}><option value="">全部模式</option><Options items={modes}/></select></header>
      {records.length?<div className="desk-list">{records.map(r=><button key={r.id} aria-pressed={id===r.id} onClick={()=>setId(r.id)}><b>{r.caseId}</b><span>{modes[r.mode]} · {r.status}</span><small>{date(r.createdAt)} · {short(r.id)}</small></button>)}</div>:<p>暂无{filter?modes[filter]:''}记录。创建记录后可填写观察与证据。</p>}
    </section>
    {id&&(state.value?<Detail key={id} api={api} record={state.value} index={index} refresh={refresh} act={act} busy={busy}/>:<Pending state={state}/>)}
  </>;
}
export function Desk({api}) {
  const page=new URLSearchParams(location.search).get('desk')==='records'?'records':'config';
  const [rev,setRev]=useState(0),[busy,setBusy]=useState(false),[notice,setNotice]=useState('');
  const refresh=()=>setRev(r=>r+1);
  const config=useRead(api,page==='config'?'/configuration':null,rev),index=useRead(api,'/index',rev);
  async function act(fn,success) {
    setBusy(true);setNotice('');
    try {await fn();setNotice(success);}catch(e){setNotice(e.message);}finally{setBusy(false);}
  }
  const ready=index.value&&(page==='records'||config.value);
  return <div className="desk"><aside><a className="desk-brand" href="/"><Icon name="logo" size={24}/>搭建助手</a>
    <div className="desk-nav-title">配置与评测台</div><nav>{[['legacy-config','layers','旧配置与草稿'],['records','tasks','评测记录']].map(([p,i,t])=><a key={p} aria-current={p===page?'page':undefined} href={'?desk='+p}><Icon name={i}/>{t}</a>)}</nav>
    <a className="desk-back" href="?desk=prompts">返回运营后台 ↗</a></aside>
    <main><div className="desk-breadcrumb">搭建助手 / 配置与评测台</div>
      {notice&&<div role="status" className="desk-notice">{notice}</div>}
      {!ready?<Pending state={index.error?index:config}/>:page==='config'?<Config {...{api,index:index.value,config:config.value,refresh,act,busy}}/>:
        <Records {...{api,index:index.value,refresh,rev,act,busy}}/>}
    </main></div>;
}
