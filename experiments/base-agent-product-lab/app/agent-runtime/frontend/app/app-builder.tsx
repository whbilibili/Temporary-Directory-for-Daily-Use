"use client";

import { useEffect, useState } from "react";
import AppChange from "./app-change";

type Field = { key: string; name: string; type: string; required: boolean; options: string[] };
type Spec = { app_name: string; tables: { key: string; name: string; fields: Field[]; records: unknown[] }[] };
type Ticket = { run_id: string; plan_hash: string; confirmation_token: string; access_token: string;
  plan: { spec: Spec; limitations: string[] }; request: string; app_name: string };
type State = { run_id: string; status: string; base_id?: string; steps: Record<string, { status: string; id?: string }>;
  verification?: { passed: boolean; checks: Record<string, boolean>; failed: string[] } };
const storageKey = "abs-app-builder-v1";
const labels: Record<string, string> = { app: "应用容器", requirements: "需求表", defects: "缺陷表",
  relation: "单需求关联", view: "待处理视图", records_requirements: "需求示例", records_defects: "缺陷示例", snapshot: "实态回查" };
const statusLabels: Record<string, string> = { awaiting_confirmation: "等待确认", approved: "已确认，等待执行",
  running: "执行中", started: "执行中", succeeded: "已完成", rejected: "已拒绝", expired: "确认已过期",
  unknown: "结果待核查", paused: "已暂停", executed_unverified: "执行结束，待核验" };
const typeLabels: Record<string, string> = { text: "单行文本", long_text: "长文本", date: "日期",
  user: "人员", single_select: "单选", relation: "关联" };

async function responseJSON(response: Response) {
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : `请求失败 ${response.status}`);
  return body;
}

