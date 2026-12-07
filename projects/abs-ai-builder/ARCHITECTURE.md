# ABS AI Builder 架构

**状态** 实施草案 · **日期** 2026-11-23 · **范围依据** [Spec](docs/SPEC.md) · [原始需求](docs/REQUIREMENTS.md)

## 规模与选型

规模评分为 5。规划、构建、交付与恢复共 3 个业务域计 1 分，12 个任务计 1 分，初始规划 1 个页面与 11 个 API 路径计 1 分，9 张业务表计 2 分，串行开发计 0 分。使用单文件任务清单。前后端属于同一项目，分别启动。

| 层次 | 选择 | 职责 |
| --- | --- | --- |
| Web | Next.js App Router 16.x、React 19.x、TypeScript、Tailwind CSS、shadcn/ui | 工作台、同源代理、SSE 消费与可访问 UI |
| API | Python 3.12、FastAPI、Pydantic 2.x、HTTPX | REST、会话、业务规则、校验、业务和平台 IO |
| Agent | LangChain Deep Agents、LangGraph SQLite checkpointer | 真实模型规划、会话续接及受控步骤 Agent |
| 数据 | SQLAlchemy 2.x、SQLite、Alembic | 业务事务、回执、真实 ID、可迁移 Schema |
| 部署与认证 | 本机或隔离单操作员环境，FastAPI 签名会话，单后端进程 | 由环境配置操作员和 NocoDB 授权目标；真实业务 token 仅在服务端 |
| 验证 | pytest、Ruff、Vitest、Playwright、ESLint、TypeScript | 离线断言、浏览器交互和真实验收 |

