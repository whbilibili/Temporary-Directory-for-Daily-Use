import {useEffect,useState} from 'react';
import {Heading,Panel,Catalogue,ViewToggle,Table,request,date,route} from './ops-ui';

function stateOf(c){
  if(c.catalogFailed)return c.catalogAt?'刷新失败 · 上次成功目录':'刷新失败 · 暂无目录';
  if(c.status!=='verified')return '连接未验证';
  if(!c.catalogAt)return '暂无目录';
  if(Date.now()-Date.parse(c.catalogAt)>300000)return '目录已过期';
  return c.tools.length?'已发现':'目录为空';
}
const access=t=>['读','写'].includes(t.access)?t.access:'未分类';
export function ToolCatalog({params,token}){
  const [rows,setRows]=useState(null),[error,report]=useState(''),[busy,setBusy]=useState(false),[,tick]=useState(0);
  useEffect(()=>{
    let live=true;
    setRows(null);report('');
    if(token)request('/connections',undefined,'GET',token).then(data=>live&&setRows(data)).catch(e=>live&&report(e.message));
    const timer=setInterval(()=>tick(n=>n+1),30000);
    return ()=>{live=false;clearInterval(timer);};
  },[token]);
  const id=params.get('connection'),name=params.get('tool'),search=params.get('q')??'',filter=params.get('access')??'',view=params.get('view')==='cards'?'cards':'list';
  const selected=id?rows?.find(c=>c.id===id):rows?.find(c=>c.active);
  function url(changes){
    const fields={...Object.fromEntries(params),connection:selected?.id,...changes};
    delete fields.desk;
    return route('tools',Object.fromEntries(Object.entries(fields).filter(([,v])=>v)));
  }
  const update=changes=>window.dispatchEvent(new CustomEvent('ops:navigate',{detail:url(changes)}));
  async function refresh(){
    setBusy(true);report('');
    try{
      const updated=await request('/connections/'+selected.id+'/catalog/refresh',{},'POST',token);
      setRows(all=>all.map(c=>c.id===updated.id?updated:c));
    }catch(e){report(e.message);}finally{setBusy(false);}
  }
  const status=selected&&stateOf(selected),tool=selected?.tools.find(t=>t.name===name);
  const link=t=><a href={url({tool:t.name})}>{t.name}</a>;
  return <><Heading title={name?'工具详情':'工具目录'} back={name?{href:url({tool:null}),label:'返回筛选列表'}:undefined}/>
    {error&&<p role="alert">{error}</p>}
    {!token?<p>请先使用运营身份授权以查看工具目录。</p>:!rows?<p>{error?'目录未载入':'正在载入目录…'}</p>:!rows.length?<p>暂无连接。请在连接管理中新建连接。</p>:<>
    {!name&&<Panel title="目录来源"><label>连接<select aria-label="连接" value={selected?.id??''} onChange={e=>update({connection:e.target.value})}><option value="" disabled>选择连接</option>{rows.map(c=><option key={c.id} value={c.id}>{c.name}{c.active?' · 前台生效':''}</option>)}</select></label>
    {selected&&<button disabled={busy||selected.status!=='verified'} onClick={refresh}>刷新工具目录</button>}</Panel>}
    {!selected?<p>{id?'找不到此连接。':'暂无前台生效连接，请选择要查看的连接。'}</p>:<>
    <p role="status">{status} · {selected.name} · {selected.environment} · 最后成功发现 {selected.catalogAt?date(selected.catalogAt):'未返回'}</p>
    {name?(tool?<Panel title={tool.name}><p>{tool.description||'工具说明未返回'}</p><p>读写属性 {access(tool)} · 调用权限未验证</p>
    <h3>输入参数</h3><Table rows={tool.parameters??[]} empty="未返回可展示的参数" columns={[[ '名称',p=>p.name],['类型',p=>p.type||'未返回'],['必填',p=>p.required?'是':'否'],['说明',p=>p.description||'未返回']]} /></Panel>:<p>此连接的目录中没有该工具。</p>):
    <Panel title="已发现的工具"><div className="ops-toolbar"><input aria-label="搜索工具名称" placeholder="搜索工具名称" value={search} onChange={e=>update({q:e.target.value})}/>
    <select aria-label="读写属性" value={filter} onChange={e=>update({access:e.target.value})}><option value="">全部属性</option>{['读','写','未分类'].map(v=><option key={v}>{v}</option>)}</select><ViewToggle value={view} onChange={v=>update({view:v})}/></div>
    <Catalogue rows={selected.tools.filter(t=>t.name.toLowerCase().includes(search.toLowerCase())&&(!filter||access(t)===filter)).map(t=>({...t,key:t.name}))} view={view} empty={selected.tools.length?'没有匹配的工具':'暂无可展示的发现记录'} columns={[[ '工具名称',link],['说明',t=>t.description||'未返回'],['连接',()=>selected.name],['属性',access],['发现时间',()=>date(selected.catalogAt)],['目录状态',()=>status]]} card={t=><>{link(t)}<p>{t.description||'未返回'}</p><small>{selected.name} · {access(t)} · {date(selected.catalogAt)} · {status}</small></>}/></Panel>}</>}</>}</>;
}
