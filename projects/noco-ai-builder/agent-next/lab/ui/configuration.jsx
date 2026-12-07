import { useEffect, useState } from 'react';
import { diffLines } from 'diff';
import { BookOpen, Braces, Check, ChevronRight, Cpu, FileText, GitCompare, Plug, RefreshCw, Search } from 'lucide-react';
import { api, labels, unavailable } from './api.mjs';
import { Badge, Busy, DetailFields, Drawer, Empty, JSONSection, Notice, Tabs } from './components.jsx';

export const configTabs = [
  { id: 'prompt', label: 'Prompt', icon: FileText }, { id: 'skill', label: 'Skill', icon: BookOpen },
  { id: 'tools', label: 'Tools', icon: Plug }, { id: 'model', label: '模型', icon: Cpu },
];

function usePrompt(version, skill = false) {
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');
  useEffect(() => {
    setResult(null);
    setError('');
    if (!version) return;
    const controller = new AbortController();
    api(`/api/context/${encodeURIComponent(version)}?skill=${skill}`, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setResult(value); })
      .catch(failure => { if (!controller.signal.aborted) setError(failure.message); });
    return () => controller.abort();
  }, [version, skill]);
  return { record: result?.prompt.version === version ? result : null, error };
}

function PromptVersionList({ versions, selected, active, choose }) {
  return <nav className="config-list" aria-label="Prompt 版本">
    <h3>已保存版本</h3>
    {versions.map(version => <button type="button" className={version === selected ? 'selected' : ''}
      aria-current={version === selected ? 'true' : undefined} key={version} onClick={() => choose(version)}>
      <FileText size={15}/><span className="mono">{version}</span>
      {version === active && <Badge tone="good">生效</Badge>}
    </button>)}
  </nav>;
}

function PromptDiff({ versions, selected, compare, setCompare, content, onClose }) {
  const { record, error } = usePrompt(compare);
  const chunks = record ? diffLines(record.prompt.content, content, { timeout: 1000 }) : null;
  return <Drawer title="版本差异" subtitle={`${compare} → ${selected}`} onClose={onClose}>
    <label className="field compact-field">基准版本<select value={compare} onChange={event => setCompare(event.target.value)}>
      {versions.filter(version => version !== selected).map(version => <option key={version}>{version}</option>)}
    </select></label>
    <Notice>{error}</Notice>
    {record && chunks ? <pre className="diff" tabIndex={0} aria-label="版本差异内容">
      {chunks.flatMap((chunk, index) => chunk.value.split(/(?<=\n)/).filter(Boolean).map((line, row) =>
        <span key={`${index}-${row}`} className={chunk.added ? 'added' : chunk.removed ? 'removed' : ''}><i aria-hidden="true">{chunk.added ? '+' : chunk.removed ? '−' : ' '}</i>{line}</span>))}
    </pre> : !error && (record ? <Notice>版本差异超出浏览器处理预算。</Notice> : <Busy/>)}
  </Drawer>;
}

