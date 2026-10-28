"use client";

import { useEffect, useState } from "react";
import SampleData from "./sample-data";

type Field = { key: string; name: string; type: string; required: boolean; multiple?: boolean; cardinality?: string; options: string[]; target_table: string | null; reason: string };
export type Design = { app_name: string; purpose: string; assumptions: string[];
  tables: { key: string; name: string; fields: Field[]; display_field_key: string; reason: string }[] };
type Ticket = { run_id: string; access_token: string; confirmation_token: string; plan_hash: string;
  source_hash: string; plan: { spec: { design: Design; target_space_id: string }; limitations: string[]; steps: { key: string }[] } };
type Run = { status: string; base_id?: string; steps: Record<string, { status: string }>;
  verification?: { passed: boolean; checks: Record<string, boolean>; failed: string[]; additional_platform_fields?: Record<string, string[]> } };
const key = "abs-dynamic-execution-v1";
const names: Record<string, string> = { awaiting_confirmation: "等待确认", approved: "已确认，等待执行", running: "执行中",
  started: "执行中", succeeded: "已完成", paused: "分批执行中", unknown: "结果未知，请核查，勿盲目重试",
  rejected: "已拒绝", expired: "确认已过期", executed_unverified: "执行结束，待核验" };
async function data(response: Response) {
  const body = await response.json();
  if (!response.ok) throw new Error(typeof body.detail === "string" ? body.detail : "请求失败");
  return body;
}

