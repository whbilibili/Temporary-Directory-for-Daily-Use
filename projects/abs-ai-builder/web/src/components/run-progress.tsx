"use client";

import { useEffect, useRef, useState } from "react";
import type { components } from "../lib/generated/api";

type Snapshot = components["schemas"]["RunSnapshot"];
type Resource = components["schemas"]["VerifiedResource"];

const states: Record<string, string> = {
  QUEUED: "等待执行", RUNNING: "搭建中", VERIFYING: "回读核验中", PAUSED: "已暂停", FAILED: "失败", COMPLETED: "已完成",
  PENDING: "待处理", VERIFIED: "已核验", UNKNOWN: "结果待核对",
};
const phases: Record<string, string> = {
  preflight: "搭建前检查", base: "Base", tables: "数据表", fields: "普通字段", relations: "跨表关联", verify: "独立回读",
};
const reasons: Record<string, string> = {
  target_revalidation_failed: "无法重新验证 NocoDB 测试目标和读取权限。",
  write_api_unsupported: "当前目标的 Meta API 版本不支持本应用的构建入口。",
  write_outcome_unknown: "写入结果未知，需要确认资源的真实归属和标识。",
  write_receipt_has_no_id: "平台响应缺少资源 ID，需要人工核对。",
  write_rejected: "NocoDB 拒绝了当前步骤。请核对权限或接口返回。",
  executor_not_dispatched: "模型未发送步骤。请检查模型配置后再试。",
  table_name_conflict: "目标已有同名数据表。",
  field_name_conflict: "目标已有同名字段。",
  display_field_mismatch: "NocoDB 回读的显示字段与已确认方案不一致。",
  system_field_mismatch: "NocoDB 回读的系统主键与已核验记录不一致。",
  required_field_unsupported: "目标接口未验证必填字段约束，未发送搭建请求。",
};

function reason(code: string) {
  return reasons[code] ?? `步骤未通过检查（${code}）。`;
}