const draftKey = version => `noco.prompt-draft.${version}`;
function PromptConfiguration({ app, notify }) {
  const versions = app.config?.versions ?? [];
  const [selected, setSelected] = useState(app.version);
  const viewed = versions.includes(selected) ? selected : app.version;
  const { record, error } = usePrompt(viewed);
  const [drafts, setDrafts] = useState({});
  const [saving, setSaving] = useState(false);
  const [modal, setModal] = useState('');
  const [destination, setDestination] = useState('');
  const [formError, setFormError] = useState('');
  const [compare, setCompare] = useState('');
  const savedDraft = viewed ? localStorage.getItem(draftKey(viewed)) : null;
  const body = drafts[viewed] ?? savedDraft ?? record?.prompt.content ?? '';
  const different = Boolean(record && body !== record.prompt.content);
  function saveDraft() {
    try {
      localStorage.setItem(draftKey(viewed), body);
      setDrafts(current => ({ ...current, [viewed]: body }));
      notify('草稿已保存在此浏览器');
    } catch (error) { notify(error.message, 'error'); }
  }
  async function saveVersion(event) {
    event.preventDefault();
    setSaving(true);
    setFormError('');
    try {
      const saved = await api('/api/prompts', { body: { version: destination.trim(), content: body } });
      app.onVersionSaved(saved.version);
      setSelected(saved.version);
      setModal('');
      notify(`${saved.version} 已保存，可显式启用`);
    } catch (error) { setFormError(error.message); }
    finally { setSaving(false); }
  }
  return <div className="config-split">
    <PromptVersionList versions={versions} selected={viewed} active={app.version} choose={setSelected}/>
    <section className="config-detail">
      <div className="section-heading">
        <div><h2>System Prompt {viewed && <code>{viewed}</code>}</h2>
          <p>{different ? savedDraft === body ? '本地草稿已保存' : '有未保存编辑' : '已保存版本'}</p></div>
        {record?.prompt.ready && viewed !== app.version && <button className="primary" type="button" disabled={app.busy}
          onClick={() => { app.setVersion(viewed); notify(`已启用 ${viewed}`); }}><Check size={15}/>启用已保存版本</button>}
      </div>
      <Notice>{error}</Notice>
      {record ? <>
        <label className="sr-only" htmlFor="prompt-editor">System Prompt Markdown</label>
        <textarea id="prompt-editor" className="prompt-editor mono" value={body} spellCheck={false} maxLength={240000}
          onChange={event => setDrafts(current => ({ ...current, [viewed]: event.target.value }))}/>
        <div className="config-actions">
          <button type="button" disabled={!different} onClick={saveDraft}>保存草稿</button>
          <button type="button" className="primary" disabled={!body.trim()} onClick={() => {
            setDestination(''); setFormError(''); setModal('save');
          }}>另存为新版本</button>
          {versions.some(version => version !== viewed) && <button type="button" onClick={() => {
            setCompare(app.version === viewed ? versions.find(version => version !== viewed) : app.version); setModal('compare');
          }}><GitCompare size={15}/>版本差异</button>}
          {different && <button type="button" className="text-button" onClick={() => {
            localStorage.removeItem(draftKey(viewed));
            setDrafts(current => ({ ...current, [viewed]: undefined }));
          }}>还原编辑</button>}
        </div>
        <p className="quiet hint">草稿不会用于任务。启用和运行均使用已保存版本。</p>
      </> : !error && <Busy/>}
      {app.context && <JSONSection title={`搭建上下文预览 · ${app.version}`} value={app.context.system}/>}
    </section>
    {modal === 'save' && <Drawer title="另存 Prompt 版本" subtitle={`基于 ${viewed}`} onClose={() => setModal('')}>
      <form className="form-stack" onSubmit={saveVersion}>
        <label className="field">新版本名<input autoFocus required placeholder="例如 v1.1" value={destination} onChange={event => setDestination(event.target.value)}/></label>
        <Notice>{formError}</Notice><div className="actions"><button type="submit" className="primary" disabled={saving}>{saving ? '保存中' : '保存新版本'}</button></div>
      </form>
    </Drawer>}
    {modal === 'compare' && record && <PromptDiff versions={versions} selected={viewed} compare={compare}
      setCompare={setCompare} content={record.prompt.content} onClose={() => setModal('')}/>}
  </div>;
}

function SkillConfiguration({ app }) {
  const { record, error } = usePrompt(app.version, true);
  const [file, setFile] = useState('SKILL.md');
  const skill = record?.skill;
  const mode = app.skillMode ?? app.config?.skillMode ?? 'routed';
  return <div className="config-split">
    <div className="config-list"><h3>Skill</h3><div className="list-label selected"><BookOpen size={16}/>Application Builder</div>
      {skill && <><h3>文件</h3>{Object.keys(skill.files).map(path =>
        <button className={file === path ? 'selected' : ''} onClick={() => setFile(path)} key={path} title={path}><FileText size={14}/><span>{path}</span></button>)}</>}
    </div>
    <section className="config-detail">
      <div className="section-heading"><div><h2>Application Builder</h2><p>应用规划、资源搭建与核验</p></div>
        <label className="field compact-field">注入模式<select value={mode} disabled={app.busy || !app.skill}
          onChange={event => app.setSkillMode(event.target.value)}>
          <option value="routed">按轮次切片</option><option value="full">全量注入</option>
        </select></label>
        <label className="check"><input type="checkbox" checked={app.skill} disabled={app.busy || !app.config} onChange={event => app.setSkill(event.target.checked)}/>
          启用 Skill</label>
      </div>
      <Notice>{error}</Notice>
      {skill ? <>
        <DetailFields entries={[
          ['状态', <Badge tone={app.skill ? 'good' : 'neutral'}>{app.skill ? '已启用' : '已关闭'}</Badge>],
          ['注入模式', mode === 'full' ? '全量注入（旧行为，11 份文件）' : '按轮次切片（下方为全量快照，实际按轮次取用）'],
          ['加载方式', app.skill ? (mode === 'full' ? '完整注入 system 消息' : '按流程切片注入 system 消息') : '关闭 · 当前不会注入'],
          ['版本 SHA-256', <code>{skill.revision}</code>],
          ['文件', Object.keys(skill.files).length],
        ]}/>
        <JSONSection key={file} title={file} value={skill.files[file]} open/>
      </> : !error && <Busy/>}
    </section>
  </div>;
}

