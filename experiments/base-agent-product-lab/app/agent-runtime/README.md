# 本地 Agent Runtime v0.1

## 2026-10-15：真实MCP适配（APP-003）

新增`agent_server.app_mcp.MCPAppAdapter`和`verify_run_snapshot`。AppSpec支持existing_base_id，将复用容器纳入审批哈希；适配器验证当前started步骤、参数、用户与目标后，才允许经GuardedWriter写入。

真实实验已完成两表、关联、视图及2+5条虚构记录；67项实态检查通过。详见[真实执行记录](../../docs/05-evaluation/APP-CREATION-LIVE-RUN.md)。目前为内部调用，尚未接自然语言/网页；不能在网页原单表入口直接投递完整AppSpec。

默认GuardedWriter仍只有createTable/createField/createBase；多步适配器由可信代码显式传入APP_WRITES，增加createView/createFilter/addSort/createRecords/linkRecords/setDisplayField。模型没有修改白名单或审批身份的入口。setDisplayField只用于本步骤新建表的业务标题字段。

适配器异常后由执行内核保存unknown并停止；未知终态对账恢复仍待实现，不自动重发。既有Base ID未替换为全局默认配置，避免把原单表流程写入实验对象。

## 2026-10-15：计划级执行内核（APP-002）

`agent_server.app_execution.AppRunStore`提供本地计划预览、单次审批、串行执行、引用解析与持久化检查点。确认绑定可信调用者、完整编译计划、人员映射和过期时间；输出不暴露令牌哈希。一个任务只有一个执行者，已完成步骤可在重启后跳过。

适配器异常、缺ID、部分结果和进程在调用中退出均可能意味着已发生副作用，保存unknown/started后停止自动重试。未提供未知终态人工对账入口；后续需实现。所有步骤完成仅进入`executed_unverified`，仍需终态grader。

当前只以注入的模拟适配器完成控制流验证，未注册真实MCP适配器、HTTP接口或网页。调用者身份及人员绑定必须来自后续可信认证层，不得取自模型自报。不能直接传入任意客户端执行真实写入；实际适配必须接已有GuardedWriter审批/白名单与真实权限、目标/用户ID预检。现有写白名单未扩大。文件检查点为本机可信状态，不具备防本机文件篡改的安全保证。

验证命令（backend目录）：

```bash
.venv/bin/python -m pytest -q tests/test_app_execution.py tests/test_app_spec.py tests/test_nocodb_guard.py tests/test_planning_gate.py
```

## 2026-10-15：两表AppSpec编译器（APP-001）

新增`agent_server.app_spec`，校验需求＋缺陷两表、单需求关系、必填数据、状态枚举及合成记录，编译8个有依赖的领域步骤与稳定计划哈希。仅离线编译，未接网页审批或执行器，`execution_ready=false`。目标空间和用户引用为显式占位符，执行前须解析真实ID并重新批准计划；不能直接把领域步骤当作上游API参数。

在`backend`目录运行：

```bash
.venv/bin/python -m agent_server.app_spec ../../../data/app-spec/requirements-defects.json
.venv/bin/python -m pytest -q tests/test_app_spec.py tests/test_nocodb_guard.py tests/test_planning_gate.py
```

必填只约束Agent提交的数据，不约束NocoDB普通表格或其他API。排序采用原生升序，不保证严重程度语义或空值位置；这是用户接受的实验边界。未新增写白名单，未修改现有单表审批接口。

入口：http://127.0.0.1:3100 。后端：http://127.0.0.1:8100 ，接口说明：http://127.0.0.1:8100/docs 。

## 已实现

Next.js + TypeScript 网页、FastAPI SSE 流式服务、LangGraph 有限工具循环、可配置模型适配器、只读商机统计工具、按会话隔离的内存上下文、可见工具结果、异常提示与停止请求。

当前模型配置在 backend/.env。密钥不入前端、不入 Git。已配置 DeepSeek deepseek-flash；deepseek-v4-pro 可在环境文件中替换后重启。真实模型与工具验收以 evals/results 中的记录为准。

OpenWebUI 已接入，入口为 <http://localhost:3000>，选择「本地 Agent · LangGraph」；用户手工导入启用、两轮合成统计及上下文实测通过，日志核验成功。维护与证据见 [Pipe 说明](openwebui/README.md)。它复用当前后端，教程知识库默认关闭，写需求仍通过原网页审批。

## 安装与启动

要求：Python 3.12、uv、Node.js 20.9+、npm。依赖锁文件已生成。