export function RunProgress({ runId }: { runId: string }) {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null);
  const [connection, setConnection] = useState("");
  const [resumeError, setResumeError] = useState("");
  const [pending, setPending] = useState(false);
  const [generation, setGeneration] = useState(0);
  const resumeRequestId = useRef<string | null>(null);
  const endpoint = `/api/v1/runs/${encodeURIComponent(runId)}`;

  useEffect(() => {
    const controller = new AbortController();
    let stream: EventSource | null = null;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let newest = -1;
    let reading = false;
    let dirty = false;

    async function read(): Promise<Snapshot | null> {
      if (controller.signal.aborted) return null;
      if (reading) { dirty = true; return null; }
      reading = true;
      try {
        const res = await fetch(endpoint, { cache: "no-store", signal: controller.signal });
        if (!res.ok) throw new Error("run_state_unavailable");
        const current = await res.json() as Snapshot;
        if (controller.signal.aborted) return null;
        if (current.last_seq >= newest) {
          newest = current.last_seq;
          setSnapshot(current);
        }
        setConnection("");
        return current;
      } catch {
        if (!controller.signal.aborted) setConnection("进度连接中断，正在重试…");
        return null;
      } finally {
        reading = false;
        if (dirty) { dirty = false; void read(); }
      }
    }

    async function connect() {
      const current = await read();
      if (controller.signal.aborted) return;
      if (!current) {
        retry = setTimeout(() => { void connect(); }, 1500);
        return;
      }
      if (["PAUSED", "COMPLETED", "FAILED"].includes(current.state)) return;
      stream = new EventSource(`${endpoint}/events?after_seq=${current.last_seq}`);
      stream.addEventListener("progress", (event: MessageEvent) => {
        if (Number(event.lastEventId) > newest) void read();
      });
      stream.addEventListener("close", () => {
        stream?.close();
        void connect();
      });
      stream.onerror = () => {
        stream?.close();
        if (controller.signal.aborted) return;
        setConnection("进度连接中断，正在重试…");
        retry = setTimeout(() => { void connect(); }, 1500);
      };
    }
    void connect();
    return () => { controller.abort(); stream?.close(); clearTimeout(retry); };
  }, [endpoint, generation]);

  async function resume() {
    setPending(true);
    setResumeError("");
    try {
      resumeRequestId.current ??= crypto.randomUUID();
      const res = await fetch(endpoint + "/resume", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ request_id: resumeRequestId.current }),
      });
      const body = await res.json();
      if (!res.ok) throw new Error(body.message ?? "无法继续搭建。");
      resumeRequestId.current = null;
      if (body.resume_result === "reconciliation_required") {
        setResumeError("请先人工核对上一次写入。该步骤没有可验证的资源 ID。");
      }
      setGeneration((value) => value + 1);
    } catch (error) {
      setResumeError(error instanceof Error ? error.message : "无法继续搭建。");
    } finally {
      setPending(false);
    }
  }

  return <section className="panel run-progress" aria-label="搭建进度">
    <h2>搭建进度</h2>
    <p role="status">{snapshot ? `V${snapshot.locked_version} · ${states[snapshot.state] ?? snapshot.state}` : "正在读取运行状态…"}</p>
    {connection && <p role="status">{connection}</p>}
    {snapshot?.reason && <p role="alert" className="error-text">{reason(snapshot.reason)}</p>}
    {snapshot && <>
      {snapshot.target && <p className="run-target">确认目标：{snapshot.target.label && `${snapshot.target.label} · `}{snapshot.target.instance}{snapshot.target.scope_hint && ` · ${snapshot.target.scope_hint}`}</p>}
      {snapshot.state === "COMPLETED" && <p>{snapshot.mode === "create_base" ? "已创建 NocoDB Base" : "已在指定 Base 创建表结构"}</p>}
      <p>{snapshot.mode === "create_base" ? "独立 Base" : "指定 Base"} · 已核验 {snapshot.verified_counts.table} 张表、{snapshot.verified_counts.field} 个字段、{snapshot.verified_counts.relation} 条关联</p>
      {snapshot.failure_receipt && <p className="run-target">失败回执：{[
        snapshot.failure_receipt.status && `HTTP ${snapshot.failure_receipt.status}`,
        snapshot.failure_receipt.request_id && `请求 ${snapshot.failure_receipt.request_id}`,
      ].filter(Boolean).join(" · ")}</p>}
      <ol className="run-steps">{snapshot.steps.map((step) => <li key={step.step_key}>
        <span>{phases[step.phase] ?? step.phase}{step.resource_label ? ` · ${step.resource_label}` : ""}</span>
        <strong>{states[step.status] ?? step.status}</strong>
        {step.reason && <small>{reason(step.reason)}</small>}
      </li>)}</ol>
      <VerifiedResources endpoint={endpoint} runId={runId} sequence={snapshot.last_seq} />
      {snapshot.access_links.map((link) => <a key={link.url} href={link.url} target="_blank" rel="noreferrer">{link.label} ↗</a>)}
      {snapshot.state === "PAUSED" && (snapshot.reconciliation_required
        ? <p>需要人工核对。已核验的对象会保留。</p>
        : <button type="button" className="primary-button" onClick={() => { void resume(); }} disabled={pending}>{pending ? "正在请求…" : "继续搭建"}</button>)}
      {resumeError && <p role="alert" className="error-text">{resumeError}</p>}
    </>}
  </section>;
}

const resourceKinds: Record<Resource["kind"], string> = {
  base: "Base", table: "数据表", field: "字段", relation: "关联",
};

function VerifiedResources({ endpoint, runId, sequence }: { endpoint: string; runId: string; sequence: number }) {
  const [open, setOpen] = useState(false);
  const [loaded, setLoaded] = useState<{ sequence: number; resources: Resource[] }>();
  const [failedAt, setFailedAt] = useState<number | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(`${endpoint}/resources`, { cache: "no-store", signal: controller.signal });
        if (!response.ok) throw new Error("resource evidence unavailable");
        const resources = await response.json() as Resource[];
        if (!controller.signal.aborted) setLoaded({ sequence, resources });
      } catch {
        if (!controller.signal.aborted) setFailedAt(sequence);
      }
    }
    void load();
    return () => controller.abort();
  }, [endpoint, open, retry, sequence]);

  const resources = loaded?.sequence === sequence ? loaded.resources : null;
  return <details className="run-resources" onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary>运行记录与已核验资源</summary>
    {open && <>
      <p className="run-target">运行 ID：<code>{runId}</code></p>
      {resources && (resources.length === 0 ? <p>暂无已核验资源。</p> :
        <ul className="run-steps">{resources.map((resource) => (
          <li key={`${resource.kind}:${resource.logical_ref}`}>
            <span>{resourceKinds[resource.kind]} · {resource.label}{resource.derived && " · 不计入新建数量"}</span>
            <code>{resource.platform_id}</code>
          </li>
        ))}</ul>)}
      {!resources && (failedAt === sequence ?
        <p role="alert">无法读取已核验资源。 <button type="button" className="secondary-button" onClick={() => {
          setFailedAt(null);
          setRetry((value) => value + 1);
        }}>重试</button></p> : <p role="status">正在读取已核验资源…</p>)}
    </>}
  </details>;
}
