"use client";

import { useEffect, useState } from "react";
import DynamicExecution from "./dynamic-execution";

type DesignField = { key: string; name: string; type: string; required: boolean; multiple: boolean;
  cardinality: string; options: string[]; target_table: string | null; reason: string };
type Table = { key: string; name: string; reason: string; display_field_key: string; fields: DesignField[] };
type Plan = { status: "planned"; spec: { app_name: string; purpose: string; assumptions: string[]; tables: Table[] };
  steps: { key: string; operation: string; depends_on: string[] }[]; plan_hash: string; limitations: string[];
  design_proof?: string; design_expires_at?: number };
type Clarification = { status: "needs_clarification"; questions: { question: string; options: string[] }[] };
const fieldLabels: Record<string, string> = { text: "单行文本", long_text: "长文本", number: "数字",
  date: "日期", single_select: "单选", user: "人员", relation: "关联" };
const cardinalityLabels: Record<string, string> = { many_to_one: "多对一", one_to_many: "一对多", many_to_many: "多对多" };
const operationLabels: Record<string, string> = { create_app: "创建应用", create_table: "创建表与基础字段",
  create_relation: "创建关联", read_and_verify: "回读核验" };

export default function AppDesigner() {
  const [request, setRequest] = useState("为销售团队设计客户与订单管理应用。一个客户可以有多张订单，每张订单只能属于一个客户。需要记录客户名称、联系方式，订单编号、金额、下单日期、订单状态。请自行补充必要字段并解释理由。");
  const [submitted, setSubmitted] = useState("");
  const [output, setOutput] = useState<Plan | Clarification | null>(null);
  const [answers, setAnswers] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [executionLocked, setExecutionLocked] = useState(false);
  useEffect(() => {
    const saved = localStorage.getItem("abs-dynamic-design-v1");
    if (saved) {
      try { const value = JSON.parse(saved); setRequest(value.request); setSubmitted(value.request); setOutput(value.output); }
      catch { localStorage.removeItem("abs-dynamic-design-v1"); }
    }
  }, []);

  async function generate(text = request) {
    if (!text.trim() || text.length > 2000) { setError("需求不能为空且不得超过2000字，请精简后重试。"); return; }
    setBusy(true); setError(""); setOutput(null); setAnswers({}); setSubmitted(text); setRequest(text);
    try {
      const response = await fetch("/api/apps/design", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ request: text }) });
      const result = await response.json();
      if (!response.ok) throw new Error(typeof result.detail === "string" ? result.detail : "请求未通过校验");
      setOutput(result);
      localStorage.setItem("abs-dynamic-design-v1", JSON.stringify({ request: text, output: result }));
    } catch (e) { setError(e instanceof Error ? e.message : "建模失败，未执行写入"); }
    finally { setBusy(false); }
  }

  function clarify() {
    if (output?.status !== "needs_clarification") return;
    const text = submitted + "\n补充说明：\n" + output.questions.map((q, i) => `${q.question}：${answers[i] || ""}`).join("\n");
    void generate(text);
  }
  const changed = !!output && request !== submitted;
  return <main style={{ maxWidth: 1150, margin: "auto", padding: 24 }}>
    <header><div><span className="eyebrow">ABS AGENT / 动态建模与受控执行</span><h1>让模型决定数据结构</h1></div>
      <a href="/build" className="quiet">固定两表执行演示</a></header>
    <p>模型决定表、字段和关联；生成方案和冻结预检不写入。只有在下方审批页确认后，才会创建独立NocoDB应用，不复用旧演示的审批令牌。</p>
    <section className="panel">
      <label htmlFor="design-request">业务需求（请勿填写密钥或真实业务数据）</label>
      <textarea id="design-request" rows={6} maxLength={2000} value={request} disabled={busy || executionLocked} onChange={e => setRequest(e.target.value)} />
      <p>范围：1—4张表，每表最多12字段；7种基础类型；支持多对一、一对多和多对多关联，人员字段支持单选或多选。不预设需求/缺陷等业务骨架。</p>
      <button className="send" disabled={busy || executionLocked || !request.trim()} onClick={() => void generate()}>{busy ? "真实模型建模中…" : "生成动态模型（不写入）"}</button>
      {error && <p role="alert" className="error">{error}</p>}
    </section>
    {changed && <p role="alert">输入已变化，下方为旧方案；请重新生成，不代表当前需求。</p>}
    {output?.status === "needs_clarification" && <section className="panel">
      <h2>先补充关键业务判断</h2>
      {output.questions.map((q, i) => <fieldset key={i}><legend>{q.question}</legend>
        {q.options.map(option => <label key={option} className="choice"><input type="radio" name={`question-${i}`} checked={answers[i] === option}
          onChange={() => setAnswers({ ...answers, [i]: option })} />{option}</label>)}
        <label className="choice">自定义：<input type="text" maxLength={180} value={q.options.includes(answers[i]) ? "" : answers[i] || ""}
          onChange={e => setAnswers({ ...answers, [i]: e.target.value })} /></label>
      </fieldset>)}
      <button className="send" disabled={busy || changed || output.questions.some((_, i) => !answers[i]?.trim())} onClick={clarify}>补充后重新建模</button>
    </section>}
    {output?.status === "planned" && <>
      <section className="panel" aria-live="polite"><h2>{output.spec.app_name}</h2><p>{output.spec.purpose}</p>
        <p>模型提出{output.spec.tables.length}张表、{output.spec.tables.reduce((n, t) => n + t.fields.length, 0)}个字段、
          {output.spec.tables.reduce((n, t) => n + t.fields.filter(f => f.type === "relation").length, 0)}个关联。</p>
        {output.spec.tables.map(table => <article key={table.key}>
          <h3>{table.name}</h3><p>对象设计理由：{table.reason}</p>
          <table><thead><tr><th>字段</th><th>类型与规则</th><th>业务理由</th></tr></thead><tbody>
            {table.fields.map(field => <tr key={field.key}><td>{field.name}{table.display_field_key === field.key ? "（主展示）" : ""}</td>
              <td>{fieldLabels[field.type]}{field.type === "user" ? (field.multiple ? " · 多选" : " · 单选") : ""}
                {field.type === "relation" ? ` · ${cardinalityLabels[field.cardinality] || field.cardinality}` : ""}
                {field.required ? " · 建议必填" : " · 可空"}
                {field.options.length > 0 && <div>{field.options.join("／")}</div>}
                {field.target_table && <div>指向：{output.spec.tables.find(t => t.key === field.target_table)?.name}；{field.cardinality === "many_to_one" ? "每条源记录至多关联一条目标记录" : "每条源记录可关联多条目标记录"}</div>}</td>
              <td>{field.reason}</td></tr>)}
          </tbody></table>
        </article>)}
        <h3>模型的假设（请重点审核）</h3>
        {output.spec.assumptions.length ? <ul>{output.spec.assumptions.map((a, i) => <li key={i}>{a}</li>)}</ul> : <p>模型未列出额外假设，不代表不存在遗漏。</p>}
      </section>
      <section className="panel"><h2>代码编译出的依赖计划 · 未执行</h2>
        <ol>{output.steps.map(step => <li key={step.key}>{operationLabels[step.operation]} · {step.key}
          <small>依赖：{step.depends_on.join("、") || "无"}</small></li>)}</ol>
        <p>计划指纹：<code>{output.plan_hash.slice(0, 16)}…</code></p>
        <ul>{output.limitations.map(l => <li key={l}>{l}</li>)}</ul>
        <h3>你需要判断</h3><p>对象是否遗漏？字段类型是否合适？关联方向和基数是否正确？假设是否符合业务？结构校验不能替代这些判断。</p>
      </section>
      <DynamicExecution spec={output.spec} proof={output.design_proof} expires={output.design_expires_at}
        sourceHash={output.plan_hash} changed={changed || busy} onLockChange={setExecutionLocked} />
    </>}
    <style jsx>{`
      .panel{border:1px solid #e2e6e3;border-radius:12px;background:white;padding:24px;margin:20px 0}
      p{color:#64736c;line-height:1.8}textarea{display:block;width:100%;margin:12px 0;padding:12px;border:1px solid #cfd8ce;border-radius:8px;font:inherit}
      table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:12px 8px;border-bottom:1px solid #e2e6e3;font-size:14px;vertical-align:top}th:first-child,td:first-child{width:22%}th:nth-child(2),td:nth-child(2){width:35%}
      article{margin:28px 0}small{display:block;color:#64736c;margin-bottom:12px;word-break:break-word}fieldset{margin:20px 0;padding:16px;border:1px solid #dfe6df}.choice{display:block;padding:8px}.choice input{margin-right:8px}code{word-break:break-all}
    `}</style>
  </main>;
}
