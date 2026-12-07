import { useState, useEffect, useRef } from 'react';
import { createRoot } from 'react-dom/client';
import { Icon } from './icons';
import { Workspace } from './workspace';
import { resultHeading, businessTasks } from './run-feedback.mjs';
import './style.css';
import { Desk } from './desk';
import { Operations } from './operations';

async function api(path,body,method=body===undefined?'GET':'POST',signal) {
  const res=await fetch('/api'+path,{method,signal,headers:body===undefined?undefined:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body)});
  const data=res.status===204?null:await res.json();
  if(!res.ok) throw Error(data?.error??'请求失败。');
  return data;
}
const at=(iso)=>new Date(iso).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'});
function Mode({mode}){return <span className={'mode-pill '+mode}><i/>{mode==='mock'?'模拟':'真实执行'}</span>;}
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
function Sidebar({sessions,current,mode,targets,workspace,setWorkspace,baseId,startSession,selectSession,selectApp,onDeleteSession,contextBusy,onSettings,onTargets,menuOpen,onClose,connectionState}){
  return <aside className={'sidebar '+(menuOpen?'mobile-open':'')} aria-label="主导航">
    <div className="brand"><span className="brand-logo"><Icon name="logo" size={22}/></span><div><strong>多维表格智能助手</strong><small>AI APP BUILDER</small></div><button className="icon-button mobile-close" aria-label="关闭导航" onClick={onClose}><Icon name="close"/></button></div>
    <div className="sidebar-content">
      <label className="workspace-select"><span className="workspace-avatar"><Icon name="layers" size={15}/></span><span><small>工作空间</small><select aria-label="选择工作空间" value={workspace} onChange={e=>setWorkspace(e.target.value)}>{workspace&&!targets.workspaces.some(w=>w.id===workspace)&&<option value={workspace} disabled>当前工作空间</option>}{!workspace&&!targets.workspaces.length&&<option value="">选择工作空间</option>}{targets.workspaces.map(w=><option key={w.id} value={w.id}>{w.title}</option>)}</select></span><Icon name="double" size={13}/></label>
      <button className="new-session" onClick={()=>startSession()}><Icon name="plus" size={18}/><span>新建会话</span></button>
      <section className="side-group"><div className="side-label"><Icon name="history" size={14}/>历史会话</div>
        {!sessions.length&&<div className="side-row active"><Icon name="chat" size={15}/><span>新建会话</span></div>}
        {sessions.map(s=><div className="history-entry" key={s.id}>
          <button className={'side-row '+(current?.id===s.id?'active':'')} onClick={()=>selectSession(s.id)} title={s.title}><Icon name="chat" size={15}/><span>{s.title}</span>{(s.thinking||s.runStatus==='running'||s.pending||s.hasResult)&&<small className="history-status">{s.thinking?'规划中':s.runStatus==='running'?'执行中':s.pending||s.runStatus==='paused'?'待确认':'有结果'}</small>}</button>
          <button className="icon-button history-delete" aria-label={`删除会话 ${s.title}`} title="删除会话" disabled={s.runStatus==='running'||s.thinking} onClick={()=>onDeleteSession(s)}><Icon name="trash" size={14}/></button>
        </div>)}
      </section>
      <section className="side-group app-group"><div className="side-label"><Icon name="app" size={14}/>应用列表<button className="icon-button" aria-label="选择应用" title="选择应用" onClick={onTargets}><Icon name="plus" size={14}/></button></div>
        {targets.bases.length? targets.bases.map(b=><button key={b.id} className={'side-row '+(baseId===b.id?'active':'')} onClick={()=>selectApp(b)} aria-pressed={baseId===b.id} disabled={contextBusy}><Icon name="database" size={15}/><span>{b.title}</span></button>):<div className="side-empty">暂无应用</div>}
      </section>
    </div>
    <div className="sidebar-bottom">
      <button className="connection" onClick={onSettings}><span className="plug-icon"><Icon name="plug" size={18}/></span><span><b>NocoDB 连接</b><small><i className={connectionState==='connected'?'':'muted-dot'}/>{connectionLabels[connectionState]}</small></span><Icon name="chevron" size={14}/></button>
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
      <button className="primary" disabled={disabled||!contextMatches||!name.trim()} onClick={()=>action('name-conflict',{choice:'rename',version,name})}>改名并查看新方案</button>
      {candidates.length>0&&<button className="outline" disabled={disabled||!contextMatches||!baseId} onClick={()=>action('name-conflict',{choice:'existing',version,baseId})}>在已有应用中继续</button>}
      <button className="ghost" disabled={disabled} onClick={()=>action('name-conflict',{choice:'cancel',version})}>取消搭建</button>
    </div>
  </div>;
}
function Conversation({session,onTab,onTargets,onClearTarget,disabled}) {
  const bottom=useRef();
  useEffect(()=>{bottom.current?.scrollIntoView({block:'end',behavior:'instant'});},[session.id,session.messages.length,session.thinking,session.run?.status]);
  return <div className="conversation" aria-live="polite">
    {session.messages.map(m=>{
      const version=session.versions.find(v=>v.version===m.version);
      return <article className={'message '+m.role} key={m.id}>
        {m.role==='assistant'&&<span className="message-avatar"><Icon name="spark" size={16}/></span>}
        <div><div className="message-meta">{m.role==='user'?'你':'多维表格智能助手'}<time>{at(m.at)}</time></div>
          <p className={m.kind==='error'?'error-text':''}>{m.kind==='plan'&&version?(version.previousVersion?`方案已更新为 V${version.version}，可以查看本轮差异。`:`方案 V${version.version} 已生成，请核对目标和影响范围。`):m.text}</p>
          {m.kind==='plan'&&version&&<button className="outline message-action" onClick={()=>onTab('overview',version.version===session.current?.version?null:version.version)}>查看方案 · V{version.version}</button>}
          {m===session.messages.at(-1)&&m.kind==='select-target'&&<button className="outline message-action" disabled={disabled} onClick={()=>onTargets(m.request)}>选择已有应用</button>}
          {m===session.messages.at(-1)&&m.kind==='clear-target'&&<button className="outline message-action" disabled={disabled} onClick={()=>onClearTarget(m.request)}>切换到待新建</button>}
        </div>
      </article>;
    })}
    {session.thinking&&<article className="message assistant"><span className="message-avatar"><Icon name="spark" size={16}/></span><div><div className="message-meta">多维表格智能助手</div><p className="thinking"><span/>正在理解需求并规划方案…</p></div></article>}
    {session.run&&<button className="outline message-action" onClick={()=>onTab(session.run.status==='running'?'execution':'result',null)}>{session.run.status==='running'?'查看执行进度':`查看结果 · ${resultHeading(session.run,businessTasks(session.run))}`}</button>}
    <div ref={bottom}/>
  </div>;
}