Next.js 负责界面和受控同源转发。FastAPI 统一持有鉴权和业务状态，Python 数据访问层可直接与 Agent 集成。SQLite 支持首版单实例部署与持久化，Alembic 管理渐进迁移；具体依赖版本在 INFRA-001 和首次真实模型验证后锁定。 [SQLite 迁移](https://alembic.sqlalchemy.org/en/latest/batch.html) · [Next.js 自托管](https://nextjs.org/docs/app/guides/self-hosting) · [LangGraph 检查点](https://docs.langchain.com/oss/python/langgraph/checkpointers)

## 分层与目录

```mermaid
flowchart LR
  Browser[工作台] --> Next[Next.js 页面和同源代理]
  Next -->|REST 与 SSE| API[FastAPI 鉴权和路由]
  API --> Plan[会话与方案服务]
  API --> Runs[确认与执行服务]
  Plan --> Main[主 Agent]
  Main --> Model[真实模型]
  Main --> CP[(LangGraph 检查点)]
  Plan --> Store[(SQLite 业务库)]
  Runs --> Store
  Runs --> Worker[确定性顺序调度器]
  Worker --> Sub[一个受控执行子 Agent]
  Sub --> Model
  Main -->|只读能力| Adapter[NocoDB Adapter]
  Sub -->|步骤级授权工具| Adapter
  Worker -->|回读与对账| Adapter
  Adapter -->|真实 OpenAPI| NocoDB[NocoDB 测试实例]
  Store -->|持久事件| API
```

```text
backend/
  src/abs_builder/
    api/                   路由、身份验证、REST DTO、SSE
    agent/                 主 Agent、受控子 Agent、提示词及 app-planner Skill
    plans/                 ApplicationPlan、版本控制、局部差异、Markdown
    builds/                确认、编译任务、调度、核验、对账恢复
    adapters/              NocoDB 能力与规范化的真实 HTTP 请求
    persistence/           SQLAlchemy 模型、会话工厂、仓储与事务
  migrations/              Alembic 修订
  tests/                   单元、离线服务集成、已授权真实只读探测
web/
  src/app/                 单页面和固定上游同源转发
  src/components/          对话、预览、确认、进度、结果
  src/lib/                 fetch/SSE hooks、后端 OpenAPI 生成的 TS 类型
  tests/                   Vitest 与 Playwright
docs/                      规格、设计、交接与验收证据
```

浏览器只通过同源 `/api/v1/` 访问后端。代理使用服务器配置的固定上游，透传受控方法、查询、会话 Cookie、状态码及流式响应。页面接收组合数据，组件通过业务 Hook 访问接口。FastAPI 维护唯一 DTO 契约。Web 使用由 FastAPI 本地导出的 OpenAPI 生成 TypeScript 类型并校验漂移。SSE 提供事件序号，工作台据此刷新类型化运行快照。Adapter 隔离 NocoDB 私有参数、ID 和部署兼容逻辑。

## API 契约

认证归属和目标权限由 FastAPI 执行，代理与界面状态只负责转发和反馈。REST 公共错误使用 `{code, message, trace_id, retryable}`，根据语义返回 `401`、`403`、`404`、`409`、`422` 或 `503`。会话、方案和运行以不透明项目 ID 标识。请求与响应细节见任务清单。

| 方法与 `/api/v1` 路径 | 合同 |
| --- | --- |
| `GET /healthz` | 本机进程与 Schema 就绪结果，缺业务环境时可显示受限状态 |
| `POST /operator/session` | 交换本机操作员会话；以 `Set-Cookie` 设置签名会话 |
| `GET /target/capabilities` | 授权目标摘要和能力状态，只读探测 |
| `POST /sessions` | 创建操作员归属的会话 |
| `GET /sessions/{session_id}` | 公开消息、历史版本索引、活动版本及运行 |
| `POST /sessions/{session_id}/messages` | 使用 `client_message_id` 幂等提交，规划或澄清，可包括 `base_version` |
| `GET /sessions/{session_id}/plans/{version}` | 默认返回 JSON 与 diff；`view=markdown` 返回从同版 JSON 派生的文档 |
| `POST /sessions/{session_id}/confirmations` | 绑定操作员、版本、哈希与目标；返回同一确认的运行和当前状态 |
| `GET /runs/{run_id}` | 运行快照、锁定目标摘要、已验证数量、已脱敏的失败回执、公开结果链接、`last_seq` |
| `GET /runs/{run_id}/resources` | 当前操作者所属运行的已核验对象列表，展开运行记录时按需读取 |
| `GET /runs/{run_id}/events` | `text/event-stream`，从 `Last-Event-ID` 或初始 `after_seq` 回放，其后送心跳与新事件 |
| `POST /runs/{run_id}/resume` | 幂等排入同一运行的恢复请求 |

对话每会话最多一个待处理规划请求。消息账本负责去重及用户可见状态，Agent 检查点以服务端会话 ID 为线程标识。持久化之前使用客户端基线和服务端活动版本作比较；版本冲突提示重新读取。Agent 状态可以补充对话语境，已保存的 JSON 作为预览、确认和构建依据。

## 数据层约束

业务库模型位于 `backend/src/abs_builder/persistence/models.py`，迁移位于 `backend/migrations/`。SQLite 使用本机文件，启用外键和有限的忙等待。启用 WAL 前，以部署环境的 SQLite 版本及本地卷支持为前提。LangGraph 检查点使用独立数据库路径和自身组件管理 Schema。 [SQLite WAL](https://www.sqlite.org/wal.html) · [LangGraph 检查点](https://docs.langchain.com/oss/python/langgraph/checkpointers)

| 表 | 主要字段与约束 |
| --- | --- |
| `sessions` | `id`、`operator_id`、`active_plan_version`、`active_message_id` 与时间戳；归属和活动版本由服务端控制 |
| `messages` | `id`、`session_id`、可空 `client_message_id`、`role`、`status`、公开内容及时间；`UNIQUE(session_id, client_message_id)`、查询索引 `(session_id, created_at, id)` |
| `plan_versions` | `session_id + version` 主键，`schema_version`、`plan_hash`、规范化 `payload_json`、`base_version`、`diff_json` 与 `source_message_id` |
| `confirmations` | 确认 ID、方案复合外键、操作员、目标摘要与指纹、确认时间；`UNIQUE(session_id, version, target_fingerprint)` |
| `build_runs` | `id`、`session_id`、`confirmation_id` 唯一、锁定 `snapshot_json`、状态和最后序号；活跃或暂停状态下单会话唯一 |
| `build_steps` | `id`、`run_id`、`step_key`、`phase`、依赖、输入摘要和状态；`UNIQUE(run_id, step_key)` |
| `step_attempts` | `step_id + attempt_no` 唯一；写前登记、状态码、脱敏回执、请求标识、对账证据和错误类别 |
| `resource_mappings` | `run_id + kind + logical_ref` 唯一；真实平台 ID、父级、派生标记、归属证明与验证时间 |
| `run_events` | `run_id + seq` 主键；公开事件类别、载荷与时间，序号在业务事务内分配 |

后端以确定顺序规范化业务 JSON，并计算不含自身哈希、确认状态和展示文案的 SHA-256。快照绑定方案版本和目标指纹；指纹覆盖已配置实例身份、API 选型、目标模式、Workspace/Base 和允许操作，凭证轮换时须重验权限。候选版本验证、差异准入及活动指针更新采用 CAS；删除表和字段仅影响新草稿。变更状态、映射和事件在同一业务事务提交。HTTP 或模型请求均在事务之外执行。

## 平台能力与执行控制

优先探测 NocoDB Meta API v3。若目标实例要求 v2，选择经过验证的完整 Adapter 路径并将版本绑定至确认目标。目标形态是「在授权工作空间创建 Base」或「在已授权测试 Base 内建表」。从一种模式切换到另一种时重新展示与确认。能力报告分别记录 `supported`、`unsupported` 和 `unknown`，注明资料或实测证据。所有真实写入走 NocoDB OpenAPI。 [NocoDB API](https://nocodb.com/docs/apis)

当前写入实现按 Meta API v3 的能力合同开发。v2 已实现读取路径，实际搭建前需补齐并验证对应的写入适配。v3 的已知字段写入参数以官方 OpenAPI 和 SDK 为依据。必填约束尚未完成写入与回读验证，带此约束的方案会在确认阶段明确阻止。 [Meta API v3](https://nocodb.com/apis/v3/meta) · [NocoDB SDK](https://github.com/nocodb/nocodb/blob/develop/packages/nocodb-sdk/src/lib/Api.ts)

1. 确认接口原子保存确认、快照、`QUEUED` 运行与初始事件。调度器从锁定方案编译稳定、顺序、有依赖的步骤。
2. FastAPI 生命周期托管一个执行循环。启动持有本机数据目录的独占进程锁，事务性领取一个步骤。已登记的在途写入在进程重启后进入对账；重启不自动重放。
3. 主 Agent 只有只读能力工具。调度器单独调用一个受控子 Agent，工具按运行、当前步骤、稳定 ref 和绑定参数构造，服务端每次验证确认、允许目标、依赖和尝试标识。禁止模型传入自定义 URL、原始凭证或改写执行参数。
4. 请求前持久化意图、尝试序号和固定请求摘要。进入发送状态的事务同时检查运行、已核验的前序步骤、尝试序号与请求摘要，旧尝试和已暂停运行不能进入发送。响应返回时记录真实状态、标识和脱敏响应；适配层独立回读验证后才持久化 `VERIFIED` 与可用映射。系统生成的显示字段、主键或反向字段单独登记。写权限、已验证依赖和目标范围在每一步验证。
5. 最终核验独立回读全部业务表和字段，包括类型、合法配置、关联目标、方向、基数；在两种目标模式下生成对应的真实访问入口。仅全量通过显示 `COMPLETED`。
6. 网络超时及响应在途退出记为 `UNKNOWN` 并先读平台。有唯一归属证据就复用结果；确认未生效且满足安全条件时同一步最多一次自动写重试。权限错误暂停，语义不兼容说明阻塞。未知归属保持暂停，已验证结果和 ID 继续有效，恢复请求复用同一确认和目标。

业务状态由持久化事件投影。快照从同一读事务取得最后事件序号，客户端按 seq 去重。Next.js 同源代理以流方式转发数据，部署时确认不缓冲 SSE、使用心跳并及时关闭断开的连接。 [Next.js 流式部署](https://nextjs.org/docs/app/guides/self-hosting)

## 设计系统约束

从 `ui-ux-pro-max` 生成的企业 SaaS 设计基线采用可信蓝、低干扰背景、Plus Jakarta Sans、显式状态和可见反馈。产品规格要求桌面双栏。组件使用 shadcn/ui 与 Tailwind，CSS 变量集中在全局样式。详细交互见 [工作台设计](docs/DESIGN.md)。

| Token | 值 | 用途 |
| --- | --- | --- |
| `--color-primary` | `#2563EB` | 确认、提交、继续等主行动 |
| `--color-secondary` | `#3B82F6` | 选中边界、辅助强调；用于文字前测对比度 |
| `--color-bg-container` | `#F8FAFC` | 工作台背景 |
| `--color-surface` | `#FFFFFF` | 消息、方案与运行面板 |
| `--color-text` | `#1E293B` | 主文本 |
| `--color-error` | `#B91C1C` | 失败和需处理的错误文本 |
| `--color-success` | `#166534` | 已验证或完成 |
| `--color-warning` | `#9A3412` | 暂停和待核实状态；沿用生成基线的橙色方向 |

正文 16px，行高 1.5，字体为 Plus Jakarta Sans 与系统 CJK 回退。项目使用本地字体资源或系统回退。间距为 4/8/12/16/24/32px，375px 起可用，768px 内主要使用标签切换，1024px 起保持对话与方案同屏，1440px 优化宽屏阅读比例。所有状态配文字，交互有可见键盘焦点，正常文字对比度至少 4.5:1，触控主操作最小 44px，支持 `prefers-reduced-motion`。

## 全局状态边界

- 服务端状态由 FastAPI 提供。React Hook 管理请求状态和快照，SSE 只应用当前运行的按序事件；重连先建立基线再补事件。
- URL 只保存工作台会话定位信息。输入草稿、面板切换、展开项、确认弹窗、连接提示使用局部状态。首版无需全局 Store。
- 权限、当前版本、构建完成和已创建数量来自服务端。客户端禁止决定写入目标、生成真实 ID 或将本地动画当成进度。

## 环境变量与部署

根目录 `.env.local` 或 `.env` 由明确的服务端启动配置读取，进程注入优先。前端代理只读取其后端地址，生产构建和离线测试均不需要业务凭证。真实凭证、密钥与数据库路径不得进入 `NEXT_PUBLIC_*`。

| 变量 | 含义 |
| --- | --- |
| `ABS_BACKEND_ORIGIN`、`ABS_WEB_ORIGIN` | 代理固定上游与唯一允许的 Web Origin |
| `ABS_OPERATOR_ACCESS_CODE`、`ABS_SESSION_SECRET` | 操作员口令及服务端签名密钥 |
| `ABS_DATABASE_PATH`、`ABS_CHECKPOINT_PATH` | 业务与 Agent 检查点的本机文件 |
| `ABS_MODEL_PROVIDER`、`ABS_MODEL_NAME`、`ABS_MODEL_API_KEY`、`ABS_MODEL_BASE_URL` | 模型服务配置，地址按供应商需求填写 |
| `ABS_NOCODB_ORIGIN`、`ABS_NOCODB_TOKEN` | 已授权 NocoDB 实例及 Token |
| `ABS_NOCODB_WORKSPACE_ID`、`ABS_NOCODB_BASE_ID`、`ABS_NOCODB_TARGET_MODE` | 测试范围及 `disabled`、`create_base`、`existing_base` 模式 |
| `ABS_ENABLE_NOCODB_WRITE` | 默认 `0`；明确启用后仍逐次核验 Web 确认和实际权限 |
| `ABS_VALIDATION_ONLY` | 由 `init.sh` 设置为 `1`；项目启动代码将其作为关闭所有外部业务调用的上限，配置文件不能覆盖 |

本机开发服务使用 loopback，后端默认一个 worker；隔离共享环境需要鉴权和部署另行评审。访问 NocoDB 资源以使用方真实权限判定，链接不含凭证。应用验证模式及测试数据库由进程环境注入，优先级高于工作区任何本地配置。

## 工程规范

- Python 使用类型标注和 `snake_case`，Pydantic 边界使用严格类型；ORM 查询参数化。应用持久化与网络 Adapter 分开，写入的权限和结果处理由调用服务显式控制。
- TypeScript 开启 `strict`，公共接口使用生成类型。组件用 PascalCase，交互重用已有原语。Markdown 禁用原始 HTML，同源 API 的错误由组件在相关动作附近展示。
- 代码验证覆盖正常及拒绝分支。对外 Adapter 和模型的测试替身仅用于独立单元测试。服务集成使用临时真实 SQLite 和本地 FastAPI，浏览器离线验证使用其实际接口与可复现的本地状态。

## 验证协议

- `bash ./init.sh` 检查工具链、锁定依赖、前端类型、临时 SQLite 迁移和完整性、离线测试及前后端构建。底层没有实现时脚本只核对工具链并列明跳过项。
- 任务的 `verification.auto` 和 `verification.data` 从项目根执行。命令指向任务交付时需要创建的脚本、测试与产物。离线 pytest 排除 `nocodb_live` 和 `model_live` 标记。
- 真实模型和 NocoDB 验收按 [Spec §6](docs/SPEC.md#6-测试策略与验收标准)。记录模型调用、目标/接口版本、方案版本、确认、实际回执、资源回读、访问入口和真实异常恢复。结果分层记录为实现、离线通过、实测通过或阻塞。

## 已排除的实现路径

| 路径 | 原因 |
| --- | --- |
| 浏览器直接调用模型或 NocoDB | 会将凭证和执行授权移出服务端边界 |
| Agent 自主选择目标、写入顺序或结束状态 | 确认、依赖和回读需由程序确定 |
| 名前匹配后续建或超时重放 | 同名对象无法证明归属，未知外部副作用须先核对 |
| 首版引入分布式调度、异步子 Agent 群或自动回滚 | 隔离单实例的闭环可通过事务、顺序调度与持久化恢复验证 |
