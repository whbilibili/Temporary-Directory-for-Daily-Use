# Deep Agents 快速搭建与 OpenWebUI 接入调研

核验日期：2026-10-14，Asia/Shanghai。用户请求为调研；本轮只读取公开资料并整理报告，没有安装框架、调用模型、迁移代码或启动服务。来源 URL、下载内容哈希和核验要点见 [sources.json](sources.json)。结论基于官方文档与 PyPI 元数据，不是本地兼容性或性能实测。

## 结论

**可以。Deep Agents 能快速搭出具有工具调用、文件工作区、上下文管理和委派能力的 Agent。它特别适合多步骤研究、编码、材料整理等长任务。** 核心入口是 `create_deep_agent(model=..., tools=..., system_prompt=...)`；返回可调用的 LangGraph 编译图。[S1][S2][S3]

**对本项目，建议将“先能在 OpenWebUI 使用”和“升级通用 Agent 能力”分开验收。** 前者优先用官方 Pipe 适配现有 FastAPI SSE；后者在独立原型中评估 Deep Agents。全部替换当前运行时会重新引入会话、事件、模型适配和审批回归工作，当前没有证据证明它比直接接入更省工。这是工程判断，不是最终迁移决定。

官方教程用少量代码就能定义并调用 Agent；这不能证明我们的业务 Agent 几分钟内可交付。模型工具调用兼容性、前端接入和业务验收决定实际工作量，本轮不提供未经实测的工期。

## 它提供什么

Deep Agents 是独立的 `deepagents` 包：基于 LangChain 的 Agent 构件，用 LangGraph 执行；不是一个新模型，也不是装好即可使用的完整聊天网站。[S1][S3]

| 能力 | 官方提供的基础 | 本项目仍需完成 |
| --- | --- | --- |
| 模型与工具循环 | 可传支持 tool calling 的 LangChain chat model、Python 函数或工具 | 将现有自定义 CompatibleModel 换接或封装为兼容 chat model，实测工具 schema、流式与错误 |
| 文件与上下文管理 | 默认 StateBackend 虚拟文件、文件工具、长工具结果卸载和历史压缩 | 工作区隔离、存储范围、资源预算；默认虚拟文件不等于自动落到本机磁盘 |
| Skills | 读取 SKILL.md，按需加载内容 | 写好业务技能；技能说明不能替代后端策略与授权 |
| 记忆 | AGENTS.md 记忆入口，可选 State/Store/Filesystem backend | checkpointer/store 与持久化配置、用户和会话映射；文件记忆不等于语义检索 |
| 任务计划与子代理 | `task` 委派工具；`write_todos` 任务列表 | 配置使用场景和预算；v0.7 起任务列表需显式加入 TodoListMiddleware |
| 人工审批 | `interrupt_on` 可暂停工具执行，支持批准、编辑或拒绝 | checkpointer、恢复入口及业务权限；保持现有指纹/令牌/审计/防重放约束 |
| MCP | 通过 LangChain MCP 集成接入外部工具 | 服务配置、允许调用的工具与写权限 |
| 流式与前端 | LangGraph 流、前端 SDK 模式、Agent Chat UI 参考应用 | 使用 Agent Server API 或自定义适配；现有 `/api/chat` 不能原样当作 Agent Server URL |

证据：[S1][S3][S4][S5][S6][S7]。执行 shell 依赖支持执行的 sandbox backend；默认虚拟文件系统不自动获得本机 shell 权限。跨线程记忆、可恢复审批和应用账号需要明确的持久化与身份配置。

PyPI 当前返回 `deepagents==0.7.25`，Python 要求 `>=3.11,<4.0`，项目 Python 3.12 满足范围；包依赖包括 `langchain>=1.4.5,<2`、`langchain-core>=1.6.10,<2`。[S11] 现有后端依赖 LangGraph 并使用自定义模型适配器；Python 版本匹配不证明锁文件和模型兼容。原型应使用独立项目虚拟环境和固定版本，本轮没有修改生产依赖。

## 模型与运行方式