```sh
cd backend
uv sync --frozen
cp -n .env.example .env  # 仅首次配置，不覆盖已有 .env
# 编辑 .env，真实模型使用 AGENT_MODE=live，填写 URL、模型、密钥
cd ../frontend
npm ci
npm run build
cd ..
python3.12 scripts/manage.py start
python3.12 scripts/manage.py status
python3.12 scripts/manage.py stop
```

默认 .env.example 为演示模式，演示适配器不调用真实模型。DeepSeek URL 为 https://api.deepseek.com，模型为 deepseek-flash；首版关闭 thinking，模型每轮最多输出 2048 token。其他兼容接口必须支持流式 chat/completions 和工具调用。

管理脚本仅启动/停止本目录记录的进程组，3100/8100 冲突时停止并提示。日志和 PID 放 .runtime/，停止不删资料。没有开机启动配置。后端启动时读取 .env，修改模型配置需要 stop/start。

开发时可分别执行 backend/.venv/bin/python -m uvicorn agent_server.main:app --host 127.0.0.1 --port 8100（在 backend）与 npm run dev（在 frontend）。

## 检查

```sh
cd backend
.venv/bin/python -m pytest -q
.venv/bin/ruff check agent_server tests
cd ../frontend
npm run typecheck
npm run lint
npm run build
```

真实模型 smoke：启动后从工作台根运行 app/agent-runtime/backend/.venv/bin/python app/agent-runtime/scripts/smoke.py。它通过网页代理发出两轮合成数据请求，会消耗少量模型额度并保存运行记录。

## 能力边界

- summarize_sales 工具仅读取三个合成商机，校验 min_amount 与额外字段；不会操作 NocoDB。
- 每请求最多 4 轮模型、每轮最多 4 个工具、60 秒超时、输入最多 4000 字符。
- 内存最多 100 个会话，空闲 1 小时回收，每会话保留最近 10 个完整轮次。重启丢失；暂无用户账号和长期记忆。
- OpenWebUI 等客户端可为 `/api/chat` 提供可选 `history`，仅限 user/assistant 文本、最多20条/64000字符。明确提供时使用该历史而不混入或更新内存轮次；空数组表示新上下文。后端系统提示词和工具策略保持在服务端。
- 取消请求后，失败轮次不写入会话历史；上游调用和费用可能已经发生。
- 工具白名单与参数检查已实现；权限体系与回滚尚未实现。
- 不将本架构称为完成的 Prototype Factory Skill；尚未构建生成器或 Codex/Claude Code 安装验收。

## NocoDB 写前审批门（已接入）

自然语言生成表结构方案，**经人工确认后才写入本地 NocoDB**。入口在网页右侧「NOCODB · 写前审批」面板。

### 三层安全约束

| 层 | 机制 | 代码位置 |
| --- | --- | --- |
| 工具白名单 | 仅 `createTable` / `createField` / `createBase` 可写入 | `nocodb.py: ALLOWED_WRITES` |
| 永久禁用 | `deleteBase` / `deleteTable` 等 14 个不可逆工具无确认路径，直接拒绝 | `nocodb.py: FORBIDDEN_TOOLS` |
| 两阶段令牌 | `preview()` 暂存并返回令牌，`confirm(token)` 单次生效、默认 15 分钟过期 | `nocodb.py: GuardedWriter` |

操作指纹（`fingerprint()`）绑定工具名与全部参数，防止确认后参数被替换。相同参数的重复预览复用同一令牌，满足「多轮不重复创建」。

### 架构

```
propose → gate → interrupt() ──批准──→ execute → END
                       └──拒绝──→ done
```

`gate` 节点调用 `interrupt()` 挂起整个图，此刻尚未发出任何 NocoDB 请求。前端收到 `awaiting_confirmation` 事件后显示审批卡片，用户选择才通过 `Command(resume=...)` 恢复。**「确认前无写入」由图结构保证，不依赖提示词约束。**

checkpointer 使用 `AsyncSqliteSaver`，落在 `.runtime/checkpoints.db`（已被 gitignore）。挂起的审批在进程重启后仍可恢复并完成。

**令牌也必须持久化。** LangGraph 的 checkpointer 只保存图状态，确认令牌原本存在 `GuardedWriter._pending` 这个普通 dict 里，重启即失。实测后果：重启后图被正确恢复，但 `confirm()` 因令牌不存在而失败——用户已经批准的写入静默失效。修复后令牌记录进审计日志，启动时重建。

