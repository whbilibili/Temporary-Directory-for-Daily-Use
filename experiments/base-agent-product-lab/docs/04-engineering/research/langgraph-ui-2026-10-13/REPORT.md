# LangGraph 对话式 Web UI 选型调研

核验日期：2026-10-13（Asia/Shanghai）。研究对象：六个候选、六个维度、每个候选 22 项检查点，共 132 项。基于官方文档与公开仓库；这是选型调研，不是已完成的安装与兼容性实测。

## 结论先行

**当前项目若继续保留 Next.js + FastAPI + LangGraph，我建议先做 assistant-ui 的小规模替换验证；CopilotKit 为强调人机协作和共享状态的备选。若你要的是 Open WebUI 那样的“装好就有账号、历史、知识库”的完整产品，则优先比较 LibreChat 与现有 Open WebUI，而不是把 React 组件库当成成品平台。** 这是结合本地项目的工程判断，不是性能测评分数，也尚未形成最终选型决策。

assistant-ui 可用自定义 Runtime 适配现有 SSE，保留后端；CopilotKit 的官方 FastAPI 路线要求 AG-UI 事件适配。二者都提供工具与交互 UI，但账号、权限、知识和调度仍有大量后端工作。完整平台能节省聊天产品开发，却会引入另一套用户、会话、工具循环和存储，因此外接自研图的中断恢复、身份映射与审批归属是决定性问题。

