import { useState } from 'react';
import { ChevronRight, ExternalLink, Workflow } from 'lucide-react';
import { api, collectCalls, date, duration, labels, number } from './api.mjs';
import { Badge, Busy, DetailFields, Drawer, JSONSection, Notice } from './components.jsx';

export function CallList({ calls, onSelect, pending = false }) {
  if (!calls.length) return <p className="quiet call-empty">{pending ? '等待工具调用' : '本轮没有工具调用记录。'}</p>;
  return <ol className="call-list">{calls.map(call =>
    <li key={call.key}><button type="button" className="call-row" onClick={() => onSelect(call)}>
      <Workflow size={16}/><span className="call-name"><code>{call.name}</code>{call.scope && <small>服务端归属核验</small>}</span>
      <Badge status={call.status}/><span className="quiet time">{duration(call.ms)}</span><ChevronRight size={15}/>
    </button></li>)}</ol>;
}

export function ToolExecutionGroup({ turn, onTool, onRun }) {
  const [saved, setSaved] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const events = turn.events ?? saved?.events;
  const calls = events ? collectCalls(events, turn.status) : null;
  const count = calls?.length ?? turn.toolCalls;
  const warning = calls?.some(call => !['ok', 'running'].includes(call.status)) || turn.toolErrors || turn.error;
  async function load(event) {
    if (!event.currentTarget.open || events || !turn.id || loading) return;
    setLoading(true);
    setError('');
    try { setSaved(await api(`/api/runs/${turn.id}`)); }
    catch (error) { setError(error.message); }
    finally { setLoading(false); }
  }
  return <details className="execution" onToggle={load}>
    <summary><ChevronRight size={15}/><Workflow size={15}/><strong>执行记录</strong><Badge status={turn.status}/>
      <span className="quiet">{count == null ? '调用次数不可用' : `${number(count)} 次工具调用`}</span>
      {turn.elapsedMs != null && <span className="quiet">{duration(turn.elapsedMs)}</span>}
      {warning && <span className="execution-warning">有异常</span>}
    </summary>
    <div className="execution-body">
      {loading ? <Busy/> : <CallList calls={calls ?? []} onSelect={call => onTool(call, undefined, turn.id)}
        pending={turn.status === 'running'}/>}
      <Notice>{error}</Notice>
      {turn.id && <button type="button" className="text-button" onClick={() => onRun(turn.id)}>查看完整运行 <ExternalLink size={13}/></button>}
    </div>
  </details>;
}

export function ToolDetailDrawer({ call, onClose, onBack }) {
  return <Drawer title={call.name} subtitle={call.scope ? '服务端归属核验' : call.id ?? '工具调用'} onClose={onClose}
    actions={onBack && <button type="button" onClick={onBack}>返回运行详情</button>}>
    <DetailFields entries={[
      ['发起方',call.source],['发现方式',call.discoverySource],['处理位置',call.stage],['状态', <Badge status={call.status}/>],
      ['开始时间', date(call.startedAt)], ['结束时间', date(call.finishedAt)], ['单次耗时', duration(call.ms)],
      ['远端请求', call.sent == null ? undefined : call.sent ? '已发出' : '未发出'],
      ...(call.retry != null ? [['重试', String(call.retry)]] : []),
      ...(call.writeOutcome ? [['写入结果', call.writeOutcome === 'unknown' ? '未知' : call.writeOutcome]] : []),
    ]}/>
    <Notice>{call.error}</Notice>
    <JSONSection title="模型输入参数" value={call.rawArgs ?? call.args} open/><JSONSection title="实际发送参数" value={call.actualArgs}/>
    <JSONSection title="返回结果" value={call.result} open/>
  </Drawer>;
}

export function Timeline({ events }) {
  const stages = events.filter(event => !['delta', 'tool_start', 'tool_end'].includes(event.type));
  return <div className="timeline">{stages.map(({ type, ...fields }, index) =>
    <JSONSection title={`${labels[type] ?? type} · ${date(fields.at)}`} value={fields} key={index}/>)}</div>;
}
