import { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { AlertCircle, Check } from 'lucide-react';
import { api, collectCalls, streamTurn } from './api.mjs';
import { AppShell } from './shell.jsx';
import { PlanPanel } from './plans.jsx';
import { Playground } from './playground.jsx';
import { ConfigurationPage, configTabs, ToolSchemaDrawer } from './configuration.jsx';
import { RunsPage, RunDetailDrawer } from './runs.jsx';
import { ToolDetailDrawer } from './trace.jsx';
import { Dialog, Notice } from './components.jsx';
import './style.css';

function readRoute() {
  const query = new URLSearchParams(window.location.search);
  const page = query.get('page');
  const tab = query.get('tab');
  return {
    page: ['config', 'runs'].includes(page) ? page : 'chat',
    tab: configTabs.some(item => item.id === tab) ? tab : 'prompt',
    sessionId: query.get('session'),
  };
}

function writeRoute(route, replace = false) {
  const url = new URL(window.location.href);
  for (const [name, value] of [['page', route.page === 'chat' ? '' : route.page],
    ['tab', route.page === 'config' ? route.tab : ''], ['session', route.sessionId]]) {
    if (value) url.searchParams.set(name, value);
    else url.searchParams.delete(name);
  }
  if (url.href !== window.location.href) window.history[replace ? 'replaceState' : 'pushState'](null, '', url);
}

function App() {
  const [route, setRoute] = useState(readRoute);
  const [config, setConfig] = useState(null);
  const [configError, setConfigError] = useState('');
  const [version, setVersion] = useState('');
  const [planPanel,setPlanPanel]=useState(null);
  const [skill, setSkill] = useState(false);
  const [skillMode, setSkillMode] = useState('routed');
  const [context, setContext] = useState(null);
  const [contextError, setContextError] = useState('');
  const [mcp, setMcp] = useState(null);
  const [checking, setChecking] = useState(false);
  const [session, setSession] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [workspaces, setWorkspaces] = useState([]);
  const [workspaceError, setWorkspaceError] = useState('');
  const [loadingWorkspaces, setLoadingWorkspaces] = useState(true);
  const [workspaceRefresh, setWorkspaceRefresh] = useState(0);
  const [catalogRevision, setCatalogRevision] = useState(0);
  const [changingWorkspace, setChangingWorkspace] = useState(false);
  const [runs, setRuns] = useState(null);
  const [runError, setRunError] = useState('');
  const [input, setInput] = useState('');
  const [busy, setBusy] = useState(false);
  const [openingSession, setOpeningSession] = useState(true);
  const [stopping, setStopping] = useState(false);
  const [live, setLive] = useState(null);
  const [error, setError] = useState('');
  const [drawer, setDrawer] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState('');
  const [toast, setToast] = useState(null);
  const routeRef = useRef(route);
  const sending = useRef(false);
  const checkingMcp = useRef(false);
  const sessionRequest = useRef(0);
  const rebinding = useRef(false);

  function notify(text, type = 'success') { setToast({ text, type }); }

  useEffect(() => {
    if (!toast) return;
    const timeout = setTimeout(() => setToast(null), 3000);
    return () => clearTimeout(timeout);
  }, [toast]);

  function move(next, replace = false) {
    routeRef.current = next;
    setRoute(next);
    writeRoute(next, replace);
  }

  function navigate(page, tab = 'prompt') {
    move({ ...routeRef.current, page, tab });
  }

  async function refreshRuns() {
    try { setRuns(await api('/api/runs')); setRunError(''); }
    catch (error) { setRunError(error.message); }
  }

  async function refreshSessions() {
    try {
      const current = await api('/api/sessions');
      setSessions(current);
      return current;
    }
    catch (error) { notify(error.message, 'error'); }
  }

  async function deleteConversation() {
    if (!deleteTarget || deleting) return;
    setDeleting(true);
    setDeleteError('');
    const id = deleteTarget.id;
    try {
      await api(`/api/sessions/${id}`, { method: 'DELETE', body: {} });
      const previous = sessions.filter(item => item.id !== id);
      setSessions(previous);
      setDeleteTarget(null);
      notify('会话已删除');
      const remaining = await refreshSessions() ?? previous;
      if (routeRef.current.sessionId === id) await openSession(remaining[0]?.id);
    } catch (error) {
      setDeleteError(error.message);
    } finally {
      setDeleting(false);
    }
  }

  async function checkMcp() {
    if (checkingMcp.current) return;
    checkingMcp.current = true;
    setChecking(true);
    try { setMcp(await api('/api/mcp')); }
    catch (error) { setMcp({ status: 'failed', error: error.message }); }
    finally { checkingMcp.current = false; setChecking(false); }
  }

  useEffect(() => {
    if (route.page === 'config' && route.tab === 'tools') void checkMcp();
  }, [route.page, route.tab]);

  async function openSession(id, { initial = false, workspaceId } = {}) {
    if (sending.current || rebinding.current) return;
    const request = ++sessionRequest.current;
    setOpeningSession(true);
    try {
      let current;
      if (id) {
        try { current = await api(`/api/sessions/${encodeURIComponent(id)}`); }
        catch (error) { if (error.status !== 404) throw error; }
      }
      current ??= await api('/api/sessions', { body: { workspaceId } });
      if (request !== sessionRequest.current) return;
      setSession(current);
      setPlanPanel(null);
      setLive(null);
      setInput('');
      setError('');
      move({ ...routeRef.current, sessionId: current.id, page: initial ? routeRef.current.page : 'chat' }, initial);
      void refreshSessions();
    } catch (error) {
      if (request === sessionRequest.current) setError(error.message);
    } finally {
      if (request === sessionRequest.current) setOpeningSession(false);
    }
  }

  async function changeWorkspace(workspaceId) {
    if (!session || workspaceId === session.workspaceId || session.running || openingSession || sending.current || rebinding.current) return;
    rebinding.current = true;
    setChangingWorkspace(true);
    try {
      const next = await api(`/api/sessions/${session.id}`, { method: 'PATCH', body: { workspaceId } });
      setSession(next);
      setPlanPanel(null);
      setLive(null);
      setError('');
    } catch (error) {
      notify(error.message, 'error');
    } finally {
      rebinding.current = false;
      setChangingWorkspace(false);
    }
  }

  useEffect(() => {
    api('/api/config').then(value => {
      const savedVersion = localStorage.getItem('noco.prompt.version');
      const savedSkill = localStorage.getItem('noco.skill.enabled');
      const savedMode = localStorage.getItem('noco.skill.mode');
      setConfig(value);
      setVersion(value.versions.includes(savedVersion) ? savedVersion : value.promptVersion);
      setSkill(savedSkill === null ? value.skillEnabled : savedSkill === 'true');
      setSkillMode(savedMode === 'full' || savedMode === 'routed' ? savedMode : value.skillMode ?? 'routed');
    }).catch(error => { setConfigError(error.message); setError(error.message); });
    void refreshRuns();
    void openSession(routeRef.current.sessionId, { initial: true });
    function pop() {
      const next = readRoute();
      const current = routeRef.current;
      if (next.sessionId !== current.sessionId) {
        if (sending.current || rebinding.current) move({ ...next, sessionId: current.sessionId }, true);
        else { routeRef.current = next; setRoute(next); void openSession(next.sessionId, { initial: true }); }
      } else {
        routeRef.current = next;
        setRoute(next);
      }
    }
    window.addEventListener('popstate', pop);
    return () => window.removeEventListener('popstate', pop);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoadingWorkspaces(true);
    setWorkspaceError('');
    api('/api/workspaces', { signal: controller.signal }).then(items => {
      if (!controller.signal.aborted) setWorkspaces(items);
    }).catch(error => {
      if (!controller.signal.aborted) setWorkspaceError(error.message);
    }).finally(() => {
      if (!controller.signal.aborted) setLoadingWorkspaces(false);
    });
    return () => controller.abort();
  }, [workspaceRefresh]);

  useEffect(() => {
    if (!version || !session) return;
    const controller = new AbortController();
    setContext(null);
    setContextError('');
    const query = new URLSearchParams({ skill: String(skill && route.page === 'config'), session: session.id });
    api(`/api/context/${encodeURIComponent(version)}?${query}`, { signal: controller.signal })
      .then(value => { if (!controller.signal.aborted) setContext(value); })
      .catch(error => { if (!controller.signal.aborted) setContextError(error.message); });
    return () => controller.abort();
  }, [version, skill, session?.id, session?.workspaceId, route.page]);

  const validContext = context?.prompt.version === version && context.skill.enabled === (skill && route.page === 'config') &&
    (context.runtimeContext?.workspaceId ?? '') === session?.workspaceId;
  const unavailableContext = !validContext || !context?.prompt.ready;
  const blockedHint = session?.running ? '此会话有运行在进行中。可从运行记录查看状态。' : !config?.model.keyConfigured ?
    '请配置服务端模型 API Key。' : contextError || (unavailableContext ? '等待可用的 Prompt 版本。' : '');
  const canSend = Boolean(!busy && !openingSession && !changingWorkspace && session && !session.running && !blockedHint &&
    input.trim());

  async function send(plan, { confirmations, input: overrideInput } = {}) {
    if (sending.current || rebinding.current) return;
    const task = plan ? `${plan.confirmation?'继续核验并完成':'确认并搭建'} V${plan.version}「${plan.plan.name}」。请按已确认方案执行并回读核实。` : (overrideInput ?? input).trim();
    const baseReady = !busy && !openingSession && !changingWorkspace && session && !session.running && !blockedHint;
    if (plan ? !baseReady : overrideInput ? !baseReady : !(baseReady && input.trim())) return;
    sending.current = true;
    setBusy(true);
    setError('');
    const id = session.id;
    const update = fields => setLive(current => current ? { ...current, ...(typeof fields === 'function' ? fields(current) : fields) } : current);
    setLive({ key: crypto.randomUUID(), workspaceId: session.workspaceId, input: task, status: 'running', answer: '', events: [] });
    if (!plan && !overrideInput) setInput('');
    let runId;
    let ended = false;
    let requestProof;
    let mayHaveChangedCatalog = false;
    try {
      await streamTurn(id, { input: task, version, skillEnabled: skill, skillMode, workspaceId: session.workspaceId,
        ...(plan ? { [plan.confirmation ? 'resume' : 'confirmation']: { id: plan.id, version: plan.version, workspaceId: plan.workspaceId } } : {}),
        ...(confirmations?.length ? { confirmations } : {}),
      }, event => {
        if (event.type === 'plan_proposed') {
          setSession(current=>({...current,currentPlan:event.item}));
          setPlanPanel(current=>current?event.item:null);
        }
        if (event.type === 'delta') { update(current => ({ answer: current.answer + event.text })); return; }
        if (event.type === 'tool_dispatch' && event.write) mayHaveChangedCatalog = true;
        if (event.type === 'model_request') requestProof = event;
        if (event.type === 'model_response' && requestProof?.step === event.step) {
          const latest = { ...requestProof, runId, providerStatus: event.providerStatus };
          setMcp(current => current?.audit ? {...current,modelRequest:{...latest,requests:[
            ...(current.modelRequest?.runId===runId ? current.modelRequest.requests??[] : []),
            {step:latest.step,count:latest.count,mcpCount:latest.mcpCount,providerStatus:latest.providerStatus},
          ]}} : current);
        }
        if (event.type === 'run_start') {
          runId = event.id;
          update(current => ({ id: event.id, startedAt: event.at, events: [...current.events, event] }));
        } else if (event.type === 'run_end') {
          ended = true;
          update(current => ({ ...event, answer: event.answer || current.answer, events: [...current.events, event] }));
        } else {
          update(current => ({ events: [...current.events, event] }));
        }
      });
      if (!ended) throw Error('执行流已断开，请查看运行记录。');
    } catch (error) {
      if (runId) update({ status: 'failed', error: error.message });
      else {
        setLive(null);
        setInput(task);
        setError(error.message);
      }
    } finally {
      if (runId) {
        try {
          const saved = await api(`/api/sessions/${id}`);
          // Preserve the live transcript and open disclosures until the operator leaves the session.
          setSession(current => ({ ...saved,
            turns: (saved.turns ?? []).map(turn => current.turns?.find(old => old.id === turn.id && old.events) ?? turn)
              .filter(turn => turn.id !== runId),
          }));
        } catch (error) { setError(error.message); }
        void refreshRuns();
        void refreshSessions();
        if (mayHaveChangedCatalog) setCatalogRevision(value => value + 1);
      }
      sending.current = false;
      setStopping(false);
      setBusy(false);
    }
  }

  // A second send commits the previous live turn before rendering a new one.
  function sendFromComposer(plan) {
    if ((!plan && !canSend) || sending.current || rebinding.current) return;
    if (live?.id) setSession(current => ({ ...current, turns: [...(current.turns ?? []), live] }));
    void send(plan);
  }

  async function stop() {
    if (!live?.id) return;
    setStopping(true);
    try { await api(`/api/runs/${live.id}/stop`, { body: {} }); }
    catch (error) { setError(error.message); setStopping(false); }
  }

  function confirmOperations(confirmations) {
    void send(null, { confirmations: (confirmations ?? []).map(item => ({ id: item.id })), input: '确认执行删除操作。' });
  }
  function cancelOperations() {
    void send(null, { input: '取消删除操作，不要改动任何资源，继续之前的目标。' });
  }
  function answerClarification(text) {
    void send(null, { input: text });
  }
  function skipClarification() {
    void send(null, { input: '这些信息由你自行决定并继续推进，不要再追问。' });
  }

  const turns = [...(session?.turns ?? []), ...(live ? [live] : [])];
  const runtimeState = {
    config, configError, version, skill, skillMode, context: validContext ? context : null, mcp, checking, checkMcp, navigate, busy,
    setVersion(value) { localStorage.setItem('noco.prompt.version', value); setVersion(value); },
    setSkill(value) { localStorage.setItem('noco.skill.enabled', String(value)); setSkill(value); },
    setSkillMode(value) { localStorage.setItem('noco.skill.mode', value); setSkillMode(value); },
    onVersionSaved(value) { setConfig(current => ({ ...current, versions: [...current.versions, value].sort() })); },
  };
  const onRun = id => setDrawer({ kind: 'run', id });
  const onTool = (call, runId, sourceId) => setDrawer({ kind: 'call', call, runId, sourceId });
  const closeDrawer = () => setDrawer(null);
  const toolCall = drawer?.kind === 'call' && drawer.sourceId && drawer.sourceId === live?.id ?
    collectCalls(live.events, live.status).find(call => call.key === drawer.call.key) ?? drawer.call : drawer?.call;
  const workspaceTitle = id => workspaces.find(item => item.id === id)?.title ?? id;

  return <AppShell sessions={sessions} session={session} page={route.page} onRoute={navigate}
    onNew={() => openSession(undefined, { workspaceId: session?.workspaceId })} onSelect={id => id === session?.id ? navigate('chat') : openSession(id)}
    onDelete={item => { setDeleteError(''); setDeleteTarget(item); }} busy={busy || openingSession || changingWorkspace}
    workspace={{ workspaces, error: workspaceError, loading: loadingWorkspaces, changing: changingWorkspace,
      configured: config?.mcp.configured, revision: catalogRevision, onSelect: changeWorkspace, onRetry: () => setWorkspaceRefresh(value => value + 1) }}>
    {route.page === 'chat' && <div className={'chat-layout'+(planPanel?' with-plan':'')}><Playground onConfig={tab => navigate('config', tab)} onRun={onRun} onTool={onTool}
      state={{ ...runtimeState, session, workspaceTitle, turns, input, setInput, openingSession, canSend, onSend: ()=>sendFromComposer(), onPlan:setPlanPanel,
        onStop: stop, active: live?.id, stopping, error, blockedHint,
        onConfirmOperations: confirmOperations, onCancelOperations: cancelOperations,
        onAnswerClarification: answerClarification, onSkipClarification: skipClarification,
      }}/>{planPanel && <PlanPanel key={planPanel.id} item={planPanel} current={session?.currentPlan}
        busy={busy || openingSession || changingWorkspace || !config?.mcp.configured} onConfirm={sendFromComposer} onClose={()=>setPlanPanel(null)}/>}</div>}
    {route.page === 'config' && <ConfigurationPage tab={route.tab} setTab={tab => navigate('config', tab)}
      app={runtimeState} notify={notify} showTool={tool => setDrawer({ kind: 'schema', tool })}/>}
    {route.page === 'runs' && <RunsPage runs={runs} error={runError} navigate={navigate} onRun={onRun}/>}
    {drawer?.kind === 'schema' && <ToolSchemaDrawer tool={drawer.tool} onClose={closeDrawer}/>}
    {drawer?.kind === 'call' && <ToolDetailDrawer key={toolCall.key} call={toolCall} onClose={closeDrawer}
      onBack={drawer.runId && (() => setDrawer({ kind: 'run', id: drawer.runId, tab: 'tools' }))}/>}
    {drawer?.kind === 'run' && <RunDetailDrawer key={drawer.id} id={drawer.id} initialTab={drawer.tab} onTool={onTool} onClose={closeDrawer}/>}
    {deleteTarget && <Dialog title="删除会话？" subtitle={deleteTarget.title || '新会话'}
      onClose={() => { if (!deleting) setDeleteTarget(null); }}>
      <p className="delete-explanation">会话和聊天入口将移除。相关运行记录、工具轨迹及 NocoDB 资源会保留。</p>
      <Notice>{deleteError}</Notice>
      <div className="actions modal-actions">
        <button type="button" autoFocus disabled={deleting} onClick={() => setDeleteTarget(null)}>取消</button>
        <button type="button" className="danger" disabled={deleting} onClick={deleteConversation}>{deleting ? '删除中' : '确认删除会话'}</button>
      </div>
    </Dialog>}
    {toast && <div className={`toast ${toast.type}`} role="status">{toast.type === 'error' ? <AlertCircle size={17}/> : <Check size={17}/>} {toast.text}</div>}
  </AppShell>;
}

createRoot(document.getElementById('root')).render(<App/>);
