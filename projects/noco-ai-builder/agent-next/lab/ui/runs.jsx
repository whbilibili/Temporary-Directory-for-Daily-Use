import { useEffect, useState } from 'react';
import { ChevronRight, Download, History, Search } from 'lucide-react';
import { api, collectCalls, date, duration, number, unavailable } from './api.mjs';
import { Badge, Busy, DetailFields, Drawer, Empty, JSONSection, MarkdownBody, Notice, Tabs } from './components.jsx';
import { CallList, Timeline } from './trace.jsx';

const detailTabs = [
  { id: 'overview', label: '概览' }, { id: 'conversation', label: '对话记录' },
  { id: 'plans', label: '应用方案' }, { id: 'tools', label: '工具调用' }, { id: 'snapshot', label: '配置快照' },
];

const shortID = id => id ? id.slice(0, 8) : unavailable;
const skillLabel = row => row.skillEnabled == null ? unavailable
  : row.skillEnabled ? `${row.skillRevision?.slice(0, 8) ?? '已启用'}${row.skillPack ? ` · ${row.skillPack}` : ''}`
  : '已关闭';

export function RunsPage({ runs, error, navigate, onRun }) {
  const [query, setQuery] = useState('');
  const filtered = runs?.filter(run => [run.input, run.id, run.modelId, run.promptVersion, run.sessionId]
    .some(value => value?.toLowerCase().includes(query.trim().toLowerCase())));
  return <div className="page-scroll"><div className="page wide">
    <header className="page-title"><div><button className="breadcrumb text-button" onClick={() => navigate('chat')}>Playground</button><ChevronRight size={13}/></div>
      <h1>运行记录</h1><p>查看每次运行的结果、执行轨迹和实际配置快照。</p></header>
    <Notice>{error}</Notice>
    {runs ? <>
      <div className="table-toolbar">
        <label className="search"><Search size={16}/><input aria-label="搜索运行记录" placeholder="搜索任务、模型、版本或 Run ID"
          value={query} onChange={event => setQuery(event.target.value)}/></label>
        <span className="quiet">{filtered.length} 条记录</span>
      </div>
      {filtered.length ? <div className="table-wrap"><table className="data-table run-table">
        <thead><tr><th>任务 / Run ID</th><th>开始时间</th><th>模型</th><th>Prompt</th><th>Skill</th><th>状态</th><th>工具</th><th>耗时</th><th>Token</th></tr></thead>
        <tbody>{filtered.map(run => <tr key={run.id}>
          <td><button type="button" title={run.input} className="row-link run-task" onClick={() => onRun(run.id)}>{run.input}</button>
            <code className="quiet run-id" title={run.id}>{shortID(run.id)}</code></td>
          <td title={run.startedAt}>{date(run.startedAt)}</td><td>{run.modelId ?? unavailable}</td>
          <td>{run.promptVersion ?? unavailable}</td><td title={run.skillRevision}>{skillLabel(run)}</td>
          <td><Badge status={run.status}/></td><td>{number(run.toolCalls)}</td><td>{duration(run.elapsedMs)}</td><td>{number(run.usage?.total)}</td>
        </tr>)}</tbody>
      </table></div> : <Empty icon={History} title={query ? '没有匹配的运行' : '暂无运行记录'}>{!query && '开始一次会话后，运行结果会显示在这里。'}</Empty>}
    </> : !error && <Busy/>}
  </div></div>;
}

function RunConversation({ run }) {
  const messages = run.history?.filter(msg => msg.type === 'human' || (msg.type === 'ai' && !msg.data?.tool_calls?.length)) ?? [];
  const text = message => Array.isArray(message?.data?.content) ? message.data.content.map(part => part.text ?? '').join('') : message?.data?.content;
  return <>
    {messages.length > 0 && <details className="disclosure">
      <summary><ChevronRight size={15}/><strong>本轮继承的会话</strong></summary>
      <div className="dialogue-archive">{messages.map((message, index) => <section key={index}>
        <strong>{message.type === 'human' ? '用户' : '助手'}</strong><MarkdownBody content={text(message) ?? ''}/>
      </section>)}</div>
    </details>}
    <section className="dialogue-entry"><h3>本轮输入</h3><div className="preserve">{run.input}</div></section>
    <section className="dialogue-entry"><h3>本轮回复</h3>{run.answer ? <MarkdownBody content={run.answer}/> : <p className="quiet">{unavailable}</p>}</section>
    <Notice>{run.error}</Notice>
  </>;
}

