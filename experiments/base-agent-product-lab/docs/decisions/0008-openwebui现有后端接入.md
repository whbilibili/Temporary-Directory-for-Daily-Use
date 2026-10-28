# 0008：先将现有后端接入 OpenWebUI

日期：2026-10-14。状态：用户授权实施，OWUI-001 / T110。

用户在 Deep Agents 搭建请求后明确要求先连接现有后端。本轮保留 FastAPI + LangGraph 和已有模型配置，使用 OpenWebUI Pipe 转换 `/api/chat` 的自定义 SSE，不安装或迁移 Deep Agents。

OpenWebUI 保存聊天历史，并在每次请求中发送最近十轮文本作为权威上下文；后端新增可选 history，不再重复追加该类请求的内存历史。旧网页不传 history 时保持原行为。系统提示词、工具消息和附件不作为外部历史传入运行时。

Pipe 只显示后端已执行的工具结果与真实 citation，不把它们转成待执行 tool_calls。教程知识证据仍受原 RAG 红线约束；写需求交接原网页的写前审批入口，本轮不在 OpenWebUI 中执行写审批。

现有 OpenWebUI v0.11.4 容器可访问 `http://host.docker.internal:8100/health`。安装仅通过正常管理员认证接口，管理独立函数 `base_agent_runtime`，不替换 Hermes 或其他模型，不读取或改写用户认证数据库。密钥与运行证据放 git-ignored `.runtime/`。没有浏览器实测则明确标注 API 验证。