**已消费的令牌不能复活。** 重建时必须用 `TERMINAL_EVENTS`（`commit_ok` / `commit_failed` / `commit_start` / `rejected` / `refused`）过滤，否则每次重启都会把已提交的令牌恢复为可用状态，重放即可创建重复对象——直接破坏「多轮不重复创建」。实测确认：重启后 `pending=0`，重放返回 `outcome=None` 且无任何写入。

### 配置

在 `backend/.env` 中设置（不要提交密钥）：

```sh
NOCODB_MCP_URL=http://127.0.0.1:8080/mcp/<id>
NOCODB_MCP_API_KEY=<key>
NOCODB_ALLOW_WRITES=0     # 默认关闭；即使开启仍需逐次审批
NOCODB_BASE_ID=<baseId>
NOCODB_AUDIT_LOG=.runtime/nocodb-audit.jsonl
```

留空时运行时不挂载该能力，对话功能不受影响。

### NocoDB MCP 的三个实测坑

1. **写工具不在默认列表中。** `tools/list` 只返回 71 个工具；`createTable` 等需通过服务端的 `callTool` 调度器调用，直接 `tools/call` 会返回 `MCP error -32602: Tool createTable not found`。`NocoDBClient.call_tool()` 对白名单工具自动走调度器。
2. **失败也返回 HTTP 200。** 服务端把工具失败放在 `result.isError` 里，文本内容是 `MCP error ...`。只判断传输层成功会把失败误当成功——`_unwrap()` 必须检查 `isError`。
3. **SSE 帧格式。** 响应是 `text/event-stream`，需带 `Accept: application/json, text/event-stream` 并提取 `data:` 行后再解析 JSON。

### 审计

所有 preview / commit / refused 事件以 JSONL 追加写入 `.runtime/nocodb-audit.jsonl`，含时间戳、工具名、参数与操作指纹。以追加模式打开，不支持改写历史。

### 验证

```sh
cd backend
.venv/bin/python -m pytest -q          # 29 项，含护栏、interrupt、跨重启与重放防护
.venv/bin/python scripts/e2e_approval.py # 真实端到端，会创建一张表

# 跨重启验证（分两阶段，中间手动重启服务）
.venv/bin/python scripts/restart_check.py start
# 重启后端后：
.venv/bin/python scripts/restart_check.py resume <标题> <令牌>
```

`e2e_approval.py` 在 `NOCODB_ALLOW_WRITES` 未开启时拒绝运行——执行会真实建表。`restart_check.py` 同理，会在 NocoDB 留下 `重启持久化验证*` / `E2E审批门验证*` 表，需手动清理。

### 运行产物

| 文件 | 位置 | 说明 |
| --- | --- | --- |
| 审计日志 | `.runtime/nocodb-audit.jsonl` | 追加写，含 preview/commit/refused 与令牌状态 |
| 图状态 | `.runtime/checkpoints.db` | SQLite（WAL 模式），挂起的审批 |
| 前端 | `app/agent-runtime/.runtime/` | 由 `manage.py` 管理 |

## 教程问答 SSE（RAG-008）

聊天已接入受控 RAG 图。`GET /api/rag/status` 返回 configured、corpus_version、strategies、state 和 degraded；聊天首个 meta 事件附带同样状态。教程问题在知识库不可用时明确拒答，普通聊天仍保留合成商机只读工具。

在 backend/.env 设置 `RAG_ENABLED=true`；可选 `RAG_RUNTIME_DIR` 默认指向 `app/agent-runtime/.runtime/rag`，其中须已有 RAG-003 生成的 `chunks.jsonl`。可设置 `RAG_DEFAULT_STRATEGY=bm25|vector|hybrid`、`RAG_DEFAULT_TOP_K=1..10`（默认 hybrid、5）。修改后重启后端；此步骤不会主动同步官方文档。

索引在应用生命周期内复用，关停释放 Qdrant 锁。FastEmbed 仅读取 `RAG_RUNTIME_DIR/models` 中已有权重；缺失时降级 BM25，不在聊天启动时联网下载。三策略对照评测请使用相同的术语映射开关；聊天 BM25 已开启内置映射。

live 模式通过现有兼容模型接口执行分类、补检索判断和回答 JSON 调用；demo 模式用确定性路由及来源片段，明确标注未调用真实模型。教程/混合请求最多两次检索，回答经引用校验后才发送 text_delta。SSE 含 node、tool_start、tool_result、tool_degraded、tool_error、citation、done/error；检索事件关联 conversation_id/request_id，citation 包含真实 chunk ID、官方 URL 与命中片段。done 附 refused、intent、retrieval_count。