官方要求底层 chat model 支持 tool calling。可以传 `provider:model` 字符串，也可以传初始化好的 model 实例。[S4] 我们现有 DeepSeek 配置可能可复用其 URL、模型名和密钥，但当前自定义适配器不是可直接传入的 LangChain BaseChatModel，Deep Agents + 当前 DeepSeek 的组合尚未实测。

当前官方文档特别指出：`openai:...` 字符串默认启用 Responses API。若接入只实现 Chat Completions 的兼容服务，应传初始化好的适配器并显式设置 `use_responses_api=False`，不能只替换 base_url 后就宣称兼容。[S4]

三种使用形态要分清：SDK 是构建业务 Agent 的库；Deep Agents Code 是官方终端编码产品；Managed Deep Agents 是 LangSmith 的托管运行方式。[S1][S12][S13] 本地 SDK 不要求为了定义 Agent 就使用托管部署；它也不会替应用准备完整 HTTP 服务、用户系统或审批恢复 UI。LangSmith tracing 可选，真实模型仍需要供应商服务或本地推理服务。

## 如何接 OpenWebUI

**路线 A：OpenWebUI Pipe → 当前 FastAPI `/api/chat`，优先建议。** 官方 Pipe 可以将自定义逻辑显示为可选模型，并支持异步生成器流式返回。[S8] 薄适配层负责提取用户消息、映射 user/chat ID、转换 SSE 文本及事件。官方事件接口支持 `status`、`source/citation`，可映射现有检索进度与真实来源。[S9] 这条路线无需为了连接而先迁移到 Deep Agents。

**路线 B：OpenWebUI Pipe → Deep Agents 独立服务，适合验证通用能力。** Pipe 保持薄层，Deep Agents 依赖、索引和 checkpointer 放在独立服务，避免塞进 OpenWebUI 环境。再将现有只读检索和受控图封装为工具/子图；实际集成方式仍需原型验证。

**路线 C：OpenAI 兼容服务 → OpenWebUI 连接设置，适合兼容多个客户端。** 开发 Chat Completions 适配；提供 models 列表便于自动发现，或在 OpenWebUI 手工配置 model ID。官方明确 `/models` 缺失并不必然阻断对话。[S10] 通用协议连接不能自动展示全部 LangGraph 事件和中断恢复，需要额外映射。

若不要求 OpenWebUI，官方 Agent Chat UI 可以连接实现 Agent Server API 的服务并展示工具、中断。它省去参考前端开发，但仍需服务协议适配；Deep Agents 前端 SDK 提供模式和原语，不等于完整多用户产品。[S6][S7]

Pipe 集成的已知具体边界：[S8][S9]

- Agent 内部已经执行工具时，不能将这些调用作为 `delta.tool_calls` 再发给 OpenWebUI 请求二次执行；官方指出这会触发外层工具循环。应映射为工具展示内容或事件。
- Pipe 的 `body.messages` 与后端已有历史不能重复累加。当前接口使用 UUID conversation_id，应由可信用户/chat 映射生成，不能仅以用户消息内容区分会话。
- 标题生成等辅助请求要识别，不能重复触发业务流程；聊天编辑、分支、取消、重试需定义行为。
- 文本通过 return/yield 返回，来源和进度走事件；普通 API 调用可能没有 event emitter，需保留可见来源链接的退路。
- OpenWebUI 的 confirmation 依赖活跃浏览器；断连/超时不能视为批准。现有后端审批状态与单次令牌继续作为写入依据，确认 UI 仅收集用户决定。
- 若 OpenWebUI 位于 Docker 内，需要核验到宿主机的地址和监听设置；宿主机 `127.0.0.1` 不能直接当作容器自己的后端地址。[S10]

这些是官方资料支持的设计检查点；本轮没有安装或检查用户实际 OpenWebUI 版本，因此不宣称已能直接导入运行。

## 已有成果如何复用

