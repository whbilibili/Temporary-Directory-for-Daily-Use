import { useRef, useState } from 'react';
import { Icon } from './icons';
import { inspectTemplate } from '../server/prompt-variables.mjs';
import { Catalogue, Confirm, Feedback, Fold, Heading, Panel, Read, Search, Status, Table, ViewToggle,
  date, match, part, request, route, short, useAction, useRead } from './ops-ui';

const usageNames={prompt_tokens:'输入 Token',completion_tokens:'输出 Token',total_tokens:'总 Token'};
function PromptEditor({registry,refresh,status,token}) {
  const active=registry.versions.find(v=>v.id===registry.activeId);
  const [source,setSource]=useState(active.id),[edited,setEdited]=useState(null),[draftId,setDraftId]=useState('');
  const [variables,setVariables]=useState({}),[input,setInput]=useState(''),[branch,setBranch]=useState('create');
  const [debugResult,setDebugResult]=useState(null),[preview,setPreview]=useState(null),[showDiff,setShowDiff]=useState(false);
  const [note,setNote]=useState(''),[verify,setVerify]=useState(null);
  const editor=useRef(null), debugBox=useRef(null);
  const action=useAction(),debug=useAction(),publish=useAction();
  const selected=registry.versions.find(v=>v.id===source)??active;
  const draft=registry.drafts.find(d=>d.id===draftId);
  const content=edited??draft?.content??selected.content;
  const dirty=Boolean(edited!==null&&edited!==(draft?.content??selected.content));
  const {references,errors}=inspectTemplate(content);
  const debugErrors=inspectTemplate(content,variables).errors;
  const versionId=draft?.id??selected.id;
  function clearDebug() {setDebugResult(null);setPreview(null);}
  function choose(id) {
    setEdited(null);setDraftId('');setSource(id);setVariables({});clearDebug();
  }
  function jump(index,length) {
    const area=editor.current;
    area.focus();area.setSelectionRange(index,index+length);
    area.scrollTop=Math.max(0,(content.slice(0,index).split('\n').length-2)*24);
  }
  function save() {
    action.run(async()=>{
      const saved=await request('/prompts/drafts',{content,baseId:selected.id});
      setDraftId(saved.id);setEdited(null);clearDebug();refresh();
    },'草稿已保存。');
  }
  function openRelease(action,versionId) {setNote('');setVerify({action,versionId});}
  function release() {
    publish.run(async()=>{
      const released=await request('/prompts/'+verify.action,{versionId:verify.versionId,activeId:active.id,note,confirm:true},'POST',token);
      choose(released.id);setVerify(null);refresh();
    },'生效版本已更新。');
  }
  function runDebug(kind) {
    debug.run(async()=>{
      const body={versionId,input,variables,branch};
      const data=await request('/prompts/debug/'+kind,body);
      if(kind==='preview'){setPreview(data);setDebugResult(null);}
      else setDebugResult(data);
    });
  }
  return <>
    <Heading title="Prompt 管理" description="编辑系统指令，检查组装后的消息并发布到当前环境。"/>
    <div className="ops-release">
      <div><Status value="success">生效版本</Status><strong title={active.id}>{short(active.id)}</strong><span>{active.createdAt?date(active.createdAt):'内置版本'}</span></div>
      <div className="ops-actions">
        <button onClick={()=>setShowDiff(!showDiff)}><Icon name="layers" size={15}/>版本差异</button>
        <button onClick={()=>{debugBox.current.open=true;debugBox.current.scrollIntoView({behavior:'smooth',block:'start'});}}><Icon name="bolt" size={15}/>调试</button>
        <button disabled={!content.trim()||!dirty||action.busy} onClick={save}>保存草稿</button>
        <button className="ops-primary" disabled={dirty||!draft||errors.length>0} onClick={()=>openRelease('publish',draft.id)}>发布版本</button>
      </div>
    </div>
    <Feedback action={action}/><Feedback action={publish}/>
    <div className="ops-editor-grid">
      <Panel title="系统 Prompt" action={<div className="ops-actions">
        <select aria-label="从发布版本起草" value={draft?'':selected.id} onChange={e=>choose(e.target.value)}>
          <option value="" disabled>草稿编辑中</option>{registry.versions.map(v=><option value={v.id} key={v.id}>{v.id===active.id?'从生效版起草':'从 '+short(v.id)+' 起草'}</option>)}
        </select>
        <select aria-label="已保存草稿" value={draft?.id??''} onChange={e=>{
          const d=registry.drafts.find(x=>x.id===e.target.value);choose(d?.baseId??active.id);setDraftId(d?.id??'');
        }}><option value="">已保存草稿</option>{registry.drafts.map(d=><option key={d.id} value={d.id}>{date(d.createdAt)} · {short(d.id)}</option>)}</select>
      </div>}>
        <textarea className="ops-prompt-editor" ref={editor} aria-label="系统 Prompt 正文" spellCheck="false" value={content} maxLength={16000}
          onChange={e=>{setEdited(e.target.value);clearDebug();}}/>
        <div className="ops-editor-meta"><span>{dirty?'有未保存修改':draft?'草稿已保存':'从发布版本起草'}</span><span>{content.length.toLocaleString()} / 16,000 字符</span></div>
        {errors.length>0&&<div className="ops-alert error" role="alert">{errors.map((e,i)=><button className="ops-link" key={i} onClick={()=>jump(e.index,2)}>第 {e.index+1} 字符 · {e.message}</button>)}</div>}
      </Panel>
      <Panel title="变量" action={<span className="ops-count">{references.length}</span>}>
        {!references.length&&<div className="ops-variable-empty">在正文输入 <code>{'{{workspace_name}}'}</code> 或 <code>{'{{target_name}}'}</code> 引用运行时变量。</div>}
        {references.map(ref=>{
          const definition=registry.variables[ref.name];
          const missing=definition?.required&&!variables[ref.name]?.trim();
          return <div className="ops-variable" key={ref.name}>
            <button className="ops-link" onClick={()=>jump(ref.index,ref.token.length)}><code>{ref.name}</code><Icon name="arrowRight" size={14}/></button>
            <Status value={!ref.registered?'failed':missing?'waiting':'success'}>{!ref.registered?'未注册':missing?'缺少调试值':'可用'}</Status>
            {ref.registered&&<><p>{definition.source} · {definition.required?'必填':'选填'}</p>
              <p>默认值 {definition.defaultValue??'无'}</p>
              <label>调试值<input value={variables[ref.name]??''} onChange={e=>{setVariables({...variables,[ref.name]:e.target.value});clearDebug();}}
                placeholder={definition.defaultValue??'填写样例'} maxLength={240}/></label></>}
          </div>;
        })}
        {!references.length&&<div className="ops-variable-keys">{Object.entries(registry.variables).map(([key,def])=><div key={key}><code>{key}</code><small>{def.label} · {def.required?'必填':'选填'}</small></div>)}</div>}
      </Panel>
    </div>
    {showDiff&&<Panel title="与生效版比较">{active.content===content?<div className="ops-empty">正文一致</div>:<div className="ops-diff"><div><h3>生效版</h3><pre>{active.content}</pre></div><div><h3>当前编辑</h3><pre>{content}</pre></div></div>}</Panel>}
    <details className="ops-panel ops-expand" ref={debugBox}><summary><Icon name="bolt" size={17}/>模型调试 <small>仅模型调用</small></summary>
      <Feedback action={debug}/>
      <div className="ops-actions"><label>调试版本<select value={versionId} onChange={e=>{
        const next=registry.drafts.find(d=>d.id===e.target.value);choose(next?.baseId??e.target.value);setDraftId(next?.id??'');
      }}>{registry.versions.map(v=><option key={v.id} value={v.id}>发布版 {short(v.id)}</option>)}
        {registry.drafts.map(v=><option key={v.id} value={v.id}>草稿 {short(v.id)}</option>)}</select></label>
        <label>消息分支<select value={branch} onChange={e=>{setBranch(e.target.value);clearDebug();}}><option value="create">新建应用</option><option value="modify">修改应用</option></select></label></div>
      <label>测试输入<textarea rows={3} value={input} maxLength={4500} onChange={e=>{setInput(e.target.value);clearDebug();}}/></label>
      {dirty&&<p>先保存当前修改，即可调试对应的草稿。</p>}
      {debugErrors.length>0&&<div className="ops-alert error" role="alert">{debugErrors.map(e=><button key={e.index} className="ops-link" onClick={()=>jump(e.index,2)}>{e.message}</button>)}</div>}
      <div className="ops-actions"><button disabled={dirty||debug.busy||!input.trim()||debugErrors.length>0} onClick={()=>runDebug('preview')}>预览组装消息</button>
        <button className="ops-primary" disabled={!preview||debug.busy||!status?.modelConfigured} onClick={()=>runDebug('run')}>发起模型调用</button>
        {!status?.modelConfigured&&<small>模型尚未配置</small>}</div>
      {preview&&<Fold title={'完整运行时消息 · '+preview.model} value={preview.messages}/>}
      {debugResult&&<div className="ops-debug-result">
        {debugResult.error&&<div className="ops-alert error" role="alert">{debugResult.error}</div>}
        <div className="ops-actions">{debugResult.validation&&<Status value={debugResult.validation.status}>结构校验 {debugResult.validation.status==='success'?'通过':'失败'}</Status>}
          <a href={route('traces',{id:debugResult.traceId})}>查看调用链路</a></div>
        <div className="ops-metrics">{Object.entries(usageNames).map(([key,label])=><div key={key}><small>{label}</small><strong>{debugResult.usage[key]??'未返回'}</strong></div>)}
          <div><small>模型耗时</small><strong>{debugResult.modelMs==null?'—':debugResult.modelMs+' ms'}</strong></div>
          <div><small>整轮耗时</small><strong>{debugResult.elapsedMs} ms</strong></div></div>
        {debugResult.response&&<Fold title="模型响应" value={debugResult.response}/>}
      </div>}
    </details>
    <details className="ops-panel ops-expand"><summary><Icon name="history" size={17}/>版本历史 <small>{registry.versions.length} 个发布版本</small></summary>
      <Table rows={registry.versions} columns={[
        ['版本',v=><button className="ops-link" onClick={()=>choose(v.id)} title={v.id}>{short(v.id)}</button>],['发布人',v=>v.actor],
        ['发布时间',v=>date(v.createdAt)],['说明',v=>v.note],['操作',v=>v.id===active.id?<Status value="success">生效中</Status>:<button onClick={()=>openRelease('rollback',v.id)}>回滚到此版本</button>],
      ]}/>
      {registry.history.length>0&&<Table rows={registry.history} columns={[
        ['切换记录',h=>h.action==='publish'?'发布':'回滚'],['版本',h=>short(h.from)+' → '+short(h.to)],['操作者',h=>h.actor],['时间',h=>date(h.at)],['说明',h=>h.note],
      ]}/>}
    </details>
    {verify&&<Confirm title={verify.action==='publish'?'发布':'回滚'} description={`环境「${status?.environment??'本地开发'}」将切换到${verify.action==='publish'?'草稿 '+short(verify.versionId)+' 生成的新版本':short(verify.versionId)}。此后创建的 Live 会话使用该版本，已建立会话继续使用原版本。`}
      action={publish} onClose={()=>setVerify(null)} onConfirm={release}>
      <label>变更说明<input value={note} onChange={e=>setNote(e.target.value)} maxLength={500} required/></label>
      {!token&&<div className="ops-alert error">请先在顶栏完成运营授权。</div>}
    </Confirm>}
  </>;
}
export function PromptPage(props) {
  const state=useRead('/prompts');
  return <Read state={state}>{registry=><PromptEditor {...props} registry={registry} refresh={state.refresh}/>}</Read>;
}

