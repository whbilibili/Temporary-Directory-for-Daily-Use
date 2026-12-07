import { useEffect, useState } from 'react';
import { Icon } from './icons';
import { PromptPage, SkillPage, McpPage } from './ops-configuration';
import { DatasetsPage } from './ops-datasets';
import { RunsPage, TracesPage } from './ops-results';
import { Modal, Status, route, request, useRead, useAction, Feedback } from './ops-ui';
import './operations.css';

import { ToolCatalog } from './tool-catalog';
const groups=[
  ['配置管理',[['prompts','Prompt 管理','code',PromptPage],['skills','Skill 管理','layers',SkillPage]]],
  ['MCP 管理',[['mcp','连接管理','plug',McpPage],['tools','工具目录','layers',ToolCatalog]]],
  ['评测与诊断',[['datasets','评测数据集','database',DatasetsPage],['runs','评测运行','tasks',RunsPage],['traces','调用链路','trend',TracesPage]]],
];
const pages=groups.flatMap(group=>group[1]);
export function Operations() {
  const [search,setSearch]=useState(location.search);
  const params=new URLSearchParams(search);
  const [page,title,,Page]=pages.find(([key])=>key===params.get('desk'))??pages[0];
  const status=useRead('/status'), auth=useAction();
  const [operator,setOperator]=useState(''),[token,setToken]=useState(''),[dialog,setDialog]=useState(false),[value,setValue]=useState('');
  const [mode,setMode]=useState(page==='prompts'?'Live 配置':page==='traces'?'Mock 链路':'Mock 默认');
  useEffect(()=>{
    const navigate=({detail})=>{history.pushState(null,'',detail);setSearch(location.search);document.querySelector('.ops-main')?.scrollTo(0,0);};
    const back=()=>setSearch(location.search);
    window.addEventListener('ops:navigate',navigate);window.addEventListener('popstate',back);
    return ()=>{window.removeEventListener('ops:navigate',navigate);window.removeEventListener('popstate',back);};
  },[]);
  useEffect(()=>setMode(page==='prompts'?'Live 配置':page==='traces'?'Mock 链路':'Mock 默认'),[page]);
  return <div className="ops" onClick={event=>{
    const link=event.target.closest('a');
    if(!link||event.defaultPrevented||event.button!==0||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey) return;
    const href=link.getAttribute('href');
    if(href?.startsWith('?desk=')&&!href.startsWith('?desk=records')) {
      event.preventDefault();window.dispatchEvent(new CustomEvent('ops:navigate',{detail:href}));
    }
  }}>
    <header className="ops-top">
      <a className="ops-brand" href={route('prompts')}><span><Icon name="logo" size={20}/></span>NocoDB AI 搭建助手</a>
      <div className="ops-crumb"><span>运营后台</span><Icon name="chevron" size={13}/><strong>{title}</strong></div>
      <div className="ops-top-actions">
        <span className="ops-environment"><i/>{status.data?.environment??'环境读取中'}</span>
        {!['tools','mcp'].includes(page)&&<Status value="neutral">{mode}</Status>}
        <button className="ops-link" onClick={()=>{setValue('');setDialog(true);}}>{operator||'本机访问 · 未授权'}</button>
        <a className="ops-back-agent" href="/">返回 Agent 工作台 <Icon name="external" size={14}/></a>
      </div>
    </header>
    <aside className="ops-sidebar">
      {groups.map(([group,entries])=><div key={group}><p>{group}</p><nav aria-label={group}>
        {entries.map(([key,label,icon])=><a key={key} href={route(key)} aria-current={page===key?'page':undefined}><Icon name={icon}/>{label}</a>)}
      </nav></div>)}
    <a className="ops-legacy" href="?desk=records"><Icon name="history" size={15}/>旧评测记录</a>
    </aside>
    <main className="ops-main">
      <Page key={page} {...{params,status:status.data,token,setMode}}/>
    </main>
    {dialog&&<Modal title="运营授权" onClose={()=>setDialog(false)}>
      <p>{status.data?.releaseConfigured?'验证本机服务端分发的运营令牌，授权当前页面的发布、回滚及 Live 评测。':'服务端尚未设置运营授权。可使用草稿、目录和 Mock 评测。'}</p>
      <Feedback action={auth}/>
      <form onSubmit={e=>{e.preventDefault();auth.run(async()=>{
        const result=await request('/status',undefined,'GET',value);
        if(!result.operator) throw Error('令牌无效或服务端未配置运营授权。');
        setOperator(result.operator);setToken(value);setValue('');setDialog(false);
      });}}>
        <label>运营令牌<input type="password" autoComplete="off" value={value} onChange={e=>setValue(e.target.value)} required/></label>
        <div className="ops-actions end">{operator&&<button type="button" onClick={()=>{setOperator('');setToken('');setDialog(false);}}>清除授权</button>}
          <button className="ops-primary" disabled={auth.busy||!status.data?.releaseConfigured}>验证令牌</button></div>
      </form>
    </Modal>}
  </div>;
}
