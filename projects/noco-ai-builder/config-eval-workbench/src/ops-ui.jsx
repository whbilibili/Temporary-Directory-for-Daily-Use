import { useEffect, useRef, useState } from 'react';
import { Icon } from './icons';

export async function request(path,body,method=body===undefined?'GET':'POST',token) {
  const response=await fetch('/api/ops'+path,{method,headers:{
    ...(body===undefined?{}:{'Content-Type':'application/json'}),
    ...(token?{'X-Ops-Token':token}:{}),
  },body:body===undefined?undefined:JSON.stringify(body)});
  const data=await response.json();
  if(!response.ok) throw new Error(data.error??'请求失败。');
  return data;
}
export const route=(page,params={})=>'?'+new URLSearchParams({desk:page,...params});
export const part=encodeURIComponent;
export const short=id=>id?.length>14?id.slice(0,8):id??'—';
export const date=value=>value?new Intl.DateTimeFormat('zh-CN',{timeZone:'Asia/Shanghai',dateStyle:'short',timeStyle:'medium',hour12:false}).format(new Date(value)):'—';
export const pretty=value=>typeof value==='string'?value:JSON.stringify(value,null,2);
export const statusLabels={success:'成功',queued:'排队',running:'运行中',completed:'完成',awaiting_confirmation:'待确认',
  blocked:'环境限制',stopped:'已停止',failed:'失败',historical:'历史记录',waiting:'待确认',
  manual:'待人工判定',pass:'通过',fail:'失败',environment:'环境限制'};
export const modeName=value=>({mock:'Mock',live:'Live',debug:'调试'}[value]??value);
export const stageName=value=>({plan:'规划',build:'执行',debug:'调试',prompt:'Prompt 渲染',skill:'Skill 加载',model:'模型调用',
  mcp:'MCP 工具',discovery:'工具发现',validation:'结构校验',confirmation:'用户确认',retry:'重试',readback:'回读'}[value]??value);
export function Status({value,children}) {
  const tone=['failed','fail'].includes(value)?'red':['queued','running'].includes(value)?'blue':['blocked','environment','waiting','awaiting_confirmation'].includes(value)?'amber':
    ['pass','success','completed'].includes(value)?'green':'neutral';
  return <span className={'ops-status '+tone}><i/>{children??statusLabels[value]??value}</span>;
}
export function useRead(path) {
  const [generation,setGeneration]=useState(0),[state,setState]=useState({});
  useEffect(()=>{
    let valid=true;
    if(path) request(path).then(data=>valid&&setState({path,data})).catch(error=>valid&&setState({path,error:error.message}));
    return ()=>{valid=false;};
  },[path,generation]);
  return {...(state.path===path?state:{}),refresh:()=>setGeneration(g=>g+1)};
}
export function Read({state,children}) {
  if(state.error) return <div className="ops-panel ops-empty" role="alert"><strong>{state.error}</strong><button onClick={state.refresh}>重新读取</button></div>;
  if(state.data===undefined) return <div className="ops-panel ops-empty" role="status">正在读取…</div>;
  return children(state.data);
}
export function useAction() {
  const [state,set]=useState({}),pending=useRef(false);
  return {...state,run:async(fn,message)=>{
    if(pending.current) return;
    pending.current=true;
    set({busy:true});
    try {const result=await fn();set({message});return result;}
    catch(error){set({error:error.message});}
    finally {pending.current=false;}
  }};
}
export function Feedback({action}) {
  if(action.error) return <div className="ops-alert error" role="alert">{action.error}</div>;
  if(action.busy||action.message) return <div className="ops-alert" role="status">{action.busy?'正在处理…':action.message}</div>;
  return null;
}
export function Heading({title,description,back,children}) {
  return <div className="ops-heading"><div>{back&&<a className="ops-back" href={back.href}>← {back.label}</a>}<h1>{title}</h1>{description&&<p>{description}</p>}</div>
    {children&&<div className="ops-actions">{children}</div>}</div>;
}
export function Panel({title,action,children,className=''}) {
  return <section className={'ops-panel '+className}>{(title||action)&&<div className="ops-panel-title"><h2>{title}</h2>{action}</div>}{children}</section>;
}
export function Fold({title,value,children}) {
  return <details className="ops-fold"><summary>{title}</summary>{children??<pre>{pretty(value)??'暂无数据'}</pre>}</details>;
}
export function Search({value,onChange,placeholder='搜索名称'}) {
  return <label className="ops-search"><Icon name="search" size={16}/><input type="search" aria-label={placeholder} placeholder={placeholder} value={value} onChange={e=>onChange(e.target.value)}/></label>;
}
export function ViewToggle({value,onChange}) {
  return <div className="ops-toggle" role="group" aria-label="显示方式">
    <button aria-pressed={value==='cards'} onClick={()=>onChange('cards')}><Icon name="app" size={15}/>卡片</button>
    <button aria-pressed={value==='list'} onClick={()=>onChange('list')}><Icon name="menu" size={15}/>列表</button>
  </div>;
}
export function Catalogue({rows,columns,view,card,empty='没有匹配项'}) {
  if(!rows.length) return <div className="ops-empty">{empty}</div>;
  if(view==='cards') return <div className="ops-card-grid">{rows.map(row=><article key={row.key??row.id}>{card(row)}</article>)}</div>;
  return <Table rows={rows} columns={columns}/>;
}
export function Table({rows,columns,empty='暂无记录'}) {
  if(!rows.length) return <div className="ops-empty">{empty}</div>;
  return <div className="ops-table-wrap"><table><thead><tr>{columns.map(([name])=><th scope="col" key={name}>{name}</th>)}</tr></thead>
    <tbody>{rows.map((row,i)=><tr key={row.key??row.id??i}>{columns.map(([name,render])=><td key={name}>{render(row)}</td>)}</tr>)}</tbody></table></div>;
}
export function Modal({title,onClose,children}) {
  const ref=useRef(null);
  useEffect(()=>{ref.current.showModal();},[]);
  return <dialog ref={ref} className="ops-modal" onCancel={e=>{e.preventDefault();onClose();}}>
    <div className="ops-panel-title"><h2>{title}</h2><button aria-label="关闭" onClick={onClose}><Icon name="close"/></button></div>{children}
  </dialog>;
}
export function Confirm({title,description,action,onClose,onConfirm,children}) {
  return <Modal title={title} onClose={onClose}><p>{description}</p><Feedback action={action}/>
    <form onSubmit={e=>{e.preventDefault();onConfirm();}}>{children}
      <div className="ops-actions end"><button type="button" onClick={onClose}>返回</button><button className="ops-primary" disabled={action.busy}>确认{title}</button></div>
    </form></Modal>;
}
export const match=(search,...values)=>values.join(' ').toLocaleLowerCase().includes(search.trim().toLocaleLowerCase());
