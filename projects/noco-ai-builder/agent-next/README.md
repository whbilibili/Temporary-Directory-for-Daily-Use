# NocoDB Agent Lab

本地 Prompt 实验入口。Agent Core 提供独立的模型接入、会话上下文与 NocoDB MCP 工具循环。React 页面和 Express API 在同一个回环端口启动。

## 启动

需要 Node.js 20.20 或以上版本。全新检出先在项目根目录运行 `npm ci`，用于加载共用的 MVP 方案 Schema 与展示组件。已有配置和依赖的本机，从根目录运行 `npm run dev --prefix agent-next` 即可启动。首次配置实验区时运行以下命令。

```sh
cd agent-next
npm ci
test -f .env || cp .env.example .env
npm run dev
```

打开 [http://127.0.0.1:4390](http://127.0.0.1:4390)。修改环境变量后重启。准备好前端构建后可直接用 `npm start`。配置仅从 `agent-next/.env` 和同名前缀的进程变量读取。

| 配置 | 用途 |
| --- | --- |
| `AGENT_NEXT_MODEL_API_KEY` | DeepSeek 官方 API Key，仅在服务端使用 |
| `AGENT_NEXT_MODEL_BASE_URL`、`AGENT_NEXT_MODEL_ID` | 默认 `https://api.deepseek.com` 和 `deepseek-flash`，使用 Chat Completions |
| `AGENT_NEXT_MAX_TOKENS`、`AGENT_NEXT_TEMPERATURE`、`AGENT_NEXT_TOP_P` | 输出上限与可选采样参数。温度和 Top P 二选一。思考模式的 reasoning token 计入输出上限 |
| `AGENT_NEXT_MODEL_THINKING`、`AGENT_NEXT_REASONING_EFFORT` | 思考模式开关（默认开启）与强度 low/high/max |
| `AGENT_NEXT_MAX_MODEL_CALLS`、`AGENT_NEXT_MAX_TOOL_CALLS` | 每轮允许的模型请求次数和实际发出的工具调用次数 |
| `AGENT_NEXT_REQUEST_TIMEOUT_MS`、`AGENT_NEXT_RUN_TIMEOUT_MS` | 单请求时限与整轮时限，后者包含 MCP 初始化和发现 |
| `AGENT_NEXT_PROMPT_VERSION`、`AGENT_NEXT_SKILL_ENABLED`、`AGENT_NEXT_SKILL_MODE` | 启动时的默认实验版本、Skill 状态与注入模式（`routed` 切片／`full` 全量），页面可逐轮切换状态与模式 |
| `AGENT_NEXT_MCP_URL`、`AGENT_NEXT_MCP_TOKEN`、`AGENT_NEXT_MCP_AUTH_HEADER` | 独立测试用 Streamable HTTP 地址与已签发的受限凭据，支持 MVP 的四种认证头 |
| `AGENT_NEXT_TEST_WORKSPACE_ID`、`AGENT_NEXT_MCP_SANDBOX_CONFIRMED` | 测试空间 ID。核实凭据权限确实局限于测试资源后设置 `true` |
| `AGENT_NEXT_MCP_WORKSPACE_ONLY` | 已有凭据的范围较广时可显式开启。服务通过绑定空间的 `listBases` 核验按应用 ID 查读的目标，并记录核验事件 |
| 按名称授权开关 | 已移除。业务读写权限完全由 NocoDB MCP APIToken 在服务端决定 |

模型默认开启思考模式。对未知模型 ID，服务使用配置值发送请求并记录失败。思考模式下携带工具的请求必须回传历史 `reasoning_content`，Runtime 在请求拦截器里收集流式推理并按会话补传；历史缺少该字段的旧会话自动降级为非思考模式，避免 400。[DeepSeek 模型](https://api-docs.deepseek.com/quick_start/pricing/) · [工具调用](https://api-docs.deepseek.com/guides/tool_calls/) · [Chat Completions 参数](https://api-docs.deepseek.com/api/create-chat-completion/) · [NocoDB MCP](https://nocodb.com/docs/mcp)

## 手动实验

- [V1.0 基线](prompts/system-v1.0.md) 保存用户提供的标题和九节正文。在「Agent 配置」查看已保存版本、编辑本地草稿、另存 Markdown 版本及比较差异，再显式启用需要的版本。
- V1.1 与 V1.2 在九节基础上补充信息边界与注入防护；V1.3 将第 9 节的验证叙事改为「结果—变更—异常」三段式，并把核对过程移入推理通道。
- 路由先判断是否需要真实环境。问候和闲聊使用所选业务 Prompt，业务轮次按路由切片注入 Skill：`plan`／`plan_read` 带常驻骨架（`SKILL.md`、`references/nocodb-runtime.md`）与 `workflows/plan.md`；确认后的搭建带 `workflows/build.md` 与对象模型、操作规范；未确认的 operate 轮带 build／modify／correction 三支；`read` 轮不注入。默认不再全量注入 11 份文档（2.3 万字符），需要对照旧行为时设 `AGENT_NEXT_SKILL_MODE=full`。无法确定意图时，同一模型先做一次无工具分类，计入本轮预算。
- 发起新会话可以独立比较版本。同会话保留已完成轮次的用户消息、模型回复与工具消息。失败、停止和超时轮次可从记录核对，后续轮次从最后已完成的上下文继续。会话 URL 记录本机 Session ID，已有完成轮次的会话可以从原链接恢复。
- 在历史会话的更多菜单中删除会话。运行中的会话需先停止并等到终态。删除持久化到本地，聊天入口和续聊路径随之移除，Run 及导出内容保留。
- 左侧可切换当前会话绑定的工作空间，展开应用查看表格、视图和仪表盘。新会话继承所选空间。历史会话按「今天」「昨天」「更早」独立展开或收起。
- 空间绑定保存在本机。切换空间时保留聊天记录，Agent 接续所选空间的上下文和方案。运行期间须等任务结束再切换。所选空间会记入 Run。Agent 在该空间内使用 NocoDB MCP 凭据授予的权限。未配置 MCP 时仍可运行模型对话与纯规划实验。打开页面加载的工作空间清单同时作为可选空间校验，结果缓存 10 分钟；新建会话和切换空间直接复用该校验，不再每次向 MCP 重新核验。
- 在对话中审阅方案，通过方案面板确认指定版本后搭建。
- 助手消息内可展开工具轨迹。独立「运行记录」页面提供对话、工具、配置快照与 JSON 导出。设计和交互约定见 [Playground 前端说明](lab/ui/README.md)。

## 现有能力与选型

| 位置 | 检查发现与处理 |
| --- | --- |
| 原项目 `server/prompt.mjs`、`server/model.mjs`、`server/plan.mjs` | MVP 实际注入规划提示、方案 JSON Schema、条件选取的 Skill 内容，并使用纠错提示。该路径依赖结构化工作流。 |
| 原项目 `server/index.mjs`、`server/build.mjs`、`server/store.mjs` | MVP 已有方案确认、版本与目标绑定、运行状态、任务停止和只读确认。配置评测副本扩展了 Prompt 版本和追踪。 |
| `config-eval-mcp-dev/server/react-execution.mjs` | 该 ReAct 实验从已确认的任务图选动作，服务端生成工具参数并执行。此处选用 LangChain.js `createAgent`，以单个原生 Agent Loop 处理模型选择与参数生成。 |
| 原项目 `server/mcp.mjs`、`server/skill.mjs` | 沿用同一 MCP SDK、Streamable HTTP、认证头、分页发现与 JSON Schema 校验方式。旧连接层引用原工作台状态和确认执行器，实验用独立薄适配。复制原 Skill 及修订算法。 |
| `evaluation/`、`docs/evaluation/` | 历史材料包含用例、断言、评分和证据。新运行由人工评判，旧数据路径独立。 |

`core/runtime.mjs` 导出 `runAgent` 和 `inspectMcp`，调用者提供配置、Prompt/Skill 快照、会话消息、取消信号和可选的事件回调。LangChain 负责原生图循环、模型绑定、工具消息回传和流式事件。框架内部会使用消息归并、工具路由、默认的并行工具调度及递归保护。通过显式的字符串 `SystemMessage` 适配 DeepSeek 的 system 字段。实验请求使用明确记录的 system 消息、会话消息和业务工具。独立协议指令位于 protocol/playground-v1.md，方案工具由实验端提供；MCP Server instructions 不注入。使用生命周期中间件记录调用并拦截超预算操作。后续产品可使用同一 Core 与其他交互层。

## 分流与 Discovery 记录

每轮 Run 保存 `intent_routed`、MCP 初始化与枚举耗时、常驻工具数、模型实际工具数、`listTools` 类别、`callTool` 内层目标、阻断原因及实际派发情况。`context_loaded` 额外记录本轮 Skill 的 `skillPack`、`skillDocs`、`skillChars` 和切片后的 `skillRevision`，可以直接比对切片与全量注入的体积和内容差异。无业务请求不连接 MCP，也不加载 Skill 和空间上下文。

## 记录与边界

- 每轮生成 Run ID，保存到 `storage/runs/<id>/`。快照含会话输入、模型配置和 SDK 版本、实际 system/业务 Prompt 和 Skill、MCP 目录、当轮开放的工具、最终答复和终态。JSONL 记录可靠送达的模型与工具事件，浏览器实时接收模型文本片段。Token 汇总只统计服务已报告的调用，界面显示覆盖率。终态「执行结束」表示 Agent Loop 跑完，业务结果由人工判断。
- 业务请求连接同源 `/mcp-discovery`，直接绑定当前 Token 的目录中通过 Schema 和范围检查的业务工具。端点提供 `listTools` 和 `callTool` 时，可以按类别发现其他工具，随后校验内层名称、参数和目标空间。同一进程按端点、认证头、Token 和空间范围复用连接，空闲 5 分钟后释放。端点目录缓存 120 秒，分类定义仅对当轮有效。工作空间导航使用独立的目录连接，复用窗口与目录缓存均为 10 分钟，避免每次浏览或新建会话都重新握手；Run 仍走上面的 120 秒目录缓存。Run 记录目录获取时间、指纹、缓存命中和初始化耗时。
- 聊天顶部仅显示最近一次检查的状态快照，进入聊天或发送消息不会自动枚举 MCP。打开 Agent 配置的 Tools 或点击「测试连接」才会重新向 MCP 服务器枚举目录。连接失效后在下次获取时重建，已经派发的写入不会自动重试。
- NocoDB MCP 使用服务端配置的 API Token 校验每次读写。切换工作空间时继续使用该 Token，并核验调用目标属于当前空间。方案确认用于审阅完整设计、启用搭建预算、绑定续建版本和触发只读确认。Runtime 还会校验 JSON Schema、内层 `callTool` 目标和 MCP 明确禁用的工具，并执行停止、预算和超时控制。
- 方案卡片、版本确认、续建和只读确认见[方案接入](lab/ui/plan-integration.md)。完整搭建使用独立的服务端执行预算，默认 32 次模型请求、100 次 MCP 调用、10 分钟，可用 `AGENT_NEXT_BUILD_MAX_MODEL_CALLS`、`AGENT_NEXT_BUILD_MAX_TOOL_CALLS`、`AGENT_NEXT_BUILD_RUN_TIMEOUT_MS` 调整。其他轮次沿用原有预算。
- 停止和总超时会取消本机执行并阻止后续调用。远端可能已受理正在执行的写入，传输失败或工具报错时记录为结果未知。按实际资源状态核对。服务退出后，尚无终态的历史运行会显示为「进程中断」。
- 本地界面只接受回环和同源访问。已配置的凭据从展示和记录中剔除。工具结果与会话仍可能含测试业务数据，测试空间使用合成数据，导出文件按业务数据处理。独立服务关闭 LangSmith 跟踪。

## 验收

`npm test` 使用本机 DeepSeek Chat Completions 和 MCP 协议替身，覆盖按 Token 隔离目录、只读凭据缺少 Discovery 入口时仍能查询、MCP 拒绝已发现的写入工具，以及切换空间后的写入、方案确认和归属检查。

`npm run verify:mcp` 检查真实 MCP 工具是否能完整通过当前 DeepSeek Chat Completions 工具接口。探针强制 `tool_choice: none`，只发送工具定义和既有 Prompt 上下文，结果及完整目录保存到 `storage/verification/mcp-catalog.json`。

- 前端浏览器验收范围见 [Playground 前端说明](lab/ui/README.md)。
- DeepSeek 官方 `deepseek-flash` 已使用 V1.0 完成无业务分流冒烟，真实请求的 `你好` 和笑话样本均为 0 次 MCP 发现、0 个工具定义、0 次业务派发。真实 Discovery 复测使用已绑定的 `w8qchllj`，端点返回 58 个定义，含 `listTools` 和 `callTool`。
- 原项目 `test/` 下 24 项通过。根目录递归测试额外发现两个既有评测开发副本中的六项失败，涉及连接路由、测试空间绑定、任务与会话状态。
- 本轮真实验收的 Run、权限边界与对照数据见 [Playground 验收记录](checks/playground-acceptance.md)。
