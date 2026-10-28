"use client";

import { useEffect, useState } from "react";

type SampleTicket = { run_id: string; plan_hash: string; confirmation_token: string;
  plan: { spec: { records: { key: string; table_name: string; display: Record<string, unknown> }[];
    links: { key: string; source: string; name: string; targets: string[] }[] } } };
type SampleState = { status: string; verification?: { passed: boolean; failed: string[] } };

export default function SampleData({ parentId, access }: { parentId: string; access: string }) {
  const [count, setCount] = useState(3);
  const [ticket, setTicket] = useState<SampleTicket | null>(null);
  const [state, setState] = useState<SampleState | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const storageKey = `abs-samples-${parentId}`;
  const path = `/api/apps/dynamic/runs/${parentId}/samples`;

  async function call(url: string, body?: unknown) {
    const response = await fetch(url, { method: body === undefined ? "GET" : "POST",
      headers: { "Content-Type": "application/json", "X-App-Access": access },
      ...(body === undefined ? { cache: "no-store" as RequestCache } : { body: JSON.stringify(body) }) });
    const value = await response.json();
    if (!response.ok) throw new Error(typeof value.detail === "string" ? value.detail : "请求失败");
    return value;
  }

  useEffect(() => {
    const saved = localStorage.getItem(storageKey);
    if (!saved) return;
    try {
      const restored: SampleTicket = JSON.parse(saved);
      setTicket(restored);
      call(`${path}/${restored.run_id}`).then(setState).catch(value => setError(value.message));
    } catch { setError("模拟数据任务无法恢复，请保留应用任务ID核查。"); }
  }, [parentId]);

  useEffect(() => {
    if (!ticket || !["approved", "running", "paused"].includes(state?.status || "")) return;
    const timer = setInterval(() => {
      call(`${path}/${ticket.run_id}`).then(setState).catch(value => setError(value.message));
    }, 1500);
    return () => clearInterval(timer);
  }, [ticket, state?.status, path]);

  async function preview() {
    setBusy(true); setError("");
    try {
      const value = await call(`${path}/preview`, { count });
      setTicket(value); setState({ status: value.status });
      localStorage.setItem(storageKey, JSON.stringify(value));
    } catch (value) { setError(value instanceof Error ? value.message : "预览失败"); }
    finally { setBusy(false); }
  }

  async function decide(approved: boolean) {
    if (!ticket) return;
    setBusy(true); setError("");
    try {
      setState(await call(`${path}/decision`, { run_id: ticket.run_id,
        token: ticket.confirmation_token, plan_hash: ticket.plan_hash, approved }));
    } catch (value) {
      setState({ status: "unknown" });
      setError(value instanceof Error ? value.message : "请求中断，请刷新任务状态，勿重复写入");
    } finally { setBusy(false); }
  }

  async function refresh() {
    if (!ticket) return;
    setBusy(true); setError("");
    try { setState(await call(`${path}/${ticket.run_id}`)); }
    catch (value) { setError(value instanceof Error ? value.message : "状态读取失败"); }
    finally { setBusy(false); }
  }

  return <section style={{ borderTop: "1px solid #dfe6df", marginTop: 24, paddingTop: 16 }}>
    <h3>增加模拟数据</h3>
    <p>向当前应用追加本批虚构记录，不修改已有记录，关联仅指向本批记录。文本带“模拟”与批次标记；日期为今天、数字为序号、单选轮换已有选项。人员留空，不冒用账号；生成的是类型示例，不保证业务规则。确认前不写入。</p>
    <label>每张表的条数：<select value={count} disabled={busy} onChange={event => setCount(Number(event.target.value))}>
      {[1, 2, 3, 4, 5].map(value => <option key={value} value={value}>{value}</option>)}
    </select></label>{" "}
    <button className="quiet" disabled={busy || (!!state && !["awaiting_confirmation", "rejected", "expired"].includes(state.status) && !state.verification?.passed)}
      onClick={() => void preview()}>生成模拟数据预览（不写入）</button>
    {error && <p role="alert">{error}</p>}
    {ticket && <>
      <p>本批 {ticket.plan.spec.records.length} 条记录、{ticket.plan.spec.links.length} 个关联操作；仅作用于当前已创建应用。</p>
      {ticket.plan.spec.records.map(record => <div key={record.key}>
        <strong>{record.table_name} · {record.key}</strong>
        <pre style={{ whiteSpace: "pre-wrap" }}>{JSON.stringify(record.display, null, 2)}</pre>
      </div>)}
      <ul>{ticket.plan.spec.links.map(link => <li key={link.key}>{link.source} · {link.name} → {link.targets.join("、")}</li>)}</ul>
      <p>审批指纹：{ticket.plan_hash.slice(0, 16)}…</p>
      {state?.status === "awaiting_confirmation" && <>
        <button className="send" disabled={busy} onClick={() => void decide(true)}>确认写入本批模拟数据</button>{" "}
        <button className="quiet" disabled={busy} onClick={() => void decide(false)}>拒绝写入</button>
      </>}
      <p aria-live="polite">{busy ? "正在处理，请勿重复操作…" : state?.verification?.passed ? "模拟数据写入完成，回读核验通过" :
        state?.verification ? `核验未通过：${state.verification.failed.join("、")}` :
        ({ awaiting_confirmation: "等待确认", rejected: "已拒绝", expired: "已过期", approved: "已批准", running: "执行中", paused: "分批执行中", unknown: "结果未知，请刷新核查，勿重复提交", executed_unverified: "执行结束，等待核验" } as Record<string, string>)[state?.status || ""]}</p>
      <button className="quiet" disabled={busy} onClick={() => void refresh()}>刷新模拟数据任务状态</button>
    </>}
  </section>;
}
