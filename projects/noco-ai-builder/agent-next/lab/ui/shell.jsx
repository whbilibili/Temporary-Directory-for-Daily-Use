import { useState } from 'react';
import { Boxes, ChevronDown, Ellipsis, History, Menu, MessageSquare, PanelLeftClose, PanelLeftOpen, Plus, Settings2, Trash2 } from 'lucide-react';
import { day } from './api.mjs';
import { ApplicationList, WorkspaceSelector } from './workspace-navigation.jsx';

const pages = [
  { id: 'config', label: 'Agent 配置', icon: Settings2 },
  { id: 'runs', label: '运行记录', icon: History },
];

function groups(sessions) {
  const buckets = new Map();
  const now = Date.now();
  const today = day(now);
  const yesterday = day(now - 86400000);
  for (const item of sessions) {
    const stamp = day(item.updatedAt);
    const label = stamp === today ? '今天' : stamp === yesterday ? '昨天' : '更早';
    if (!buckets.has(label)) buckets.set(label, []);
    buckets.get(label).push(item);
  }
  return [...buckets];
}

function ConversationSidebar({ sessions, session, page, onRoute, onSelect, onNew, onDelete, busy, collapsed, onToggle, mobileOpen, workspace }) {
  const [closedGroups, setClosedGroups] = useState({});
  return <aside className={`sidebar${mobileOpen ? ' mobile-open' : ''}`} aria-label="会话导航">
    <div className="brand-row">
      {!collapsed && <button type="button" className="brand" onClick={() => onRoute('chat')}><span className="brand-icon"><Boxes size={19}/></span>Noco AI Builder</button>}
      <button type="button" className="icon-button sidebar-toggle" onClick={onToggle} aria-label={collapsed ? '展开边栏' : '折叠边栏'}>
        {collapsed ? <PanelLeftOpen size={18}/> : <PanelLeftClose size={18}/>}
      </button>
    </div>
    <div className="sidebar-top">
      {!collapsed && <WorkspaceSelector {...workspace} session={session} busy={busy || session?.running}/>}
      <button className="new-chat" type="button" onClick={onNew} disabled={busy} title="新建会话"><Plus size={17}/>{!collapsed && '新建会话'}</button>
    </div>
    {!collapsed && <div className="sidebar-scroll">
      <ApplicationList key={`${session?.id}:${session?.workspaceId}`} session={session} configured={workspace.configured} revision={workspace.revision}/>
      <nav className="conversation-list" aria-label="历史会话">
        <h2 className="history-heading">历史会话</h2>
        {groups(sessions).map(([label, items], index) => <div className="conversation-group" key={label}>
          <h3><button type="button" className="sidebar-disclosure" aria-expanded={!closedGroups[label]} aria-controls={`session-group-${index}`}
            onClick={() => setClosedGroups(groups => ({ ...groups, [label]: !groups[label] }))}>
            <ChevronDown size={13}/><span>{label}</span><small>{items.length}</small>
          </button></h3>
          <div id={`session-group-${index}`} hidden={closedGroups[label]}>
            {items.map(item => {
              const selected = item.id === session?.id;
              return <div className={`conversation-item${selected ? ' selected' : ''}`} key={item.id}>
                <button type="button" className="conversation" title={item.title || '新会话'}
                  aria-current={selected ? 'true' : undefined} disabled={busy && !selected}
                  onClick={() => onSelect(item.id)}><MessageSquare size={15}/><span>{item.title || '新会话'}</span></button>
                <details className="conversation-actions" onToggle={event => {
                  const menu = event.currentTarget;
                  if (!menu.open) return;
                  for (const other of menu.closest('nav').querySelectorAll('.conversation-actions[open]')) {
                    if (other !== menu) other.open = false;
                  }
                }} onKeyDown={event => {
                  if (event.key === 'Escape') event.currentTarget.open = false;
                }}>
                  <summary title="更多操作" aria-label={`${item.title || '新会话'}更多操作`}><Ellipsis size={17}/></summary>
                  <div className="conversation-menu">
                    <button type="button" disabled={item.running || (busy && selected)} onClick={event => {
                      event.currentTarget.closest('details').open = false;
                      onDelete(item);
                    }}><Trash2 size={15}/>删除会话</button>
                    {(item.running || (busy && selected)) && <small>运行结束后可删除</small>}
                  </div>
                </details>
              </div>;
            })}
          </div>
        </div>)}
      </nav>
    </div>}
    <nav className="sidebar-bottom" aria-label="主导航">
      {pages.map(({ id, label, icon: Icon }) => <button type="button" key={id} title={label}
        className={page === id ? 'selected' : ''} aria-current={page === id ? 'page' : undefined} onClick={() => onRoute(id)}>
        <Icon size={17}/>{!collapsed && label}</button>)}
    </nav>
  </aside>;
}

export function AppShell({ children, ...props }) {
  const [collapsed, setCollapsed] = useState(localStorage.getItem('noco.sidebar.collapsed') === 'true');
  const [mobileOpen, setMobileOpen] = useState(false);
  const withClose = action => (...args) => { setMobileOpen(false); action(...args); };
  function toggleSidebar() {
    if (window.matchMedia('(max-width: 740px)').matches) { setMobileOpen(false); return; }
    setCollapsed(!collapsed);
    localStorage.setItem('noco.sidebar.collapsed', String(!collapsed));
  }
  return <div className={`app-shell${collapsed ? ' collapsed' : ''}`}>
    <button type="button" className="mobile-menu icon-button" aria-label="打开会话导航" onClick={() => {
      setMobileOpen(true);
      setCollapsed(false);
    }}><Menu size={19}/></button>
    {mobileOpen && <button className="mobile-overlay" aria-label="关闭会话导航" onClick={() => setMobileOpen(false)}/>}
    <ConversationSidebar {...props} collapsed={collapsed} mobileOpen={mobileOpen} onToggle={toggleSidebar}
      onRoute={withClose(props.onRoute)} onNew={withClose(props.onNew)} onSelect={withClose(props.onSelect)}
      onDelete={withClose(props.onDelete)}/>
    <main className="main-surface">{children}</main>
  </div>;
}
