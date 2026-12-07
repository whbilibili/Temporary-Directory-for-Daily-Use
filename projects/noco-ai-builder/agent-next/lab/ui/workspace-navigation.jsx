import { useEffect, useState } from 'react';
import { Boxes, ChevronDown, LayoutDashboard, PanelTop, RefreshCw, Table2 } from 'lucide-react';
import { api } from './api.mjs';

function useCatalog(path, revision) {
  const [result, setResult] = useState(null);
  useEffect(() => {
    if (!path) return;
    const controller = new AbortController();
    api(path, { signal: controller.signal }).then(data => {
      if (!controller.signal.aborted) setResult({ path, revision, data });
    }).catch(error => {
      if (!controller.signal.aborted) setResult({ path, revision, error: error.message });
    });
    return () => controller.abort();
  }, [path, revision]);
  return result?.path === path && result.revision === revision ? result : null;
}

export function WorkspaceSelector({ session, workspaces, error, loading, onSelect, onRetry, busy, changing }) {
  const current = session?.workspaceId ?? '';
  const options = current && !workspaces.some(item => item.id === current) ? [{ id: current, title: current }, ...workspaces] : workspaces;
  return <div className="workspace-control">
    <label htmlFor="active-workspace">当前工作空间</label>
    <div className="workspace-select">
      <select id="active-workspace" value={current} onChange={event => onSelect(event.target.value)}
        disabled={busy || loading || !session || options.length === 0}>
        {!current && <option value="" disabled>{loading ? '正在加载空间…' : '未绑定空间'}</option>}
        {options.map(item => <option value={item.id} key={item.id}>{item.title}</option>)}
      </select>
      <ChevronDown size={14} aria-hidden="true"/>
    </div>
    {changing && <small role="status">正在切换空间…</small>}
    {error && <div className="sidebar-state" role="status">{error} <button type="button" onClick={onRetry}>重试</button></div>}
  </div>;
}

function ResourceRow({ icon: Icon, title }) {
  return <li className="resource-row" title={title}><Icon size={14}/><span>{title}</span></li>;
}

function TableRow({ table }) {
  if (!table.views.length) return <ResourceRow icon={Table2} title={table.title}/>;
  return <li><details className="table-views">
    <summary className="resource-row" title={table.title}><Table2 size={14}/><span>{table.title}</span><ChevronDown size={12}/></summary>
    <ul>{table.views.map(view => <ResourceRow key={view.id} icon={PanelTop} title={view.title}/>)}</ul>
  </details></li>;
}

function EntityList({ path, revision, onRetry, workspaceId }) {
  const result = useCatalog(path, revision);
  if (!result) return <p className="sidebar-state" role="status">正在加载应用内容…</p>;
  if (result.error || result.data.workspaceId !== workspaceId) return <div className="sidebar-state" role="status">
    {result.error || '工作空间已切换。'} <button type="button" onClick={onRetry}>重试</button>
  </div>;
  const { tables, dashboards } = result.data;
  return <div className="base-content">
    <h3>表格</h3>
    {tables?.length ? <ul>{tables.map(table => <TableRow key={table.id} table={table}/>)}</ul> :
      <p className="sidebar-state">{tables ? '暂无表格' : '无法读取表格'}</p>}
    <h3>仪表盘</h3>
    {dashboards?.length ? <ul>{dashboards.map(item => <ResourceRow key={item.id} icon={LayoutDashboard} title={item.title}/>)}</ul> :
      <p className="sidebar-state">{dashboards ? '暂无仪表盘' : '无法读取仪表盘'}</p>}
    {(!tables || !dashboards) && <div className="sidebar-state"><button type="button" onClick={onRetry}>重新读取</button></div>}
  </div>;
}

export function ApplicationList({ session, configured, revision }) {
  const [expandedBase, setExpandedBase] = useState(null);
  const [manualRefresh, setManualRefresh] = useState(0);
  const [expanded, setExpanded] = useState(true);
  const path = session?.workspaceId && configured ? `/api/sessions/${encodeURIComponent(session.id)}/bases` : null;
  const requestVersion = `${revision}:${manualRefresh}`;
  const result = useCatalog(path, requestVersion);
  const retry = () => setManualRefresh(value => value + 1);
  const bases = result?.data?.workspaceId === session?.workspaceId ? result?.data?.bases : null;
  return <nav className="application-list" aria-label="应用列表">
    <div className="sidebar-section-heading">
      <h2><button type="button" className="sidebar-disclosure" aria-controls="workspace-applications" aria-expanded={expanded}
        onClick={() => setExpanded(value => !value)}><ChevronDown size={14}/><span>应用</span></button></h2>
      {path && <button type="button" className="icon-button application-refresh" onClick={retry} disabled={!result}
        title="刷新应用列表" aria-label="刷新应用列表"><RefreshCw size={13}/></button>}
    </div>
    <div id="workspace-applications" hidden={!expanded}>
      {!path && <p className="sidebar-state">{configured ? '请选择工作空间' : '配置 MCP 后可浏览应用'}</p>}
      {path && !result && <p className="sidebar-state" role="status">正在加载应用…</p>}
      {path && result && !bases && <div className="sidebar-state" role="status">{result.error || '工作空间已切换。'}
        {' '}<button type="button" onClick={retry}>重试</button></div>}
      {bases?.length === 0 && <p className="sidebar-state">此空间暂无应用</p>}
      {bases?.map(base => {
        const open = expandedBase === base.id;
        return <div className="base-item" key={base.id}>
          <button type="button" className="sidebar-disclosure base-disclosure" aria-expanded={open} title={base.title}
            onClick={() => setExpandedBase(open ? null : base.id)}><Boxes size={15}/><span>{base.title}</span><ChevronDown size={13}/></button>
          {open && expanded && <EntityList path={`${path}/${encodeURIComponent(base.id)}`} revision={requestVersion}
            workspaceId={session.workspaceId} onRetry={retry}/>}
        </div>;
      })}
    </div>
  </nav>;
}
