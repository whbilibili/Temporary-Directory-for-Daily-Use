# 本地 Agent 架构实施计划

日期：2026-10-13。依据：用户本轮要求在此目录快速启动，以及 AI PM Skill OS 交接共识。原文保存于 references/2026-10-13-AI-PM-Skill-OS-Handoff.md。

目标：本地可打开的 Web Agent 架构，流式展示响应与工具执行。真实模型配置未确定时提供显式演示模式；不宣称完成真实模型验收或 ABS 写入闭环。

## 选择与边界

采用 Next.js + TypeScript 前端、FastAPI + LangGraph 后端。本地双进程启动，避免等待 Docker 构建。普通聊天 UI 可最快验证 SSE 与工具事件；CopilotKit/assistant-ui 后续按需评估。替代方案为纯 FastAPI 页面（更快但偏离默认前端）或完整 CopilotKit（集成范围更大）。

后端图为 agent → tools → agent → end，限制模型轮数、请求超时、输入规模；工具白名单及参数校验。示例工具读取合成销售数据做统计，无业务写操作。真实模型使用可配置的兼容接口适配器，密钥只在后端环境变量中使用。多轮上下文暂存内存，重启丢失。

## 文件与执行步骤

- [x] 1. 后端依赖与锁文件：app/agent-runtime/backend/pyproject.toml、uv.lock；本地 .venv。
- [x] 2. 工具：agent_server/tools.py，三个合成商机的统计工具，拒绝未注册工具及无效参数。
- [x] 3. 运行时：model.py、runtime.py，演示与兼容接口适配、LangGraph、SSE、有限循环和会话隔离。
- [x] 4. API：main.py、配置与错误边界；/health、/api/chat；仅通过本机前端使用。
- [x] 5. 网页：frontend/app，聊天、工具活动、模式状态、错误、清空会话；显示演示模式边界。
- [x] 6. 检查：后端参数/工具/会话/循环/模型适配测试、前端 typecheck/lint/build、双进程 HTTP 与流式工具 smoke。
- [x] 7. 启动：前端 3100、后端 8100（先检查占用）；提供 start/stop/status；保留实际记录，更新工作台状态。

## 验收

网页和健康检查可达；演示输入可经过真实 LangGraph 节点调用真实只读工具并显示结果；请求完成事件可验证；异常不泄漏密钥；相同会话可继续、不同会话隔离；有限循环触顶终止。真实模型只在获得有效配置后验收，T103 的原有完整标准保持不变。

## 暂缓

NocoDB、生产写操作、长期记忆、RAG、多 Agent、生成器 Skill、双客户端安装验证不在本轮。历史经历与本地实验分开记录。

执行证据见 sessions/2026-10-13-01.md 与 evals/results/agent-runtime-smoke-2026-10-13.json。所有完成项仅针对基础运行时。
