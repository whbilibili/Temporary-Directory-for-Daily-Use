# NocoDB 架构、集成和 Agent 调研证据

检索日：2026-10-16。web.run 多次 search/open 均返回空，无可提供的 web citation ref IDs。此处改由 curl 读取官方 HTML、提取可见正文，原件及 .txt 均已保存；sources.json 含精确 URL 与 SHA-256。GitHub raw 源码因连接重置失败，未据此下结论。以下均为当前官方文档陈述，未实际安装验证。

## 1. 必须分清三种“数据库”

- 自部署主数据库：NC_DB 存 NocoDB 自己的数据和元数据，未设置时回退本地 SQLite；当前推荐部署为 PostgreSQL。环境变量页的描述不能被解释成所有外部业务数据都被复制进主库。
  - source_url: https://nocodb.com/docs/self-hosting/environment-variables
  - 证据：Database、Postgres data reflection 小节，正文更新时间 2026-10-13。默认可在 PG 为每个项目创建 schema，镜像 UI 中表和字段；有权限要求，可用 NC_DISABLE_PG_DATA_REFLECTION 关闭。
- 外部业务数据源：连接既有数据库，再在 NocoDB 内提供表格界面；权限可允许直接编辑数据和 schema。当前普通文档主要是 PostgreSQL、MySQL；SQL Server 和 Oracle 是 Enterprise 加购能力。不能照搬网上“SQLite、MariaDB、SQL Server 全部免费支持”的旧清单。
  - source_url: https://nocodb.com/docs/product/integrations/data-sources/connect-to-data-source
  - 证据：Before you begin 推荐 MySQL 5.7+ 和 PG14+；Availability 明示 SQL Server/Oracle Enterprise add-on；更新时间 2026-10-09。未明确说 MariaDB 或 SQLite 是当前外部连接支持范围，因此不要自行补上。
- “Meta Sync” 是让 NocoDB 同步外部 schema 的元数据更改，操作路径为 External Database→Meta Sync→Sync Now；此页没有承诺 CDC、事件推送或数据复制同步。
  - source_url: https://nocodb.com/docs/product/integrations/data-sources/sync-with-data-source
  - 证据：标题及步骤明确 metadata changes；更新时间 2026-10-09。

## 2. 连接权限与边界

- Allow Data Edit 默认开，能插入/更新/删除外部库真实记录；Allow Schema Edit 默认关，可建改删真实表、字段、关系。要禁用数据编辑，必须同时禁用 schema 编辑。关闭 schema 编辑仍可使用虚拟 Lookup/Rollup/Formula、视图与协作。
  - source_url: https://nocodb.com/docs/product/integrations/data-sources/connect-to-data-source
  - 限制：文档有结构修改破坏数据完整性的显著警示。这里的虚拟列不修改外部数据库 schema。
- Connection 是工作区级凭据连接，Data Source 是项目使用连接后选定的数据库/schema。创建连接需要 Workspace Creator+；Project Creator+ 能从数据库连接创建数据源。Connections 没有单独 owner，工作区内符合资格的成员都能使用连接。
  - source_url: https://nocodb.com/docs/product/integrations/create-connection
  - 证据：PG/MySQL 支持 TLS/mTLS，客户端证书、key 和 Root CA；更新时间 2026-10-09。
- 外部连接凭据加密取决于 NC_CONNECTION_ENCRYPT_KEY；未配置时文档注明明文存在数据库。更换 key 应用专用 Secret CLI。附件签名访问默认关闭；可打开 NC_ATTACHMENT_ACCESS_CONTROL_ENABLED。私网数据库访问默认关闭，要显式 NC_ALLOW_LOCAL_EXTERNAL_DBS=true。
  - source_url: https://nocodb.com/docs/self-hosting/environment-variables
  - 限制：属于自部署配置事实；不要据此说 NocoDB Cloud 凭据明文存储。

## 3. 推荐部署与运维

- 当前 Quickstart 是四容器 Compose：nocodb 提供 UI/API、同镜像 worker 跑导入导出自动化后台任务、PostgreSQL 存主数据和元数据、Redis 缓存及作业队列。数据用命名卷持久化。它与旧教程“一个 SQLite 容器立即投产”的建议不同。
  - source_url: https://nocodb.com/docs/self-hosting/installation/quickstart
  - 证据：What this runs 表格；更新时间 2026-10-03。
- 单服务器安装器进一步配置 Traefik 和 Let's Encrypt；生产建议 Linux，macOS/Windows 也能跑。应固定镜像版本。自部署官网最低 2 vCPU/2GB RAM/10GB 磁盘；生产推荐 4 vCPU/8GB/50GB+。
  - source_url: https://nocodb.com/docs/self-hosting/installation/single-server
  - source_url: https://nocodb.com/docs/self-hosting
  - 限制：推荐资源不是容量或性能保证。
- 可对接托管 PG、外部 Redis、自有 SSL/代理并水平扩容；Redis 用于分布式协调，规模更大可上 Kubernetes。Custom infrastructure 页写 PG 12+ 且推荐当前维护 major 版本；它与外部业务源推荐 PG14+ 是不同用途。页面“all actively maintained releases (12 and later)”表述本身不严谨，应采用当前受维护 PG 版本而不硬推 12。
  - source_url: https://nocodb.com/docs/self-hosting/installation/custom-infrastructure
  - 证据：Multi-replica/scaling；更新时间 2026-10-03。
- 备份至少三件：Postgres（数据和元数据）、附件、配置。附件默认本地 nocodb_data 卷；若配 S3 则备份 bucket。命名卷在原主机存活不等于异地备份。托管 PG 用提供商快照；自管可 pg_dump。
  - source_url: https://nocodb.com/docs/self-hosting/maintenance/backups
  - 证据：What to back up、Attachments、Restoring；更新时间 2026-10-09。
