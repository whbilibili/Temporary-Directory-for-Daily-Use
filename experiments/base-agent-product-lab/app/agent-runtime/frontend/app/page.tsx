"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

type Message = { role: "user" | "assistant"; text: string };
type Activity = { label: string; detail?: string };
type Health = { mode: string; model: string };
type AgentEvent = { type: string; text?: string; name?: string; round?: number; result?: unknown; message?: string };
type NocoDBStatus = { configured: boolean; writes_enabled: boolean; pending: number; allowlist: string[] };
type PlanField = { name: string; type: string };
type Plan = { title: string; fields: PlanField[] };
type Gate = { token: string; tool: string; summary?: Record<string, unknown> };

export default function Home() {
  const [health, setHealth] = useState<Health | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [activity, setActivity] = useState<Activity[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const conversation = useRef("");
  const controller = useRef<AbortController | null>(null);
  const bottom = useRef<HTMLDivElement>(null);

  const [nocodb, setNocodb] = useState<NocoDBStatus | null>(null);
  const [design, setDesign] = useState("");
  const [plan, setPlan] = useState<Plan | null>(null);
  const [gate, setGate] = useState<Gate | null>(null);
  const [planBusy, setPlanBusy] = useState(false);
  const [planLog, setPlanLog] = useState<string[]>([]);
  const [planOutcome, setPlanOutcome] = useState("");

  useEffect(() => {
    conversation.current = crypto.randomUUID();
    fetch("/health").then(r => { if (!r.ok) throw new Error(); return r.json(); })
      .then(setHealth).catch(() => setError("暂时无法连接服务，请检查后端是否启动。"));
    fetch("/api/nocodb").then(r => r.ok ? r.json() : null).then(setNocodb).catch(() => {});
    return () => controller.current?.abort();
  }, []);
  useEffect(() => { bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [messages]);

  async function send(text: string) {
    if (!text.trim() || busy) return;
    if (!conversation.current) conversation.current = crypto.randomUUID();
    setInput(""); setError(""); setBusy(true); setActivity([]);
    setMessages(previous => [...previous, { role: "user", text }, { role: "assistant", text: "" }]);
    controller.current = new AbortController();
    let completed = false;
    function receive(event: AgentEvent) {
      if (event.type === "text_delta") {
        setMessages(previous => previous.map((m, i) => i === previous.length - 1 ? { ...m, text: m.text + event.text } : m));
      } else if (event.type === "node") {
        if ((event.round || 0) > 1) {
          setMessages(previous => previous.map((m, i) => i === previous.length - 1 && m.text ? { ...m, text: m.text + "\n\n" } : m));
        }
        setActivity(previous => [...previous, { label: `分析与回应 · 第 ${event.round} 轮` }]);
      } else if (event.type === "tool_start") {
        setActivity(previous => [...previous, { label: "正在执行工具", detail: event.name }]);
      } else if (event.type === "tool_result") {
        setActivity(previous => [...previous, { label: "工具返回结果", detail: JSON.stringify(event.result, null, 2) }]);
      } else if (event.type === "error") {
        throw new Error(event.message || "本次请求失败");
      } else if (event.type === "done") {
        completed = true;
        setActivity(previous => [...previous, { label: "本轮完成" }]);
      }
    }
    try {
      const response = await fetch("/api/chat", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ conversation_id: conversation.current, message: text }),
        signal: controller.current.signal,
      });
      if (!response.ok || !response.body) {
        const body = await response.json().catch(() => ({}));
        throw new Error(typeof body.detail === "string" ? body.detail : `请求失败（${response.status}）`);
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value, { stream: !done });
        let end;
        while ((end = buffer.indexOf("\n\n")) !== -1) {
          const frame = buffer.slice(0, end); buffer = buffer.slice(end + 2);
          const data = frame.split("\n").filter(line => line.startsWith("data:")).map(line => line.slice(5).trim()).join("\n");
          if (data) receive(JSON.parse(data));
        }
        if (done) break;
      }
      if (!completed) throw new Error("连接提前结束，本轮未完成，请重试。");
    } catch (caught) {
      setError(caught instanceof Error && caught.name === "AbortError" ? "已停止本轮请求。" : caught instanceof Error ? caught.message : "连接失败，请重试。");
      controller.current?.abort();
    } finally {
      setBusy(false); controller.current = null;
    }
  }

  function submit(event: FormEvent) { event.preventDefault(); void send(input); }
  function reset() { conversation.current = crypto.randomUUID(); setMessages([]); setActivity([]); setError(""); }

  function note(line: string) { setPlanLog(previous => [...previous, line]); }

  async function draftPlan() {
    const request = design.trim();
    if (!request || planBusy) return;
    setPlanBusy(true); setError(""); setPlan(null); setGate(null); setPlanOutcome(""); setPlanLog([]);
    note("提交需求，生成表结构方案…");
    try {
      const response = await fetch("/api/plan", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ conversation_id: conversation.current, request }),
      });
      if (!response.ok || !response.body) {
        const body = await response.json().catch(() => ({}));
        throw new Error(typeof body.detail === "string" ? body.detail : `请求失败（${response.status}）`);
      }
      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value, { stream: !done });
        let end;
        while ((end = buffer.indexOf("\n\n")) !== -1) {
          const frame = buffer.slice(0, end); buffer = buffer.slice(end + 2);
          const data = frame.split("\n").filter(l => l.startsWith("data:")).map(l => l.slice(5).trim()).join("\n");
          if (!data) continue;
          const event = JSON.parse(data) as AgentEvent & { plan?: Plan; status?: string; tool?: string; summary?: Record<string, unknown>; confirmation_token?: string };
          if (event.type === "plan" && event.plan) { setPlan(event.plan); note(`方案已生成：${event.plan.title}（${event.plan.fields.length} 个字段）`); }
          else if (event.status === "awaiting_confirmation" && event.confirmation_token) {
            setGate({ token: event.confirmation_token, tool: event.tool || "createTable", summary: event.summary });
            note("已中断在审批门，等待人工确认。此时尚未写入。");
          }
          else if (event.type === "plan_error" || event.status === "refused" || event.status === "failed" || event.type === "error") {
            note(event.message || "生成失败");
            setPlanOutcome("failed");
          }
        }
        if (done) break;
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "连接失败，请重试。");
      note("请求失败：" + (caught instanceof Error ? caught.message : "未知错误"));
    } finally {
      setPlanBusy(false);
    }
  }

  async function decide(approved: boolean) {
    if (!gate || planBusy) return;
    setPlanBusy(true);
    try {
      const response = await fetch("/api/approve", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ conversation_id: conversation.current, token: gate.token, approved }),
      });
      const result = await response.json();
      const outcome = result.outcome as string;
      setPlanOutcome(outcome);
      setGate(null);
      note(approved
        ? (outcome === "committed" ? `已提交并写入 NocoDB。表 ID：${result.gate?.result?.id ?? "见回查"}` : `提交未完成：${outcome}`)
        : "已拒绝，写入被取消。");
    } catch {
      setPlanOutcome("failed");
      note("提交请求失败");
    } finally {
      setPlanBusy(false);
    }
  }

  return <div className="shell">
    <aside className="sidebar">
      <a className="brand" href="/" aria-label="Agent Lab 首页"><span className="brand-icon">a.</span><span>Agent Lab<small>LOCAL PRODUCT STUDIO</small></span></a>
      <div className="side-label">工作空间</div>
      <div className="nav-active"><span>◈</span> Agent 对话 <span className="nav-dot" /></div>
      <div className="sidebar-note"><span className="pill">原型 · 01</span><h3>从一个闭环开始。</h3><p>需求进入，工具执行，结果可见。逐步扩展你的 Agent 能力。</p></div>
      <div className="side-footer"><span className={health ? "status-dot" : "status-dot offline"} />{health ? "本地服务已连接" : "连接本地服务中"}<small>会话仅保留在当前服务内存中</small></div>
    </aside>
    <main>
      <header><div><span className="eyebrow">BASE AGENT / 实验台</span><h1>Agent 对话</h1></div><div style={{ display: "flex", gap: 12 }}><a className="quiet" href="/build">创建两表应用</a><button className="quiet" disabled={busy} onClick={reset}>＋ 新会话</button></div></header>
      <div className="mode-bar"><span className="status-dot" /><strong>{health?.mode === "live" ? "真实模型" : "演示模式"}</strong><span>{health?.mode === "live" ? health.model : "先验证工具与运行链路；尚未调用真实模型"}</span></div>
      <div className="workspace">
        <section className="chat" aria-label="对话区">
          <div className="messages" aria-live="polite">
            {messages.length === 0 && <div className="welcome"><div className="welcome-mark">a.</div><span className="eyebrow">START WITH A QUESTION</span><h2>把想法交给 Agent，<br />看它如何行动。</h2><p>这是一套可以继续扩展的本地架构。<br />先从一条真实的工具调用开始。</p><div className="suggestions"><button disabled={busy} onClick={() => void send("统计示例商机的数量、总金额和阶段分组")}>↗ 统计示例商机金额<small>执行只读工具，查看合成数据</small></button><button disabled={busy} onClick={() => void send("介绍当前 Agent 的能力边界")}>↗ 了解能力边界<small>查看已接入与待扩展能力</small></button></div></div>}
            {messages.map((message, index) => <article className={`message ${message.role}`} key={index}><span className="avatar">{message.role === "user" ? "你" : "a."}</span><div><small>{message.role === "user" ? "你" : "Agent"}</small><div className="markdown"><ReactMarkdown remarkPlugins={[remarkGfm]}>{message.text || (busy ? "正在处理…" : "未生成完整回复")}</ReactMarkdown></div></div></article>)}
            <div ref={bottom} />
          </div>
          {error && <div className="error" role="alert">{error}</div>}
          <form onSubmit={submit} className="composer"><label className="sr-only" htmlFor="prompt">输入消息</label><textarea id="prompt" value={input} onChange={e => setInput(e.target.value)} placeholder="描述你的问题或任务…" maxLength={4000} rows={2} disabled={busy} onKeyDown={e => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void send(input); } }} /><div className="composer-bottom"><span>Enter 发送 · Shift + Enter 换行</span>{busy ? <button type="button" className="send" onClick={() => controller.current?.abort()}>停止</button> : <button className="send" disabled={!input.trim()}>发送 ↑</button>}</div></form>
          <p className="disclaimer">对话工具使用合成数据 · 业务写入仅经右侧审批门写入本地 NocoDB</p>
        </section>
        <aside className="activity"><div className="activity-title"><span className="eyebrow">ACTIVITY</span><h2>执行过程 <span>{busy ? "运行中" : "就绪"}</span></h2></div><div className="flow"><span>需求</span><i>→</i><span>Agent</span><i>⇄</i><span>工具</span></div>{activity.length ? <ol>{activity.map((item, i) => <li key={i}><span className="timeline-dot" /><strong>{item.label}</strong>{item.detail && <pre>{item.detail}</pre>}</li>)}</ol> : <div className="activity-empty"><span>◎</span><p>工具调用和返回结果<br />会在这里展示。</p></div>}<div className="boundary"><strong>这次实验</strong><p>流式回应 · 工具白名单<br />有限循环 · 独立会话</p></div>

          <div className="planner">
            <div className="planner-head">
              <span className="eyebrow">NOCODB · 写前审批</span>
              <span className={nocodb?.writes_enabled ? "tag on" : "tag off"}>
                {nocodb?.writes_enabled ? "写入已开启" : nocodb?.configured ? "写入已关闭" : "未配置"}
              </span>
            </div>
            <p className="planner-note">生成方案 → 人工确认 → 才写入本地 NocoDB。禁用工具与白名单在服务端强制。</p>
            <textarea
              className="planner-input" rows={2} value={design} maxLength={2000}
              disabled={planBusy || !nocodb?.configured}
              placeholder="描述要建的表，例如：客户跟进表，含姓名、阶段、金额"
              onChange={e => setDesign(e.target.value)}
            />
            <div className="planner-actions">
              <button className="send" disabled={planBusy || !design.trim() || !nocodb?.configured} onClick={() => void draftPlan()}>
                {planBusy ? "处理中…" : "生成方案"}
              </button>
            </div>

            {plan && <div className="plan-card">
              <strong>{plan.title}</strong>
              <ul>{plan.fields.map(f => <li key={f.name}><span>{f.name}</span><code>{f.type}</code></li>)}</ul>
            </div>}

            {gate && <div className="gate-card" role="alertdialog" aria-label="写入审批">
              <strong>待确认写入</strong>
              <p>工具 <code>{gate.tool}</code>，令牌 <code>{gate.token.slice(0, 8)}…</code></p>
              <p className="gate-warn">此刻尚未发生任何写入。</p>
              <div className="gate-actions">
                <button className="send" disabled={planBusy} onClick={() => void decide(true)}>批准写入</button>
                <button className="quiet" disabled={planBusy} onClick={() => void decide(false)}>拒绝</button>
              </div>
            </div>}

            {planOutcome && planOutcome !== "failed" && <div className="outcome">结果：{planOutcome}</div>}

            {planLog.length > 0 && <ol className="planner-log">{planLog.map((line, i) => <li key={i}>{line}</li>)}</ol>}

            {nocodb && <div className="planner-foot">写入白名单：{nocodb.allowlist.join(" · ")}</div>}
          </div>
        </aside>
      </div>
    </main>
  </div>;
}
