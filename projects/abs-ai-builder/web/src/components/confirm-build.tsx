"use client";

import { useRef, useState } from "react";
import type { components } from "../lib/generated/api";

type Preview = components["schemas"]["TargetPreview"];
export type ConfirmedRun = components["schemas"]["ConfirmResponse"];

export function ConfirmBuild({ sessionId, version, planHash, onConfirmed }: {
  sessionId: string; version: number; planHash: string; onConfirmed?: (run: ConfirmedRun) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [problem, setProblem] = useState("");
  const [pending, setPending] = useState(false);
  const [confirmed, setConfirmed] = useState<ConfirmedRun | null>(null);

  async function open() {
    setPreview(null);
    setProblem("");
    dialog.current?.showModal();
    try {
      const response = await fetch("/api/v1/target/capabilities", { cache: "no-store" });
      if (!response.ok) throw new Error("无法读取 NocoDB 目标。");
      const data = await response.json() as Preview;
      if (!data.target_key) throw new Error("当前没有已验证可读的 NocoDB 测试目标。");
      if (data.api_variant !== "v3") throw new Error("此目标可只读访问，搭建需要 Meta API v3。");
      setPreview(data);
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "无法读取构建目标。");
    }
  }

  async function confirm() {
    if (!preview?.target_key || pending) return;
    setPending(true);
    setProblem("");
    try {
      const response = await fetch(`/api/v1/sessions/${encodeURIComponent(sessionId)}/confirmations`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ version, plan_hash: planHash, target_key: preview.target_key }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.message ?? "无法确认构建。");
      setConfirmed(data);
      onConfirmed?.(data);
      dialog.current?.close();
    } catch (error) {
      setProblem(error instanceof Error ? error.message : "无法确认构建。");
    } finally {
      setPending(false);
    }
  }

  return <>
    {confirmed ? <p role="status">V{confirmed.locked_version} 已锁定，构建状态为 {confirmed.state}。</p>
      : <button className="primary-button" type="button" onClick={() => { void open(); }}>确认搭建</button>}
    <dialog ref={dialog} className="confirm-dialog" aria-labelledby="confirm-title" onCancel={(event) => {
      if (pending) event.preventDefault();
    }}>
      <h2 id="confirm-title">确认搭建 V{version}</h2>
      {problem && <p role="alert" className="error-text">{problem}</p>}
      {!preview && !problem && <p role="status">正在读取目标…</p>}
      {preview && <>
        <p>{preview.target.mode === "create_base" ? "在测试工作空间创建独立 Base" : "在指定测试 Base 创建表和字段"}</p>
        <p>{preview.target.label} {preview.scope_hint} · {preview.instance} · Meta API {preview.api_variant}</p>
        {preview.writes_enabled === false && <p>写入开关已关闭，确认后运行将排队。</p>}
      </>}
      <div className="dialog-actions">
        <button className="secondary-button" type="button" disabled={pending} onClick={() => dialog.current?.close()}>取消</button>
        <button className="primary-button" type="button" disabled={!preview || pending} onClick={() => { void confirm(); }}>
          {pending ? "正在提交…" : "确认并提交"}
        </button>
      </div>
    </dialog>
  </>;
}
