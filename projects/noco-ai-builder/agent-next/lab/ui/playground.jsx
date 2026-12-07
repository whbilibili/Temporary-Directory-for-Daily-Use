import { useLayoutEffect, useRef } from 'react';
import { ArrowDown, ArrowRight, ArrowUp, Boxes, Briefcase, FileText, ListChecks, Network, Plug, Square } from 'lucide-react';
import { Badge, Busy, MarkdownBody, Notice } from './components.jsx';
import { PlanCard } from './plans.jsx';
import { ConfirmationsCard, ClarificationCard } from './decisions.jsx';
import { ToolExecutionGroup } from './trace.jsx';

const examples = [
  { icon: Briefcase, title: '搭建 CRM 客户管理系统', intent: '管理客户、商机和跟进记录' },
  { icon: ListChecks, title: '创建项目管理应用', intent: '整理项目、任务和进度' },
  { icon: Network, title: '检查当前应用结构', intent: '了解已有表和字段关系' },
  { icon: FileText, title: '为已有应用增加合同管理模块', intent: '规划合同及续约跟踪' },
];

function ChatHeader({ config, version, skill, mcp, checking, session, workspaceTitle, onConfig }) {
  return <header className="chat-header">
    <div className="chat-header-title"><h1>Application Builder</h1>
      {session?.workspaceId && <span className="workspace-label" title={session.workspaceId}>工作空间 {workspaceTitle(session.workspaceId)}</span>}
    </div>
    <div className="live-config" aria-label="当前运行配置">
      <button title="当前模型" onClick={() => onConfig('model')}><span>模型</span><code>{config?.model.id ?? '载入中'}</code></button>
      <button title="当前 Prompt 版本" onClick={() => onConfig('prompt')}><span>Prompt</span><code>{version || '—'}</code></button>
      <button title="Skill 状态" onClick={() => onConfig('skill')}><span>Skill</span><strong>{config ? skill ? '已启用' : '已关闭' : '—'}</strong></button>
      <button title="MCP 连接状态" onClick={() => onConfig('tools')}><Plug size={14}/><span>MCP</span>
        {mcp ? <Badge status={mcp.status}/> : <strong>{checking ? '检查中' : '待检查'}</strong>}
        {mcp?.audit && <strong>{mcp.audit.direct} 个直连工具</strong>}</button>
    </div>
  </header>;
}

function Welcome({ onExample }) {
  return <div className="welcome">
    <div className="welcome-icon"><Boxes size={27} strokeWidth={1.65}/></div>
    <h2>今天想搭建什么？</h2>
    <p>描述你的业务需求，或从检查已有应用开始。</p>
    <div className="examples">{examples.map(({ icon: Icon, title, intent }) =>
      <button type="button" onClick={() => onExample(title)} key={title}>
        <span className="example-icon"><Icon size={17}/></span>
        <span><strong>{title}</strong><small>{intent}</small></span><ArrowRight size={14} className="example-arrow"/>
      </button>)}</div>
  </div>;
}

function ChatMessage({ turn, onTool, onRun, onPlan, previousWorkspace, isLatest, onConfirmOperations, onCancelOperations, onAnswerClarification, onSkipClarification, busy }) {
  return <article className="chat-turn">
    {previousWorkspace && <p className="turn-workspace">工作空间 {previousWorkspace}</p>}
    <div className="user-message"><span className="sr-only">你</span><div>{turn.input}</div></div>
    <div className="agent-message">
      <div className="assistant-icon"><Boxes size={16}/></div>
      <div className="assistant-content">
        <div className="assistant-name">Application Builder</div>
        <ToolExecutionGroup turn={turn} onTool={onTool} onRun={onRun}/>
        {turn.answer ? <MarkdownBody content={turn.answer}/> :
          turn.status === 'running' ? <Busy>等待回复</Busy> : !turn.error && <p className="quiet">本轮未返回文本。</p>}
        {(turn.plans ?? turn.events?.filter(e=>e.type==='plan_proposed').map(e=>e.item) ?? []).map(item=><PlanCard key={item.id} item={item} onOpen={onPlan}/>)}
        {isLatest && <ConfirmationsCard confirmations={turn.pendingConfirmations} busy={busy}
          onConfirm={()=>onConfirmOperations(turn.pendingConfirmations)} onCancel={onCancelOperations}/>}
        {isLatest && (turn.clarifications ?? []).map(item => <ClarificationCard key={item.summary ?? item.questions?.[0]?.key} item={item}
          busy={busy} onAnswer={onAnswerClarification} onSkip={onSkipClarification}/>)}
        {turn.verification && <details className="disclosure"><summary>方案回读 · {{verified:'已核实',partial:'部分符合',unverified:'待核实'}[turn.verification.status]}</summary>
          <p>{turn.verification.error}</p>{turn.verification.checks.map((c,i)=><div key={i}>{c.match?'✓':'待核对'} · {c.name}</div>)}
          {turn.verification.url && <a href={turn.verification.url} rel="noreferrer" target="_blank">打开应用</a>}</details>}
        <Notice>{turn.error}</Notice>
      </div>
    </div>
  </article>;
}