const accessText = {
  scope_required:'缺少可核验空间', read: '只读', write: '由 MCP 凭证授权',
  create: '由 MCP 凭证授权 · 新建应用', blocked: 'MCP 明确禁用',
};

function ToolsConfiguration({ app, showTool }) {
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const tools = app.mcp?.tools ?? [];
  const audit = app.mcp?.audit;
  const sent = app.mcp?.modelRequest;
  const shown = tools.filter(tool => (filter === 'all' || (filter === 'enabled' ? !['blocked','scope_required'].includes(tool.access) : ['blocked','scope_required'].includes(tool.access))) &&
    tool.name.toLowerCase().includes(query.trim().toLowerCase()));
  return <section className="config-detail full">
    <div className="section-heading"><div><h2>NocoDB MCP</h2><p>默认测试空间 <code>{app.config?.mcp.workspaceId || unavailable}</code></p></div>
      <div className="actions">{app.mcp && <Badge status={app.mcp.status}/>}<button type="button" onClick={app.checkMcp} disabled={app.checking}>
        <RefreshCw size={15} className={app.checking ? 'spin' : ''}/>{app.checking ? '测试中' : '测试连接'}</button></div>
    </div>
    <p>Agent 使用当前 API Token 对应的 MCP 工具目录，并通过 Discovery 按需获取其他工具。每次读写由 MCP 服务校验该 Token 对目标资源的权限。</p>
    <Notice>{app.mcp?.error}</Notice>
    <DetailFields entries={[
      ['MCP Server', app.mcp?.server?.name ?? unavailable],
      ['Discovery 端点工具', audit?.discovered], ['Runtime 直接注册', audit?.direct],
      ['首轮模型可见', audit?.modelInitial], ['明确禁用 / 范围待核验', audit && `${audit.blocked} / ${audit.scopeRequired}`],
      ['最近实际请求的工具数', sent ? `${sent.count} · HTTP ${sent.providerStatus}` : unavailable],
    ]}/>
    <p className="quiet hint">列表展示 Discovery 端点实际枚举的全部工具。首轮模型可见数不含 callTool；当 listTools 返回本类别定义后，callTool 才进入下一次模型请求。最近请求数量还可能包含方案协议工具。</p>
    {sent?.requests && <JSONSection title="本次运行各模型请求的绑定数量" value={sent.requests}/>}
    {sent && <JSONSection title="最近绑定的工具及策略" value={{strategy:sent.strategy,names:sent.names}}/>}
    {audit?.issues?.length > 0 && <Notice>{audit.issues.map(issue => `${issue.name} · ${issue.reason}`).join('\n')}</Notice>}
    <div className="table-toolbar">
      <label className="search"><Search size={16}/><input aria-label="搜索工具" placeholder="搜索工具名称" value={query} onChange={event => setQuery(event.target.value)}/></label>
      <select aria-label="工具状态" value={filter} onChange={event => setFilter(event.target.value)}><option value="all">全部状态</option>
        <option value="enabled">具备执行路径</option><option value="blocked">执行受限</option></select>
      <span className="quiet">{shown.length} / {tools.length} 项</span>
    </div>
    {shown.length ? <div className="table-wrap"><table className="data-table"><thead><tr><th>工具</th><th>说明</th><th>Runtime 状态</th><th>详情</th></tr></thead>
      <tbody>{shown.map(tool => <tr key={tool.name}>
        <td><button className="row-link mono" type="button" onClick={() => showTool(tool)}>{tool.name}</button></td>
        <td className="description">{tool.description?.split('\n')[0] || unavailable}</td>
        <td><Badge tone={tool.access === 'blocked' ? 'neutral' : undefined} status={tool.access}>{accessText[tool.access] ?? unavailable}</Badge></td>
        <td><button className="icon-button" type="button" title="查看参数 Schema" aria-label={`查看 ${tool.name} 的 Schema`} onClick={() => showTool(tool)}><Braces size={17}/></button></td>
      </tr>)}</tbody></table></div>
      : app.checking ? <Busy>正在发现工具</Busy> : <Empty icon={Plug} title={tools.length ? '没有匹配的工具' : '暂无工具目录'}/>}
  </section>;
}

