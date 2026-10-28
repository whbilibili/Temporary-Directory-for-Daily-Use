let currentTask = null;

const $ = (id) => document.getElementById(id);
const splitValues = (id) => $(id).value.split(",").map((item) => item.trim()).filter(Boolean);

$("probe-platform").addEventListener("click", async () => {
  const target = $("probe-result");
  target.innerHTML = '<p class="status">正在读取实时能力快照……</p>';
  try {
    const snapshot = await api("/api/platform/probe");
    target.innerHTML = `<article class="plan-card">
      <h3>${escapeHtml(snapshot.base.title)} · 只读连接成功</h3>
      <p>表数：${snapshot.base.table_count}；本次返回：${snapshot.page.returned_tables}；快照：<code>${snapshot.digest}</code></p>
      <p>${snapshot.tables.map((table) => `<span class="pill">${escapeHtml(table.title)} · ${table.field_count} 字段</span>`).join("")}</p>
      <p><strong>写入能力：${snapshot.capabilities.write_enabled_in_this_adapter ? "已启用" : "未启用"}</strong></p>
    </article>`;
  } catch (error) {
    target.innerHTML = `<p class="status">探测未完成：${escapeHtml(error.message)}</p>`;
  }
});

$("show-canary").addEventListener("click", async () => {
  const target = $("canary-result");
  target.innerHTML = '<p class="status">正在读取脱敏证据……</p>';
  try {
    const evidence = await api("/api/evidence/nocodb-canary");
    target.innerHTML = `<article class="plan-card">
      <h3>${escapeHtml(evidence.target.table_title)} · ${escapeHtml(evidence.status)}</h3>
      <p>目标：${escapeHtml(evidence.target.base_title)}；字段回读：${evidence.verification.schema.length}；合成记录：${evidence.verification.record_count}；Score 合计：${evidence.verification.score_sum}</p>
      <p><strong>未修改或删除已有资源：${evidence.safety.existing_resources_modified_or_deleted ? "否" : "是"}</strong>；写入自动重试：${evidence.safety.writes_retried_automatically ? "是" : "否"}</p>
      <p>证据摘要：<code>${escapeHtml(evidence.digest)}</code></p>
      <p class="status">边界：${evidence.limitations.map(escapeHtml).join("；")}</p>
    </article>`;
  } catch (error) {
    target.innerHTML = `<p class="status">证据未加载：${escapeHtml(error.message)}</p>`;
  }
});

$("show-real-app").addEventListener("click", async () => {
  const target = $("real-app-result");
  target.innerHTML = '<p class="status">正在读取脱敏真实应用证据……</p>';
  try {
    const evidence = await api("/api/evidence/real-application");
    target.innerHTML = `<article class="plan-card">
      <h3>真实项目＋缺陷应用 · ${escapeHtml(evidence.status)}</h3>
      <p>${evidence.target.tables.map((table) => `<span class="pill">${escapeHtml(table.title)}</span>`).join("")}</p>
      <p>项目：${evidence.verification.project_record_count}；缺陷：${evidence.verification.defect_record_count}；已关联：${evidence.verification.linked_defect_count}；待处理：${evidence.verification.pending_view_record_count}</p>
      <p>待处理顺序：<code>${evidence.verification.pending_view_titles.map(escapeHtml).join(" → ")}</code></p>
      <p>证据摘要：<code>${escapeHtml(evidence.digest)}</code></p>
    </article>`;
  } catch (error) {
    target.innerHTML = `<p class="status">证据未加载：${escapeHtml(error.message)}</p>`;
  }
});

$("task-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const payload = {
    goal: $("goal").value,
    workspace_ref: $("workspace").value,
    app_name: $("app-name").value,
    decisions: {
      object_scope: "project_defect",
      resolved_status: $("resolved-status").value,
      pending_statuses: splitValues("pending-statuses"),
      severity_order: splitValues("severity-order"),
      same_severity_sort: $("sort").value,
      date_semantics: "date_and_datetime",
      relation_required: $("relation-required").checked,
      on_delete: "restrict",
    },
  };
  currentTask = await api("/api/tasks", { method: "POST", body: JSON.stringify(payload) });
  renderPlan(currentTask);
});

$("confirm").addEventListener("click", async () => {
  currentTask = await api(`/api/tasks/${currentTask.task_id}/confirm`, {
    method: "POST",
    body: JSON.stringify({ plan_hash: currentTask.plan_hash, actor_ref: "local-demo-user" }),
  });
  $("task-meta").textContent = `状态：${currentTask.state} · 版本：v${currentTask.plan_version} · Hash：${currentTask.plan_hash}`;
  $("execution").classList.remove("hidden");
});

$("execute").addEventListener("click", async () => {
  await runExecution(async () => api(`/api/tasks/${currentTask.task_id}/execute`, {
      method: "POST",
      body: JSON.stringify({ confirmation_id: currentTask.confirmation.confirmation_id }),
    }));
});

