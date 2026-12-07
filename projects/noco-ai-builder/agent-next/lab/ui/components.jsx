import { Children, useEffect, useId, useRef, useState } from 'react';
import { AlertCircle, Check, ChevronRight, Copy, LoaderCircle, X } from 'lucide-react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { labels, unavailable } from './api.mjs';

const good = new Set(['completed', 'ok', 'connected', 'read']);
const bad = new Set(['failed', 'timeout', 'tool_error', 'transport_error', 'error']);
const warn = new Set(['blocked', 'budget_exceeded', 'stalled', 'interrupted', 'stopped', 'create', 'build']);

export function Badge({ status, children, tone }) {
  const variant = tone ?? (good.has(status) ? 'good' : bad.has(status) ? 'bad' : warn.has(status) ? 'warn' : status === 'running' ? 'live' : 'neutral');
  return <span className={`badge ${variant}`}><i aria-hidden="true"/>{children ?? labels[status] ?? status ?? unavailable}</span>;
}

export function Busy({ children = '载入中' }) {
  return <span className="busy" role="status"><LoaderCircle size={15} className="spin"/>{children}</span>;
}

export function Notice({ children, tone = 'error' }) {
  if (!children) return null;
  return <div className={`notice ${tone}`} role={tone === 'error' ? 'alert' : undefined}><AlertCircle size={16}/><div>{children}</div></div>;
}

export function Empty({ icon: Icon, title, children }) {
  return <div className="empty">{Icon && <Icon size={23}/>}<strong>{title}</strong>{children && <p>{children}</p>}</div>;
}

export function Tabs({ items, value, onChange, label, panel }) {
  const group = useId();
  function keyDown(event, index) {
    const step = { ArrowLeft: -1, ArrowRight: 1 }[event.key];
    if (!step && event.key !== 'Home' && event.key !== 'End') return;
    event.preventDefault();
    const next = step ? (index + step + items.length) % items.length : event.key === 'Home' ? 0 : items.length - 1;
    onChange(items[next].id);
    document.getElementById(`${group}-${items[next].id}`)?.focus();
  }
  return <div className="tabs" role="tablist" aria-label={label}>
    {items.map(({ id, label, icon: Icon }, index) =>
      <button key={id} id={`${group}-${id}`} type="button" role="tab" aria-selected={value === id} tabIndex={value === id ? 0 : -1}
        aria-controls={panel} onClick={() => onChange(id)} onKeyDown={event => keyDown(event, index)}>
        {Icon && <Icon size={15}/>} {label}
      </button>)}
  </div>;
}

function Overlay({ title, subtitle, onClose, actions, children, centered = false }) {
  const dialog = useRef(null);
  const close = useRef(onClose);
  const titleId = useId();
  close.current = onClose;
  useEffect(() => {
    const node = dialog.current;
    node.showModal();
    return () => node.close();
  }, []);
  return <dialog ref={dialog} className={centered ? 'modal' : 'drawer'} aria-labelledby={titleId}
    onCancel={event => { event.preventDefault(); close.current(); }}
    onClick={event => {
      if (event.target !== event.currentTarget) return;
      const box = event.currentTarget.getBoundingClientRect();
      if (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom) close.current();
    }}>
    <div className="drawer-shell">
      <header className="drawer-header">
        <div><h2 id={titleId}>{title}</h2>{subtitle && <p>{subtitle}</p>}</div>
        <div className="actions">{actions}<button className="icon-button" type="button" aria-label="关闭详情" onClick={onClose}><X size={19}/></button></div>
      </header>
      <div className="drawer-content">{children}</div>
    </div>
  </dialog>;
}

export function Drawer(props) { return <Overlay {...props}/>; }
export function Dialog(props) { return <Overlay {...props} centered/>; }

export function CopyButton({ value, label = '复制' }) {
  const [state, setState] = useState('');
  useEffect(() => {
    if (!state) return;
    const id = setTimeout(() => setState(''), 1800);
    return () => clearTimeout(id);
  }, [state]);
  return <button className="copy-button" type="button" onClick={async () => {
    try { await navigator.clipboard.writeText(value); setState('已复制'); }
    catch { setState('复制失败'); }
  }} aria-label={label}>
    {state === '已复制' ? <Check size={14}/> : <Copy size={14}/>} <span aria-live="polite">{state || label}</span>
  </button>;
}

export function JSONSection({ title, value, open = false }) {
  if (value === undefined) return <div className="data-unavailable"><strong>{title}</strong><span>{unavailable}</span></div>;
  const text = typeof value === 'string' ? value : JSON.stringify(value, null, 2);
  return <details className="disclosure" open={open || undefined}>
    <summary><ChevronRight size={15}/><strong>{title}</strong></summary>
    <div className="code-frame">
      <div className="code-toolbar"><span>{typeof value === 'string' ? 'TEXT' : 'JSON'}</span><CopyButton value={text}/></div>
      <pre tabIndex={0}>{text}</pre>
    </div>
  </details>;
}

function CodeBlock({ children }) {
  const code = Children.toArray(children)[0];
  const text = String(code?.props?.children ?? '').replace(/\n$/, '');
  const language = code?.props?.className?.replace(/^language-/, '') || '代码';
  return <div className="code-frame"><div className="code-toolbar"><span>{language}</span><CopyButton value={text} label="复制代码"/></div>
    <pre tabIndex={0}>{children}</pre></div>;
}

const markdownComponents = {
  pre: CodeBlock,
  table: ({ node, ...props }) => <div className="markdown-table" tabIndex={0}><table {...props}/></div>,
  a: ({ node, ...props }) => <a {...props} target="_blank" rel="noopener noreferrer"/>,
  img: ({ alt }) => alt ? <span>{alt}</span> : null,
};
const plugins = [remarkGfm];

export function MarkdownBody({ content }) {
  return <div className="markdown"><Markdown remarkPlugins={plugins} skipHtml components={markdownComponents}>{content}</Markdown></div>;
}

export function DetailFields({ entries }) {
  return <dl className="detail-fields">{entries.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value ?? unavailable}</dd></div>)}</dl>;
}
