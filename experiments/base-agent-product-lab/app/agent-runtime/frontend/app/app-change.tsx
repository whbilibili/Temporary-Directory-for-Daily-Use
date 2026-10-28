"use client";

import { useEffect, useState } from "react";

type Parent = { run_id: string; access_token: string };
type Ticket = { run_id: string; access_token: string; confirmation_token: string; plan_hash: string;
  request: string; plan: { app_name: string; table_name: string; base_id: string; table_id: string;
    before_field_count: number; preserve: string } };
type Run = { status: string; steps: Record<string, { status: string }>;
  verification?: { passed: boolean; checks: Record<string, boolean>; failed: string[] } };
const statusLabels: Record<string, string> = { awaiting_confirmation: "等待确认", approved: "已确认，等待执行",
  running: "执行中", executed_unverified: "执行结束，待核验", rejected: "已拒绝", expired: "确认已过期",
  blocked_drift: "原结构或数据已变化，请重新预览", blocked_preflight: "写前检查未通过，未执行",
  unknown: "结果未知，禁止盲目重试" };
async function result(response: Response) {
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === "string" ? data.detail : "修改请求失败");
  return data;
}

export default function AppChange({ parent, writesEnabled }: { parent: Parent; writesEnabled: boolean }) {
  const [request, setRequest] = useState("给缺陷表增加“修复说明”长文本字段，保留现有数据和关联不变。");
  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [busy, setBusy] = useState(false);
  const [polling, setPolling] = useState(false);
  const [error, setError] = useState("");
  const key = `abs-app-change-v1-${parent.run_id}`;
  useEffect(() => {
    const saved = localStorage.getItem(key);
    if (saved) {
      try { const data = JSON.parse(saved); setTicket(data); setRequest(data.request); setPolling(true); }
      catch { localStorage.removeItem(key); }
    }
  }, [key]);
  useEffect(() => {
    if (!ticket || !polling) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const next: Run = await fetch(`/api/apps/changes/${ticket!.run_id}`, {
          headers: { "X-App-Access": ticket!.access_token }, cache: "no-store" }).then(result);
        if (cancelled) return;
        setRun(next);
        if (["approved", "running"].includes(next.status) ||
            (next.status === "executed_unverified" && !next.verification)) timer = setTimeout(poll, 1000);
        else setPolling(false);
      } catch (e) { if (!cancelled) { setError(e instanceof Error ? e.message : "状态读取失败"); setPolling(false); } }
    }
    void poll();
    return () => { cancelled = true; clearTimeout(timer); };
  }, [polling, ticket]);

  const running = polling || ["approved", "running"].includes(run?.status || "");
  async function preview() {
    setBusy(true); setError("");
    // A failed new preview must not leave an earlier approval available.
    setTicket(null); setRun(null); localStorage.removeItem(key);
    try {
      const next = await fetch(`/api/apps/${parent.run_id}/changes`, { method: "POST",
        headers: { "Content-Type": "application/json", "X-App-Access": parent.access_token },
        body: JSON.stringify({ request }) }).then(result);
      if (next.status === "needs_clarification") { setError(next.question); return; }
      const saved = { ...next, request };
      setTicket(saved); setRun({ status: next.status, steps: {} });
      localStorage.setItem(key, JSON.stringify(saved));
    } catch (e) { setError(e instanceof Error ? e.message : "修改规划失败"); }
    finally { setBusy(false); }
  }
  async function decide(approved: boolean) {
    if (!ticket) return;
    setBusy(true); setError("");
    try {
      const next = await fetch("/api/apps/changes/decision", { method: "POST",
        headers: { "Content-Type": "application/json", "X-App-Access": ticket.access_token },
        body: JSON.stringify({ run_id: ticket.run_id, token: ticket.confirmation_token,
          plan_hash: ticket.plan_hash, approved }) }).then(result);
      setRun(next); if (approved) setPolling(true);
    } catch (e) { setError(e instanceof Error ? e.message : "确认失败，请读取状态"); setPolling(true); }
    finally { setBusy(false); }
  }
  return <section style={{ padding: 24, marginTop: 24, border: "1px solid #e2e6e3", borderRadius: 12, background: "white" }}>
    <h2>4. 继续修改已有应用</h2>
    <p>仅支持追加可空的“修复说明”长文本字段。不删除、不修改旧字段，不填充旧记录。</p>
    <label htmlFor="change-request">修改需求</label>
    <textarea id="change-request" rows={3} maxLength={1000} style={{ width: "100%", padding: 12, margin: "10px 0", font: "inherit" }}
      value={request} disabled={busy || running} onChange={e => setRequest(e.target.value)} />
    <button className="send" disabled={busy || running || !request.trim() || run?.status === "unknown"}
      onClick={() => void preview()}>生成修改差异（不写入）</button>
    {error && <p role="alert">{error}</p>}
    {ticket && <>
      <h3>修改差异</h3>
      <p>目标：{ticket.plan.app_name} / {ticket.plan.table_name}</p>
      <p>Base：{ticket.plan.base_id} · 表：{ticket.plan.table_id}</p>
      <p>现有字段{ticket.plan.before_field_count}个 → 新增1个：修复说明（长文本、可空）。</p>
      <p>保留：{ticket.plan.preserve}</p>
      <p>计划指纹：<code>{ticket.plan_hash.slice(0, 16)}…</code>。确认后若发现数据或结构变化，将停止写入。</p>
      {run?.status === "awaiting_confirmation" && <div style={{ display: "flex", gap: 12 }}>
        <button className="send" disabled={busy || request !== ticket.request || !writesEnabled} onClick={() => void decide(true)}>确认新增字段</button>
        <button className="quiet" disabled={busy} onClick={() => void decide(false)}>拒绝修改</button>
      </div>}
      {request !== ticket.request && <p>需求已变化，请重新生成差异。</p>}
    </>}
    {run && <div aria-live="polite">
      <p>变更状态：{run.verification?.passed ? "修改完成，旧数据与关联核验通过" : statusLabels[run.status] || run.status}</p>
      {ticket && <p>变更任务：{ticket.run_id}</p>}
      {run.verification && <p>{run.verification.passed ? `${Object.keys(run.verification.checks).length}项检查通过` : `核验未通过：${run.verification.failed.join("、")}`}</p>}
      <button className="quiet" disabled={busy || polling} onClick={() => setPolling(true)}>刷新变更状态</button>
    </div>}
  </section>;
}