$("execute-live").addEventListener("click", async () => {
  const phrase = $("live-authorization").value.trim();
  if (phrase !== "创建真实应用") {
    $("result").innerHTML = '<p class="status">请输入完整授权短语“创建真实应用”。</p>';
    return;
  }
  await runExecution(async () => api(`/api/tasks/${currentTask.task_id}/execute/nocodb`, {
      method: "POST",
      body: JSON.stringify({
        confirmation_id: currentTask.confirmation.confirmation_id,
        authorization_phrase: phrase,
      }),
    }));
});

async function api(path, options = {}) {
  const response = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  const body = await response.json();
  if (!response.ok) {
    const detail = body.detail?.message || body.detail || JSON.stringify(body);
    throw new Error(detail);
  }
  return body;
}

function renderPlan(task) {
  const plan = task.plan;
  $("review").classList.remove("hidden");
  $("execution").classList.add("hidden");
  $("task-meta").textContent = `状态：${task.state} · 版本：v${task.plan_version} · Hash：${task.plan_hash}`;
  $("plan-markdown").href = `/api/tasks/${task.task_id}/plan.md`;
  $("plan").innerHTML = `
    <article class="plan-card"><h3>${escapeHtml(plan.app.name)}</h3><p>${escapeHtml(plan.goal)}</p>
      <p><strong>目标用户：</strong>${escapeHtml(plan.product_brief.target_user)}</p>
      <p><strong>问题：</strong>${escapeHtml(plan.product_brief.problem)}</p>
      <p><strong>AI 角色：</strong>${escapeHtml(plan.product_brief.ai_role)}</p>
      <p>${plan.delivery_scope.objects.map((item) => `<span class="pill">${escapeHtml(item)}</span>`).join("")}</p></article>
    ${plan.tables.map((table) => `<article class="plan-card"><h3>${escapeHtml(table.name)}表</h3>
      <table><thead><tr><th>字段</th><th>类型</th><th>必填</th><th>枚举</th></tr></thead><tbody>
      ${table.fields.map((field) => `<tr><td>${escapeHtml(field.name)}</td><td>${field.type}</td><td>${field.required ? "是" : "否"}</td><td>${(field.options || []).map(escapeHtml).join(" / ")}</td></tr>`).join("")}
      </tbody></table></article>`).join("")}
    <article class="plan-card"><h3>待处理视图</h3><p>筛选：${plan.views[0].filter.values.map(escapeHtml).join(" / ")}</p>
      <p>主排序：${plan.views[0].sorts[0].option_order.map(escapeHtml).join(" → ")}；同级按创建时间 ${plan.views[0].sorts[1].direction === "asc" ? "升序" : "降序"}</p></article>
    <article class="plan-card"><h3>验收标准</h3><ul>${plan.acceptance_criteria.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul></article>
    <article class="plan-card"><h3>风险控制与边界</h3><ul>${plan.risk_controls.map((item) => `<li>${escapeHtml(item)}</li>`).join("")}</ul>
      <p>${plan.limitations.map((item) => `<span class="pill">${escapeHtml(item)}</span>`).join("")}</p></article>`;
  $("review").scrollIntoView({ behavior: "smooth" });
}

function renderResult(task) {
  const acceptance = task.acceptance;
  const resources = task.resource_map.resources;
  const isLive = task.resource_map.adapter === "nocodb-mcp-live-application";
  const urls = task.live_execution?.app_urls || {};
  $("result").innerHTML = `<article class="plan-card">
    <h3>${isLive ? "真实 NocoDB" : "本地模拟"}程序验收：<span class="${acceptance.execution_accuracy === "PASS" ? "pass" : "fail"}">${acceptance.execution_accuracy}</span></h3>
    <p>已创建 ${resources.filter((item) => item.type === "table").length} 张表${isLive ? "、1 个待处理视图，并写入 2＋5 条合成记录" : `、${resources.filter((item) => item.type === "field").length} 个字段、${resources.filter((item) => item.type === "record").length} 条合成记录`}。</p>
    <p>待处理视图顺序：<code>${acceptance.behavior.record_refs.join(" → ")}</code></p>
    ${isLive ? `<p>${urls.pending_view ? `<a class="text-link" href="${escapeHtml(urls.pending_view)}" target="_blank" rel="noopener">打开真实待处理视图</a>` : "平台未返回可打开链接"}</p><p>证据摘要：<code>${escapeHtml(task.live_execution.evidence.digest)}</code></p>` : ""}
    <p>业务质量审阅：<strong>${acceptance.quality_review.status}</strong>；程序通过不等于真实用户已接受业务方案。</p>
  </article>`;
}

async function runExecution(action) {
  $("result").innerHTML = '<p class="status">正在执行并回读验收，请勿重复提交……</p>';
  $("execute").disabled = true;
  $("execute-live").disabled = true;
  try {
    currentTask = await action();
    renderResult(currentTask);
  } catch (error) {
    $("result").innerHTML = `<p class="status">执行未完成：${escapeHtml(error.message)}</p>`;
  } finally {
    $("execute").disabled = false;
    $("execute-live").disabled = false;
  }
}

function escapeHtml(value) {
  return String(value).replace(/[&<>'"]/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#039;", '"': "&quot;" })[char]);
}