| 已有模块 | 建议处理 | 原因 |
| --- | --- | --- |
| 官方同步、manifest、哈希与切块 | 保留 | 是数据来源和可追溯性能力，与 Agent 框架无关 |
| BM25/Qdrant/FastEmbed 检索 | 保留 | 可以作为只读工具；Deep Agents 不自动完成该知识库建设 |
| RAG 策略图与引用检查 | 作为受控子图/服务复用 | 强制检索、真实引用、最多两次是业务契约；只挂 search 工具不能保证这些行为 |
| NocoDB 审批图、writer、审计 | 保留执行边界 | `interrupt_on` 本身不提供现有单次令牌、参数指纹与重启防重放语义 |
| 通用 Agent 循环和上下文管理 | 按需要评估替换 | Deep Agents 在这部分最有节省价值 |
| 当前自写网页 | 可先由 OpenWebUI 承担聊天入口 | 前端和 Agent 运行时可以分别选型 |

本地依据：[架构](../../../../ARCHITECTURE.md)、[运行说明](../../../../app/agent-runtime/README.md)、[RAG 验证报告](../../../05-evaluation/REPORT.md)、[此前前端调研](../langgraph-ui-2026-10-13/REPORT.md)。

迁移时检索预算必须约束整个用户请求；不能让外层 Agent 反复调用每次可检索两轮的子图，实际突破两次上限。来源充分性缺陷 RAG-EVAL-001 不会因换框架自动消失；真实模型、跨语言向量效果仍需原语料和问题集验证。

## 建议下一轮的单个可评审产物

以“OpenWebUI 可选中本项目 Agent，并完成两轮有来源的问答”为最小交付，不把全套平台迁移作为前置条件。优先实现路线 A；如用户选择 Deep Agents，则将路线 B 作为独立 PoC，不先替换生产运行时。以下是建议验收，尚未创建或执行工程任务：

1. 在真实 OpenWebUI 中显示模型项，真实模型回答，文本流与官方来源可见；普通聊天仍可调用既有合成只读工具。
2. 两轮追问不重复历史；不同用户/会话隔离；取消和错误有可观察结果，标题生成不触发业务工具。
3. 用零命中、伪造引用、已有无答案反例验证拒答边界；保留失败，不能用能聊天代替 RAG 质量验收。
4. 第一版只开放聊天/只读检索；写操作交接既有审批入口。只有验证完整确认、拒绝、重启、过期和重放行为之后，再将写审批搬入聊天 UI。
5. 若评估 Deep Agents，另测一个需要 Skills 和文件产物的多步骤任务，记录耗时、工具/模型调用、token 与失败，判断它相对当前运行时是否值得迁移。无需为了体验默认开放子代理或 shell。

简单的“提问 → 调几个工具 → 回答”也可以用 LangChain `create_agent`；如果实际不需要文件、Skills 和长任务委派，它可能更轻。[S1] 选型应该围绕下一次可用交付，而不是框架功能越多越好。

## 官方资料

- [S1 Deep Agents overview](https://docs.langchain.com/oss/python/deepagents/overview)
- [S2 Quickstart](https://docs.langchain.com/oss/python/deepagents/quickstart)
- [S3 Customization](https://docs.langchain.com/oss/python/deepagents/customization)
- [S4 Models](https://docs.langchain.com/oss/python/deepagents/models)
- [S5 Tools/MCP](https://docs.langchain.com/oss/python/deepagents/tools)
- [S6 Deep Agents frontend](https://docs.langchain.com/oss/python/deepagents/frontend/overview)
- [S7 Agent Chat UI](https://docs.langchain.com/oss/python/langgraph/ui)
- [S8 OpenWebUI Pipe](https://docs.openwebui.com/features/extensibility/plugin/functions/pipe)
- [S9 OpenWebUI Events](https://docs.openwebui.com/features/extensibility/plugin/development/events)
- [S10 OpenAI-compatible connections](https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-openai-compatible)
- [S11 PyPI deepagents](https://pypi.org/project/deepagents/)
- [S12 Deep Agents Code](https://docs.langchain.com/oss/python/deepagents/cli/overview)
- [S13 Managed Deep Agents](https://docs.langchain.com/oss/python/deepagents/deploy)

版本与接口会变化。PyPI 版本已核验，公开仓库 raw 请求连接失败，未检查该版本源码。文档可能更新快于发布包；所有建议接口需要固定版本后的原型确认。T109 是调研完成，T108 质量验收和 OpenWebUI 接入状态不因此改变。