**严格开源口径要修正：Open WebUI v0.6.6+ 官方明确不是 OSI-approved 许可。** 本报告将其作为市场主流对照项，另外五个候选核心采用 MIT/Apache-2.0。不能把新版 Open WebUI 记为纯 BSD，也不建议为了白标直接用多年旧版绕过维护问题。[许可说明](https://docs.openwebui.com/license/)

## 研究口径

“原生”指框架确实提供组件或产品；不代表无需配置。“组件+开发”指有UI原语，实际执行、数据或权限仍由应用实现。“实验性”需要管理员开启、版本锁定与POC。“未确认”是本轮一手资料不足，不等于绝对不存在。“工程推断”表示集成成本判断，不是官方报价或工期保证。

本轮按当前官方文档/主分支核查，尤其 LibreChat 多个页面标注 Latest (dev)，一些工作区、调度功能为实验性；不能据文档页面就认定你任一Docker稳定镜像包含全部功能。采购/迁移前必须固定release、npm依赖、镜像digest再测试。

会话历史 ≠ 跨会话语义Memory；附件上传 ≠ 完整RAG；Artifact ≠ 服务器文件工作区；执行Bash ≠ 可交互PTY；能运行git ≠ 原生Git状态面板；有确认卡片 ≠ 后端不可绕过授权。Thinking仅能显示模型/Agent明确输出的可展示信息，不能从UI恢复隐藏推理。

## 候选与主流性

GitHub stars只是2026-10-13的受关注度快照，不代表功能成熟度或性能。数字来自官方API或当日GitHub页面，详见 repository-snapshot.json。

| 候选 | 类型 | Stars快照 | LangGraph接入方式 | 许可边界 |
| --- | --- | --- | --- | --- |
| Open WebUI | 完整聊天工作台 | 155,215（API） | 官方 Pipelines 示例或兼容聊天 API / Pipe 桥接；不是直接连接 LangGraph Server 即获得完整 graph UI。 | 新版 Open WebUI License；v0.6.6+ 官方明确非 OSI-approved |
| LibreChat | 完整聊天与 Agent 工作台 | 约45.6k（GitHub页面） | 有自带 Agent 系统；可通过自定义兼容 endpoint 承载外部 Agent，但不等于现成的任意 LangGraph Deployment 直连客户端。 | MIT |
| Chainlit | Python 对话应用框架 | 12,513（API） | 官方 Python 示例直接调用 LangGraph graph.stream，配 callback / Message / Step；不是原样消费现有自定义 SSE。 | Apache-2.0 |
| CopilotKit | 嵌入产品的 Agent UI + Runtime | 37,978（API） | 官方 LangGraph adapter；自托管 FastAPI 可用 ag-ui-langgraph 暴露 AG-UI。现有自定义 SSE 不自动兼容。 | MIT 核心；Intelligence 商业平台另计 |
| assistant-ui | React 对话 UI 组件与 Runtime adapters | 约12.5k（GitHub页面） | 有 LangGraph / LangChain React / AG-UI adapter；也可用 LocalRuntime / ExternalStoreRuntime 适配当前 FastAPI SSE。 | MIT 核心；Assistant Cloud 单独产品 |
| Agent Chat UI | LangChain 官方参考应用 | 3,214（API） | 直连实现 LangGraph Server / Agent Server API 的服务，要求 graph消息键。普通 FastAPI /api/chat 不能直接当Deployment URL。 | MIT |

官方受欢迎程度与许可来源：[OW0](https://github.com/open-webui/open-webui) [LC0](https://github.com/LibreChat-AI/LibreChat) [CL0](https://github.com/Chainlit/chainlit) [CK0](https://github.com/CopilotKit/CopilotKit) [AU0](https://github.com/assistant-ui/assistant-ui) [AG0](https://github.com/langchain-ai/agent-chat-ui)。

## 六个维度详解


### 1. Open WebUI

**一句话定位：** 带账号、知识库与模型管理的一站式 AI 工作台，以适配层承载 LangGraph。

**接入边界：** 官方 Pipelines 示例或兼容聊天 API / Pipe 桥接；不是直接连接 LangGraph Server 即获得完整 graph UI。

#### 核心对话能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 流式与协议 | **原生**：聊天支持 SSE，实时协调还使用 Socket.IO / WebSocket；不能说全链路只有一种协议。 | [OW18](https://docs.openwebui.com/troubleshooting/performance/) [OW4](https://docs.openwebui.com/features/extensibility/plugin/tools/) |
| 多模型切换 | **原生**：模型选择与多模型比较；支持 Ollama 与兼容接口。 | [OW0](https://github.com/open-webui/open-webui) |
| 会话搜索 / 置顶 / 归档 / 标签 | **原生**：搜索标题/消息/标签；置顶、归档、标签及文件夹。 | [OW3](https://docs.openwebui.com/features/chat-conversations/chat-features/history-search/) |
| Token / 费用 | **有条件**：捕获 provider usage、管理员 token 分析；费用需按模型费率计算，非供应商精确账单。 | [OW15](https://docs.openwebui.com/features/administration/analytics/) |
| 语音输入 | **原生+配置**：STT、TTS 和语音入口；引擎与权限需配置。 | [OW16](https://docs.openwebui.com/features/chat-conversations/chat-features/) |

#### Agent 特有能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| Thinking 展示 | **有条件**：支持 think 标签和 reasoning 类流字段折叠展示；外部图事件需映射。 | [OW5](https://docs.openwebui.com/features/chat-conversations/chat-features/reasoning-models/) [OW2](https://github.com/open-webui/pipelines/blob/main/examples/pipelines/integrations/langgraph_pipeline/README.md) |
| 工具名称 / 参数 / 返回结果 | **原生+桥接**：本体工具有执行展示与结果；外接图中的名称、参数、结果须映射成可识别事件。 | [OW4](https://docs.openwebui.com/features/extensibility/plugin/tools/) |
| 危险操作确认 | **实验性**：Tool Approval 默认关闭，可 Allow/Deny；只覆盖工作台自身的工具执行，不自动拦截外部图内部动作。 | [OW4](https://docs.openwebui.com/features/extensibility/plugin/tools/) |
| 持久化跨会话记忆 | **原生+边界**：用户 Memory 跨聊天；与 LangGraph Store / checkpoint 不是同一存储，需要确定主事实源。 | [OW6](https://docs.openwebui.com/features/chat-conversations/memory/) |
| Cron / 定时任务 | **原生**：Automations 支持重复调度与自定义 RRULE；不是标准 Cron 表达式，外接图执行语义待测。 | [OW7](https://docs.openwebui.com/features/chat-conversations/chat-features/automations/) |

#### 用户与权限

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 多用户 | **原生**：本地账号与用户隔离。 | [OW8](https://docs.openwebui.com/features/authentication-access/) |
| RBAC | **原生**：Admin / User / Pending、组、资源与功能权限。 | [OW8](https://docs.openwebui.com/features/authentication-access/) |
| SSO / OAuth2 / LDAP | **原生+配置**：支持 OAuth / OIDC、SSO 和 LDAP。 | [OW8](https://docs.openwebui.com/features/authentication-access/) [OW9](https://docs.openwebui.com/features/authentication-access/auth/sso/) |
| 自研 JWT 集成成本 | **工程推断：中**：优先 OIDC；只有 JWT 时由可信网关验证后注入身份头。需用户映射与边界防伪，不能直接复用任意 JWT。 | [OW9](https://docs.openwebui.com/features/authentication-access/auth/sso/) |

#### 文件与工作区

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 文件浏览 / 编辑面板 | **额外服务**：知识文件与预览可用；执行工作区的文件树/编辑接 Open Terminal，非本体单容器能力。 | [OW12](https://docs.openwebui.com/features/workspace/knowledge/) [OW10](https://docs.openwebui.com/features/open-terminal/file-browser/) |
| Web 终端 / PTY | **额外服务 / PTY未确认**：Open Terminal 提供交互 shell 的 Terminal Pane 和 WebSocket；本轮未核验底层 PTY 实现。 | [OW11](https://docs.openwebui.com/features/open-terminal/terminal-pane/) |
| Git 状态感知 | **未确认专用面板**：可以经工具执行 git；独立 Open WebUI Computer 产品不算本体 Git 状态面板。 | [OW17](https://docs.openwebui.com/ecosystem/open-terminal/) |

#### 知识与搜索

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| RAG / 文档上传 | **原生+配置**：知识库、上传、RAG / Full Context、混合检索与引用；索引和向量存储需配置。 | [OW12](https://docs.openwebui.com/features/workspace/knowledge/) |
| 原生联网搜索 | **原生+配置**：有联网搜索能力；需要搜索供应商或自托管搜索服务。 | [OW4](https://docs.openwebui.com/features/extensibility/plugin/tools/) |

#### 部署与扩展

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 前后端 / 数据库 | **已核实**：SvelteKit + Python/FastAPI；默认 SQLite，生产扩展可用 PostgreSQL；向量库另计。 | [OW0](https://github.com/open-webui/open-webui) [OW13](https://docs.openwebui.com/getting-started/advanced-topics/scaling/) |
| Docker / Kubernetes | **官方支持**：Docker 与 Kubernetes/Helm；额外 Pipelines / Open Terminal 是独立服务。 | [OW14](https://docs.openwebui.com/deployment/kubernetes/) [OW2](https://github.com/open-webui/pipelines/blob/main/examples/pipelines/integrations/langgraph_pipeline/README.md) [OW17](https://docs.openwebui.com/ecosystem/open-terminal/) |
| 水平扩展 / Redis | **有条件**：共享 PostgreSQL、Redis 实时协调、向量库和文件存储；默认 SQLite / 本地向量目录不应直接复制成多副本。 | [OW13](https://docs.openwebui.com/getting-started/advanced-topics/scaling/) |

**最适合：** 成熟聊天产品、团队账号、RAG、语音；已有部署、接受品牌条款。

**最不适合：** 严格 OSI / 无条件白标，或需要原生图状态与审批恢复的业务产品。


### 2. LibreChat

**一句话定位：** 开源多用户聊天与 Agent 产品，账号、用量、知识、工具和调度较完整。

**接入边界：** 有自带 Agent 系统；可通过自定义兼容 endpoint 承载外部 Agent，但不等于现成的任意 LangGraph Deployment 直连客户端。

#### 核心对话能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 流式与协议 | **原生**：聊天 SSE；新的 Agents 可恢复流支持独立订阅与 Redis 跨实例恢复。 | [LC16](https://www.librechat.ai/docs/features/resumable_streams) |
| 多模型切换 | **原生**：多供应商 / 模型选择与 Agents 配置；外接图由兼容 endpoint 映射为模型。 | [LC0](https://github.com/LibreChat-AI/LibreChat) [LC1](https://www.librechat.ai/docs/configuration/librechat_yaml/object_structure/custom_endpoint) |
| 会话搜索 / 置顶 / 归档 / 标签 | **原生 / 部分未确认**：消息搜索、置顶、归档、项目分类；当前任意标签 UX 未单独核实，不与 Projects 等同。 | [LC3](https://www.librechat.ai/docs/features/navigation) |
| Token / 费用 | **原生+配置**：usage / Transactions / balance；实时上下文与费用可开启，费用默认隐藏，自定义模型须配置费率。 | [LC4](https://www.librechat.ai/docs/configuration/token_usage) |
| 语音输入 | **原生+配置**：浏览器或外部 STT / TTS；具体 provider 和浏览器能力决定可用性。 | [LC5](https://www.librechat.ai/docs/configuration/stt_tts) |

#### Agent 特有能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| Thinking 展示 | **原生+模型条件**：实时 reasoning 区块与标签；需要模型输出可用 reasoning。 | [LC2](https://www.librechat.ai/docs/features/agents) |
| 工具名称 / 参数 / 返回结果 | **原生+桥接**：自带 Agents 有工具活动、细节和结果；外部图经兼容 endpoint 后的事件完整性须验证。 | [LC2](https://www.librechat.ai/docs/features/agents) [LC1](https://www.librechat.ai/docs/configuration/librechat_yaml/object_structure/custom_endpoint) |
| 危险操作确认 | **原生+配置**：Ask User / toolApproval 可审批、拒绝、改参数；部署级默认关闭，外部图需要自己的执行前门控。 | [LC2](https://www.librechat.ai/docs/features/agents) |
| 持久化跨会话记忆 | **原生+配置**：User Memory，需启用配置及权限；可共享或按 Agent 分区。外接图读取关系需接通。 | [LC6](https://www.librechat.ai/docs/features/memory) |
| Cron / 定时任务 | **实验性**：Scheduled Chats 默认关闭，支持五字段 Cron 与时区、运行历史；调度的是保存的 LibreChat Agent。 | [LC7](https://www.librechat.ai/docs/features/scheduled_chats) |

#### 用户与权限

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 多用户 | **原生**：账号、用户隔离、管理入口。 | [LC9](https://www.librechat.ai/docs/configuration/authentication) |
| RBAC | **原生**：角色权限与 Agent / MCP 等资源 ACL。 | [LC8](https://www.librechat.ai/docs/features/access_control) |
| SSO / OAuth2 / LDAP | **原生+配置**：OAuth2/OIDC、SSO、LDAP/AD；也提供 SAML 配置。 | [LC9](https://www.librechat.ai/docs/configuration/authentication) [LC10](https://www.librechat.ai/docs/configuration/authentication/ldap) [LC11](https://www.librechat.ai/docs/configuration/authentication/OAuth2-OIDC) |
| 自研 JWT 集成成本 | **工程推断：中**：已有 OIDC issuer 可复用令牌路径；纯私有 JWT 需要认证适配、用户映射与 ACL，不能仅共用签名密钥。 | [LC11](https://www.librechat.ai/docs/configuration/authentication/OAuth2-OIDC) |

#### 文件与工作区

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 文件浏览 / 编辑面板 | **部分+实验性服务**：上传与 Artifact 面板原生；attached Code workspace 支持文件操作/变更记录，需要额外执行服务，不是完整 IDE 文件树。 | [LC12](https://www.librechat.ai/docs/features/code_interpreter) |
| Web 终端 / PTY | **Shell可接 / PTY未确认**：attached worker 可运行 Bash，terminal-style trace 不等于可交互 PTY；未核实成熟原生 PTY 面板。 | [LC12](https://www.librechat.ai/docs/features/code_interpreter) |
| Git 状态感知 | **部分 / 专用状态未确认**：可配置 Git author、执行 Git；没有据此确认专门 branch/status/diff 面板。 | [LC12](https://www.librechat.ai/docs/features/code_interpreter) |

#### 知识与搜索

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| RAG / 文档上传 | **原生界面+服务**：RAG API / File Search 与文档上传；自托管 RAG 服务与向量数据库需部署。 | [LC13](https://www.librechat.ai/docs/features/rag_api) |
| 原生联网搜索 | **原生+配置**：内置 Web Search，搜索/抓取/重排服务按配置接入。 | [LC14](https://www.librechat.ai/docs/features/web_search) |

#### 部署与扩展

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 前后端 / 数据库 | **已核实**：React/TypeScript + Node.js；MongoDB；可选 Meilisearch；RAG API 与 PostgreSQL/pgvector 为独立部分。 | [LC0](https://github.com/LibreChat-AI/LibreChat) [LC17](https://github.com/LibreChat-AI/LibreChat/blob/main/docker-compose.yml) |
| Docker / Kubernetes | **官方Docker / K8s需配置**：Compose 可用；容器可部署 K8s，存储和外部依赖仍需自建配置，未核验某一官方 Helm 发行。 | [LC17](https://github.com/LibreChat-AI/LibreChat/blob/main/docker-compose.yml) [LC18](https://www.librechat.ai/docs/remote) |
| 水平扩展 / Redis | **有条件**：官方 Redis 支持缓存、会话和跨副本流；Cron + 人审需共享流与持久 checkpoint，不能只扩前端 Pod。 | [LC15](https://www.librechat.ai/docs/configuration/redis) [LC7](https://www.librechat.ai/docs/features/scheduled_chats) |

**最适合：** 希望替代完整聊天产品、复用多用户与治理，且接受桥接自研 Agent。

**最不适合：** 只想给现有图换一个薄前端，或不愿引入 MongoDB、搜索、RAG 等额外服务。


### 3. Chainlit

**一句话定位：** 用 Python 把 LangGraph 快速变成带过程展示和交互提问的聊天应用。

**接入边界：** 官方 Python 示例直接调用 LangGraph graph.stream，配 callback / Message / Step；不是原样消费现有自定义 SSE。

#### 核心对话能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 流式与协议 | **原生**：浏览器链路基于 WebSocket / Socket.IO；Message / Step 可 stream_token，上游 LLM SSE 是另一段链路。 | [CL2](https://docs.chainlit.io/deploy/overview) [CL3](https://docs.chainlit.io/api-reference/step-class) [CL12](https://github.com/Chainlit/chainlit/blob/main/AGENTS.md) |
| 多模型切换 | **组件+开发**：Chat Profiles / Settings 可选择模型或 Agent，开发者实现实际模型路由。 | [CL5](https://docs.chainlit.io/api-reference/chat-profiles) |
| 会话搜索 / 置顶 / 归档 / 标签 | **部分**：配置数据层和认证后可搜索/恢复历史；置顶、归档未确认；Step tags/metadata 不等于成熟会话标签管理。 | [CL6](https://docs.chainlit.io/data-persistence/history) [CL3](https://docs.chainlit.io/api-reference/step-class) |
| Token / 费用 | **需开发 / 未确认默认显示**：本轮未找到开箱即用的统一聊天 Token / 费用面板；可记录 LLM metadata 后自建展示和费率计算。 | [CL3](https://docs.chainlit.io/api-reference/step-class) [CL13](https://docs.chainlit.io/llms.txt) |
| 语音输入 | **入口+开发**：麦克风音频流回调与语音示例；需实现音频处理/STT，非自动带模型转写服务。 | [CL10](https://docs.chainlit.io/advanced-features/multi-modal) |

#### Agent 特有能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| Thinking 展示 | **可实现**：Step 支持流式、嵌套与中间步骤展示；专用 thinking 字段需要回调映射。 | [CL3](https://docs.chainlit.io/api-reference/step-class) |
| 工具名称 / 参数 / 返回结果 | **原生组件+配置**：Step 有名称、input、output；输入默认不显示，需设置 show_input，callback可呈现工具步骤。 | [CL3](https://docs.chainlit.io/api-reference/step-class) [CL1](https://docs.chainlit.io/integrations/langchain) |
| 危险操作确认 | **原生交互原语+开发**：AskActionMessage 等等待确认/取消；把它放在危险工具之前并接 checkpoint / resume，策略仍由应用实现。 | [CL4](https://docs.chainlit.io/api-reference/ask/ask-for-action) |
| 持久化跨会话记忆 | **后端实现**：历史持久化不等于跨会话语义记忆；记忆检索由 LangGraph Store/自建后端提供。 | [CL6](https://docs.chainlit.io/data-persistence/history) |
| Cron / 定时任务 | **需外部调度**：未确认内置 Cron 管理产品；由应用调度器或基础设施触发 Agent。 | [CL13](https://docs.chainlit.io/llms.txt) |

#### 用户与权限

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 多用户 | **支持配置**：启用认证并设置唯一 user identifier，可隔离历史。 | [CL7](https://docs.chainlit.io/authentication/overview) [CL6](https://docs.chainlit.io/data-persistence/history) |
| RBAC | **需开发**：用户 metadata / 条件 Chat Profile 可做角色限制；未提供完整 RBAC 管理产品。 | [CL5](https://docs.chainlit.io/api-reference/chat-profiles) [CL7](https://docs.chainlit.io/authentication/overview) |
| SSO / OAuth2 / LDAP | **部分原生**：支持 OAuth 和 Header Auth；SSO 可经 provider 接入；未确认直接 LDAP 配置。 | [CL7](https://docs.chainlit.io/authentication/overview) [CL9](https://docs.chainlit.io/authentication/oauth) |
| 自研 JWT 集成成本 | **工程推断：低到中**：Header callback验证现有JWT并返回 User，再同步所有数据层与工具权限；应用承担身份可信性。 | [CL8](https://docs.chainlit.io/authentication/header) |

#### 文件与工作区

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 文件浏览 / 编辑面板 | **显示组件 / 工作区需开发**：有文件/PDF/图表等 Elements 和上传；不是服务器工作区文件浏览与编辑。 | [CL10](https://docs.chainlit.io/advanced-features/multi-modal) [CL3](https://docs.chainlit.io/api-reference/step-class) |
| Web 终端 / PTY | **需开发**：未核实原生服务器 PTY；代码展示或可执行函数不是浏览器终端。 | [CL13](https://docs.chainlit.io/llms.txt) |
| Git 状态感知 | **需开发**：未核实原生 Git 状态面板。 | [CL13](https://docs.chainlit.io/llms.txt) |

#### 知识与搜索

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| RAG / 文档上传 | **上传原生 / RAG后端自建**：支持文档附件；检索、向量库、知识管理由 LangGraph/LangChain 或应用实现。 | [CL10](https://docs.chainlit.io/advanced-features/multi-modal) [CL1](https://docs.chainlit.io/integrations/langchain) |
| 原生联网搜索 | **需工具接入**：联网搜索由自定义 tool 提供，不是现成内置搜索产品。 | [CL1](https://docs.chainlit.io/integrations/langchain) [CL13](https://docs.chainlit.io/llms.txt) |

#### 部署与扩展

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 前后端 / 数据库 | **已核实**：Python/FastAPI + React/TypeScript + Socket.IO；数据层可选 SQLAlchemy/Postgres/SQLite、DynamoDB，文件存储单独配置。 | [CL12](https://github.com/Chainlit/chainlit/blob/main/AGENTS.md) [CL11](https://docs.chainlit.io/data-layers/sqlalchemy) |
| Docker / Kubernetes | **可部署**：官方给 Docker 运行注意事项；K8s可自行部署容器，但本轮未核验官方完整 Helm 方案。 | [CL2](https://docs.chainlit.io/deploy/overview) |
| 水平扩展 / Redis | **有条件 / Redis方案未确认**：官方要求 WebSocket 会话亲和；持久 DB 不自动共享活跃内存会话，未确认内置 Redis 即可无状态扩容。 | [CL2](https://docs.chainlit.io/deploy/overview) |

**最适合：** 快速本地验证、Python 团队、工具过程展示、内部原型。

**最不适合：** 高度定制 Next.js 业务产品，或要求开箱即用的完整 RBAC / 工作区 IDE。


### 4. CopilotKit

**一句话定位：** 面向业务应用的人机协作、工具卡片、共享状态和生成式 UI 开发栈。

**接入边界：** 官方 LangGraph adapter；自托管 FastAPI 可用 ag-ui-langgraph 暴露 AG-UI。现有自定义 SSE 不自动兼容。

#### 核心对话能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 流式与协议 | **原生协议+适配**：通常 HTTP/SSE 的 AG-UI 事件；协议可拓展其他传输，当前不是依赖 Socket.IO。 | [CK1](https://docs.copilotkit.ai/langgraph-python/quickstart?agent=bring-your-own) [CK9](https://www.npmjs.com/package/@ag-ui/client) |
| 多模型切换 | **需应用路由**：支持多个 Agent/后端模型；不是完整模型管理平台，模型选择和授权自行配置。 | [CK1](https://docs.copilotkit.ai/langgraph-python/quickstart?agent=bring-your-own) |
| 会话搜索 / 置顶 / 归档 / 标签 | **核心需自建 / 平台增强**：开源核心传 threadId；自建列表、搜索/置顶/标签。Rich Threads有归档等，但属于Intelligence，不与自建DB即插即用等同。 | [CK6](https://docs.copilotkit.ai/ag2/threads-self-managed) [CK7](https://docs.copilotkit.ai/langgraph-python/threads) |
| Token / 费用 | **需开发**：模型 usage 可经后端事件接出；本轮未核实开源 chat 自带统一费用/账单 UI。 | [CK2](https://docs.copilotkit.ai/langgraph-python/generative-ui/tool-rendering) |
| 语音输入 | **组件+配置**：当前官方 Voice支持runtime转写；需转写服务配置与供应商支持，非无依赖免费语音。 | [CK4](https://docs.copilotkit.ai/langgraph-python/voice) |

#### Agent 特有能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| Thinking 展示 | **原生+事件条件**：v2 reasoning专用消息与折叠卡片；上游必须发相应 reasoning事件，不会推导模型隐藏思维。 | [CK3](https://docs.copilotkit.ai/langgraph-python/generative-ui/reasoning) |
| 工具名称 / 参数 / 返回结果 | **原生**：默认工具渲染及自定义工具 renderer，可展示执行、参数和返回。 | [CK2](https://docs.copilotkit.ai/langgraph-python/generative-ui/tool-rendering) |
| 危险操作确认 | **可实现 / 版本门槛**：useHumanInTheLoop 提供确认卡片；图interrupt仍需后端暂停/恢复。当前Python文档同时有说明与“不支持”提示，视为兼容性冲突，必须锁版本POC。 | [CK5](https://docs.copilotkit.ai/langgraph-python/human-in-the-loop) |
| 持久化跨会话记忆 | **后端自建 / 平台另计**：开源可用 LangGraph checkpointer / Store，自行决定会话与语义记忆；Intelligence User Memories不算免费核心。 | [CK6](https://docs.copilotkit.ai/ag2/threads-self-managed) [CK10](https://www.copilotkit.ai/blog/copilotkit-enterprise-intelligence-platform) |
| Cron / 定时任务 | **后端自建**：本轮未确认开源核心内置 Cron；由运行时调度 Agent，别把平台或其他产品功能算进 UI。 | [CK0](https://github.com/CopilotKit/CopilotKit) [CK1](https://docs.copilotkit.ai/langgraph-python/quickstart?agent=bring-your-own) |

#### 用户与权限

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 多用户 | **宿主提供**：核心库无完整用户账号产品，使用宿主应用身份。 | [CK8](https://docs.copilotkit.ai/langgraph-typescript/auth) |
| RBAC | **宿主提供**：角色、工具权限和资源所有权由业务后端实施。 | [CK8](https://docs.copilotkit.ai/langgraph-typescript/auth) |
| SSO / OAuth2 / LDAP | **宿主/商业平台**：React核心通过宿主接SSO/OAuth；无独立LDAP目录；Intelligence企业能力另计。 | [CK8](https://docs.copilotkit.ai/langgraph-typescript/auth) [CK10](https://www.copilotkit.ai/blog/copilotkit-enterprise-intelligence-platform) |
| 自研 JWT 集成成本 | **工程推断：低到中**：官方 headers透传 Bearer JWT；Runtime / FastAPI验签与所有权校验，避免把token放可见图状态。 | [CK8](https://docs.copilotkit.ai/langgraph-typescript/auth) |

#### 文件与工作区

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 文件浏览 / 编辑面板 | **业务组件需开发**：能渲染卡片/内容/生成式UI；无通用服务器工作区文件树。 | [CK2](https://docs.copilotkit.ai/langgraph-python/generative-ui/tool-rendering) |
| Web 终端 / PTY | **需额外执行层**：没有据此核实核心内置 PTY；接终端服务与隔离运行时。 | [CK0](https://github.com/CopilotKit/CopilotKit) |
| Git 状态感知 | **需开发**：业务工具可取 Git 状态，专用面板自行建设。 | [CK0](https://github.com/CopilotKit/CopilotKit) |

#### 知识与搜索

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| RAG / 文档上传 | **附件组件+后端**：支持多模态输入；知识库/RAG ingestion与检索由 Agent后端建设。 | [CK1](https://docs.copilotkit.ai/langgraph-python/quickstart?agent=bring-your-own) [CK4](https://docs.copilotkit.ai/langgraph-python/voice) |
| 原生联网搜索 | **后端工具**：联网检索由 LangGraph工具接入，不是自带搜索平台。 | [CK2](https://docs.copilotkit.ai/langgraph-python/generative-ui/tool-rendering) |

#### 部署与扩展

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 前后端 / 数据库 | **已核实**：React/TypeScript + Copilot Runtime（Node等server适配）+ Python/FastAPI/LangGraph；核心不规定数据库。 | [CK1](https://docs.copilotkit.ai/langgraph-python/quickstart?agent=bring-your-own) [CK8](https://docs.copilotkit.ai/langgraph-typescript/auth) |
| Docker / Kubernetes | **自托管可容器化 / 平台另计**：核心随宿主应用做Docker/K8s；Intelligence自托管Helm/企业部署不能当免费核心。 | [CK10](https://www.copilotkit.ai/blog/copilotkit-enterprise-intelligence-platform) |
| 水平扩展 / Redis | **需整体设计**：前端静态资源易扩；Runtime、stream、checkpoint、thread所有权与Redis协调需要应用/Agent服务实现，平台托管另计。 | [CK6](https://docs.copilotkit.ai/ag2/threads-self-managed) [CK10](https://www.copilotkit.ai/blog/copilotkit-enterprise-intelligence-platform) |

**最适合：** AppSpec 预览/表单/确认卡片、Agent与业务页面共享状态，接受协议适配和部分自建基础设施。

**最不适合：** 希望装一个容器就获得免费完整账号、会话、知识库与运维产品。


### 5. assistant-ui

**一句话定位：** 把成熟聊天交互组件嵌入自己的 React 产品，同时保留自研 Agent 与账号后端。

**接入边界：** 有 LangGraph / LangChain React / AG-UI adapter；也可用 LocalRuntime / ExternalStoreRuntime 适配当前 FastAPI SSE。

#### 核心对话能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 流式与协议 | **原生+适配**：支持流式；LangGraph adapter常用SDK事件，自建SSE可通过模型/外部store adapter映射，不能只换URL。 | [AU1](https://www.assistant-ui.com/docs/runtimes/concepts/architecture) [AU2](https://www.assistant-ui.com/docs/runtimes/langgraph/streaming) |
| 多模型切换 | **组件+应用路由**：模型选择 UI 可组合；实际模型清单、路由与权限来自应用后端。 | [AU6](https://www.assistant-ui.com/components) [AU1](https://www.assistant-ui.com/docs/runtimes/concepts/architecture) |
| 会话搜索 / 置顶 / 归档 / 标签 | **原语+存储适配**：有多线程/归档等生命周期适配；远程持久列表需自建adapter或Cloud。搜索、置顶、标签需补，不能当成现成聊天平台。 | [AU3](https://www.assistant-ui.com/docs/runtimes/langgraph/threads) |
| Token / 费用 | **组件/metadata +开发**：可接usage/上下文组件，但需后端提供数据；未确认统一原生货币计费与供应商账单。 | [AU9](https://www.assistant-ui.com/docs/api-reference/adapters) |
| 语音输入 | **原生组件+adapter**：有 Dictation / Speech adapters与麦克风组件；浏览器或外部STT可配置。 | [AU8](https://www.assistant-ui.com/docs/api-reference/voice/speech-dictation) |

#### Agent 特有能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| Thinking 展示 | **原生+数据条件**：Reasoning / ChainOfThought 可折叠实时展示模型提供内容与工具步骤。 | [AU7](https://www.assistant-ui.com/docs/api-reference/primitives/chain-of-thought) |
| 工具名称 / 参数 / 返回结果 | **原生组件**：Tool fallback、tool group和自定义renderer支持名称、args、result/status；数据必须正确转换。 | [AU6](https://www.assistant-ui.com/components) [AU9](https://www.assistant-ui.com/docs/api-reference/adapters) |
| 危险操作确认 | **原生组件+后端**：有 Approval UI / interrupt-resume教程；后端必须在执行前暂停并持久化，卡片不能自动识别所有危险动作。 | [AU4](https://www.assistant-ui.com/docs/runtimes/langgraph/interrupts) [AU5](https://www.assistant-ui.com/docs/runtimes/langgraph/tutorial/part-3) |
| 持久化跨会话记忆 | **后端实现**：自建持久历史和LangGraph Store可实现跨会话记忆；Cloud历史持久化不等于语义Memory。 | [AU3](https://www.assistant-ui.com/docs/runtimes/langgraph/threads) |
| Cron / 定时任务 | **需外部调度**：React库无独立Cron执行系统；调用后端调度API可自行做界面。 | [AU1](https://www.assistant-ui.com/docs/runtimes/concepts/architecture) |

#### 用户与权限

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 多用户 | **宿主提供**：账号认证与用户隔离由宿主应用/后端完成，核心不是多用户产品。 | [AU1](https://www.assistant-ui.com/docs/runtimes/concepts/architecture) [AU10](https://www.assistant-ui.com/docs/cloud/concepts) |
| RBAC | **宿主提供**：RBAC与资源所有权自己实现。 | [AU1](https://www.assistant-ui.com/docs/runtimes/concepts/architecture) |
| SSO / OAuth2 / LDAP | **宿主提供**：接已有SSO/OAuth体系；无核心LDAP登录服务器。 | [AU1](https://www.assistant-ui.com/docs/runtimes/concepts/architecture) [AU10](https://www.assistant-ui.com/docs/cloud/concepts) |
| 自研 JWT 集成成本 | **工程推断：低到中**：在fetch/adapter或同源API附JWT，由FastAPI验签；无需替换已有账号库，需开发服务端权限。 | [AU1](https://www.assistant-ui.com/docs/runtimes/concepts/architecture) [AU9](https://www.assistant-ui.com/docs/api-reference/adapters) |

#### 文件与工作区

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 文件浏览 / 编辑面板 | **附件展示 / 工作区需开发**：有文件附件、预览和业务卡片；不自带服务器文件树/通用编辑器。 | [AU6](https://www.assistant-ui.com/components) [AU9](https://www.assistant-ui.com/docs/api-reference/adapters) |
| Web 终端 / PTY | **需额外服务**：无已核实原生PTY，需要终端组件与执行服务。 | [AU1](https://www.assistant-ui.com/docs/runtimes/concepts/architecture) |
| Git 状态感知 | **需开发**：没有开箱即用Git状态工作区；自定义工具renderer可呈现Git信息。 | [AU9](https://www.assistant-ui.com/docs/api-reference/adapters) |

#### 知识与搜索

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| RAG / 文档上传 | **上传组件+后端**：附件处理adapter可接上传；RAG/知识库索引、ACL和检索需后端实现。 | [AU9](https://www.assistant-ui.com/docs/api-reference/adapters) |
| 原生联网搜索 | **需工具接入**：有工具显示能力，不内置搜索provider或搜索业务。 | [AU6](https://www.assistant-ui.com/components) |

#### 部署与扩展

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 前后端 / 数据库 | **已核实**：TypeScript/React，常嵌入Next.js；数据库与Agent服务自选，Assistant Cloud非必选。 | [AU0](https://github.com/assistant-ui/assistant-ui) [AU1](https://www.assistant-ui.com/docs/runtimes/concepts/architecture) |
| Docker / Kubernetes | **随宿主部署**：可随Next.js应用容器化和部署K8s；核心是npm库，非完整多服务发行包。 | [AU0](https://github.com/assistant-ui/assistant-ui) |
| 水平扩展 / Redis | **需后端实现**：静态前端可扩；thread store、用户隔离、Agent checkpoint和Redis由宿主设计。 | [AU1](https://www.assistant-ui.com/docs/runtimes/concepts/architecture) [AU3](https://www.assistant-ui.com/docs/runtimes/langgraph/threads) |

**最适合：** 保留当前 Next.js / FastAPI；快速替换自写聊天细节，加入业务工具卡片和AppSpec预览。

**最不适合：** 希望开箱即用账号、RBAC、知识库、Cron、终端和完整运维。


### 6. Agent Chat UI

**一句话定位：** 开箱验证 LangGraph 运行、工具调用、中断和状态分支的官方聊天应用。

**接入边界：** 直连实现 LangGraph Server / Agent Server API 的服务，要求 graph消息键。普通 FastAPI /api/chat 不能直接当Deployment URL。

#### 核心对话能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 流式与协议 | **原生+服务协议**：LangGraph SDK实时流，标准部署通常SSE；协议版本需与Agent Server匹配。 | [AG1](https://docs.langchain.com/oss/python/langchain/ui) [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| 多模型切换 | **主要切换graph**：可配置Deployment URL与Graph/Assistant ID；模型选择由图配置，不是多供应商模型管理台。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| 会话搜索 / 置顶 / 归档 / 标签 | **部分 / 未确认高级项**：支持threads/中断线程及状态分支；未确认完整搜索/置顶/归档/标签产品能力。 | [AG1](https://docs.langchain.com/oss/python/langchain/ui) [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| Token / 费用 | **需开发**：本轮未核验原生Token费用展示；可从模型metadata加组件，账单仍自建。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| 语音输入 | **未确认原生**：本轮未核验默认语音输入；需要扩展输入与音频后端。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |

#### Agent 特有能力

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| Thinking 展示 | **未确认专用thinking**：能流式展示消息和工具；默认专用reasoning折叠块未核实，不能把tool轨迹当全部思维。 | [AG1](https://docs.langchain.com/oss/python/langchain/ui) [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| 工具名称 / 参数 / 返回结果 | **原生**：官方明确开箱渲染tool calls和tool results，支持定制消息可见性。 | [AG1](https://docs.langchain.com/oss/python/langchain/ui) |
| 危险操作确认 | **原生+图条件**：自动识别interrupts，提供人审交互；危险策略和执行前暂停由图实现。 | [AG1](https://docs.langchain.com/oss/python/langchain/ui) [AG3](https://github.com/langchain-ai/agent-chat-ui/tree/main/src/components/thread/agent-inbox) |
| 持久化跨会话记忆 | **Agent后端负责**：threads与checkpoints可持久，跨会话语义记忆仍需Agent Store；UI不是Memory引擎。 | [AG1](https://docs.langchain.com/oss/python/langchain/ui) [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| Cron / 定时任务 | **后端能力**：UI无已核实Cron面板；Agent Server是否提供任务调度需独立核验许可/部署。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |

#### 用户与权限

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 多用户 | **生产需自建**：参考应用的API连接/密钥不是完整用户账户系统；生产需代理、认证与thread隔离。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| RBAC | **需自建**：未提供完整RBAC管理台；后端所有权/工具权限另做。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| SSO / OAuth2 / LDAP | **需自建**：业务SSO/OAuth/LDAP未内置，生产代理或Agent Server auth集成。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| 自研 JWT 集成成本 | **工程推断：中**：README有生产代理与自定义auth路径；接JWT还需建立用户到thread授权，成本不止添加请求头。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |

#### 文件与工作区

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 文件浏览 / 编辑面板 | **Artifacts面板**：支持右侧生成内容/产物panel，不是服务器文件树和通用编辑器。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| Web 终端 / PTY | **需额外服务**：未核验原生交互PTY；需自建终端与执行层。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| Git 状态感知 | **需开发**：未核验原生Git状态面板；需业务工具及组件。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |

#### 知识与搜索

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| RAG / 文档上传 | **后端Agent负责**：生成式UI可展示结果；上传/RAG检索与知识库管理不是现成平台能力。 | [AG1](https://docs.langchain.com/oss/python/langchain/ui) [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| 原生联网搜索 | **后端工具**：由图提供search工具，UI展示，不内置搜索provider。 | [AG1](https://docs.langchain.com/oss/python/langchain/ui) |

#### 部署与扩展

| 检查项 | 当前功能与实施条件 | 一手证据 |
| --- | --- | --- |
| 前后端 / 数据库 | **已核实**：Next.js/React/TypeScript；Agent Server另部署，UI不带业务数据库。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| Docker / Kubernetes | **自行容器化**：可容器化并部署K8s；没有从此确认免费生产Agent Server发行/Helm许可。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |
| 水平扩展 / Redis | **需后端实现**：UI可多副本；线程、执行任务、数据库/Redis与auth由Agent服务承担。 | [AG2](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md) |

**最适合：** 已有标准Agent Server，想最快展示/调试自己的图，而非完整企业聊天产品。

**最不适合：** 坚持当前自定义SSE又不适配协议，或需要成熟多用户/知识库/模型市场产品。


## 横向判断与组合建议

| 你的主要目标 | 首选候选 | 为什么 | 必须接受的代价 |
| --- | --- | --- | --- |
| 当前项目换成熟聊天组件，保留自研Agent | assistant-ui | 同为React/Next，Runtime可贴合当前FastAPI与业务卡片 | 账号/权限/持久化仍需建设；并非成品聊天平台 |
| AppSpec预览、交互表单、共享业务状态 | CopilotKit | Agent UI与生成式UI、工具/HITL原语丰富 | AG-UI适配；高级会话/Memory不能默认算开源核心 |
| 最快做Python LangGraph展示 | Chainlit | 直接在Python回调中运行graph，Step/Ask组件现成 | UI定制与企业管理弱于完整产品；活跃会话扩容需设计 |
| 直接观察标准LangGraph工具、中断、分支 | Agent Chat UI | 官方图协议参考应用 | 要Agent Server API；不是本地任意SSE都能直连 |
| 严格开源完整多用户聊天产品 | LibreChat | MIT核心、账号/ACL/用量/知识、现有产品功能多 | 自研图需桥接；更多服务依赖，dev/实验项需核验 |
| 最少部署变动复用已装工作台 | Open WebUI | 现有环境与完整聊天/RAG/模型体验 | 新许可；外接LangGraph完整事件/审批与双记忆需验证 |

上表是针对目标的工程推断。若你说的“成熟框架”是完整产品，我会把 LibreChat / Open WebUI 排在比较入口；若是减少现有 React 代码维护而保留业务交互，我会把 assistant-ui / CopilotKit 排在入口。两条路线的验收重点不同，不应强行给出一个不带条件的总冠军。

## 对当前本地代码的实际影响

本地现状来自已实现代码：Next.js页面 + FastAPI `/api/chat`，输出自定义 meta/node/text_delta/tool_start/tool_result/done 事件，图状态用自定义消息字典；没有持久checkpoint、标准Agent Server、用户体系或AppSpec写入。服务运行记录在工作台 sessions/2026-10-13-01.md，不是候选框架的实测。

1. assistant-ui：先用 LocalRuntime / ExternalStoreRuntime 把现有流映射为文本、工具和状态。后端可以保留，但稳定message/tool-call ID、附件与thread生命周期要明确；若改用专用LangGraph adapter，应同时切换标准事件/服务契约。
2. CopilotKit：新增AG-UI endpoint或适配层并规范消息/工具事件，复用现有模型与工具逻辑；不能只替换网页组件。Python interrupt兼容性提示冲突是POC门槛，未通过之前不承诺审批恢复。
3. Chainlit：通常直接调用graph并用Step转呈过程；可保留后端逻辑模块，但需要Chainlit会话与图thread映射。它也有FastAPI集成路径，仍不是自动识别现有SSE。
4. Agent Chat UI：需要标准Agent Server API及messages状态，当前FastAPI端口并非标准部署；原始URL填进去不会自然支持threads/runs/interrupts。
5. LibreChat / Open WebUI：先把现有图包装成兼容endpoint/Pipeline再接工作台；把同一个Agent当模型暴露时，模型切换只是选择不同图路由。必须验证外部工具事件、暂停恢复和用户身份，不把两套Agent循环混用。

## 下一步POC计划（建议，尚未执行）

不同时重建六套产品。先选一条路线，用相同DeepSeek模型与合成数据验证，新增候选页面与现有运行时并行，保留回退入口。

| 用例 | 通过条件 |
| --- | --- |
| 流式、取消、错误 | 文本渐进显示；取消状态正确；断线/限流/错误可见且可重试 |
| 工具完整展示 | 工具名称、参数、返回、开始/结束和失败可见，不能只返回最后一段文字 |
| AppSpec卡片 | 用户能预览、编辑方案；版本可追溯 |
| 审批前后 | 执行前图暂停；拒绝无写入；批准仅一次；过期参数不能被再次执行 |
| 持久恢复 | 刷新/重启后恢复同一thread及待审批状态，不重复调用写工具 |
| JWT与隔离 | 不同用户不能读写他人thread/对象；后端验签与所有权不可绕过 |
| 费用与附件 | DeepSeek usage事件映射正确；费率有日期；文件上传与知识权限分别检查 |

通过这些用例后再记ADR，确定UI、Agent执行与存储边界。本次仅调研，没有迁移或关闭当前服务，没有安装这些候选，没有虚构兼容性测试成绩。

## 限制、冲突与待确认

- Star计数只是关注度指标。两个匿名GitHub API请求不可用，采用官方页面近似计数，并记录来源；不补造精确值。
- 官方文档随版本更新，LibreChat Latest(dev)、实验性调度和Code environments须核实进入哪个release。Open WebUI实验性Tool Approval亦须版本POC。
- CopilotKit Python HITL页同时出现图interrupt说明与“不支持”提示；目前记录为冲突，而非直接判定稳定支持或完全不支持。需实际锁定adapter/runtime版本测试。
- 本轮未确认各产品全部PTY底层实现、Git专用工作区、Chainlit完整标签UX或统一费用面板；未确认项在表中保留。
- 水平扩展是Agent执行、checkpoints、文件、向量库、身份和流连接的整体问题，不因前端能复制Pod就成立。前端库可容器化不等于官方一键Kubernetes方案。

## 方法附录

按用户六维22项拆分需求；先筛完整产品与UI开发栈，再查官方集成/协议、认证、存储、工具、人审、文件和部署文档。技术判断仅依赖官方资料与官方源码；负面条目使用“未确认/需开发”而非把搜不到当成不存在。重大结论用相互补充的官方资料交叉检查，无法获得独立第三方验证的功能不冒充实测。所有选型和成本结论标为工程推断，不给未经测试的性能排名或工期。

调研发现新版本原生调度、许可限制和商业会话服务后，调整了原先仅按聊天功能排名的结构，改按“完整产品/组件栈/标准图参考应用”分别给建议。完整来源见下节和 sources.json；可复用功能矩阵见 comparison.json。

## 一手来源目录


- [OW0 · Open WebUI 仓库](https://github.com/open-webui/open-webui)（2026-10-13核验）

- [OW1 · Open WebUI 许可说明](https://docs.openwebui.com/license/)（2026-10-13核验）

- [OW2 · 官方 LangGraph Pipeline 示例](https://github.com/open-webui/pipelines/blob/main/examples/pipelines/integrations/langgraph_pipeline/README.md)（2026-10-13核验）

- [OW3 · 会话历史与搜索](https://docs.openwebui.com/features/chat-conversations/chat-features/history-search/)（2026-10-13核验）

- [OW4 · 工具与 Tool Approval](https://docs.openwebui.com/features/extensibility/plugin/tools/)（2026-10-13核验）

- [OW5 · Reasoning Models](https://docs.openwebui.com/features/chat-conversations/chat-features/reasoning-models/)（2026-10-13核验）

- [OW6 · Memory](https://docs.openwebui.com/features/chat-conversations/memory/)（2026-10-13核验）

- [OW7 · Automations](https://docs.openwebui.com/features/chat-conversations/chat-features/automations/)（2026-10-13核验）

- [OW8 · 认证与访问](https://docs.openwebui.com/features/authentication-access/)（2026-10-13核验）

- [OW9 · SSO 与可信身份头](https://docs.openwebui.com/features/authentication-access/auth/sso/)（2026-10-13核验）

- [OW10 · Open Terminal 文件面板](https://docs.openwebui.com/features/open-terminal/file-browser/)（2026-10-13核验）

- [OW11 · Open Terminal 终端面板](https://docs.openwebui.com/features/open-terminal/terminal-pane/)（2026-10-13核验）

- [OW12 · 知识库](https://docs.openwebui.com/features/workspace/knowledge/)（2026-10-13核验）

- [OW13 · 水平扩展](https://docs.openwebui.com/getting-started/advanced-topics/scaling/)（2026-10-13核验）

- [OW14 · Kubernetes](https://docs.openwebui.com/deployment/kubernetes/)（2026-10-13核验）

- [OW15 · 使用分析](https://docs.openwebui.com/features/administration/analytics/)（2026-10-13核验）

- [OW16 · 聊天功能与语音](https://docs.openwebui.com/features/chat-conversations/chat-features/)（2026-10-13核验）

- [OW17 · Open Terminal 生态与产品边界](https://docs.openwebui.com/ecosystem/open-terminal/)（2026-10-13核验）

- [OW18 · 聊天性能与流式](https://docs.openwebui.com/troubleshooting/performance/)（2026-10-13核验）

- [LC0 · LibreChat 仓库及许可证](https://github.com/LibreChat-AI/LibreChat)（2026-10-13核验）

- [LC1 · 自定义兼容接口](https://www.librechat.ai/docs/configuration/librechat_yaml/object_structure/custom_endpoint)（2026-10-13核验）

- [LC2 · Agents 的推理与工具、人审](https://www.librechat.ai/docs/features/agents)（2026-10-13核验）

- [LC3 · 侧栏、置顶与归档](https://www.librechat.ai/docs/features/navigation)（2026-10-13核验）

- [LC4 · Token 与费用](https://www.librechat.ai/docs/configuration/token_usage)（2026-10-13核验）

- [LC5 · 语音设置](https://www.librechat.ai/docs/configuration/stt_tts)（2026-10-13核验）

- [LC6 · User Memory](https://www.librechat.ai/docs/features/memory)（2026-10-13核验）

- [LC7 · Scheduled Chats](https://www.librechat.ai/docs/features/scheduled_chats)（2026-10-13核验）

- [LC8 · Access Control](https://www.librechat.ai/docs/features/access_control)（2026-10-13核验）

- [LC9 · 认证](https://www.librechat.ai/docs/configuration/authentication)（2026-10-13核验）

- [LC10 · LDAP](https://www.librechat.ai/docs/configuration/authentication/ldap)（2026-10-13核验）

- [LC11 · OAuth2 / OIDC](https://www.librechat.ai/docs/configuration/authentication/OAuth2-OIDC)（2026-10-13核验）

- [LC12 · Code Interpreter 与 attached environments](https://www.librechat.ai/docs/features/code_interpreter)（2026-10-13核验）

- [LC13 · RAG API](https://www.librechat.ai/docs/features/rag_api)（2026-10-13核验）

- [LC14 · Web Search](https://www.librechat.ai/docs/features/web_search)（2026-10-13核验）

- [LC15 · Redis](https://www.librechat.ai/docs/configuration/redis)（2026-10-13核验）

- [LC16 · Resumable Streams](https://www.librechat.ai/docs/features/resumable_streams)（2026-10-13核验）

- [LC17 · 官方 Compose 服务组成](https://github.com/LibreChat-AI/LibreChat/blob/main/docker-compose.yml)（2026-10-13核验）

- [LC18 · 远程部署](https://www.librechat.ai/docs/remote)（2026-10-13核验）

- [CL0 · Chainlit 仓库、Apache2 及维护说明](https://github.com/Chainlit/chainlit)（2026-10-13核验）

- [CL1 · LangChain / LangGraph 集成](https://docs.chainlit.io/integrations/langchain)（2026-10-13核验）

- [CL2 · 部署、WebSocket 与 session affinity](https://docs.chainlit.io/deploy/overview)（2026-10-13核验）

- [CL3 · Step 名称、输入输出与流式](https://docs.chainlit.io/api-reference/step-class)（2026-10-13核验）

- [CL4 · AskActionMessage](https://docs.chainlit.io/api-reference/ask/ask-for-action)（2026-10-13核验）

- [CL5 · Chat Profiles](https://docs.chainlit.io/api-reference/chat-profiles)（2026-10-13核验）

- [CL6 · 聊天历史](https://docs.chainlit.io/data-persistence/history)（2026-10-13核验）

- [CL7 · 认证入口](https://docs.chainlit.io/authentication/overview)（2026-10-13核验）

- [CL8 · Header Auth](https://docs.chainlit.io/authentication/header)（2026-10-13核验）

- [CL9 · OAuth](https://docs.chainlit.io/authentication/oauth)（2026-10-13核验）

- [CL10 · 多模态、麦克风与文件上传](https://docs.chainlit.io/advanced-features/multi-modal)（2026-10-13核验）

- [CL11 · SQLAlchemy Data Layer](https://docs.chainlit.io/data-layers/sqlalchemy)（2026-10-13核验）

- [CL12 · 官方源码中的技术栈地图](https://github.com/Chainlit/chainlit/blob/main/AGENTS.md)（2026-10-13核验）

- [CL13 · 官方文档索引（功能范围核查）](https://docs.chainlit.io/llms.txt)（2026-10-13核验）

- [CK0 · CopilotKit 仓库及 MIT](https://github.com/CopilotKit/CopilotKit)（2026-10-13核验）

- [CK1 · LangGraph Python / FastAPI Quickstart](https://docs.copilotkit.ai/langgraph-python/quickstart?agent=bring-your-own)（2026-10-13核验）

- [CK2 · Tool Rendering](https://docs.copilotkit.ai/langgraph-python/generative-ui/tool-rendering)（2026-10-13核验）

- [CK3 · Reasoning](https://docs.copilotkit.ai/langgraph-python/generative-ui/reasoning)（2026-10-13核验）

- [CK4 · Voice](https://docs.copilotkit.ai/langgraph-python/voice)（2026-10-13核验）

- [CK5 · Human-in-the-loop 概览（含能力提示冲突）](https://docs.copilotkit.ai/langgraph-python/human-in-the-loop)（2026-10-13核验）

- [CK6 · 自建会话持久化边界](https://docs.copilotkit.ai/ag2/threads-self-managed)（2026-10-13核验）

- [CK7 · Rich Threads / Intelligence](https://docs.copilotkit.ai/langgraph-python/threads)（2026-10-13核验）

- [CK8 · JWT / 自托管认证接入](https://docs.copilotkit.ai/langgraph-typescript/auth)（2026-10-13核验）

- [CK9 · AG-UI 官方客户端传输](https://www.npmjs.com/package/@ag-ui/client)（2026-10-13核验）

- [CK10 · Intelligence 自托管与商业边界](https://www.copilotkit.ai/blog/copilotkit-enterprise-intelligence-platform)（2026-10-13核验）

- [AU0 · assistant-ui 仓库与 MIT](https://github.com/assistant-ui/assistant-ui)（2026-10-13核验）

- [AU1 · Runtime 架构与自定义后端](https://www.assistant-ui.com/docs/runtimes/concepts/architecture)（2026-10-13核验）

- [AU2 · LangGraph Streaming](https://www.assistant-ui.com/docs/runtimes/langgraph/streaming)（2026-10-13核验）

- [AU3 · LangGraph Threads 自建与云持久化](https://www.assistant-ui.com/docs/runtimes/langgraph/threads)（2026-10-13核验）

- [AU4 · Interrupts / checkpoints](https://www.assistant-ui.com/docs/runtimes/langgraph/interrupts)（2026-10-13核验）

- [AU5 · Approval UI 教程](https://www.assistant-ui.com/docs/runtimes/langgraph/tutorial/part-3)（2026-10-13核验）

- [AU6 · 组件与附件 / 语音 / 工具](https://www.assistant-ui.com/components)（2026-10-13核验）

- [AU7 · ChainOfThoughtPrimitive](https://www.assistant-ui.com/docs/api-reference/primitives/chain-of-thought)（2026-10-13核验）

- [AU8 · Speech / Dictation adapters](https://www.assistant-ui.com/docs/api-reference/voice/speech-dictation)（2026-10-13核验）

- [AU9 · 适配器接口](https://www.assistant-ui.com/docs/api-reference/adapters)（2026-10-13核验）

- [AU10 · Cloud 身份与产品范围](https://www.assistant-ui.com/docs/cloud/concepts)（2026-10-13核验）

- [AG0 · Agent Chat UI 仓库与 MIT](https://github.com/langchain-ai/agent-chat-ui)（2026-10-13核验）

- [AG1 · 官方 Agent Chat UI 说明](https://docs.langchain.com/oss/python/langchain/ui)（2026-10-13核验）

- [AG2 · README / 服务连接 / 生产代理 / artifacts](https://github.com/langchain-ai/agent-chat-ui/blob/main/README.md)（2026-10-13核验）

- [AG3 · 人审 UI 源码目录](https://github.com/langchain-ai/agent-chat-ui/tree/main/src/components/thread/agent-inbox)（2026-10-13核验）