- 付费自部署许可只可在 Postgres 主库激活，SQLite/MySQL 不能。Community 与 Enterprise 同一个镜像，由许可解锁。标准许可每 6 小时联网检查，失败每小时重试，48 小时无成功检查暂停付费能力；airgapped/offline 为 Enterprise 专属。
  - source_url: https://nocodb.com/docs/self-hosting/license-activation
  - 证据：Before you begin、How it stays active、Good to know；更新时间 2026-10-08。

## 4. API 与自动化集成

- Data API 用于记录 CRUD，Meta API 用于项目/表/字段/视图等资源，支持 v3 与 v2；v3 有改进过滤表达式。REST 总览写默认 5 次/秒/用户，超限 429 后等 30 秒；自部署环境页对 metadata token 单独列默认 60 次/60 秒，数据 token 为 5 次/秒，故总览的“所有 API 都是 5/s”不宜无条件照搬。主报告可写“有分类型限流，自部署可配置，数据 API 默认 5/s”。
  - source_url: https://nocodb.com/docs/apis-and-mcp/rest-apis
  - source_url: https://nocodb.com/docs/self-hosting/environment-variables
  - 版本：当前 v3 批量数据 API 默认每次 10 条，可在自部署配置；不要与 MCP 100 条混为一谈。
- Meta APIs 本身也有方案限制：Collaboration Meta APIs：Cloud Business+ 和付费自部署 Business+。View/Script Meta APIs：Cloud Enterprise、自部署 Business+。
  - source_url: https://nocodb.com/docs/apis-and-mcp/rest-apis
  - 证据：Availability；更新时间 2026-10-14。
- Webhook 能按记录/视图/字段/评论/按钮触发 HTTP 操作，也可 Run Script。View/Field/Comment 触发仅付费；记录条件触发为旧值不满足、新值满足时触发，而非每次满足时都触发。
  - source_url: https://nocodb.com/docs/product/tables/table-operations/webhook/create-webhook
  - 不确定性：本次未从该文档确认外部数据库绕过 NocoDB 直接改写是否触发 webhook；不能宣称它是数据库 CDC。
- Integrations 当前目录有数据库、AI 供应商等分类；官方列 NocoDB/MySQL/PG/SQL Server/Oracle 和 OpenAI/Claude/Google。Twilio 有单独连接配置。集成存在不代表所有套餐均可用，仍需逐功能核对。
  - source_url: https://nocodb.com/docs/product/integrations
  - source_url: https://nocodb.com/docs/product/integrations/create-connection

## 5. MCP、Skills 与 Agent 适配

- 所有版本 MCP 能读 schema 和记录、筛选/计数/聚合、读取附件、CRUD 记录与链接；Community Edition 只开放记录工具。Cloud/已许可自部署进一步支持 schema/视图/脚本/工作流/界面/仪表盘/文档/权限/审计等（同时受套餐和本人权限约束）。MCP 单次常规记录工具最多 100 条，批量 API 的 10 条限制和计费要分开理解。
  - source_url: https://nocodb.com/docs/apis-and-mcp/mcp
  - 证据：Available tools、CE 明示限制；更新时间 2026-10-14。
- 付费版 MCP 支持选择项目范围与工具 allowlist，并在每次调用取授权人与工具权限交集；支持 Codex/Claude Code/Cursor/Windsurf 的 HTTP 直连，以及 Claude/ChatGPT 的 OAuth。旧 CE 按项目建 endpoint。MCP 调用计入 workspace API 用量，不总是“一工具调用=一 API 额度”。
  - source_url: https://nocodb.com/docs/apis-and-mcp/mcp
  - 重要限制：默认工具选择非常宽，应按用途缩小。工作流 MCP 节点测试为模拟，不执行动作；脚本等需要真实运行的步骤必须在编辑器实际测试后方可发布。
- 官方另提供 Claude Skill，通过 API token 管 workspace/project/table/field/view/record/links/附件；这与 MCP 是两种接入方法，不能把 Skill 所列 workspace 创建能力误写成 MCP 也能创建 workspace（MCP 明确不能）。
  - source_url: https://nocodb.com/docs/apis-and-mcp/skills
  - 证据：Supported Operations；更新时间 2026-10-09。
- 自部署 AI/脚本执行不是完全离线能力：文档代码沙箱依赖 E2B API key，webhook/workflow Run Script 和 AI code analysis 共用 E2B；AI web search/fetch 依赖 Exa key。未配 key 对应能力关闭。老 E2B/Exa 环境变量已不再读取，需要新 NC_COMPUTE_E2B_* 与 NC_WEB_EXA_API_KEY。
  - source_url: https://nocodb.com/docs/self-hosting/environment-variables
  - 推论需标记：若把“数据必须完全不离网”作为选型条件，不能只确认 NocoDB 自部署，还要逐项确认模型、E2B、Exa、邮件等出站路径。

## 未核实内容

- 未运行实例、未验证性能/并发量/实际 API 返回。未确认当前 Node/NestJS/Vue/Nuxt 精确版本；GitHub raw 请求失败，不从旧印象给出技术栈结论。
- 未确认 MariaDB 外部源现状、社区版所有连接数量额度、SQL Server/Oracle 商务价格或具体驱动限制。
- 未确认外部 SQL 直接更新的 CreatedTime/LastModified 自动追踪和 webhook/自动化事件语义；需实际 PoC。
- 本证据是 2026-10-16 官网现行文档快照，不能逆推某个旧 NocoDB release 已具有这些能力。
