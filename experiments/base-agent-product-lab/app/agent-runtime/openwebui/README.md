# 将现有 Agent 后端接入 OpenWebUI

目标前端：<http://localhost:3000>，函数/模型 ID `base_agent_runtime`，显示名「本地 Agent · LangGraph」。当前复用 FastAPI + LangGraph + 后端已有模型配置，本轮不引入 Deep Agents。现有 Hermes 与其他连接不受安装器影响。

当前已通过用户正常登录手工导入并启用，两轮金额/数量与上下文实测正确，访问日志均成功。没有配置管理员 Key，未运行自动安装或认证 API smoke 脚本；以下为可选维护方式，已完成接入不需要再配置 Key。详见会话交接。

## 自动安装（管理员）

1. 登录 OpenWebUI，头像 → 设置 → 账户 → API Keys，生成管理员 Key。没有该选项时由管理员在管理面板设置中开启 API Key 功能。若启用了 Key 端点限制，需允许函数管理、模型列表、聊天接口。
2. 在 `app/agent-runtime/.runtime/openwebui.env` 填写 `OPENWEBUI_API_KEY=...`。可选 `OPENWEBUI_URL=http://127.0.0.1:3000`。文件不要提交或分享到聊天。若使用普通登录 access token，可用 `OPENWEBUI_ACCESS_TOKEN`；安装器不会读取浏览器 cookie 或认证数据库。
3. 从工作台根执行：

```sh
app/agent-runtime/backend/.venv/bin/python app/agent-runtime/openwebui/install.py
app/agent-runtime/backend/.venv/bin/python app/agent-runtime/openwebui/smoke.py
```

安装器仅创建/更新自己的函数、在未激活时启用，并检查模型可见。不会调用会删除其他函数的 `/sync`，不会修改其他模型，也不会覆盖已有 Valves。首次默认后端地址 `http://host.docker.internal:8100`；当前 macOS Docker 容器到后端已验证可达。

## 手工导入

管理面板 → Functions/函数 → Import/导入，选择 [base_agent_runtime.json](base_agent_runtime.json)，导入后开启函数旁边的启用开关。也可新建函数、ID 填 `base_agent_runtime`、复制 [agent_pipe.py](agent_pipe.py) 内容并保存启用。刷新聊天页，在模型列表选「本地 Agent · LangGraph」。

可重生成导入文件：

```sh
app/agent-runtime/backend/.venv/bin/python app/agent-runtime/openwebui/install.py --export app/agent-runtime/openwebui/base_agent_runtime.json
```

Valves 的 `BACKEND_URL` 是 **OpenWebUI 服务端**访问的地址；Docker 中 `localhost` 指容器自己。`APPROVAL_UI_URL` 是 **浏览器**打开的原网页地址，默认 `http://localhost:3100`。后端 `.env` 中的模型 Key 不需复制到 Pipe。

## 使用和边界

先问「调用 summarize_sales 统计全部合成商机」，预期工具结果 3 条、56000；再问「只统计金额不少于20000的商机」，预期 1 条、28000。这些是三个合成记录，不代表真实业务数据。文字流和工具结果保存在聊天消息中，真实引用使用 OpenWebUI source 事件；没有事件接收器时退回官方原文链接及命中片段。

OpenWebUI 最近二十条 user/assistant 消息作为权威历史传入。总历史最多64000字符、单条历史16000字符、当前提问4000字符。旧网页不传 history 时仍用后端内存会话。Pipe 去除自己的工具/引用卡片，忽略外部系统提示词，拒绝附件、多模态和待执行外部工具消息。标题/标签等后台任务不调用后端。停止生成会关闭上游连接，已发生的模型费用无法撤销。

教程知识库当前默认未启用，教程问题会拒答。本轮仅连接并映射既有 RAG 事件；不改语料配置，不宣称真实 RAG 质量验证完成。NocoDB 写需求链接到原网页「写前审批」面板，Pipe 不调用 `/api/plan` 或 `/api/approve`。不要给此模型再挂 OpenWebUI 外部工具以重复执行。

聊天账户与历史由 OpenWebUI 管理，后端仍是仅用于本机的服务。会话 ID 按用户+聊天隔离，缺少身份或聊天 ID 的 API 请求使用独立 UUID；这不等于后端增加了账号鉴权。`smoke.py` 走正常认证的 OpenWebUI API，报告只放 `.runtime/openwebui-api-smoke.json`，包括真实模型两轮上下文与合成统计、知识库未配置拒答；API 通过不代表浏览器引用卡片已实测。

验证：在 backend 运行 `.venv/bin/python -m pytest -q tests/test_openwebui_history.py tests/test_openwebui_pipe.py tests/test_openwebui_install.py tests/test_rag_api.py tests/test_nocodb_guard.py tests/test_planning_gate.py` 和 `.venv/bin/ruff check agent_server tests ../openwebui`。

本轮运行结果和安装状态以 [会话交接](../../../sessions/2026-10-14-11.md) 为准。