function Overview({ run }) {
  return <>
    <DetailFields entries={[
      ['Run ID', <code>{run.id}</code>], ['会话 ID', run.sessionId && <code>{run.sessionId}</code>],
      ['状态', <Badge status={run.status}/>], ['开始时间', date(run.startedAt)],
      ['模型', run.model?.id], ['模型调用次数', number(run.modelCalls)], ['总耗时', duration(run.elapsedMs)],
      ['Token 用量', number(run.usage?.total)], ['输入 / 输出 Token', run.usage && `${number(run.usage.input)} / ${number(run.usage.output)}`],
      ['用量已报告次数', number(run.usage?.callsReported)],
    ]}/>
    {run.toolCounts && <JSONSection title="工具发现、业务派发及拦截计数" value={run.toolCounts}/>}
    <Notice>{run.error}</Notice>
    {run.events?.length > 0 && <><h3 className="drawer-section-title">运行事件</h3><Timeline events={run.events}/></>}
  </>;
}

function Snapshot({ run }) {
  const { prompt, skill, runtimeContext } = run.context ?? {};
  return <>
    <DetailFields entries={[
      ['模型', run.model?.id], ['Prompt', prompt?.version], ['Skill', skill?.enabled == null ? unavailable : skill.enabled ? '已启用' : '已关闭'],
      ['Skill 修订', skill?.revision && <code>{skill.revision}</code>], ['工作空间', run.mcp?.workspaceId],
    ]}/>
    <JSONSection title="Model 与执行预算" value={run.model && { model: run.model, limits: run.limits, runtime: run.runtime }}/>
    <JSONSection title="System Prompt 正文" value={prompt?.content}/>
    <JSONSection title="实际 system 消息" value={run.context?.system}/>
    {runtimeContext && <JSONSection title="会话环境" value={runtimeContext}/>}
    {skill && <JSONSection title="Skill 快照" value={skill}/>}
    {run.mcp?.audit && <JSONSection title="工具发现、直接注册和模型实际请求" value={{
      registration: run.mcp.audit, modelRequests: run.mcp.modelRequests,
    }}/>}
    {run.mcp && <JSONSection title="MCP 与开放工具" value={run.mcp}/>}
  </>;
}

export function RunDetailDrawer({ id, initialTab, onClose, onTool }) {
  const [run, setRun] = useState(null);
  const [error, setError] = useState('');
  const [tab, setTab] = useState(initialTab ?? 'overview');
  useEffect(() => {
    const abort = new AbortController();
    api(`/api/runs/${id}`, { signal: abort.signal }).then(setRun)
      .catch(error => { if (!abort.signal.aborted) setError(error.message); });
    return () => abort.abort();
  }, [id]);
  return <Drawer title="运行详情" subtitle={id} onClose={onClose}
    actions={run && <a className="button" href={`/api/runs/${id}?download=1`}><Download size={16}/>导出 JSON</a>}>
    <Notice>{error}</Notice>
    {run ? <>
      <Tabs items={detailTabs} value={tab} onChange={setTab} label="运行详情分类" panel="run-detail-panel"/>
      <div className="detail-tab" id="run-detail-panel" role="tabpanel" aria-label={detailTabs.find(item => item.id === tab)?.label}>
        {tab === 'overview' && <Overview run={run}/>}
        {tab === 'conversation' && <RunConversation run={run}/>}
        {tab === 'plans' && <><JSONSection title="本轮提交版本" value={run.plans ?? []}/><JSONSection title="已确认方案" value={run.confirmed ?? null}/></>}
        {tab === 'tools' && <CallList calls={collectCalls(run.events, run.status)} onSelect={call => onTool(call, id)}/>}
        {tab === 'snapshot' && <Snapshot run={run}/>}
      </div>
    </> : !error && <Busy/>}
  </Drawer>;
}