export default function DynamicExecution({ spec, proof, expires, sourceHash, changed, onLockChange }: {
  spec: Design; proof?: string; expires?: number; sourceHash: string; changed: boolean; onLockChange: (value: boolean) => void;
}) {
  const [name, setName] = useState(`${spec.app_name}-动态实验`);
  const [session, setSession] = useState("");
  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [config, setConfig] = useState<{ configured: boolean; writes_enabled: boolean } | null>(null);
  const [busy, setBusy] = useState(false);
  const [polling, setPolling] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    fetch("/api/apps/dynamic/config").then(data).then(setConfig).catch(e => setError(e.message));
    const saved = localStorage.getItem(key);
    if (saved) {
      try {
        const value = JSON.parse(saved);
        if (value.ticket?.run_id && value.session) {
          setSession(value.session); setTicket(value.ticket); setName(value.ticket.plan.spec.design.app_name); setPolling(true); return;
        }
      } catch { localStorage.removeItem(key); }
    }
    setSession(crypto.randomUUID());
  }, []);
  const locked = polling || ["approved", "running", "paused", "unknown"].includes(run?.status || "");
  useEffect(() => { onLockChange(busy || locked); }, [busy, locked, onLockChange]);
  useEffect(() => {
    if (!polling || !ticket) return;
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    async function poll() {
      try {
        const next: Run = await fetch(`/api/apps/dynamic/runs/${ticket!.run_id}`, { cache: "no-store",
          headers: { "X-App-Access": ticket!.access_token } }).then(data);
        if (stopped) return;
        setRun(next);
        if (["approved", "running", "paused"].includes(next.status) || (next.status === "executed_unverified" && !next.verification)) timer = setTimeout(poll, 1000);
        else setPolling(false);
      } catch (e) { if (!stopped) { setError(e instanceof Error ? e.message : "状态读取失败"); setPolling(false); } }
    }
    void poll();
    return () => { stopped = true; clearTimeout(timer); };
  }, [ticket, polling]);

  async function freeze() {
    setBusy(true); setError("");
    try {
      const result = await fetch("/api/apps/dynamic/preview", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: session, spec, design_proof: proof, design_expires_at: expires, app_name: name }) }).then(data);
      const saved = { ...result, source_hash: sourceHash };
      setTicket(saved); setRun({ status: result.status, steps: {} });
      localStorage.setItem(key, JSON.stringify({ session, ticket: saved }));
    } catch (e) { setError(e instanceof Error ? e.message : "冻结失败，未执行写入"); }
    finally { setBusy(false); }
  }
  async function decide(approved: boolean) {
    if (!ticket) return;
    setBusy(true); setError("");
    try {
      const next = await fetch("/api/apps/dynamic/decision", { method: "POST",
        headers: { "Content-Type": "application/json", "X-App-Access": ticket.access_token },
        body: JSON.stringify({ run_id: ticket.run_id, token: ticket.confirmation_token, plan_hash: ticket.plan_hash, approved }) }).then(data);
      setRun(next); if (approved) setPolling(true);
    } catch (e) { setError(e instanceof Error ? e.message : "确认失败，请查看任务状态"); setPolling(true); }
    finally { setBusy(false); }
  }
  const mismatch = changed || (ticket && (ticket.source_hash !== sourceHash || ticket.plan.spec.design.app_name !== name));
  return <section className="panel">
    <h2>冻结方案与真实创建</h2>
    <p>冻结仅做只读预检，不写入。确认后新建独立应用，只创建表/字段/关联；不插入示例数据，也不创建视图。</p>
    <label htmlFor="dynamic-app-name">新应用名称</label>
    <input id="dynamic-app-name" maxLength={60} style={{ width: "100%", padding: 12, margin: "12px 0", font: "inherit" }}
      value={name} disabled={busy || locked} onChange={e => setName(e.target.value)} />
    <button className="send" disabled={busy || locked || changed || !proof || !session || !config?.configured || !name.trim()} onClick={() => void freeze()}>冻结并查看审批方案（不写入）</button>
    {!proof && <p>当前方案没有服务端凭证，请重新生成模型方案。</p>}
    {error && <p role="alert">{error}</p>}
    {ticket && <>
      <h3>本次冻结方案</h3><p>工作空间：{ticket.plan.spec.target_space_id} · 新应用：{ticket.plan.spec.design.app_name}</p>
      {ticket.plan.spec.design.tables.map(t => <div key={t.key}><h4>{t.name}</h4>
        <ul>{t.fields.map(f => <li key={f.key}>{f.name} · {f.type}{f.type === "user" ? (f.multiple ? " · 多选人员" : " · 单选人员") : ""}{f.required ? " · 建议必填" : " · 可空"}
          {f.options.length ? ` · ${f.options.join("／")}` : ""}
          {f.target_table ? ` → ${ticket.plan.spec.design.tables.find(x => x.key === f.target_table)?.name}（${({ many_to_one: "多对一", one_to_many: "一对多", many_to_many: "多对多" } as Record<string, string>)[f.cardinality || "many_to_one"] || f.cardinality}）` : ""}
        </li>)}</ul></div>)}
      <ul>{ticket.plan.limitations.map(v => <li key={v}>{v}</li>)}</ul>
      <p>审批指纹：<code>{ticket.plan_hash.slice(0, 16)}…</code> · {ticket.plan.steps.length}个领域步骤</p>
      {mismatch && <p role="alert">输入、名称或模型版本已变化，不能确认旧方案；请重新生成/冻结。</p>}
      {run?.status === "awaiting_confirmation" && <div style={{ display: "flex", gap: 12 }}>
        <button className="send" disabled={busy || !!mismatch || !config?.writes_enabled} onClick={() => void decide(true)}>确认并创建动态应用</button>
        <button className="quiet" disabled={busy} onClick={() => void decide(false)}>拒绝创建</button>
      </div>}
      {!config?.writes_enabled && <p>写入开关关闭，仍可预览和拒绝。</p>}
      <div aria-live="polite"><p>状态：{run?.verification?.passed ? "创建完成，结构核验通过" : names[run?.status || ""] || run?.status} · 任务：{ticket.run_id}</p>
        <ol>{Object.entries(run?.steps || {}).map(([k, v]) => <li key={k}>{k}：{names[v.status] || v.status}</li>)}</ol>
        {run?.verification && <p>{run.verification.passed ? `${Object.keys(run.verification.checks).length}项检查通过` : `核验未通过：${run.verification.failed.join("、")}`}</p>}
        {run?.verification?.additional_platform_fields && <p>平台额外字段（含系统或反向关联，未作为自定义业务字段验收）：{Object.entries(run.verification.additional_platform_fields).map(([t, values]) => `${t}：${values.join("、") || "无"}`).join("；")}</p>}
        {run?.base_id && <p>Base ID：{run.base_id} · <a href="http://localhost:8080" target="_blank" rel="noreferrer">打开NocoDB按应用名称查找</a></p>}
        <button className="quiet" disabled={busy || polling} onClick={() => setPolling(true)}>刷新执行状态</button>
      </div>
      {run?.verification?.passed && <SampleData key={ticket.run_id} parentId={ticket.run_id} access={ticket.access_token} />}
    </>}
    <style jsx>{`.panel{border:1px solid #e2e6e3;border-radius:12px;background:white;padding:24px;margin:20px 0}p{color:#64736c;line-height:1.8}li{line-height:1.8}code{word-break:break-all}`}</style>
  </section>;
}
