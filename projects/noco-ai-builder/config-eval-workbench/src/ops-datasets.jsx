import { useEffect, useState } from 'react';
import { Icon } from './icons';
import { Catalogue, Confirm, Feedback, Fold, Heading, Modal, Panel, Read, Search, Status, Table, ViewToggle, date, match,
  part, pretty, request, route, short, useAction, useRead } from './ops-ui';

const datasetPath=(id,version)=>'/datasets/'+part(id)+(version?'/versions/'+part(version):'');
const versionRoute=(id,version,extra={})=>route('datasets',{id,...(version?{version}:{}),...extra});
const casePath=(id,version,item)=>datasetPath(id,version)+'/cases'+(item?'/'+part(item):'');
const navigate=href=>window.dispatchEvent(new CustomEvent('ops:navigate',{detail:href}));
const versionState=v=><Status value={v.frozen?'success':'neutral'}>{v.frozen?'已冻结':'可编辑'}</Status>;
function DatasetList() {
  const state=useRead('/datasets'),action=useAction();
  const [search,setSearch]=useState(''),[view,setView]=useState('list'),[filter,setFilter]=useState('');
  const [creating,setCreating]=useState(false),[name,setName]=useState(''),[purpose,setPurpose]=useState('');
  function create(e) {
    e.preventDefault();
    action.run(async()=>{
      const dataset=await request('/datasets',{name,purpose});
      navigate(versionRoute(dataset.id));
    });
  }
  return <>
    <Heading title="评测数据集" description="维护用例、前置夹具与验收项，保留每次运行使用的版本。">
      <button className="ops-primary" onClick={()=>setCreating(true)}><Icon name="plus" size={16}/>创建数据集</button>
    </Heading>
    <Read state={state}>{items=>{
      const rows=items.filter(item=>match(search,item.name,item.purpose)&&(!filter||item.frozen===(filter==='frozen')));
      const label=d=><a href={versionRoute(d.id)}><strong>{d.name}</strong></a>;
      return <Panel><div className="ops-toolbar"><Search value={search} onChange={setSearch} placeholder="搜索数据集"/>
        <select aria-label="版本状态" value={filter} onChange={e=>setFilter(e.target.value)}><option value="">全部状态</option><option value="frozen">已冻结</option><option value="editable">可编辑</option></select>
        <span>{rows.length} 个</span><ViewToggle value={view} onChange={setView}/></div>
        <Catalogue rows={rows} view={view} columns={[
          ['数据集',label],['用途',d=>d.purpose||'—'],['当前版本',d=><code title={d.current}>{short(d.current)}</code>],
          ['用例数',d=>d.count+' 条'],['状态',versionState],
        ]} card={d=><>{label(d)}<p>{d.purpose||'—'}</p><div className="ops-actions">{versionState(d)}<small>{short(d.current)} · {d.count} 条</small></div></>}/>
      </Panel>;
    }}</Read>
    {creating&&<Modal title="创建数据集" onClose={()=>setCreating(false)}><Feedback action={action}/>
      <form onSubmit={create}><label>名称<input value={name} onChange={e=>setName(e.target.value)} required maxLength={100}/></label>
        <label>用途<textarea rows={3} value={purpose} onChange={e=>setPurpose(e.target.value)} maxLength={500}/></label>
        <div className="ops-actions end"><button type="button" onClick={()=>setCreating(false)}>取消</button><button className="ops-primary" disabled={action.busy}>创建</button></div>
      </form></Modal>}
  </>;
}
function RunSetup({selection,collection,status,token,onClose,setMode}) {
  const prompts=useRead('/prompts'),action=useAction();
  const [mode,setRunMode]=useState('mock'),[prompt,setPrompt]=useState(''),[workspace,setWorkspace]=useState(''),
    [environment,setEnvironment]=useState(''),[preflight,setPreflight]=useState(null);
  function check(e) {
    e.preventDefault();
    action.run(async()=>{
      const data=await request('/runs/preview',{datasetId:collection.id,versionId:collection.version.id,cases:selection,mode,
        ...(mode==='live'?{workspace,environment,...(prompt?{promptVersion:prompt}:{})}:{workspace:workspace||'demo-team'})},'POST',token);
      setPreflight(data);setMode(mode==='live'?'Live 评测':'Mock 评测');
    });
  }
  function start() {
    action.run(async()=>{
      const run=await request('/runs',{ticket:preflight.ticket,confirm:true},'POST',token);
      navigate(route('runs',{id:run.id}));
    });
  }
  return <Modal title="运行评测" onClose={onClose}>
    <p>{collection.name} · 版本 {short(collection.version.id)} · {selection?.length??collection.version.cases.length} 条用例</p>
    <Feedback action={action}/>
    {preflight?<><dl className="ops-kv"><dt>运行目标</dt><dd>{preflight.config.environment} · {preflight.config.workspace}</dd>
      <dt>运行模式</dt><dd>{preflight.config.mode==='live'?'Live':'Mock'}</dd><dt>Prompt</dt><dd>{short(preflight.config.promptVersion)}</dd>
      <dt>模型</dt><dd>{preflight.config.model?.model??'Mock 本地规则'}</dd><dt>Skill</dt><dd>{preflight.config.skill.name} · {short(preflight.config.skill.revision)}</dd>
      <dt>MCP</dt><dd>{preflight.config.mcp.tools.length} 项 · {short(preflight.config.mcp.fingerprint)}</dd></dl>
      <Fold title="MCP 工具契约摘要" value={preflight.config.mcp}/>
      <Table rows={preflight.cases} columns={[
        ['用例',c=>c.name],['夹具',c=>c.fixture?.description??c.fixture?.fixture??c.fixture?.baseId??c.fixture?.mock?.title??(c.fixture?.requirements?<Fold title="原始环境要求" value={c.fixture.requirements}/>:'独立空白上下文')],
        ['请求范围',c=>c.operations.map(op=>op==='read'?'读':'写').join(' / ')+' · '+(c.stage==='plan'?'只规划':'可进入待确认')],
        ['预检',c=>c.reasons.length?c.reasons.join('；'):<Status value="success">可入队</Status>],
      ]}/>
      <p>执行按用例串行推进。需要执行写操作时，进入该用例结果页确认实际方案；有前置缺口的用例记录为环境限制。</p>
      <div className="ops-actions end"><button onClick={()=>setPreflight(null)}>修改配置</button><button className="ops-primary" onClick={start} disabled={action.busy}>确认启动 {preflight.cases.length} 条</button></div>
    </>:<form onSubmit={check}>
      <label>运行模式<select value={mode} onChange={e=>{
        const live=e.target.value==='live';setRunMode(e.target.value);setWorkspace(live?status?.liveWorkspace??'':'');setEnvironment(live?status?.liveEnvironment??'':'');
      }}><option value="mock">Mock · 本地规则与合成夹具</option><option value="live">Live · 隔离测试环境</option></select></label>
      {mode==='live'&&<>
        <label>目标环境<input required value={environment} onChange={e=>setEnvironment(e.target.value)}/></label>
        <label>测试空间 ID<input required value={workspace} onChange={e=>setWorkspace(e.target.value)}/></label>
        <Read state={prompts}>{items=><label>Prompt 发布版<select value={prompt} onChange={e=>setPrompt(e.target.value)}>
          <option value="">当前生效版 {short(items.activeId)}</option>{items.versions.map(v=><option key={v.id} value={v.id}>{short(v.id)}</option>)}</select></label>}</Read>
        {!token&&<div className="ops-alert error">请先完成顶栏运营授权。</div>}
      </>}
      {mode==='mock'&&<label>模拟工作空间<select value={workspace||'demo-team'} onChange={e=>setWorkspace(e.target.value)}>
        <option value="demo-team">产品与运营工作空间</option><option value="demo-personal">我的演示空间</option></select></label>}
      <div className="ops-actions end"><button type="button" onClick={onClose}>取消</button>
        <button className="ops-primary" disabled={action.busy||(mode==='live'&&!token)}>检查运行配置</button></div>
    </form>}
  </Modal>;
}

