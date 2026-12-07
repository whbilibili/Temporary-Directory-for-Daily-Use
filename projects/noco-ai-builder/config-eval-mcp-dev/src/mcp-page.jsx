import {useEffect,useState} from 'react';
import {Heading,Panel,ViewToggle,request,date,route} from './ops-ui';
const empty={name:'',environment:'',auth:'xc-mcp-token',url:'',token:''};
const labels={verified:'已验证',failed:'验证失败',unverified:'未验证'};
export function McpPage({token}){
  const [rows,setRows]=useState([]),[id,select]=useState(''),[view,setView]=useState('list');
  const [form,edit]=useState(null),[busy,working]=useState(false),[error,report]=useState('');
  const current=rows.find(r=>r.id===id);
  const fetchRows=()=>request('/connections',undefined,'GET',token);
  useEffect(()=>{
    let mounted=true;
    setRows([]);edit(null);report('');
    if(token)fetchRows().then(r=>mounted&&setRows(r)).catch(e=>mounted&&report(e.message));
    return ()=>{mounted=false;};
  },[token]);
  async function run(path,body,method){
    working(true);report('');
    try{
      const record=await request('/connections'+path,body,method,token);
      setRows(await fetchRows());select(record.id);edit(null);
    }catch(e){report(e.message);}finally{working(false);}
  }
  function field(key,value){edit({...form,[key]:value});}
  return <><Heading title="连接管理"><button disabled={!token||busy} onClick={()=>{select('');edit({...empty});}}>新建连接</button></Heading>
  {!token&&<p>请先使用运营身份授权。</p>}{error&&<p role="alert">{error}</p>}
  <Panel title="连接列表"><ViewToggle value={view} onChange={setView}/><div className={view==='list'?'':'ops-cards'}>{rows.map(r=><article key={r.id}><button onClick={()=>{select(r.id);edit(null);}}>{r.name}</button> {r.environment} · {r.address} · {labels[r.status]} {r.active?'· 前台生效':''}</article>)}</div></Panel>
  {form?<Panel title={current?'编辑连接':'新建连接'}><form onSubmit={e=>{e.preventDefault();const data={...form};if(!data.url)delete data.url;if(!data.token)delete data.token;run(current?'/'+id:'',data,current?'PUT':'POST');}}>
    {[['name','名称'],['environment','环境'],['url','MCP 地址'],['token','凭据']].map(([key,label])=><label key={key}>{label}<input required={['name','environment'].includes(key)||key==='url'&&!current} type={key==='token'?'password':key==='url'?'url':'text'} autoComplete="off" value={form[key]} onChange={e=>field(key,e.target.value)}/></label>)}
    <label>认证方式<select value={form.auth} onChange={e=>field('auth',e.target.value)}>{['xc-mcp-token','x-api-key','Authorization','xc-token'].map(v=><option key={v}>{v}</option>)}</select></label>
    <button disabled={busy}>保存连接</button><button type="button" onClick={()=>edit(null)}>取消</button></form></Panel>:current&&<Panel title={current.name}>
    <p>{current.environment} · {current.address} · 版本 {current.version}</p><p>{labels[current.status]} · 最近验证 {date(current.checked)}</p>
    <button disabled={busy} onClick={()=>edit({...empty,name:current.name,environment:current.environment,auth:current.auth})}>编辑连接</button>
    <button disabled={busy} onClick={()=>run('/'+id+'/test',{})}>测试连接</button>
    <button disabled={busy||current.active||current.status!=='verified'} onClick={()=>run('/'+id+'/activate',{})}>设为前台生效连接</button>
    <h3>工作空间</h3>{current.workspaces.map(w=><p key={w.id}>{w.title} · {w.id}</p>)}
    <h3>工具目录</h3><a href={route('tools',{connection:id})}>查看此连接的工具</a><p>测试仅检查工具发现和只读访问。写权限未经验证。</p>{current.tools.map(t=><p key={t.name}>{t.name} · {t.access}</p>)}
  </Panel>}</>;
}
