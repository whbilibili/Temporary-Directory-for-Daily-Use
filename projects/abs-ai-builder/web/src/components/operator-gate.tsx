"use client";

import { Boxes, Database, KeyRound, Workflow } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { getWorkbench, signIn, type Health, type Operator } from "../lib/operator-api";
import { TargetStatus } from "./target-status";
import { ConversationPanel } from "./conversation-panel";
import { PlanPreview } from "./plan-preview";
import { RunProgress } from "./run-progress";
import type { SessionDetail } from "../lib/session-api";

function AccessCodeForm({ onSignIn }: { onSignIn: (operator: Operator) => void }) {
  const [code, setCode] = useState("");
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState("");

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending) return;
    setPending(true);
    setProblem("");
    try {
      onSignIn(await signIn(code));
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "无法验证访问口令。");
    } finally {
      setPending(false);
    }
  }

  return (
    <form onSubmit={submit} className="access-form">
      <label htmlFor="access-code">访问口令</label>
      <input
        id="access-code"
        type="password"
        autoComplete="current-password"
        value={code}
        onChange={(event) => setCode(event.target.value)}
        required
        maxLength={256}
        aria-invalid={Boolean(problem)}
        aria-describedby={problem ? "access-error" : undefined}
      />
      {problem && <p role="alert" id="access-error" className="error-text">{problem}</p>}
      <button className="primary-button" type="submit" disabled={pending}>
        {pending ? "正在验证…" : "进入工作台"}
      </button>
    </form>
  );
}

export function WorkbenchShell({ health }: { health: Health }) {
  const [pane, setPane] = useState<"chat" | "plan">("chat");
  const [session, setSession] = useState<SessionDetail | null>(null);

  return (
    <section className="workspace" aria-label="工作台">
      <div className="workspace-heading">
        <h1>应用搭建工作台</h1>
        <div className="status-list">
          <span><Workflow size={16} aria-hidden /> 模型{health.model_configured ? "已配置" : "未就绪"}</span>
          {health.nocodb_configured ? <TargetStatus /> : <span><Database size={16} aria-hidden /> NocoDB未就绪</span>}
        </div>
      </div>
      <nav className="workspace-switch" aria-label="工作区视图">
        <button className="secondary-button" type="button" aria-pressed={pane === "chat"} onClick={() => setPane("chat")}>对话</button>
        <button className="secondary-button" type="button" aria-pressed={pane === "plan"} onClick={() => setPane("plan")}>方案</button>
      </nav>
      <div className="workbench-grid">
        <ConversationPanel active={pane === "chat"} modelConfigured={health.model_configured} onSessionChange={setSession} />
        <PlanPreview active={pane === "plan"} sessionId={session?.session_id} version={session?.active_plan_version} versions={session?.plan_versions}
          onConfirmed={(run) => setSession((current) => current ? { ...current, run_id: run.run_id } : current)} />
      </div>
      {session?.run_id && <RunProgress key={session.run_id} runId={session.run_id} />}
    </section>
  );
}

export function OperatorGate() {
  const [health, setHealth] = useState<Health | null>(null);
  const [operator, setOperator] = useState<Operator | null>(null);
  const [problem, setProblem] = useState("");
  const [requestNumber, setRequestNumber] = useState(0);

  useEffect(() => {
    let cancelled = false;
    getWorkbench().then((result) => {
      if (cancelled) return;
      setHealth(result.health);
      setOperator(result.operator);
    }).catch((error: unknown) => {
      if (!cancelled) setProblem(error instanceof Error ? error.message : "当前无法连接工作台服务。");
    });
    return () => { cancelled = true; };
  }, [requestNumber]);

  return (
    <>
      <header className="app-header">
        <div className="brand"><span className="brand-mark"><Boxes size={19} aria-hidden /></span> ABS AI Builder</div>
      </header>
      <main>
        {operator && health ? <WorkbenchShell health={health} /> : (
          <section className="panel access-panel" aria-labelledby="access-title">
            <div className="access-symbol"><KeyRound size={24} aria-hidden /></div>
            <h1 id="access-title">操作员登录</h1>
            {problem ? (
              <>
                <p role="alert" className="error-text">{problem}</p>
                <button className="secondary-button" onClick={() => {
                  setProblem("");
                  setRequestNumber((value) => value + 1);
                }}>重新连接</button>
              </>
            ) : !health ? <p role="status">正在连接工作台…</p>
              : health.schema !== "ready" ? <p role="alert">工作台数据库尚未初始化。</p>
              : !health.operator_configured ? <p role="status">操作员入口尚未配置。</p>
              : <><p>输入访问口令，进入本机工作台。</p><AccessCodeForm onSignIn={setOperator} /></>}
          </section>
        )}
      </main>
    </>
  );
}
