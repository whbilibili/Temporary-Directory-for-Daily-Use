import { useState, useEffect, useRef } from 'react';
import { createRoot } from 'react-dom/client';
import { Icon } from './icons';
import { ResultStats, Workspace } from './workspace';
import { runFeedback } from './run-feedback.mjs';
import './style.css';

async function api(path,body,method=body===undefined?'GET':'POST',signal) {
  const res=await fetch('/api'+path,{method,signal,headers:body===undefined?undefined:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
  const data=res.status===204?null:await res.json();
  if(!res.ok) throw Error(data?.error??'请求失败。');
  return data;
}
const at=(iso)=>new Date(iso).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'});
function Mode({mode}){return <span className={'mode-pill '+mode}><i/>{mode==='mock'?'Mock Mode':'Live Mode'}</span>;}
function Dialog({title,onClose,children,subtitle}){
  const ref=useRef();
  useEffect(()=>{
    const prior=document.activeElement;
    ref.current.showModal();
    return ()=>{ref.current?.close();prior?.focus();};
  },[]);
  return <dialog ref={ref} onCancel={event=>{event.preventDefault();onClose();}} className="dialog"><header><div><h2>{title}</h2>{subtitle&&<p>{subtitle}</p>}</div><button className="icon-button" aria-label="关闭" onClick={onClose}><Icon name="close"/></button></header>{children}</dialog>;
}
const emptyTargets={workspaces:[],bases:[]};
const connectionLabels={idle:'待连接',connecting:'连接中…',connected:'已连接',failed:'连接失败',disconnected:'已断开',unconfigured:'未配置'};
const rememberedWorkspace=mode=>localStorage.getItem(`noco-workspace-${mode}`)??'';
const rememberWorkspace=(mode,id)=>localStorage.setItem(`noco-workspace-${mode}`,id);
function Settings({settings,onClose,onSaved,switchMode,mode,live,connectionState,reconnect}) {
  const [form,setForm]=useState({url:'',token:'',auth:settings.auth,workspace:settings.workspace});
  const [working,setWorking]=useState('');
  const [message,setMessage]=useState('');
  const [failure,setFailure]=useState('');
  const field=(key,value)=>setForm(f=>({...f,[key]:value}));
  async function update(action) {
    setWorking(action);setMessage('');setFailure('');
    try {
      if(action==='model') {
        const value=await api('/settings/model',{});
        setMessage(`模型已连接 · ${value.model}`);
        return;
      }
      const value=action==='disconnect'
        ?await api('/settings/mcp',undefined,'DELETE')
        :await api('/settings',action==='workspace'?{workspace:form.workspace}:form,'PUT');
      setForm({url:'',token:'',auth:value.auth,workspace:value.workspace});
      onSaved(value);
      if(action==='workspace')setMessage('默认工作空间已保存。');
    } catch(e){setFailure(e.message);}
    finally{setWorking('');}
  }
  const connected=connectionState==='connected';
  return <Dialog title="连接设置" subtitle="管理工作台使用的 NocoDB MCP 连接。" onClose={onClose}>
    <div className="dialog-content settings-form">
      <div className="mode-setting"><div><b>运行模式</b><small>当前会话会保留原有运行模式。</small></div><div className="segmented"><button className={mode==='mock'?'active':''} onClick={()=>switchMode('mock')}>Mock</button><button className={mode==='live'?'active':''} onClick={()=>switchMode('live')}>Live</button></div></div>
      <div className="model-setting">
        <div><Icon name="plug"/><span><b>{settings.host||'NocoDB MCP'}</b><small role="status">{connectionLabels[connectionState]}{connected?` · ${live.targets.toolCount} 个工具`:''}</small></span></div>
        {settings.mcpConfigured&&<button className="outline" disabled={!!working} onClick={()=>update('disconnect')}>{working==='disconnect'?'正在断开…':'断开连接'}</button>}
      </div>
      {settings.mcpConfigured?<>
        {live.targets.workspaces.length>0&&<label>默认工作空间<select aria-label="默认工作空间" value={form.workspace} onChange={e=>field('workspace',e.target.value)}><option value="">第一个可访问的工作空间</option>{live.targets.workspaces.map(w=><option value={w.id} key={w.id}>{w.title}</option>)}</select></label>}
        {connected&&<div className="cap-list">{Object.entries(live.targets.capabilities??{}).map(([key,available])=><span key={key} className={'badge '+(available?'success':'skipped')}>{key} · {available?'可用':'受限'}</span>)}</div>}
        {connectionState==='failed'&&<p role="alert" className="notice error">{live.error}</p>}
      </>:<>
        <label>MCP 服务地址<input type="url" autoComplete="off" value={form.url} onChange={e=>field('url',e.target.value)} placeholder="https://your-nocodb.example/mcp/…"/></label>
        <div className="form-row"><label>认证方式<select aria-label="认证方式" value={form.auth} onChange={e=>field('auth',e.target.value)}><option value="xc-mcp-token">NocoDB MCP Token</option><option value="x-api-key">NocoDB API Key（x-api-key）</option><option value="Authorization">Bearer Token</option><option value="xc-token">xc-token</option></select></label><label>认证令牌<input type="password" autoComplete="new-password" value={form.token} onChange={e=>field('token',e.target.value)} placeholder="留空使用地址内的认证信息"/></label></div>
      </>}
      <div className="model-setting"><div><Icon name="spark"/><span><b>DeepSeek</b><small>{settings.model} · {settings.modelConfigured?'已配置服务端密钥':'等待服务端配置'}</small></span></div><button className="outline" type="button" disabled={!!working||!settings.modelConfigured} onClick={()=>update('model')}>{working==='model'?'测试中…':'测试模型'}</button></div>
      {(message||failure)&&<p role="status" className={'notice '+(failure?'error':'')}>{failure||message}</p>}
    </div>
    <footer>
      {settings.mcpConfigured?<>
        {connectionState==='failed'&&<button className="outline" disabled={!!working} onClick={reconnect}>重新连接</button>}
        {form.workspace!==settings.workspace&&<button className="primary" disabled={!!working} onClick={()=>update('workspace')}>保存默认工作空间</button>}
        <button className="outline" onClick={onClose}>完成</button>
      </>:<button className="primary" disabled={!!working||!form.url.trim()} onClick={()=>update('add')}><Icon name="plug" size={15}/>{working==='add'?'正在保存…':'保存并连接'}</button>}
    </footer>
  </Dialog>;
}
function Sidebar({sessions,current,mode,targets,workspace,setWorkspace,baseId,startSession,selectSession,selectApp,onOpenEntity,onDeleteSession,contextBusy,onSettings,onTargets,menuOpen,onClose,connectionState,entityRevision}){
  const [collapsedGroups,setCollapsedGroups]=useState({});
  const [expandedApps,setExpandedApps]=useState({});
  const [entityCache,setEntityCache]=useState({});
  const groups=Object.values(sessions.reduce((result,session)=>{
    const id=session.workspaceId||'unbound';
    const title=session.workspaceId===workspace
      ?targets.workspaces.find(item=>item.id===session.workspaceId)?.title??session.workspaceTitle??session.workspaceId
      :session.workspaceTitle??targets.workspaces.find(item=>item.id===session.workspaceId)?.title??session.workspaceId??'未绑定空间';
    if(!result[id])result[id]={id,title,sessions:[],updated:session.updated};
    result[id].sessions.push(session);
    if(session.updated>result[id].updated)result[id].updated=session.updated;
    return result;
  },{})).sort((a,b)=>a.id===workspace?-1:b.id===workspace?1:b.updated.localeCompare(a.updated));
  const basesKey=targets.bases.map(base=>base.id).join('|');
  const appKey=base=>`${mode}:${workspace}:${base.id}`;
  const entityKey=base=>`${appKey(base)}:${entityRevision}`;
  async function loadEntities(base,force=false){
    if(!workspace)return;
    const key=entityKey(base),cached=entityCache[key];
    if(!force&&(cached?.status==='loading'||cached?.status==='ready'))return;
    setEntityCache(previous=>({...previous,[key]:{status:'loading'}}));
    try{
      const data=await api(`/targets/${encodeURIComponent(base.id)}/entities?mode=${mode}&workspace=${encodeURIComponent(workspace)}`);
      setEntityCache(previous=>({...previous,[key]:{status:'ready',data}}));
    }catch(error){
      setEntityCache(previous=>({...previous,[key]:{status:'error',error:error.message}}));
    }
  }
  function toggleApp(base){
    const key=appKey(base),next=!expandedApps[key];
    setExpandedApps(previous=>({...previous,[key]:next}));
    if(next)void loadEntities(base);
  }
  useEffect(()=>{
    if(!baseId)return;
    const base=targets.bases.find(item=>item.id===baseId);
    if(!base)return;
    const key=appKey(base);
    setExpandedApps(previous=>previous[key]?previous:{...previous,[key]:true});
    void loadEntities(base);
  },[baseId,basesKey,mode,workspace,entityRevision]);
  return <aside className={'sidebar '+(menuOpen?'mobile-open':'')} aria-label="主导航">
    <div className="brand"><span className="brand-logo"><Icon name="logo" size={22}/></span><div><strong>多维表格智能助手</strong><small>AI APP BUILDER</small></div><button className="icon-button mobile-close" aria-label="关闭导航" onClick={onClose}><Icon name="close"/></button></div>
    <div className="sidebar-content">
      <label className="workspace-select"><span className="workspace-avatar"><Icon name="layers" size={15}/></span><span><small>当前会话空间</small><select aria-label="选择工作空间" value={workspace} disabled={contextBusy} onChange={e=>setWorkspace(e.target.value)}>{workspace&&!targets.workspaces.some(w=>w.id===workspace)&&<option value={workspace} disabled>当前工作空间</option>}{!workspace&&!targets.workspaces.length&&<option value="">选择工作空间</option>}{targets.workspaces.map(w=><option key={w.id} value={w.id}>{w.title}</option>)}</select></span><Icon name="double" size={13}/></label>
      <button className="new-session" disabled={contextBusy} onClick={()=>startSession()}><Icon name="plus" size={18}/><span>新建会话</span></button>
      <section className="side-group"><div className="side-label"><Icon name="history" size={14}/>历史会话</div>
        {!sessions.length&&<div className="side-row active"><Icon name="chat" size={15}/><span>新建会话</span></div>}
        {groups.map(group=>{
          const open=!collapsedGroups[group.id];
          return <div className="history-group" key={group.id}>
            <button className="history-group-toggle" aria-expanded={open} onClick={()=>setCollapsedGroups(previous=>({...previous,[group.id]:open}))}>
              <Icon name={open?'down':'chevron'} size={13}/><span>{group.title}</span><small>{group.sessions.length}</small>
            </button>
            {open&&<div className="history-group-list">{group.sessions.map(s=><div className="history-entry" key={s.id}>
              <button className={'side-row '+(current?.id===s.id?'active':'')} onClick={()=>selectSession(s.id)} title={s.title}><Icon name="chat" size={15}/><span>{s.title}</span>{s.mode==='live'&&<i className="live-dot"/>}</button>
              <button className="icon-button history-delete" aria-label={`删除会话 ${s.title}`} title="删除会话" disabled={s.runStatus==='running'||current?.id===s.id&&current.thinking} onClick={()=>onDeleteSession(s)}><Icon name="trash" size={14}/></button>
            </div>)}</div>}
          </div>;
        })}
      </section>
      <section className="side-group app-group"><div className="side-label"><Icon name="app" size={14}/>应用列表<button className="icon-button" aria-label="选择应用" title="选择应用" onClick={onTargets} disabled={contextBusy}><Icon name="plus" size={14}/></button></div>
        {targets.bases.length?targets.bases.map(base=>{
          const key=appKey(base),expanded=Boolean(expandedApps[key]),entry=entityCache[entityKey(base)];
          return <div className="app-tree" key={base.id}>
            <div className="app-tree-head">
              <button className="tree-toggle" aria-label={`${expanded?'收起':'展开'}应用 ${base.title}`} aria-expanded={expanded} onClick={()=>toggleApp(base)}><Icon name={expanded?'down':'chevron'} size={13}/></button>
              <button className={'side-row '+(baseId===base.id?'active':'')} onClick={()=>selectApp(base)} aria-pressed={baseId===base.id} disabled={contextBusy}><Icon name="database" size={15}/><span>{base.title}</span></button>
            </div>
            {expanded&&<div className="tree-children">
              {entry?.status==='loading'&&<div className="tree-status">正在读取实体…</div>}
              {entry?.status==='error'&&<button className="tree-status error-text" onClick={()=>loadEntities(base,true)}>{entry.error} · 点击重试</button>}
              {entry?.status==='ready'&&<>
                {entry.data.tables.map(table=><div className="tree-table" key={table.id}>
                  <button className="tree-row" disabled={contextBusy} onClick={()=>onOpenEntity(base,'table',table)} title={table.description??table.title}>
                    <Icon name="table" size={14}/><span>{table.title}</span><small>{table.fieldCount} 字段 · {table.views.length} 视图</small>
                  </button>
                  {table.views.length>0&&<div className="tree-views">{table.views.map(view=><button className="tree-view" key={view.id} disabled={contextBusy} title={`${table.title} / ${view.title}`} onClick={()=>onOpenEntity(base,'table',table)}><Icon name={view.type==='calendar'?'calendar':view.type==='gallery'?'fields':'table'} size={12}/><span>{view.title}</span><small>{view.type}</small></button>)}</div>}
                </div>)}
                {entry.data.dashboards.map(dashboard=><button className="tree-row" key={dashboard.id} disabled={contextBusy} title={dashboard.description??dashboard.title} onClick={()=>onOpenEntity(base,'dashboard',dashboard)}><Icon name="chart" size={14}/><span>{dashboard.title}</span><small>仪表盘</small></button>)}
                {entry.data.warnings?.dashboards&&<div className="tree-status">{entry.data.warnings.dashboards}</div>}
                {!entry.data.tables.length&&!entry.data.dashboards.length&&<div className="tree-status">暂无表格或仪表盘</div>}
              </>}
            </div>}
          </div>;
        }):<div className="side-empty">暂无应用</div>}
      </section>
    </div>
    <div className="sidebar-bottom">
      <button className="connection" onClick={onSettings}><span className="plug-icon"><Icon name="plug" size={18}/></span><span><b>NocoDB MCP</b><small><i className={connectionState==='connected'?'':'muted-dot'}/>{connectionLabels[connectionState]}</small></span><Icon name="chevron" size={14}/></button>
      <button className="side-row settings-row" onClick={onSettings}><Icon name="settings" size={17}/><span>连接设置</span></button>
    </div>
  </aside>;
}
function Home({examples,fill,onTargets,mode,application}) {
  if(application) return <div className="home">
    <div className="hero-mark"><Icon name="database" size={30}/></div>
    <h1>{application.title}</h1>
    <p>询问应用里的数据，或描述你想做的修改。</p>
  </div>;
  return <div className="home">
    <div className="hero-mark"><Icon name="spark" size={34}/></div>
    <h1>今天想搭建什么？</h1>
    <p>描述你的业务需求，我会为你设计并搭建<br className="hero-break"/>可直接使用的多维表格应用。</p>
    <div className="example-heading"><span>从示例开始</span><div/></div>
    <div className="examples">{examples.map((ex,i)=><button className="example" key={ex.id} onClick={()=>fill(ex.prompt)}><span className={'object-icon tone-'+i%5}><Icon name={ex.icon} size={18}/></span><span><b>{ex.title}</b><small>{ex.description}</small></span><Icon name="chevron" size={15}/></button>)}<button className="example existing" onClick={onTargets}><span className="object-icon tone-5"><Icon name="database" size={18}/></span><span><b>从已有应用开始</b><small>{mode==='mock'?'选择应用继续编辑':'连接 NocoDB 工作空间'}</small></span><Icon name="chevron" size={15}/></button></div>
  </div>;
}
function NameConflictActions({conflict,version,action,disabled,contextMatches=true}) {
  const [name,setName]=useState(conflict.suggestedName);
  const [existing,setExisting]=useState('');
  useEffect(()=>{setName(conflict.suggestedName);setExisting('');},[version,conflict.suggestedName]);
  const candidates=conflict.candidates;
  const baseId=candidates.length===1?candidates[0].id:existing;
  return <div className="name-conflict">
    <p className="notice">{conflict.uncertain?`发现同名应用「${conflict.requestedName}」，此前创建结果需要核对。请选择下一步。`:`工作空间已存在「${conflict.requestedName}」。请选择下一步。`}</p>
    {!contextMatches&&<p className="notice">移除当前应用上下文后，可继续处理这个新建方案。</p>}
    <label>新应用名称<input value={name} maxLength={100} onChange={event=>setName(event.target.value)}/></label>
    {candidates.length>1&&<label>选择已有应用<select aria-label="选择已有应用" value={existing} onChange={event=>setExisting(event.target.value)}><option value="">请选择</option>{candidates.map(base=><option key={base.id} value={base.id}>{base.title} · {String(base.id).slice(-6)}</option>)}</select></label>}
    <div className="confirm-actions">
      <button className="primary" disabled={disabled||!contextMatches||!name.trim()} onClick={()=>action('name-conflict',{choice:'rename',version,name})}>改名并确认方案</button>
      {candidates.length>0&&<button className="outline" disabled={disabled||!contextMatches||!baseId} onClick={()=>action('name-conflict',{choice:'existing',version,baseId})}>在已有应用中继续</button>}
      <button className="ghost" disabled={disabled} onClick={()=>action('name-conflict',{choice:'cancel',version})}>取消搭建</button>
    </div>
  </div>;
}
function ConfirmCard({current,mode,action,onFocus,error,disabled,contextMatches}){
  const [special,setSpecial]=useState(false);
  useEffect(()=>setSpecial(false),[current.version]);
  const risks=current.impacts.filter(i=>i.risk);
  const missing=[...new Set(current.tasks.flatMap(t=>t.missing))];
  if(current.nameConflict) return <section className="confirm-card">
    <div className="confirm-top"><span className="object-icon tone-1"><Icon name="help"/></span><div><b>确认操作目标</b><small>{current.plan.name} · V{current.version}</small></div><span className="badge paused">等待用户选择</span></div>
    <NameConflictActions conflict={current.nameConflict} version={current.version} action={action} disabled={disabled} contextMatches={contextMatches}/>
  </section>;
  return <section className="confirm-card">
    <div className="confirm-top"><span className="object-icon tone-0"><Icon name="tasks"/></span><div><b>{current.baseId?'增量修改方案':'应用搭建方案'}</b><small title={current.skill?.revision}>{current.plan.name} · V{current.version}{current.skill?` · ${current.skill.name}`:''}</small></div><span className="badge waiting">待确认</span></div>
    {current.nameAdjustment&&<p className="notice">工作空间里已有「{current.nameAdjustment.requestedName}」。本方案将创建「{current.plan.name}」。</p>}
    {current.impacts.map((i,index)=><div className={'impact '+(i.risk?'risky':'')} key={index}><b>{i.title}</b><span>{i.target}{i.affected!=null?` · 当前表共 ${i.affected} 条记录`:''}</span>{i.details&&Object.keys(i.details).length>0&&<details><summary>查看变更内容</summary><pre>{JSON.stringify(i.details,null,2)}</pre></details>}{i.dryRun&&<small>{i.dryRun.note??`预检查可能清除 ${i.dryRun.cleared_rows??'未知数量的'} 行数据`}</small>}</div>)}
    {missing.length>0&&<p className="notice">当前连接缺少 {missing.join('、')}，相关资源保留为预览。可切换支持这些工具的连接后重新规划。</p>}
    {risks.length>0&&<label className="special"><input type="checkbox" checked={special} onChange={e=>setSpecial(e.target.checked)}/>我已核对高风险操作和影响范围，同意执行。</label>}
    {!contextMatches&&<p className="notice">{current.baseId?'切回此方案的应用上下文后可确认。':'移除当前应用上下文后可确认此新建方案。'}</p>}
    {error&&<p className="error-text">{error}</p>}
    <div className="confirm-actions"><button className="primary" disabled={disabled||!contextMatches||!!risks.length&&!special} onClick={()=>action('confirm',{version:current.version,special})}><Icon name="check" size={15}/>{current.baseId?'确认并修改':'确认并创建'}</button><button className="outline" onClick={onFocus} disabled={disabled||!contextMatches}>调整方案</button><button className="ghost" disabled={disabled} onClick={()=>action('cancel',{version:current.version})}>取消</button>{mode==='mock'&&<small>模拟执行</small>}</div>
  </section>;
}
function RunCard({run,mode,onTab,action,onFocus,disabled,contextMatches}) {
  const feedback=runFeedback(run);
  const done=run.tasks.filter(t=>t.status==='success').length,total=run.tasks.length;
  const percent=Math.round(done/Math.max(1,total)*100);
  const active=run.tasks.find(t=>['running','retrying'].includes(t.status));
  const dashboardLimit=run.tasks.find(t=>t.dashboardLimit!==undefined)?.dashboardLimit;
  return <section className="run-card">
    <div className="confirm-top"><span className={'object-icon '+(run.status==='success'?'tone-0':'tone-1')}><Icon name={run.status==='success'?'checkCircle':'bolt'}/></span><div><b>{feedback.heading}</b><small title={run.skill?.revision}>{mode==='mock'?'模拟执行':'NocoDB Live'} · V{run.version}{run.skill?` · ${run.skill.name}`:''}{run.finished?` · ${((new Date(run.finished)-new Date(run.started))/1000).toFixed(1)}s`:''}</small></div><span className={'badge '+run.status}>{feedback.statusLabel}</span></div>
    <div className="progress-label"><span>{active?.label??`已校验 ${done} / ${total} 项`}</span><span>{percent}%</span></div>
    <progress value={done} max={Math.max(1,total)} aria-label="已校验任务进度"/>
    {run.status==='paused'&&run.nameConflict&&<NameConflictActions conflict={run.nameConflict} version={run.version} action={action} disabled={disabled} contextMatches={contextMatches}/>}
    {run.error&&<p role="alert" className="error-text">{run.error}</p>}
    {run.status!=='running'&&<ResultStats counts={run.totals}/>}
    {dashboardLimit!==undefined&&<p className="notice">NocoDB 仪表盘额度（{dashboardLimit} 个）已用满。可以在工作区查看本次方案的仪表盘预览。</p>}
    {feedback.message&&<p className="muted">{feedback.message}</p>}
    {!contextMatches&&['partial','failed','stopped'].includes(run.status)&&<p className="notice">切回这次执行的应用上下文后可重试。</p>}
    <div className="confirm-actions">
      {run.url&&mode==='live'&&<a className="primary" href={run.url} target="_blank" rel="noreferrer">打开应用 <Icon name="external" size={14}/></a>}
      {run.dashboardUrls?.[0]&&mode==='live'&&<a className="outline" href={run.dashboardUrls[0].url} target="_blank" rel="noreferrer">打开仪表盘 <Icon name="external" size={14}/></a>}
      <button className="outline" onClick={()=>onTab('execution')}>查看执行详情</button>
      {run.status==='running'?<button className="ghost" disabled={disabled||run.stopRequested} onClick={()=>action('stop',{})}>{run.stopRequested?'正在停止…':'停止后续执行'}</button>:<><button className="ghost" onClick={()=>onTab('schema')}>查看应用结构</button><button className="ghost" onClick={()=>onTab('dashboard')}>{dashboardLimit!==undefined?'查看仪表盘预览':'查看仪表盘'}</button>{run.status==='success'?<button className="ghost" onClick={onFocus} disabled={disabled||!contextMatches}>继续修改</button>:run.status!=='paused'&&<button className="primary" disabled={disabled||!contextMatches} onClick={()=>action('retry',{})}><Icon name="refresh" size={14}/>重试未完成任务</button>}</>}
    </div>
  </section>;
}
function Conversation({session,mode,action,onFocus,onTab,error,disabled}) {
  const bottom=useRef();
  useEffect(()=>{bottom.current?.scrollIntoView({block:'end',behavior:'instant'});},[session.id,session.messages.length,session.thinking,session.run?.status]);
  return <div className="conversation" aria-live="polite">
    {session.messages.map(m=>{
      const version=session.versions.find(v=>v.version===m.version);
      return <article className={'message '+m.role} key={m.id}>
        {m.role==='assistant'&&<span className="message-avatar"><Icon name="spark" size={16}/></span>}
        <div><div className="message-meta">{m.role==='user'?'你':'多维表格智能助手'}<time>{at(m.at)}</time></div><p className={m.kind==='error'?'error-text':''}>{m.text}</p>
          {m.kind==='plan'&&version?.state==='pending'&&<ConfirmCard current={version} mode={mode} action={action} onFocus={onFocus} error={error} disabled={disabled||session.thinking} contextMatches={(version.baseId??null)===(session.baseId??null)}/>}
          {m.kind==='plan'&&version?.state!=='pending'&&<span className="tag">V{version?.version} · {{superseded:'已修订',cancelled:'已取消',approved:'已确认'}[version?.state]}</span>}
        </div>
      </article>;
    })}
    {session.thinking&&<article className="message assistant"><span className="message-avatar"><Icon name="spark" size={16}/></span><div><div className="message-meta">多维表格智能助手</div><p className="thinking"><span/>正在理解需求并规划方案…</p></div></article>}
    {session.run&&<RunCard run={session.run} mode={mode} action={action} onTab={onTab} onFocus={onFocus} disabled={disabled} contextMatches={(session.run.baseId??session.current?.baseId??null)===(session.baseId??null)}/>}
    <div ref={bottom}/>
  </div>;
}

function App(){
  const [boot,setBoot]=useState(null),[ready,setReady]=useState(false),[session,setSession]=useState(null);
  const [live,setLive]=useState({state:'idle',targets:emptyTargets}),[mockTargets,setMockTargets]=useState(emptyTargets),[reconnects,setReconnects]=useState(0);
  const [mode,setMode]=useState(localStorage.getItem('noco-mode')??'mock'),[workspaceRequest,setWorkspaceState]=useState(''),[draft,setDraft]=useState('');
  const [tab,setTab]=useState('overview'),[visible,setVisible]=useState(()=>window.innerWidth>1000),[expanded,setExpanded]=useState(false);
  const [dialog,setDialog]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[mobile,setMobile]=useState(false);
  const [renaming,setRenaming]=useState(''),[version,setVersion]=useState(null),[selectedApp,setSelectedApp]=useState(null),[deleteTarget,setDeleteTarget]=useState(null);
  const [entityRevision,setEntityRevision]=useState(0);
  const ref=useRef(), currentId=useRef(null);
  function select(s){
    currentId.current=s?.id??null;
    setSession(s);
    setSelectedApp(null);
    if(s?.id)localStorage.setItem('noco-session',s.id);else localStorage.removeItem('noco-session');
  }
  const settings=boot?.settings;
  const liveWorkspace=(mode==='live'?workspaceRequest:rememberedWorkspace('live'))||settings?.workspace||'';
  const connectionState=settings?.mcpConfigured?live.state:settings?.mcpDisconnected?'disconnected':'unconfigured';
  const targets=mode==='live'?(settings?.mcpConfigured?live.targets:emptyTargets):mockTargets;
  const requestedWorkspace=mode==='live'?liveWorkspace:workspaceRequest;
  const loadedWorkspace=targets.requestedWorkspace===requestedWorkspace?targets.workspaceId:undefined;
  const workspace=session?.workspaceId??loadedWorkspace??requestedWorkspace;
  const bases=loadedWorkspace===workspace?targets.bases:[];
  const targetApp=session?.baseId
    ? bases.find(b=>b.id===session.baseId)??{id:session.baseId,title:session.baseTitle??session.title}
    : selectedApp;
  const updateBoot=async()=>{const b=await api('/bootstrap');setBoot(b);return b;};
  function notification(e){setError(e.message);}
  useEffect(()=>{
    async function initialize() {
      try {
        const b=await updateBoot();
        const id=localStorage.getItem('noco-session');
        const stored=localStorage.getItem('noco-mode');
        const previousMode=['live','mock'].includes(stored)?stored:b.settings.mcpConfigured?'live':'mock';
        setMode(previousMode);
        setWorkspaceState(rememberedWorkspace(previousMode));
        if(id&&b.sessions.some(s=>s.id===id)) {
          const s=await api(`/sessions/${id}`);
          select(s);
          setMode(s.mode);
          setWorkspaceState(s.workspaceId);
          if(s.run)setTab('execution');
        }
      }catch(e){notification(e);}
      finally{setReady(true);}
    }
    void initialize();
  },[]);
  useEffect(()=>{
    if(!ready||!settings?.mcpConfigured)return;
    const controller=new AbortController();
    setLive(previous=>({state:'connecting',targets:previous.targets}));
    api(`/targets?mode=live&workspace=${encodeURIComponent(liveWorkspace)}`,undefined,'GET',controller.signal).then(data=>{
      if(!controller.signal.aborted)setLive({state:'connected',targets:{...data,requestedWorkspace:liveWorkspace}});
    }).catch(e=>{
      if(!controller.signal.aborted)setLive(previous=>({state:'failed',targets:{...previous.targets,bases:[]},error:e.message}));
    });
    return ()=>controller.abort();
  },[ready,settings?.mcpConfigured,settings?.mcpRevision,liveWorkspace,reconnects]);
  useEffect(()=>{
    if(!ready||mode!=='mock')return;
    const controller=new AbortController();
    api(`/targets?mode=mock&workspace=${encodeURIComponent(workspaceRequest)}`,undefined,'GET',controller.signal).then(data=>{
      if(!controller.signal.aborted)setMockTargets({...data,requestedWorkspace:workspaceRequest});
    }).catch(()=>{
      if(!controller.signal.aborted)setMockTargets(emptyTargets);
    });
    return ()=>controller.abort();
  },[ready,mode,workspaceRequest]);
  const processing=session?.thinking||session?.run?.status==='running';
  useEffect(()=>{
    if(!session?.id||!processing)return;
    const id=session.id;
    let keep=true;
    let timer;
    const poll=async()=>{
      try{
        const s=await api(`/sessions/${id}`);
        if(!keep||currentId.current!==id)return;
        select(s);
        if(s.thinking||s.run?.status==='running') timer=setTimeout(poll,450);
        else{
          if(s.current?.state==='pending'){setTab('overview');if(window.innerWidth>1000)setVisible(true);}
          const addApp=data=>s.baseId&&data.workspaceId===s.workspaceId&&!data.bases.some(b=>b.id===s.baseId)
            ?{...data,bases:[...data.bases,{id:s.baseId,title:s.baseTitle??s.current?.plan.name??s.title}]}:data;
          if(s.mode==='live')setLive(previous=>({...previous,targets:addApp(previous.targets)}));
          else setMockTargets(addApp);
          setEntityRevision(value=>value+1);
          updateBoot().catch(()=>{});
        }
      }catch(e){if(keep){notification(e);timer=setTimeout(poll,1400);}}
    };
    timer=setTimeout(poll,220);
    return ()=>{keep=false;clearTimeout(timer);};
  },[session?.id,processing]);
  const focus=()=>ref.current?.focus();
  function showTab(next){setTab(next);setVisible(true);}
  function switchMode(next){
    if(next===mode)return;
    setMode(next);localStorage.setItem('noco-mode',next);select(null);setWorkspaceState(rememberedWorkspace(next));setDraft('');setError('');setTab('overview');
  }
  async function changeWorkspace(next){
    if(!next||next===workspace||busy||processing)return;
    setBusy(true);setError('');
    try{
      if(session){
        const id=session.id;
        const workspaceTitle=targets.workspaces.find(item=>item.id===next)?.title??null;
        const updated=await api(`/sessions/${id}/workspace`,{workspaceId:next,workspaceTitle},'PATCH');
        if(currentId.current===id)select(updated);
        rememberWorkspace(mode,next);
        setWorkspaceState(next);
        setTab('overview');
        setEntityRevision(value=>value+1);
        updateBoot().catch(()=>{});
      }else{
        rememberWorkspace(mode,next);
        setWorkspaceState(next);
        setSelectedApp(null);
        setTab('overview');
        setEntityRevision(value=>value+1);
      }
    }catch(e){notification(e);}
    finally{setBusy(false);}
  }
  async function startSession(options={}){
    if(!workspace||mode==='live'&&(connectionState!=='connected'||!targets.workspaces.some(w=>w.id===workspace))){setDialog('settings');return null;}
    const created=await api('/sessions',{mode,workspaceId:workspace,workspaceTitle:targets.workspaces.find(item=>item.id===workspace)?.title??null,baseId:options.baseId,baseTitle:options.baseTitle,title:options.title});
    select(created);setError('');setDraft('');setDialog('');setMobile(false);setTab('overview');updateBoot().catch(()=>{});setTimeout(focus,15);return created;
  }
  async function newSession(){
    if(busy)return;
    setBusy(true);
    try{await startSession();}catch(e){notification(e);}
    finally{setBusy(false);}
  }
  async function chooseSession(id){
    if(busy||session?.id===id)return;
    setBusy(true);
    setError('');
    try {
      const s=await api(`/sessions/${id}`);
      select(s);
      setMode(s.mode);
      localStorage.setItem('noco-mode',s.mode);
      rememberWorkspace(s.mode,s.workspaceId);
      setWorkspaceState(s.workspaceId);
      setDraft('');
      setTab(s.run?'execution':'overview');
      setMobile(false);
    }catch(e){notification(e);}
    finally{setBusy(false);}
  }
  async function chooseApp(app){
    if(busy||processing)return false;
    setDialog('');
    setMobile(false);
    if(targetApp?.id===app?.id)return true;
    setError('');
    if(!session){
      setSelectedApp(app);
      setTimeout(focus,15);
      return true;
    }
    setBusy(true);
    const id=session.id;
    try{
      const next=await api(`/sessions/${id}/context`,{baseId:app?.id??null,baseTitle:app?.title},'PATCH');
      if(currentId.current===id) {
        select(next);
        setTimeout(focus,15);
      }
      updateBoot().catch(()=>{});
      return true;
    }catch(e){notification(e);return false;}
    finally{setBusy(false);}
  }
  async function openEntity(app,kind){
    if(busy||processing)return;
    if(!await chooseApp(app))return;
    showTab(kind==='dashboard'?'dashboard':'schema');
  }
  async function send(event){
    event?.preventDefault();
    const text=draft.trim();
    if(!text||busy||processing)return;
    setError('');setBusy(true);
    try {
      const s=session??await startSession({baseId:targetApp?.id,baseTitle:targetApp?.title});
      if(!s)return;
      const updated=await api(`/sessions/${s.id}/message`,{text});
      if(currentId.current===s.id){select(updated);setDraft('');}
    }catch(e){setDraft(text);notification(e);}
    finally{setBusy(false);}
  }
  async function action(name,payload){
    if(!session||busy)return;
    setError('');setBusy(true);
    const id=session.id;
    try{
      const next=await api(`/sessions/${id}/${name}`,payload);
      if(currentId.current===id){
        select(next);
        if(['confirm','retry'].includes(name)){setTab('execution');if(window.innerWidth>1000)setVisible(true);}
        else if(name==='name-conflict'&&payload.choice!=='cancel')setTab('overview');
      }
    }catch(e){notification(e);}
    finally{setBusy(false);}
  }
  async function edit(){
    setBusy(true);
    try{
      select(await api(`/sessions/${session.id}`,{title:renaming},'PATCH'));
      setDialog('');await updateBoot();
    }catch(e){notification(e);}
    finally{setBusy(false);}
  }
  function askDelete(target){
    if(busy)return;
    setDeleteTarget(target);
    setError('');
    setDialog('delete');
  }
  async function deleteSession(){
    if(!deleteTarget||busy)return;
    const id=deleteTarget.id;
    setBusy(true);
    setError('');
    try{
      await api(`/sessions/${id}`,undefined,'DELETE');
      if(currentId.current===id){
        select(null);
        setDraft('');
        setTab('overview');
      }
      setDialog('');
      setDeleteTarget(null);
      await updateBoot();
    }catch(e){notification(e);}
    finally{setBusy(false);}
  }
  function saved(next) {
    const changed=next.mcpRevision!==settings?.mcpRevision;
    if(changed)setLive({state:next.mcpConfigured?'connecting':'idle',targets:emptyTargets});
    if(changed||next.workspace!==settings?.workspace) {
      localStorage.removeItem('noco-workspace-live');
      if(mode==='live'&&!session)setWorkspaceState('');
    }
    setBoot(b=>({...b,settings:next}));
  }
  useEffect(()=>setVersion(null),[session?.id,session?.current?.version]);
  const historical=session?.versions.find(v=>v.version===version);
  const displayRun=historical?session.runs.find(r=>r.version===historical.version):session?.run;
  const sample=!targetApp && !session?.current && !session?.messages.length;
  return <div className={'shell '+(visible?'with-workspace':'without-workspace')}>
    {mobile&&<button className="mobile-scrim" aria-label="关闭导航" onClick={()=>setMobile(false)}/>}
    <Sidebar sessions={boot?.sessions??[]} current={session} targets={{...targets,bases}} workspace={workspace} setWorkspace={changeWorkspace} baseId={targetApp?.id} startSession={newSession} selectSession={chooseSession} selectApp={chooseApp} onOpenEntity={openEntity} onDeleteSession={askDelete} contextBusy={busy||processing} mode={mode} onSettings={()=>setDialog('settings')} onTargets={()=>setDialog('targets')} menuOpen={mobile} onClose={()=>setMobile(false)} connectionState={connectionState} entityRevision={entityRevision}/>
    <main className="center">
      <header className="main-header"><div className="breadcrumb"><button className="icon-button mobile-toggle" aria-label="打开导航" onClick={()=>setMobile(true)}><Icon name="menu"/></button><Icon name="app" size={16}/><span>工作台</span><Icon name="chevron" size={13}/><b>{session?.title??targetApp?.title??'新建会话'}</b></div><div className="header-actions"><button className="mode-button" onClick={()=>setDialog('settings')} aria-label="切换运行模式"><Mode mode={mode}/></button>{!visible&&<button className="icon-button" aria-label="展开工作区" title="展开工作区" onClick={()=>setVisible(true)}><Icon name="panel" size={17}/></button>}{session&&<button className="icon-button" aria-label="会话管理" title="会话管理" onClick={()=>{setRenaming(session.title);setDialog('manage');}}><Icon name="more"/></button>}</div></header>
      <div className={'center-scroll '+(session?.messages.length?'has-messages':'')}>
        {session?.messages.length?<Conversation session={session} mode={mode} onFocus={focus} onTab={showTab} action={action} error={error} disabled={busy}/>:<Home examples={boot?.examples??[]} fill={value=>{setDraft(value);focus();}} onTargets={()=>setDialog('targets')} mode={mode} application={targetApp}/>}
      </div>
      <div className="compose-wrapper">
        {error&&<div className="inline-error" role="alert"><Icon name="warning" size={16}/>{error}<button className="icon-button" aria-label="关闭错误" onClick={()=>setError('')}><Icon name="close" size={14}/></button></div>}
        <form className="composer" onSubmit={send}>
          <textarea ref={ref} rows="2" aria-label="描述你的业务需求" placeholder={targetApp?'输入查询或修改需求…':'描述你想搭建的应用…'} value={draft} onChange={e=>setDraft(e.target.value)} maxLength={4500} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();send();}}}/>
          <div className="composer-tools"><div className={`composer-target${targetApp?' attached':''}`}><button type="button" className="target-button" aria-label={targetApp?`应用上下文 ${targetApp.title}`:'选择应用上下文'} title="选择应用上下文" disabled={busy||processing} onClick={()=>setDialog('targets')}><Icon name="database" size={15}/><span>{targetApp?.title??'选择应用'}</span>{!targetApp&&<Icon name="down" size={12}/>}</button>{targetApp&&<button type="button" className="remove-target" aria-label="移除应用上下文" title="移除应用上下文" disabled={busy||processing} onClick={()=>chooseApp(null)}><Icon name="close" size={13}/></button>}</div><div><span className="keyboard">↵ 发送</span><button type="submit" className="send" title="发送需求" aria-label="发送需求" disabled={!draft.trim()||busy||processing}><Icon name="arrow" size={19}/></button></div></div>
        </form>
        <div className="composer-foot"><span><Icon name="spark" size={13}/>{mode==='mock'?'模拟模式 · 示例数据':`DeepSeek · ${boot?.settings?.model??'Live Mode'}`}</span><span>创建或修改前需要确认</span></div>
      </div>
    </main>
    {visible&&<Workspace plan={historical?.plan??session?.current?.plan??(sample?boot?.sample:null)} current={historical??session?.current} run={displayRun} versions={session?.versions} version={version} onVersion={setVersion} example={sample} tab={tab} setTab={setTab} expanded={expanded} onExpand={()=>setExpanded(!expanded)} onHide={()=>{setVisible(false);setExpanded(false);}} catalog={session?.catalog}/>}
    {dialog==='settings'&&boot&&<Settings settings={settings} onClose={()=>setDialog('')} onSaved={saved} switchMode={switchMode} mode={mode} live={live} connectionState={connectionState} reconnect={()=>setReconnects(n=>n+1)}/>}
    {dialog==='targets'&&<Dialog title="选择应用上下文" subtitle="选中的应用会用于当前会话的后续消息。" onClose={()=>setDialog('')}><div className="dialog-content target-list">
      {targetApp&&<button className="outline" onClick={()=>chooseApp(null)}><Icon name="close"/>移除应用上下文</button>}
      {bases.map(b=><button className="outline" key={b.id} onClick={()=>chooseApp(b)} aria-pressed={targetApp?.id===b.id}><Icon name="database"/>{b.title}<Icon name="chevron" size={15}/></button>)}
      {!bases.length&&<p className="muted">{mode==='mock'?'演示空间暂无应用。完成一次搭建后可在此选择。':'当前工作空间暂无可见应用。'}</p>}
      {mode==='live'&&connectionState!=='connected'&&<button className="primary" onClick={()=>setDialog('settings')}>配置 MCP 连接</button>}
    </div></Dialog>}
    {dialog==='manage'&&session&&<Dialog title="管理会话" onClose={()=>setDialog('')}><div className="dialog-content settings-form"><label>会话名称<input value={renaming} onChange={e=>setRenaming(e.target.value)} maxLength={80} autoFocus/></label></div><footer><button className="ghost error-text" disabled={processing} onClick={()=>askDelete(session)}><Icon name="trash" size={15}/>删除会话</button><button className="primary" disabled={processing||busy||!renaming.trim()} onClick={()=>edit()}>保存名称</button></footer></Dialog>}
    {dialog==='delete'&&deleteTarget&&<Dialog title="删除会话？" subtitle={`会话「${deleteTarget.title}」及其历史方案、执行记录将永久删除。`} onClose={()=>setDialog('')}>{error&&<div className="dialog-content"><p role="alert" className="error-text">{error}</p></div>}<footer><button className="outline" onClick={()=>setDialog('')}>取消</button><button className="danger" onClick={deleteSession} disabled={busy}>删除会话</button></footer></Dialog>}
  </div>;
}
createRoot(document.getElementById('root')).render(<App/>);
