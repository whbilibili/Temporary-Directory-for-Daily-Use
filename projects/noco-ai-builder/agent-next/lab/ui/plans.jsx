import { useState } from 'react';
import { Boxes } from 'lucide-react';
import { Workspace } from '../../../src/workspace.jsx';
export function PlanCard({item,onOpen}) {
  const {counts:c,plan:p}=item;
  return <button className="plan-card" onClick={()=>onOpen(item)}><span><Boxes size={16}/> 应用搭建方案 · V{item.version}</span>
    <strong>{p.name}</strong><span>{p.description}</span><small>{c.tables} 张表 · {c.fields} 个字段 · {c.relations} 个关联 · {c.records} 条模拟数据</small></button>;
}
export function PlanPanel({item,current,busy,onClose,onConfirm}) {
  const [tab,setTab]=useState('overview');
  const [expanded,setExpanded]=useState(false);
  const latest=current?.id===item.id;
  return <section className={'plan-panel'+(expanded?' expanded':'')} aria-label="方案详情">
    <Workspace plan={item.plan} current={{version:item.version,state:latest && current.confirmation?'approved':'draft'}}
      tab={tab} setTab={setTab} expanded={expanded} onExpand={()=>setExpanded(!expanded)} onHide={onClose}/>
    <footer><div><strong>V{item.version} · {latest ? current.confirmation?'已确认':'待确认':'历史版本'}</strong>
      <small>目标空间 {item.workspaceId}</small></div>
      {item.version>1 && <small>变更部分 {item.changed.join('、')}</small>}
      {latest && <button className="primary" disabled={busy} onClick={()=>onConfirm(current)}>{current.confirmation?'核验并继续搭建':'确认并搭建'}</button>}</footer>
  </section>;
}