function taskTab(s){
  return s?.run?.status==='running'?'execution':s?.run?'result':'overview';
}

function App(){
  const [boot,setBoot]=useState(null),[ready,setReady]=useState(false),[session,setSession]=useState(null);
  const [live,setLive]=useState({state:'idle',targets:emptyTargets}),[mockTargets,setMockTargets]=useState(emptyTargets),[reconnects,setReconnects]=useState(0);
  const [mode,setMode]=useState(localStorage.getItem('noco-mode')??'mock'),[workspaceRequest,setWorkspaceState]=useState(''),[draft,setDraft]=useState('');
  const [tab,setTab]=useState('overview'),[visible,setVisible]=useState(()=>window.innerWidth>1000),[expanded,setExpanded]=useState(false);
  const [dialog,setDialog]=useState(''),[busy,setBusy]=useState(false),[error,setError]=useState(''),[mobile,setMobile]=useState(false);
  const [renaming,setRenaming]=useState(''),[version,setVersion]=useState(null),[selectedApp,setSelectedApp]=useState(null),[deleteTarget,setDeleteTarget]=useState(null);
  const ref=useRef(), currentId=useRef(null), selectedTab=useRef('overview'), targetsRequest=useRef('');
  function select(s){
    currentId.current=s?.id??null;
    setSession(s);
    if(s) {
      const {id,title,mode,updated,thinking,pending,hasResult,runStatus}=s;
      const summary={id,title,mode,updated,thinking,pending,hasResult,runStatus};
      setBoot(b=>b&&({...b,sessions:[summary,...b.sessions.filter(item=>item.id!==id)].sort((a,b)=>b.updated.localeCompare(a.updated))}));
    }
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
          setTab(taskTab(s));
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
  const backgroundTask=boot?.sessions.some(s=>s.id!==session?.id&&(s.thinking||s.runStatus==='running'));
  useEffect(()=>{
    if(!backgroundTask) return;
    const timer=setInterval(()=>{updateBoot().catch(()=>{});},2000);
    return ()=>clearInterval(timer);
  },[backgroundTask]);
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
          else if(s.run&&selectedTab.current==='execution') setTab('result');
          const addApp=data=>s.baseId&&data.workspaceId===s.workspaceId&&!data.bases.some(b=>b.id===s.baseId)
            ?{...data,bases:[...data.bases,{id:s.baseId,title:s.baseTitle??s.current?.plan.name??s.title}]}:data;
          if(s.mode==='live')setLive(previous=>({...previous,targets:addApp(previous.targets)}));
          else setMockTargets(addApp);
          updateBoot().catch(()=>{});
        }
      }catch(e){if(keep){notification(e);timer=setTimeout(poll,1400);}}
    };
    timer=setTimeout(poll,220);
    return ()=>{keep=false;clearTimeout(timer);};
  },[session?.id,processing]);
  useEffect(()=>{selectedTab.current=tab;},[tab]);
  const focus=()=>ref.current?.focus();
  function resumeInput(){
    if(window.innerWidth<=1000)setVisible(false);
    requestAnimationFrame(focus);
  }
  function showTab(next,version=null){setVersion(version);setTab(next);setVisible(true);}
  function openTargets(request=''){targetsRequest.current=request;setDialog('targets');}
  async function clearTarget(request){
    await chooseApp(null);
    setDraft(request);
    focus();
  }
  function switchMode(next){
    if(next===mode)return;
    setMode(next);localStorage.setItem('noco-mode',next);select(null);setWorkspaceState(rememberedWorkspace(next));setDraft('');setError('');setTab('overview');
  }
  function changeWorkspace(next){
    if(next===workspace)return;
    rememberWorkspace(mode,next);setWorkspaceState(next);select(null);setDraft('');setTab('overview');setError('');
  }
  async function startSession(options={}){
    if(!workspace||mode==='live'&&(connectionState!=='connected'||!targets.workspaces.some(w=>w.id===workspace))){setDialog('settings');return null;}
    const created=await api('/sessions',{mode,workspaceId:workspace,baseId:options.baseId,baseTitle:options.baseTitle,title:options.title});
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
      setTab(taskTab(s));
      setMobile(false);
    }catch(e){notification(e);}
    finally{setBusy(false);}
  }
  async function chooseApp(app){
    if(busy||processing)return;
    const request=targetsRequest.current;
    targetsRequest.current='';
    setDialog('');
    setMobile(false);
    if(targetApp?.id===app?.id)return;
    setError('');
    if(!session){
      setSelectedApp(app);
      setTimeout(focus,15);
      return;
    }
    setBusy(true);
    const id=session.id;
    try{
      const next=await api(`/sessions/${id}/context`,{baseId:app?.id??null,baseTitle:app?.title},'PATCH');
      if(currentId.current===id) {
        select(next);
        if(app&&request)setDraft(request);
        setTimeout(focus,15);
      }
      updateBoot().catch(()=>{});
    }catch(e){notification(e);}
    finally{setBusy(false);}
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
        if(['confirm','retry'].includes(name)){setVersion(null);setTab('execution');setVisible(true);}
        else if(name==='name-conflict'&&payload.choice!=='cancel')setTab('overview');
      }
    }catch(e){
      notification(e);
      const fresh=await api(`/sessions/${id}`).catch(()=>null);
      if(fresh&&currentId.current===id){
        select(fresh);
        if(fresh.current?.version!==session.current?.version||fresh.run?.status==='running')setTab(taskTab(fresh));
      }
    }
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
  const displayed=historical??session?.current;
  const displayRun=[session?.run,...(session?.runs??[])].find(r=>r?.version===displayed?.version);
  const workspaceTitle=targets.workspaces.find(w=>w.id===workspace)?.title??session?.current?.target?.workspace??workspace??'';
  const activeTarget=processing&&session?.run?.status==='running'?session.run.target:null;
  const currentTarget=activeTarget?.application??targetApp?.title??'待新建';
  const followUp=async run=>{
    if(run.baseId&&session.baseId!==run.baseId) await chooseApp({id:run.baseId,title:run.target?.application});
    resumeInput();
  };
  const sample=!targetApp && !session?.current && !session?.messages.length;
  return <div className={'shell '+(visible?'with-workspace':'without-workspace')}>
    {mobile&&<button className="mobile-scrim" aria-label="关闭导航" onClick={()=>setMobile(false)}/>}
    <Sidebar sessions={boot?.sessions??[]} current={session} targets={{...targets,bases}} workspace={workspace} setWorkspace={changeWorkspace} baseId={targetApp?.id} startSession={newSession} selectSession={chooseSession} selectApp={chooseApp} onDeleteSession={askDelete} contextBusy={busy||processing} mode={mode} onSettings={()=>setDialog('settings')} onTargets={()=>openTargets()} menuOpen={mobile} onClose={()=>setMobile(false)} connectionState={connectionState}/>
    <main className="center">
      <header className="main-header"><div className="breadcrumb"><button className="icon-button mobile-toggle" aria-label="打开导航" onClick={()=>setMobile(true)}><Icon name="menu"/></button><Icon name="app" size={16}/><span className="header-space" title={workspaceTitle}>{(activeTarget?.workspace??workspaceTitle)||'选择工作空间'}</span><Icon name="chevron" size={13}/><b title={activeTarget?.application??currentTarget}>{currentTarget}</b></div><div className="header-actions"><button className="mode-button" onClick={()=>setDialog('settings')} aria-label="切换运行模式"><Mode mode={mode}/></button>{!visible&&<button className="icon-button" aria-label="展开工作区" title="展开工作区" onClick={()=>setVisible(true)}><Icon name="panel" size={17}/></button>}{session&&<button className="icon-button" aria-label="会话管理" title="会话管理" onClick={()=>{setRenaming(session.title);setDialog('manage');}}><Icon name="more"/></button>}</div></header>
      <div className={'center-scroll '+(session?.messages.length?'has-messages':'')}>
        {session?.messages.length?<Conversation session={session} onTab={showTab} onTargets={openTargets} onClearTarget={clearTarget} disabled={busy||processing}/>:<Home examples={boot?.examples??[]} fill={value=>{setDraft(value);focus();}} onTargets={()=>openTargets()} mode={mode} application={targetApp}/>}
      </div>
      <div className="compose-wrapper">
        {error&&(!visible||!displayed)&&<div className="inline-error" role="alert"><Icon name="warning" size={16}/>{error}<button className="icon-button" aria-label="关闭错误" onClick={()=>setError('')}><Icon name="close" size={14}/></button></div>}
        <form className="composer" onSubmit={send}>
          <textarea ref={ref} rows="2" aria-label="描述你的业务需求" placeholder={targetApp?'描述修改需求，或查询现有数据…':'描述你想新建的应用…'} value={draft} readOnly={busy} onChange={e=>setDraft(e.target.value)} maxLength={4500} onKeyDown={e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.nativeEvent.isComposing){e.preventDefault();send();}}}/>
          <div className="composer-tools"><div className={`composer-target${targetApp?' attached':''}`}><button type="button" className="target-button" aria-label={targetApp?`应用上下文 ${targetApp.title}`:'选择应用上下文'} title="选择应用上下文" disabled={busy||processing} onClick={()=>openTargets()}><Icon name="database" size={15}/><span>{targetApp?.title??'新建应用 · 选择已有'}</span>{!targetApp&&<Icon name="down" size={12}/>}</button>{targetApp&&<button type="button" className="remove-target" aria-label="移除应用上下文" title="移除应用上下文" disabled={busy||processing} onClick={()=>chooseApp(null)}><Icon name="close" size={13}/></button>}</div><div><span className="keyboard">↵ 发送</span><button type="submit" className="send" title="发送需求" aria-label="发送需求" disabled={!draft.trim()||busy||processing}><Icon name="arrow" size={19}/></button></div></div>
        </form>
        <div className="composer-foot"><span><Icon name="spark" size={13}/>{targetApp?'修改已有应用':'新建应用'}</span><span>创建或修改前需要确认</span></div>
      </div>
    </main>
    {visible&&<Workspace key={session?.id??'home'} plan={displayed?.plan??(sample?boot?.sample:null)} current={displayed} run={displayRun} versions={session?.versions} version={version} onVersion={value=>showTab('overview',value)} example={sample} tab={tab} setTab={setTab} expanded={expanded} onExpand={()=>setExpanded(!expanded)} onHide={()=>{setVisible(false);setExpanded(false);}} catalog={displayed?.catalog??(!historical?session?.catalog:[])} workspaceTitle={workspaceTitle} mode={mode} error={error} onDismissError={()=>setError('')}
      action={action} disabled={busy||processing} actionBusy={busy} ongoing={session?.thinking} onEdit={resumeInput} onContinue={followUp} onStop={()=>action('stop',{})}
      contextMatches={(!displayed?.target||displayed.target.workspaceId===workspace&&displayed.target.mode===mode)&&(displayed?.baseId??null)===(session?.baseId??null)}
      retryMatches={(displayRun?.baseId??displayed?.baseId??null)===(session?.baseId??null)}
      isLatest={Boolean(displayed&&displayed.version===session?.current?.version)}
      renderConflict={(conflict,number,disabled,contextMatches)=><NameConflictActions conflict={conflict} version={number} action={action} disabled={disabled} contextMatches={contextMatches}/>}/>}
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
const deskPage=new URLSearchParams(location.search).get('desk');
createRoot(document.getElementById('root')).render(['records','legacy-config'].includes(deskPage)?<Desk api={api}/>:deskPage?<Operations/>:<App/>);