const emptyCase={
  case_name:'',user_input:'',conversation_context:[],evaluation_mode:'plan',environment:{},
  allowed_operations:['read'],expected_final_state:{},assertions:[],capability_tags:[],source:{},
};
function splitLines(value) {return value.split('\n').map(s=>s.trim()).filter(Boolean);}
function CaseEditor({item,collection}) {
  const action=useAction();
  const [value,setValue]=useState(()=>({...emptyCase,...item,allowed_operations:item?.allowed_operations??(item?.evaluation_mode==='e2e'?['read','write']:['read'])}));
  const [turns,setTurns]=useState(value.conversation_context.join('\n')),[tags,setTags]=useState(value.capability_tags.join('，'));
  const [structured,setStructured]=useState(()=>Object.fromEntries(['environment','expected_final_state','assertions','source'].map(key=>[key,pretty(value[key])])));
  const change=(key,val)=>setValue({...value,[key]:val});
  function submit(e) {
    e.preventDefault();
    action.run(async()=>{
      const fields=Object.fromEntries(Object.keys(emptyCase).map(key=>[key,value[key]]));
      const labels={environment:'前置夹具',expected_final_state:'预期结果',assertions:'验收项',source:'来源'};
      for(const key of Object.keys(structured)) {
        try {fields[key]=JSON.parse(structured[key]);}catch {throw Error(labels[key]+'须填写有效的 JSON。');}
      }
      fields.conversation_context=splitLines(turns);
      fields.capability_tags=tags.split(/[，,]/).map(s=>s.trim()).filter(Boolean);
      const saved=await request(casePath(collection.id,collection.version.id,item?.case_id),fields,item?'PUT':'POST');
      navigate(versionRoute(collection.id,saved.versionId,{case:saved.case.case_id}));
    });
  }
  return <Panel><Feedback action={action}/>
    <form onSubmit={submit}>
      <div className="ops-form-grid">
        <label>用例名称<input value={value.case_name} onChange={e=>change('case_name',e.target.value)} required maxLength={150}/></label>
        <label>评测阶段<select value={value.evaluation_mode} onChange={e=>change('evaluation_mode',e.target.value)}><option value="plan">规划</option><option value="e2e">端到端</option></select></label>
      </div>
      <label>原始输入<textarea required rows={5} maxLength={4500} value={value.user_input} onChange={e=>change('user_input',e.target.value)}/></label>
      <label>后续输入 · 每行一轮<textarea rows={3} value={turns} onChange={e=>setTurns(e.target.value)}/></label>
      <div className="ops-check-row"><span>允许的操作</span><label><input type="checkbox" checked disabled/>读取</label>
        <label><input type="checkbox" checked={value.allowed_operations.includes('write')} onChange={e=>change('allowed_operations',e.target.checked?['read','write']:['read'])}/>写入（单条确认后）</label></div>
      <label>标签 · 逗号分隔<input value={tags} onChange={e=>setTags(e.target.value)}/></label>
      <div className="ops-form-grid">
        {[['environment','前置夹具'],['expected_final_state','预期结果'],['assertions','验收项'],['source','来源']].map(([key,label])=>
          <label key={key}>{label}（JSON）<textarea className="ops-json" rows={6} value={structured[key]} onChange={e=>setStructured({...structured,[key]:e.target.value})}/></label>)}
      </div>
      <Fold title="夹具和验收项填写示例"><div className="ops-form-grid">
        <div><h3>合成前置应用夹具</h3><pre>{pretty({mock:{title:'巡检',tables:[{title:'巡检登记',fields:[{title:'事项',type:'SingleLineText'}],records:[{'事项':'待检查'}]}]}})}</pre>
          <p>Live 已准备应用可填写 baseId。需外部准备的条件可填写 requires。</p></div>
        <div><h3>验收项</h3><pre>{pretty([{assertion_id:'K01',importance:'critical',description:'检查是否包含待复查状态。'}])}</pre></div>
      </div></Fold>
      <div className="ops-actions end"><a href={versionRoute(collection.id,collection.version.id,item?{case:item.case_id}:{})}>取消</a><button className="ops-primary" disabled={action.busy}>保存用例</button></div>
    </form>
  </Panel>;
}
function CaseDetail({collection,caseId,edit,...props}) {
  const state=useRead(caseId?casePath(collection.id,collection.version.id,caseId):null);
  const [running,setRunning]=useState(false);
  const back={href:versionRoute(collection.id,collection.version.id),label:collection.name};
  const editable=!collection.version.frozen&&collection.current===collection.version.id;
  if(!caseId) return <><Heading title="创建用例" back={back}/>{editable?<CaseEditor collection={collection}/>:<Panel>所选版本无法编辑，先派生当前版本。</Panel>}</>;
  return <Read state={state}>{item=><>
    <Heading title={item.case_name} description={item.case_id+' · 用例版本 '+short(item.case_version)} back={back}>
      {editable&&!edit&&<a className="ops-button" href={versionRoute(collection.id,collection.version.id,{case:caseId,edit:'1'})}>编辑用例</a>}
      {!edit&&<button className="ops-primary" onClick={()=>setRunning(true)}>运行此用例</button>}
    </Heading>
    {edit&&editable?<CaseEditor item={item} collection={collection}/>:<>
      {edit&&<div className="ops-alert error">仅当前未冻结版本可编辑。</div>}
      <Panel title="原始输入"><pre className="ops-plain">{item.user_input}</pre>
        {item.conversation_context?.length>0&&<Fold title="多轮输入" value={item.conversation_context}/>}
        <div className="ops-actions">{item.capability_tags?.map(tag=><Status key={tag} value="neutral">{tag}</Status>)}</div></Panel>
      <Panel title="夹具与验收"><dl className="ops-kv"><dt>评测阶段</dt><dd>{item.evaluation_mode==='plan'?'规划':'端到端'}</dd>
        <dt>操作范围</dt><dd>{(item.allowed_operations??(item.evaluation_mode==='plan'?['read']:['read','write'])).map(op=>op==='read'?'读':'写').join(' / ')}</dd></dl>
        <Fold title="前置夹具" value={item.environment}/><Fold title="预期结果（评测端）" value={{behavior:item.expected_behavior,final_state:item.expected_final_state}}/>
        <Fold title="验收项（评测端）" value={item.assertions}/><Fold title="来源" value={item.source}/></Panel>
    </>}
    {running&&<RunSetup collection={collection} selection={[caseId]} onClose={()=>setRunning(false)} {...props}/>}
  </>}</Read>;
}
function DatasetDetail({collection,refresh,...props}) {
  const [selected,setSelected]=useState([]),[search,setSearch]=useState(''),[running,setRunning]=useState(null),[verify,setVerify]=useState('');
  const action=useAction(),version=collection.version;
  const editable=!version.frozen&&collection.current===version.id;
  const rows=version.cases.filter(c=>match(search,c.name,c.id,...c.tags));
  useEffect(()=>{setSelected([]);setSearch('');},[version.id]);
  function changeVersion() {
    action.run(async()=>{
      const data=await request(datasetPath(collection.id,version.id)+'/'+verify,{});
      setVerify('');
      if(data.id!==collection.id||data.current!==version.id) navigate(versionRoute(data.id,data.current));
      else refresh();
    },verify==='freeze'?'所选版本已冻结。':'已派生可编辑版本。');
  }
  return <>
    <Heading title={collection.name} description={collection.purpose} back={{href:route('datasets'),label:'评测数据集'}}>
      {editable&&<a className="ops-button" href={versionRoute(collection.id,version.id,{new:'1'})}><Icon name="plus" size={16}/>创建用例</a>}
      <button onClick={()=>setVerify(editable?'freeze':'derive')}>{editable?'冻结版本':'派生可编辑版本'}</button>
    </Heading>
    <Feedback action={action}/>
    <Panel title="数据集版本" action={versionState(version)}>
      <label>查看版本<select value={version.id} onChange={e=>navigate(versionRoute(collection.id,e.target.value))}>
        {collection.versions.map(v=><option value={v.id} key={v.id}>{short(v.id)} · {v.id===collection.current?'当前版本 · ':''}{v.frozen?'已冻结':'可编辑'} · {v.count} 条</option>)}</select></label>
      <Fold title="版本记录"><Table rows={collection.versions} columns={[
        ['版本',v=><a href={versionRoute(collection.id,v.id)} title={v.id}>{short(v.id)}</a>],['状态',versionState],['用例数',v=>v.count+' 条'],['时间',v=>date(v.at)],
      ]}/></Fold>
    </Panel>
    <Panel title="用例清单" action={<div className="ops-actions">
      {version.frozen&&<button disabled={!version.cases.length} onClick={()=>setRunning({})}>运行冻结版全部用例</button>}
      <button className="ops-primary" disabled={!selected.length} onClick={()=>setRunning({selection:selected})}>运行所选 {selected.length} 条</button>
    </div>}>
      <div className="ops-toolbar"><Search value={search} onChange={setSearch} placeholder="搜索用例或标签"/><span>{rows.length} 条</span></div>
      <Table rows={rows} columns={[
        ['选择',c=><input type="checkbox" aria-label={'选择 '+c.name} checked={selected.includes(c.id)}
          onChange={e=>setSelected(e.target.checked?[...selected,c.id]:selected.filter(id=>id!==c.id))}/>],
        ['用例',c=><a href={versionRoute(collection.id,version.id,{case:c.id})}>{c.name}</a>],['编号',c=><code title={c.id}>{short(c.id)}</code>],
        ['阶段',c=>c.type==='plan'?'规划':'端到端'],['标签',c=>c.tags.join(' · ')||'—'],
      ]}/>
    </Panel>
    {running&&<RunSetup collection={collection} selection={running.selection} onClose={()=>setRunning(null)} {...props}/>}
    {verify&&<Confirm title={verify==='freeze'?'冻结':'派生'} description={`对象为「${collection.name}」版本 ${short(version.id)}。${verify==='freeze'?'冻结后编辑通过派生版本进行。':'派生将以此版本的用例创建可编辑版本。'}`}
      action={action} onClose={()=>setVerify('')} onConfirm={changeVersion}/>}
  </>;
}
export function DatasetsPage({params,...props}) {
  const id=params.get('id'),version=params.get('version'),caseId=params.get('case');
  const state=useRead(id?'/datasets/'+part(id)+(version?'?'+new URLSearchParams({version}):''):null);
  if(!id) return <DatasetList/>;
  return <Read state={state}>{collection=>(caseId||params.has('new'))?
    <CaseDetail key={collection.version.id+':'+caseId+':'+params.has('edit')} {...props} collection={collection} caseId={caseId} edit={params.has('edit')}/>:
    <DatasetDetail key={collection.id} {...props} collection={collection} refresh={state.refresh}/>}</Read>;
}