export function ToolSchemaDrawer({ tool, onClose }) {
  return <Drawer title={tool.name} subtitle="NocoDB MCP 工具" onClose={onClose}>
    <Badge status={tool.access} tone={tool.access === 'blocked' ? 'neutral' : undefined}>{accessText[tool.access]}</Badge>
    {tool.description && <p className="tool-description">{tool.description}</p>}
    <JSONSection title="参数 Schema" value={tool.inputSchema} open/>
    {tool.annotations && <JSONSection title="工具注解" value={tool.annotations}/>}
  </Drawer>;
}

function ModelConfiguration({ config }) {
  if (!config) return <Busy/>;
  const { model, limits, runtime } = config;
  const provider = model.baseURL && new URL(model.baseURL).hostname === 'api.deepseek.com' ? 'DeepSeek 官方 API' : 'Chat Completions 兼容接口';
  return <section className="config-detail model-form">
    <div className="section-heading"><div><h2>模型与执行预算</h2><p>由服务端环境变量配置，修改后需重启实验台。</p></div><Badge tone="neutral">只读</Badge></div>
    <div className="form-grid" aria-label="当前模型参数">
      {[['模型供应商', provider], ['Model ID', model.id], ['API Base URL', model.baseURL],
        ['API Key', model.keyConfigured ? '已配置' : '未配置'], ['思考模式', model.thinking === 'disabled' ? '已关闭' : model.thinking],
        ['最大输出 Token', model.maxTokens], ['Temperature', model.temperature ?? '未设置'], ['Top P', model.topP ?? '未设置'],
        ['最大模型调用次数', limits.modelCalls], ['最大 MCP 调用次数', limits.toolCalls],
        ['请求超时（ms）', limits.requestMs], ['总执行时限（ms）', limits.runMs],
      ].map(([label, value]) => <label className="field" key={label}>{label}<input readOnly value={value ?? unavailable}/></label>)}
    </div>
    {config.buildLimits && <JSONSection title="确认搭建的执行预算" value={config.buildLimits}/>}
    <JSONSection title="运行时版本" value={runtime}/>
  </section>;
}

export function ConfigurationPage({ tab, setTab, app, notify, showTool }) {
  return <div className="page-scroll">
    <div className="page">
      <header className="page-title"><div><button className="breadcrumb text-button" onClick={() => app.navigate('chat')}>Playground</button><ChevronRight size={13}/></div>
        <h1>Agent 配置</h1><p>管理后续运行使用的 Prompt、Skill、工具和模型。</p></header>
      <Tabs items={configTabs} value={tab} onChange={setTab} label="Agent 配置分类" panel="configuration-panel"/>
      <div className="tab-content" id="configuration-panel" role="tabpanel" aria-label={configTabs.find(item => item.id === tab)?.label}>
        {app.configError ? <Notice>{app.configError}</Notice> : <>
          {tab === 'prompt' && <PromptConfiguration app={app} notify={notify}/>}
          {tab === 'skill' && <SkillConfiguration app={app}/>}
          {tab === 'tools' && <ToolsConfiguration app={app} showTool={showTool}/>}
          {tab === 'model' && <ModelConfiguration config={app.config}/>}
        </>}
      </div>
    </div>
  </div>;
}