mixed/nocodb_action 返回 handoff 提示使用现有规划入口，聊天不会自动生成审批或执行写入。检索正文不写审批 checkpoint；RAG 不持久化 query、命中片段或审计日志，只通过本次 SSE 暴露。会话只保留用户消息与最终答案，重启仍丢失。

验证：在 backend 执行 `.venv/bin/python -m pytest -q tests/test_rag_api.py tests/test_nocodb_guard.py tests/test_planning_gate.py`。本轮验证基于离线 fixture、模拟模型 HTTP 和确定性 embedding；真实语料问答质量、权重与外部模型端到端验证仍待后续任务。当前网页未增加引用卡片和 RAG 状态展示，本节 SSE 能力以 API 消费端为准。

## 动态数据建模预览（APP-006）

打开 <http://127.0.0.1:3100/design>，输入不同业务需求，模型决定1—4张表、字段/类型/枚举/多对一关联及业务理由；Schema校验和通用依赖编译不预设业务表模板。模糊需求展示结构化澄清卡片，选项或自定义回答可补充后重新生成。使用现有live模型，失败不回退静态方案。

本入口只调用模型，不调用NocoDB，不生成写入确认票据，未接动态执行器；不与/build固定两表示例混淆。无真实数据或示例记录传给模型；请勿在输入中填写秘密或真实业务数据。默认不在服务端保存请求或方案。必填/唯一性/范围等须区分规划建议与实际能力，结构通过不能代替业务评审。边界见[产品规则](../../docs/03-product/DYNAMIC-DESIGN-V1.md)，真实结果及缺口见[Smoke](../../docs/05-evaluation/DYNAMIC-DESIGN-SMOKE.md)。

## 两表应用创建网页（APP-004）

启动现有后端8100、前端3100后，打开 <http://127.0.0.1:3100/build>。填写唯一实验应用名及自然语言需求，生成计划后检查字段、枚举和关联，再选择确认或拒绝。生成与预览不写入NocoDB；确认后后台新建隔离Base，展示8步执行状态与独立实态检查。修改输入须重新生成计划；页面刷新从本机localStorage恢复票据，不应分享票据。

需要live模型、可用MCP以及显式写入开关；配置不就绪会拒绝，不以静态模板伪装模型成功。当前模型受需求＋缺陷6＋8字段骨架约束，附2＋5条合成示例；不是任意应用生成或生产级多用户服务。普通字段必填仅由Agent校验，排序沿用平台原生能力。未知状态停止，不自动回滚或盲目重试。同名Base预检冲突时请使用新实验名称；已完成对象勿重复创建。证据见[会话10](../../sessions/2026-10-15-10.md)。

### 创建后修改（APP-005）

创建成功且核验通过后，/build下方显示“继续修改已有应用”。当前仅支持“给缺陷表增加修复说明长文本字段”。生成差异只读；确认新增字段前会显示精确应用/表ID、新字段和保留项。原创建令牌不能批准修改，每次变更使用独立的一次性确认票据。

修改前比对原快照，漂移或权限不符时停止；修改后检查新增字段及原字段、业务值、关联与待处理视图。不会填充旧记录、修改字段类型、删除或自动回滚。字段已存在拒绝重复添加。结果未知时保留任务ID先核查，禁止盲目重试。本地Base锁不阻止外部用户并发修改，不保证跨系统事务。详见[变更规则](../../docs/03-product/APP-CHANGE-V1.md)。

## 固定评测与三策略对照（RAG-009）

在 backend 执行：

```sh
.venv/bin/python -m agent_server.rag.evaluate
.venv/bin/python -m agent_server.rag.evaluate --term-mapping --output ../.runtime/rag-evaluation/dev-mapped.json
.venv/bin/python -m pytest -q tests/test_rag_evaluation.py
```

默认配置为 `evals/configs/nocodb-rag-v1.json`，固定用例为 `evals/cases/nocodb-rag-v1.jsonl`：7 条合成英文片段、18 条人工构造问题，train/dev/reserved_validation 各6条。默认只跑 dev，三策略共用一套 registry、语料版本和用例；默认关闭术语映射与英译。输出到 `.runtime/rag-evaluation/report.json`，含分策略/分 split 的 Recall@5、Hit@5、MRR@5、无答案拒答率、误拒率、引用有效率、延迟、降级与错误计数，并保留每题命中、原始/检索 query、答案、引用和耗时。query、答案和引用片段明确持久化在本地运行报告中，不写业务 checkpoint，不提交运行目录。