function ChatComposer({ input, setInput, inputRef, busy, session, canSend, onSend, onStop, active, stopping, error, blockedHint }) {
  const composing = useRef(false);
  function keyDown(event) {
    if (event.key !== 'Enter' || event.shiftKey || composing.current || event.nativeEvent.isComposing || event.keyCode === 229) return;
    event.preventDefault();
    if (canSend) onSend();
  }
  return <div className="composer-dock">
    <div className="chat-width">
      <Notice>{error}</Notice>
      <form className="composer" onSubmit={event => { event.preventDefault(); if (canSend) onSend(); }}>
        <textarea ref={inputRef} aria-label="实验任务" placeholder="描述你想完成的任务…" rows={2} maxLength={30000}
          value={input} disabled={busy || !session} onChange={event => setInput(event.target.value)}
          onCompositionStart={() => { composing.current = true; }} onCompositionEnd={() => { composing.current = false; }} onKeyDown={keyDown}/>
        <div className="composer-actions">
          <div className="composer-options">
          </div>
          {busy ? <button type="button" className="stop-button" aria-label="停止任务" title="停止任务" disabled={!active || stopping} onClick={onStop}>
            <Square size={15} fill="currentColor"/><span>{stopping ? '停止中' : '停止'}</span></button> :
            <button type="submit" className="send-button" aria-label="发送任务" title="发送任务" disabled={!canSend}><ArrowUp size={19}/></button>}
        </div>
      </form>
      <div className="composer-hint">{blockedHint || 'Enter 发送 · Shift + Enter 换行'}</div>
    </div>
  </div>;
}

export function Playground({ state, onConfig, onRun, onTool }) {
  const transcript = useRef(null);
  const inputRef = useRef(null);
  const pinned = useRef(true);
  const previousSession = useRef(null);
  const { session, turns, input, setInput, openingSession } = state;
  const last = turns.at(-1);
  useLayoutEffect(() => {
    const node = transcript.current;
    if (!node) return;
    const observer = new ResizeObserver(() => { if (pinned.current) node.scrollTop = node.scrollHeight; });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);
  useLayoutEffect(() => {
    const node = transcript.current;
    if (!node) return;
    if (previousSession.current !== session?.id) {
      previousSession.current = session?.id;
      pinned.current = true;
    }
    if (pinned.current) node.scrollTop = node.scrollHeight;
  }, [session?.id, turns.length, last?.answer, last?.events, last?.status]);
  return <div className="playground">
    <ChatHeader {...state} onConfig={onConfig}/>
    <div className="transcript" ref={transcript} aria-label="对话内容" onScroll={event => {
      const node = event.currentTarget;
      pinned.current = node.scrollHeight - node.scrollTop - node.clientHeight < 72;
      node.dataset.scrolledUp = String(!pinned.current);
    }}>
      {turns.length ? <div className="chat-width turns">{turns.map(turn =>
        <ChatMessage turn={turn} key={turn.key ?? turn.id} onRun={onRun} onTool={onTool} onPlan={state.onPlan}
          isLatest={turn === last} busy={state.busy}
          onConfirmOperations={state.onConfirmOperations} onCancelOperations={state.onCancelOperations}
          onAnswerClarification={state.onAnswerClarification} onSkipClarification={state.onSkipClarification}
          previousWorkspace={turn.workspaceId && turn.workspaceId !== session?.workspaceId ? state.workspaceTitle(turn.workspaceId) : null}/>)}</div>
        : openingSession ? <div className="chat-width initial-loading"><Busy>载入会话</Busy></div>
          : <Welcome onExample={value => { setInput(value); inputRef.current?.focus(); }}/>}
    </div>
    <div className="jump-wrap"><button type="button" className="icon-button jump-bottom" aria-label="滚动到最新消息" onClick={() => {
      const node = transcript.current;
      pinned.current = true;
      node.scrollTop = node.scrollHeight;
      node.dataset.scrolledUp = 'false';
    }}><ArrowDown size={17}/></button></div>
    <ChatComposer {...state} input={input} setInput={setInput} inputRef={inputRef}/>
  </div>;
}
