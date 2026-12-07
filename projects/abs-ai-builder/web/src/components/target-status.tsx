"use client";

import { Database } from "lucide-react";
import { useEffect, useState } from "react";

type TargetReport = {
  target: { mode: "disabled" | "create_base" | "existing_base"; label: string | null };
  api_variant: "v3" | "v2" | "unknown";
  capabilities: {
    state: "not_configured" | "unavailable" | "readable";
    server_version: string | null;
    sampled_table: boolean;
    sampled_fields: number;
    reason: string | null;
  };
};

function reportProblem(reason: string | null): string {
  if (reason === "http_error_401" || reason === "http_error_403") return "目标未授予读取权限。";
  if (reason === "target_mismatch") return "平台返回的目标与配置不一致。";
  if (reason === "no_authorized_sample_base") return "尚未指定可读取结构的测试 Base。";
  if (reason === "no_sample_table") return "指定测试 Base 内没有可供探测的表。";
  return "当前无法验证 NocoDB 目标。";
}

export function TargetStatus() {
  const [report, setReport] = useState<TargetReport | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch("/api/v1/target/capabilities", {
          cache: "no-store", signal: controller.signal,
        });
        if (!response.ok) throw new Error("无法读取目标状态。");
        setReport((await response.json()) as TargetReport);
      } catch {
        if (!controller.signal.aborted) setError("无法读取目标状态。");
      }
    }
    void load();
    return () => controller.abort();
  }, [attempt]);

  function refresh() {
    setReport(null);
    setError("");
    setAttempt((current) => current + 1);
  }

  const info = report?.capabilities;
  const label = error || (!info ? "正在检查 NocoDB…" : info.state === "readable"
    ? "NocoDB 可读" : "NocoDB 未就绪");

  return (
    <details className="target-status">
      <summary><Database size={16} aria-hidden /> {label}</summary>
      <div className="target-status-details">
        {report?.target.label && <p>{report.target.label}</p>}
        {report && report.api_variant !== "unknown" && (
          <p>Meta API {report.api_variant} · 实例版本 {info?.server_version ?? "未报告"}</p>
        )}
        {info?.state === "readable" && <p>{info.sampled_table
          ? `已回读测试表结构，包含 ${info.sampled_fields} 个字段。`
          : reportProblem(info.reason)}</p>}
        {info?.state === "unavailable" && <p role="status">{reportProblem(info.reason)}</p>}
        {info?.state === "not_configured" && <p>尚未配置 NocoDB 测试目标。</p>}
        {info?.state === "readable" && <p>写入权限待确认后验证。</p>}
        <button type="button" className="secondary-button" onClick={refresh} disabled={!report && !error}>
          重新探测
        </button>
      </div>
    </details>
  );
}