Recall 是每题命中 gold 比例的宏平均，Hit 是至少一个 gold 命中的比例，MRR 只看 top-k 内首个 gold；无答案题不进入召回分母。零分母为 null，不能解读为满分。引用有效率只验证本轮真实命中/URL/片段，不证明答案忠实或相关；无答案题实际是否拒答由策略图返回，gold 标签从不传给生成器。

`--split train` 或显式 `--split reserved_validation` 选择分组；可重复指定多个 split，但指标仍分组呈现。开发调参只用 dev。预留集本轮仅做结构校验，未据它调参或给最终质量结论；人工双人标注与一致性检验尚未完成。

离线默认使用 `deterministic` embedding 与 `extractive` 片段生成，报告 `quality_comparable=false`，只验证管道。需要真实实验时，自建 `recorded_snapshot` 配置，指定 `chunks_path` 与文件 `chunks_sha256`、匹配 corpus_id/gold 的评测集，再显式选择 `--embedding cached --generation live`。cached 只读取既有 FastEmbed 权重；缺失时降级 BM25 并标记，不能把降级结果当作向量对照。live 读取 backend/.env，需要 AGENT_MODE=live，会调用已配置模型并消耗额度。

`--translate --generation live` 显式开启查询英译实验，同一题只翻译一次供三策略共用，原始 query、译文和预处理耗时保留；翻译失败停止评测，不静默回退。没有默认英译或修改生产聊天的降级链。本轮只验证了翻译注入接口，没有进行真实 LLM 英译。

当前策略仍可能对“有熟悉词但语料无答案”的问题作答，固定 dev-06 保留这个反例。默认 fixture 下向量总能返回近邻，不等于近邻足以支撑问题；拒答阈值和语义相关性仍待真实模型/语料验证。下一任务为 RAG-010：离线端到端、真实小批同步与运行交接。

## 端到端验证与小批同步（RAG-010）

从工作台根执行：

```sh
bash init.sh
app/agent-runtime/backend/.venv/bin/python app/agent-runtime/backend/scripts/rag_smoke.py --offline
app/agent-runtime/backend/.venv/bin/python app/agent-runtime/backend/scripts/rag_smoke.py --sync --limit 2 --offset 1
```

离线 smoke 实际串起fixture同步、切块、真实本地BM25/Qdrant、TestClient聊天SSE，多轮问答/引用、BM25零命中拒答、伪造引用、向量降级、写审批隔离、Qdrant重开和篡改失败均校验。无需密钥、外部模型或服务进程；采用demo与哈希embedding，passed只表示工程检查通过。默认报告在 `.runtime/rag-smoke/offline.json`；可用 `--output` 另存重复运行证据。

`--sync` 会联网只读访问官方robots/llms.txt和少量.md页面，最多5页、至少1秒间隔，URL/哈希/日期/HTTP状态写入报告。`--offset` 从真实发现列表明确选择起点，默认0；当前首项bases.md返回404，所以保留失败记录后以offset1选择tables/fields两页。同步正文只留 `.runtime/rag-smoke/official`，不覆盖默认聊天语料；重复同步保留已有manifest并核对正文哈希。源未给ETag时仍重新下载，不伪称304。脚本不调用真实LLM或NocoDB写工具。

检查失败返回非零并保存 passed=false；离线模式每次使用独立临时目录，官方同步复用自己的manifest。脚本不清理默认语料/审批数据，不永久修改模型配置、聊天生产语料或写入开关。

RAG-001～010工程任务验收完成，T108质量验收仍在推进；后续工程任务尚待明确，当前无待执行原子任务。详见 [验证报告](../../docs/05-evaluation/REPORT.md)，真实模型/向量质量、证据充分性和网页展示仍未完成。
# 增加模拟数据

在 `/design` 已完成且核验通过的应用下，找到“增加模拟数据”，选择每张表1—5条，点击生成预览，检查记录及关联后点击“确认写入本批模拟数据”。确认前不写入；成功后可再次追加，已有记录保留。后台逐步执行并回读检查新记录、关联及原数据；遇到未知结果请刷新任务状态，不重复提交。

文本带模拟及批次标记，数字为序号、日期为当天、单选轮换已有选项；仅生成类型示例，不保证业务规则。关联仅指向同批新记录。人员留空，必填人员字段拒绝；每表追加后最多100条，分页快照、结构或原数据漂移拒绝。本轮仅模拟平台测试与真实只读预检，真实追加须网页独立批准。

