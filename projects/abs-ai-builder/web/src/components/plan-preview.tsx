"use client";

import { Boxes } from "lucide-react";
import { useEffect, useState } from "react";
import { ConfirmBuild, type ConfirmedRun } from "./confirm-build";

type PlanField = { ref: string; name: string; type: string; config: { options?: string[] } };
type PlanTable = { ref: string; name: string; description: string; fields: PlanField[] };
type PlanRelation = { ref: string; name: string; source_table_ref: string; target_table_ref: string };

type Plan = {
  app: { name: string; description: string };
  version: number;
  status?: "review" | "confirmed";
  tables: PlanTable[];
  relations: PlanRelation[];
};
type Change = {
  operation: string; kind: string; ref: string; reason: string;
  before: { name?: string } | null; after: { name?: string } | null;
};
type Projection = { plan: Plan; plan_hash?: string; diff: { base_version: number; changes: Change[] } | null };

const fieldTypes: Record<string, string> = {
  short_text: "短文本", long_text: "长文本", phone: "电话", number: "数值",
  date_time: "日期时间", person: "人员", single_select: "单选", decimal: "十进制",
};

export function PlanPreview({ active, sessionId, version, versions = [], onConfirmed }: {
  active: boolean; sessionId?: string; version?: number | null; versions?: { version: number }[];
  onConfirmed?: (run: ConfirmedRun) => void;
}) {
  const [loaded, setLoaded] = useState<{ key: string; data: Projection } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [selection, setSelection] = useState<{ currentKey: string; version: number } | null>(null);
  const currentKey = sessionId && version ? sessionId + "/" + version : null;
  const chosenVersion = selection?.currentKey === currentKey ? selection?.version : version;
  const endpoint = sessionId && chosenVersion
    ? `/api/v1/sessions/${encodeURIComponent(sessionId)}/plans/${chosenVersion}` : null;

  useEffect(() => {
    if (!endpoint) return;
    const address = endpoint;
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(address, {
          cache: "no-store", signal: controller.signal,
        });
        if (!response.ok) throw new Error("无法读取方案。");
        const result = await response.json() as Projection;
        if (!controller.signal.aborted) setLoaded({ key: address, data: result });
      } catch {
        if (!controller.signal.aborted) setProblem(address);
      }
    }
    void load();
    return () => controller.abort();
  }, [endpoint]);

  const data = loaded?.key === endpoint ? loaded?.data : null;
  const plan = data?.plan;
  const tableNames = new Map(plan?.tables.map((table) => [table.ref, table.name]));

  return (
    <section className={`panel plan-panel ${active ? "pane-active" : "pane-inactive"}`} aria-labelledby="plan-title">
      <header className="pane-heading">
        <h2 id="plan-title"><Boxes size={20} aria-hidden /> 方案</h2>
        {chosenVersion && currentKey && versions.length > 1 ? (
          <label className="version-picker">方案版本 <select value={chosenVersion} onChange={(event) => {
            setSelection({ currentKey, version: Number(event.target.value) });
          }}>
            {versions.map((item) => <option value={item.version} key={item.version}>V{item.version}</option>)}
          </select></label>
        ) : plan && <span>V{plan.version}</span>}
      </header>
      {!endpoint ? <p className="pane-empty">当前没有应用方案。</p>
        : !plan ? <p role={problem === endpoint ? "alert" : "status"}>{problem === endpoint ? "无法读取方案。" : "正在读取方案…"}</p>
        : <div className="plan-content">
          <h3>{plan.app.name}</h3>
          <p>{plan.app.description}</p>
          {plan.status && <p className="pane-empty">{plan.status === "confirmed" ? "已确认" : "待审阅"}</p>}
          {data.diff && <details>
            <summary>与 V{data.diff.base_version} 的差异</summary>
            <ul>{data.diff.changes.map((change) => <li key={change.ref}>
              {({add: "新增", remove: "删除", update: "修改"})[change.operation] ?? change.operation}
              {change.after?.name || change.before?.name || change.ref}
              {change.reason !== "direct" && <span>依赖变更</span>}
            </li>)}</ul>
          </details>}
          {plan.tables.map((table) => (
            <details key={table.ref} open>
              <summary>{table.name}</summary>
              <p>{table.description}</p>
              <ul>{table.fields.map((field) => (
                <li key={field.ref}>
                  {field.name} <span>{fieldTypes[field.type] ?? field.type}</span>
                  {field.config.options && <p>{field.config.options.join("、")}</p>}
                </li>
              ))}</ul>
            </details>
          ))}
          {plan.relations.length > 0 && <>
            <h4>表关联</h4>
            <ul>{plan.relations.map((relation) => (
              <li key={relation.ref}>{tableNames.get(relation.source_table_ref)} → {tableNames.get(relation.target_table_ref)}（{relation.name}，多对一）</li>
            ))}</ul>
          </>}
          <MarkdownPreview key={`markdown:${endpoint}`} endpoint={endpoint} />
          {sessionId && plan.version === version && data.plan_hash && (
            <ConfirmBuild key={`confirmation:${endpoint}`} sessionId={sessionId} version={plan.version} planHash={data.plan_hash} onConfirmed={onConfirmed} />
          )}
        </div>}
    </section>
  );
}

function MarkdownPreview({ endpoint }: { endpoint: string }) {
  const [markdown, setMarkdown] = useState<string | null>(null);
  const [problem, setProblem] = useState(false);

  async function load(open: boolean) {
    if (!open || markdown !== null) return;
    try {
      const response = await fetch(`${endpoint}?view=markdown`, { cache: "no-store" });
      if (!response.ok) throw new Error("Markdown unavailable");
      setMarkdown(await response.text());
      setProblem(false);
    } catch {
      setProblem(true);
    }
  }

  return <details onToggle={(event) => { void load(event.currentTarget.open); }}>
    <summary>Markdown 预览</summary>
    {markdown !== null ? <pre className="markdown-preview">{markdown}</pre>
      : <p role={problem ? "alert" : "status"}>{problem ? "无法读取 Markdown。" : "正在读取 Markdown…"}</p>}
  </details>;
}
