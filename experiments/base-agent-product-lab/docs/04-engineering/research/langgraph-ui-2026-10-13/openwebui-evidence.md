# Open WebUI 选型证据（2026-10-13）

结论：Open WebUI 是完整可自托管的多用户 AI 工作台，LangGraph 通过官方 Pipelines 示例或自写 OpenAI-compatible API / Pipe 接入，不能当成原生 LangGraph SDK 前端。官方仓库页面当前显示约 155k stars（2026-10-13 页面快照，取整数；非历史统计）。[官方仓库](https://github.com/open-webui/open-webui)

## LangGraph 与许可证边界

- 官方 Pipelines 仓库提供 `langgraph_pipeline` 示例，使用 LangGraph stream writer 和 custom streaming，并明确支持 `<think>` 展示。需安装 Pipelines 并上传示例，不是即填 LangGraph deployment URL 即拥有 threads/interrupt/resume 全套 UI。[官方示例](https://github.com/open-webui/pipelines/blob/main/examples/pipelines/integrations/langgraph_pipeline/README.md)
- 接已有 FastAPI 的适配建议（工程推断）：暴露 OpenAI-compatible streaming endpoint；普通文本接入成本中等，LangGraph 工具事件、状态、interrupt/resume 则需要显式映射，不能假定 Open WebUI native tool approval 能拦住外部 LangGraph 内部执行的工具。
- v0.6.6+ 为 Open WebUI License，官方明确不是 OSI-approved 开源许可；源公开、免费本地运行但存在品牌保留条款。≤50 用户/30 天可以满足品牌移除例外，其他情况参考完整条款。v0.6.5 及更早 BSD-3-Clause，但不应为避许可而直接推荐旧版作为当前安全部署。[官方许可证说明](https://docs.openwebui.com/license/) · [完整 LICENSE](https://github.com/open-webui/open-webui/blob/main/LICENSE)

## 1. 核心对话

| 细项 | 核实结果 |
|---|---|
| 流式响应 | 原生支持。聊天流 SSE；另有 Socket.IO / WebSocket 做实时事件、连接协调，不应一概说只用 WebSocket。[性能文档](https://docs.openwebui.com/troubleshooting/performance/) · [API 流](https://docs.openwebui.com/reference/server-side-tool-calling/) |
| 多模型切换 | 有模型选择、多模型并排比较；连接 Ollama、OpenAI-compatible 等。[Features](https://docs.openwebui.com/features/) |
| 会话管理 | 原生搜索标题/消息/标签，支持置顶、归档、标签、文件夹、导出，筛选前缀可组合。[History & Search](https://docs.openwebui.com/features/chat-conversations/chat-features/history-search/) |
| Token/费用 | 原生捕获和汇总 provider token usage，模型应启用 Usage capability；没有 usage 时可能无统计。管理员 Analytics 支持输入/输出 token 与模型分布；官方费用文档要求按 provider 费率自行计算，不能表述为原生精确账单。[Analytics](https://docs.openwebui.com/features/administration/analytics/) |
| 语音 | 原生语音输入/STT、TTS、语音模式；实际引擎需配置。[Chat Features](https://docs.openwebui.com/features/chat-conversations/chat-features/) |

## 2. Agent 能力

| 细项 | 核实结果 |
|---|---|
| Thinking | 原生实时解析 `<think>` tags 和 `reasoning_content` / `reasoning` / `thinking` delta，折叠展示。取决于模型是否公开相应内容；不是任意 LangGraph 内部状态自动显示。[Reasoning Models](https://docs.openwebui.com/features/chat-conversations/chat-features/reasoning-models/) |
| 工具名称/参数/返回 | 原生 native tool calling UI，工具结果可内联，Rich UI 返回可渲染 iframe，参数可传给 iframe；插件可发 status。外部 LangGraph 工具事件需桥接映射，不自动复用这些能力。[Rich UI](https://docs.openwebui.com/features/extensibility/plugin/development/rich-ui/) · [Tools](https://docs.openwebui.com/features/extensibility/plugin/tools/) |
| 危险操作确认 | 当前原生 **Tool Approval 实验性、默认关闭**。管理员启用 `ENABLE_TOOL_PERMISSIONS`，用户选 Ask for approval 后工具调用呈 Allow/Deny；并非自动识别危险工具的独立风险策略。Automations / channel replies 始终 full access。此机制只覆盖该工作台执行的工具，不能自动保护外部 LangGraph 内部工具。[Tools / Tool Approval](https://docs.openwebui.com/features/extensibility/plugin/tools/) |
| 跨会话记忆 | 原生用户 Memory，可跨聊天记住信息和由内置工具管理；与 LangGraph Store/checkpointer 是两个独立系统，需确定事实源。[Memory](https://docs.openwebui.com/features/chat-conversations/memory/) |
| Cron/定时 | 当前原生 Automations，支持一次/每小时/日/周/月与 custom RRULE，可暂停、Run Now、运行历史、权限门控。是定时提示词执行能力，**不是标准 Cron 表达式调度器**；可走正常 pipelines，但 LangGraph 接入执行语义需验证。[Automations](https://docs.openwebui.com/features/chat-conversations/chat-features/automations/) |

## 3. 用户和权限

- 原生多用户；Admin/User/Pending 系统角色，组、资源权限及功能开关。SSO/OIDC/OAuth、LDAP 均有官方配置。[Authentication & Access](https://docs.openwebui.com/features/authentication-access/) · [Roles](https://docs.openwebui.com/features/authentication-access/rbac/roles/)
- 自研 JWT 集成成本（推断）：若可做 OIDC provider，走已有 OIDC；若只已有 JWT，可用验证 JWT 的认证网关，注入 trusted email/name/groups/role headers，成本中等，需映射身份和组。不能直接把任意自研 JWT 当 WebUI 签发 JWT 使用。必须让后端只由可信网关触达并剥掉外部伪造身份头。[SSO / Trusted Header](https://docs.openwebui.com/features/authentication-access/auth/sso/) · [Hardening](https://docs.openwebui.com/getting-started/advanced-topics/hardening/)

## 4. 文件与工作区

| 细项 | 核实结果 |
|---|---|
| 文件浏览/编辑 | 基础产品有 Knowledge 的文件树、预览/索引文本编辑和 Notes；真正执行工作区文件树/文本编辑面板通过 **额外部署的 Open Terminal 服务** 提供，UI 是官方集成。可上传、下载、预览、编辑、新建/删除。[Knowledge](https://docs.openwebui.com/features/workspace/knowledge/) · [Open Terminal File Browser](https://docs.openwebui.com/features/open-terminal/file-browser/) |
| Web 终端/PTY | 官方集成 Terminal Pane，连接 Open Terminal 后有真实交互 Shell 和每个 Agent 命令标签；代理用 WebSocket。只安装 Open WebUI 本体没有这台执行机器；本次 Terminal Pane 文档未明确使用 PTY 字样，因此严格 PTY 实现未确认。[Terminal Pane](https://docs.openwebui.com/features/open-terminal/terminal-pane/) |
| Git 状态 | Open Terminal 能运行 git 命令；**未确认 Open WebUI 本体有专门 Git 状态/branch/diff 面板**。官方称独立项目 **Open WebUI Computer** 提供 files/editor/terminal/git，应单独评估，不可算入本体。[Open Terminal 边界](https://docs.openwebui.com/features/open-terminal/) |

注意：Open Terminal 是额外 action runtime，可 Docker 隔离或 host；企业 `Terminals` fleet orchestrator 的生产使用要求 Enterprise license，不能把全部隔离/配额功能当免费本体。[生态边界](https://docs.openwebui.com/ecosystem/open-terminal/)

## 5. 知识与搜索

- 原生文档上传/知识库、RAG 与 Full Context、hybrid BM25/vector/rerank、检索引用；默认 ChromaDB，可配 PGVector 等。异步处理需等待。[Knowledge Bases](https://docs.openwebui.com/features/workspace/knowledge/)
- 原生联网搜索开关及工具，外部搜索 provider（SearXNG/Google/Tavily 等）需配置，不表示免费搜索基础设施包含在容器中。[Tools Native Features](https://docs.openwebui.com/features/extensibility/plugin/tools/)

## 6. 部署与扩展

- 前端 SvelteKit；后端 Python/FastAPI，生产由 FastAPI 服务已构建前端。[官方 .env 示例](https://github.com/open-webui/open-webui/blob/main/.env.example)
- 本地默认 SQLite；扩展时共享 PostgreSQL、Redis（Socket.IO pub/sub），外部安全向量数据库以及 S3/GCS/Azure 或共享文件存储，统一 `WEBUI_SECRET_KEY`。[Scaling](https://docs.openwebui.com/getting-started/advanced-topics/scaling/) · [Redis](https://docs.openwebui.com/tutorials/integrations/redis/)
- 官方 Docker quick start，官方 Kubernetes Helm chart。多副本受共享存储/数据库/向量库制约，默认本地 SQLite/ChromaDB 不能直接多副本。[Docker Quick Start](https://docs.openwebui.com/getting-started/quick-start/) · [Kubernetes](https://docs.openwebui.com/deployment/kubernetes/)

## 一句话与场景

**一句话：** 面向团队的一站式多模型 AI 工作台，复用账号、知识、会话和工具生态，通过适配层承载 LangGraph。

**最适合：** 希望尽快获得成熟聊天产品、多用户、SSO、RAG、语音、模型管理；可接受官方品牌及额外桥接投入。

**最不适合：** 以自研 Next.js 产品和 AppSpec 预览/审批为中心，希望细粒度 graph state/interrupt 原生绑定；要求最新版严格 OSI 许可、无条件白标；只安装一容器就期望全部沙箱/PTY/Git 开发工作台。

**对本项目：** 可做完整工作台备选；若坚持现有 Next.js + FastAPI + LangGraph 并将 AppSpec 审批/业务卡片嵌入主流程，应先比较 LangGraph 原生 React 适配组件方案。两套 Agent loop 并存（Open WebUI native tool loop 与 LangGraph loop）需明确执行归属、记忆归属与审批归属，避免 UI 的 Allow/Deny 被误认为后端不可绕过授权。