export function SkillPage({params}) {
  const registry=useRead('/skills'),[search,setSearch]=useState(''),[view,setView]=useState('list');
  const skill=params.get('id'), file=params.get('file')??'SKILL.md';
  const document=useRead(skill?'/skills/'+part(skill)+'/file?'+new URLSearchParams({path:file}):null);
  const trace=useRead(params.has('trace')?'/traces/'+part(params.get('trace')):null);
  const action=useAction();
  return <Read state={registry}>{rows=>{
    const found=rows.find(row=>row.name===skill);
    if(skill) return <>
      <Heading title={found?.name??'Skill 详情'} description={found?.purpose} back={{href:route('skills'),label:'Skill 管理'}}/>
      {!found?<Panel>Skill 未登记。</Panel>:<div className="ops-file-grid">
        <Panel title="文件树"><div className="ops-file-tree">{['','workflows','references'].map(dir=><div key={dir}>
          {dir&&<strong>{dir}/</strong>}{found.files.filter(f=>(f.path.split('/').length===1?'':f.path.split('/')[0])===dir).map(f=>
            <a key={f.path} aria-current={f.path===file?'page':undefined} href={route('skills',{id:skill,file:f.path,...(params.has('trace')?{trace:params.get('trace')}:{})})}>
              <Icon name="fields" size={14}/>{f.path.split('/').at(-1)}
              {trace.data?.snapshot.skill?.injected?.includes(f.path)&&<small>已注入</small>}</a>)}</div>)}</div></Panel>
        <Panel title={file} action={<button disabled={!document.data} onClick={()=>action.run(()=>navigator.clipboard.writeText(document.data.body),'正文已复制。')}>复制正文</button>}>
          <Feedback action={action}/>{trace.data&&<p>链路 {short(trace.data.id)} · {trace.data.snapshot.skill?.injected?.includes(file)?'实际注入模型消息':'无注入记录'}</p>}
          <Read state={document}>{d=><pre className="ops-document">{d.body}</pre>}</Read>
        </Panel>
      </div>}
    </>;
    const shown=rows.filter(row=>match(search,row.name,row.purpose));
    const link=row=><a href={route('skills',{id:row.name})}><strong>{row.name}</strong></a>;
    const state=row=><Status value={row.available?'success':'failed'}>{row.available?'目录可读':'加载失败'}</Status>;
    return <><Heading title="Skill 管理" description="查看登记的流程文件、参考资料和内容版本。"/>
      <Panel><div className="ops-toolbar"><Search value={search} onChange={setSearch} placeholder="搜索 Skill"/><span>{shown.length} 项</span><ViewToggle value={view} onChange={setView}/></div>
        <Catalogue rows={shown.map(r=>({...r,id:r.name}))} view={view} columns={[
          ['名称',link],['用途',r=>r.purpose],['版本',r=><code title={r.revision}>{short(r.revision)}</code>],['文件数',r=>r.files.length+' 个'],['目录状态',state],
        ]} card={r=><>{link(r)}<p>{r.purpose}</p><div className="ops-actions">{state(r)}<small>{short(r.revision)} · {r.files.length} 个文件</small></div></>}/>
      </Panel></>;
  }}</Read>;
}
export { McpPage } from './mcp-page';