export default function AppBuilder() {
  const [request, setRequest] = useState("创建需求与缺陷管理应用。一个缺陷归属一个需求，需求可以有多个缺陷；用视图查看新建和处理中的缺陷。");
  const [name, setName] = useState("需求与缺陷管理-网页实验");
  const [session, setSession] = useState("");
  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [state, setState] = useState<State | null>(null);
  const [config, setConfig] = useState<{ configured: boolean; live_model: boolean; writes_enabled: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [question, setQuestion] = useState("");
  const [polling, setPolling] = useState(false);

  useEffect(() => {
    fetch("/api/apps/config").then(responseJSON).then(setConfig).catch(e => setError(e.message));
    const saved = localStorage.getItem(storageKey);
    if (saved) {
      try {
        const data = JSON.parse(saved);
        if (typeof data.session === "string" && typeof data.ticket?.run_id === "string") {
          setSession(data.session); setTicket(data.ticket); setRequest(data.ticket.request);
          setName(data.ticket.app_name); setPolling(true); return;
        }
      } catch { localStorage.removeItem(storageKey); }
    }
    setSession(crypto.randomUUID());
  }, []);

  useEffect(() => {
    if (!polling || !ticket) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const next: State = await fetch(`/api/apps/runs/${ticket!.run_id}`, {
          headers: { "X-App-Access": ticket!.access_token }, cache: "no-store",
        }).then(responseJSON);
        if (cancelled) return;
        setState(next);
        if (["approved", "running"].includes(next.status) ||
            (next.status === "executed_unverified" && !next.verification)) {
          timer = setTimeout(poll, 900);
        } else setPolling(false);
      } catch (e) {
        if (!cancelled) { setError(e instanceof Error ? e.message : "状态读取失败"); setPolling(false); }
      }
    }
    void poll();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [polling, ticket]);

  const running = polling || ["approved", "running"].includes(state?.status || "");
  const changed = ticket && (ticket.request !== request || ticket.app_name !== name);

  async function preview() {
    setBusy(true); setError(""); setQuestion("");
    try {
      const result = await fetch("/api/apps/preview", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: session, request, app_name: name }) }).then(responseJSON);
      if (result.status === "needs_clarification") { setQuestion(result.question); return; }
      const next: Ticket = { ...result, request, app_name: name };
      setTicket(next); setState({ run_id: result.run_id, status: result.status, steps: {} });
      localStorage.setItem(storageKey, JSON.stringify({ session, ticket: next }));
    } catch (e) { setError(e instanceof Error ? e.message : "规划失败"); }
    finally { setBusy(false); }
  }

  async function decide(approved: boolean) {
    if (!ticket) return;
    setBusy(true); setError("");
    try {
      const next = await fetch("/api/apps/decision", { method: "POST",
        headers: { "Content-Type": "application/json", "X-App-Access": ticket.access_token },
        body: JSON.stringify({ run_id: ticket.run_id, token: ticket.confirmation_token,
          plan_hash: ticket.plan_hash, approved }) }).then(responseJSON);
      setState(next); if (approved) setPolling(true);
    } catch (e) {
      setError(e instanceof Error ? e.message : "确认未完成；请读取任务状态，勿重复创建");
      setPolling(true);
    } finally { setBusy(false); }
  }

  return <main style={{ maxWidth: 1100, margin: "auto" }}>
    <header><div><span className="eyebrow">ABS AGENT / 固定两表执行演示</span><h1>从需求到可用应用</h1></div><nav><a href="/design" className="quiet">动态建模预览</a> · <a href="/" className="quiet">返回对话</a></nav></header>
    <p>固定范围：需求与缺陷两张表、单需求关联、待处理视图及7条虚构数据。模型根据描述规划命名，字段骨架沿用已评审方案。</p>
    <div className="builder-grid">
      <section className="builder-panel">
        <h2>1. 描述需求</h2>
        <label htmlFor="app-name">新应用名称</label>
        <input id="app-name" value={name} maxLength={60} disabled={busy || running} onChange={e => setName(e.target.value)} />
        <label htmlFor="app-request">业务需求</label>
        <textarea id="app-request" value={request} rows={6} maxLength={2000} disabled={busy || running} onChange={e => setRequest(e.target.value)} />
        <p>确认后新建独立应用，已验收的应用保持不变。必填仅由Agent校验；使用平台原生排序。</p>
        <button className="send" onClick={() => void preview()} disabled={busy || running || !session || !request.trim() || !name.trim() || !config?.configured || !config?.live_model}>{busy ? "处理中…" : "生成计划（此时不写入）"}</button>
        {config && !config.live_model && <p role="alert">当前不是实时模型模式，本入口暂停规划。</p>}
        {question && <p role="status">需要补充：{question} 请修改需求后重新生成。</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </section>
      <section className="builder-panel">
        <h2>2. 审阅并确认</h2>
        {!ticket && <p>生成后，在这里检查表、字段、关联、选项和示例数量。</p>}
        {ticket && <>
          <h3>{ticket.plan.spec.app_name}</h3>
          {ticket.plan.spec.tables.map(table => <div key={table.key}>
            <h3>{table.name} · {table.records.length}条虚构示例</h3>
            <table><thead><tr><th>字段</th><th>类型／配置</th></tr></thead><tbody>
              {table.fields.map(field => <tr key={field.key}><td>{field.name}{field.required ? " *" : ""}</td><td>{typeLabels[field.type] || field.type}{field.options.length ? `：${field.options.join("／")}` : ""}{field.type === "relation" ? "：每个缺陷一个需求" : ""}</td></tr>)}
            </tbody></table>
          </div>)}
          <p>视图：新建 OR 处理中；严重程度及期望修复日期原生升序。* 为Agent入口校验项。</p>
          <p>计划指纹：<code>{ticket.plan_hash.slice(0, 16)}…</code></p>
          {changed && <p role="alert">需求或名称已修改，请重新生成后确认。</p>}
          {state?.status === "awaiting_confirmation" && <div style={{ display: "flex", gap: 12 }}>
            <button className="send" disabled={busy || !!changed || !config?.writes_enabled} onClick={() => void decide(true)}>确认并创建新应用</button>
            <button className="quiet" disabled={busy} onClick={() => void decide(false)}>拒绝</button>
          </div>}
          {config && !config.writes_enabled && <p>当前配置关闭写入，可以预览和拒绝。</p>}
        </>}
      </section>
    </div>
    {state && <section className="builder-panel" aria-live="polite">
      <h2>3. 执行与核验</h2><p>状态：{state.verification?.passed ? "创建完成，核验通过" : statusLabels[state.status] || state.status} · 任务：{state.run_id}</p>
      <ol>{Object.entries(state.steps).map(([key, step]) => <li key={key}>{labels[key] || key}：{statusLabels[step.status] || step.status}</li>)}</ol>
      {state.verification && <p>{state.verification.passed ? `实态检查通过（${Object.keys(state.verification.checks).length}项）` : `检查未通过：${state.verification.failed.join("、")}`}</p>}
      {state.status === "unknown" && <p role="alert">结果未知，已停止自动重试。保留任务ID，先核查实际对象。</p>}
      {state.base_id && <p>Base ID：{state.base_id} · <a className="quiet" href="http://localhost:8080" target="_blank" rel="noreferrer">打开NocoDB，按应用名称查找</a></p>}
      <button className="quiet" disabled={busy || polling} onClick={() => setPolling(true)}>刷新任务状态</button>
    </section>}
    {ticket && state?.status === "executed_unverified" && state.verification?.passed &&
      <AppChange key={ticket.run_id} parent={ticket} writesEnabled={!!config?.writes_enabled} />}
    <style jsx>{`
      .builder-grid{display:grid;grid-template-columns:1fr 1.3fr;gap:22px;margin:24px 0}
      .builder-panel{padding:24px;border:1px solid #e2e6e3;border-radius:12px;background:white}
      label{display:block;margin:16px 0 8px}input,textarea{width:100%;padding:12px;border:1px solid #cfd8ce;border-radius:8px;font:inherit}
      p{line-height:1.8;color:#64736c}table{width:100%;border-collapse:collapse;font-size:13px}th,td{text-align:left;padding:8px;border-bottom:1px solid #e2e6e3}
      @media(max-width:760px){.builder-grid{grid-template-columns:1fr}main{padding:18px}}
    `}</style>
  </main>;
}
