# NocoDB 完整调研：从协作数据库到 AI 业务应用平台

调研日期：2026-10-16（Asia/Shanghai）｜用途：建立完整产品认知与选型依据

## Executive Summary｜核心结论

NocoDB 当前可以理解为围绕结构化数据构建的业务协作平台：底层组织表、字段、记录和关系，上层提供多种视图、表单、文档、工作流和业务界面，并通过 REST API、MCP 与 AI 助手连接外部系统。它既可以管理自身创建的数据，也可以为现有 SQL 数据库提供业务人员可操作的界面。仅用“开源 Airtable 替代品”描述当前产品，会遗漏新增能力和许可证变化。[1][26][44][49]

调研日 GitHub 最新正式发布是 **2026.09.1**，发布于 **2026-09-29**。官网部分文档更新到 2026-10-14；文档日期、软件发布日期、云端上线时间以及用户实际部署版本必须分开看。本报告描述官网现行能力，并没有安装实例、进行性能压测或验证某个账户的实际权益。[43][44][51]

值得关注的优势是数据模型、业务协作与自动化之间的连贯性：既有 PostgreSQL/MySQL 数据可以直接接入，非研发人员通过表格和表单参与，Agent 则通过受权限约束的 MCP 操作记录和部分平台资源。Community Edition 也已有有限工作流和 Interfaces，因此并非所有新能力都必须付费。[6][16][18][26][44]

选型的关键约束集中在三个地方。第一，Cloud、自托管社区版、自托管付费版的权益不同；自托管免费不代表高级权限和 AI 免费。第二，Personal View 和隐藏列不能承担数据隔离，字段权限主要控制编辑，记录可见性需要 RLS。第三，官方说明自 **2026-01-09** 转为 Sustainable Use License，属于源码可用、非 OSI 批准的许可证；对外托管和客户直接访问存在商业授权边界。[10][31][32][46][49][50]

**综合判断**：它适合内部台账、轻量 CRM、项目与工单管理、现有数据库的业务操作界面，以及以结构化数据为中心的 Agent 实践。若需求重点是复杂交易一致性、强行业业务逻辑、大规模分析、完全离线 AI 或对外多租户 SaaS，应先围绕对应边界做专项验证。这是基于本报告能力和约束的选型判断，并非实测结论。

## Introduction｜范围与阅读方式

本次从用户提供的官方 Product 文档出发，覆盖产品对象、关系建模、视图与表单、自动化与应用、权限和安全、数据库及系统集成、部署运维、定价授权与竞品方向。资料以官方功能细页、GitHub 正式发布和许可证原文为主，同时核对 n8n、Baserow、NocoBase 的官方文档，以补充生态与替代路线。[1][50][51][53][54][55]

文中编号对应末尾完整来源。凡标为“判断”“建议”“待验证”的内容，均与官方产品事实区分。套餐中的 Plus+ 表示 Plus 及以上，其他套餐同理；价格均为美元，年付数字是每月折算值，价格和权益以本次采集页面为时点快照。

当前文档主要称 **Project（项目）**，部分 API、脚本与旧发布说明仍称 **Base**。阅读时可把它们视为这里同一产品层级的新旧叫法；开发时仍须保留接口实际要求的 `baseId`、`bases` 或脚本 `base`，不可直接把参数改成 project。[2][17][43]

## Main Analysis｜八个方面理解 NocoDB

### 1. 产品定位与对象模型：把业务数据组织成协作系统

NocoDB 的基础链路是 **Workspace → Project → Table → Record / Field**。Workspace 组织项目和协作者；Project 容纳同一业务的数据与工具；Table 由字段和记录组成；View 则定义同一张表的展示或输入方式。一个项目还可以组织文档、仪表盘、工作流和 Interfaces；当前 Apps 规定一个项目最多有一个 App。[2][3][18][19][58]

这与把每个 Excel 文件当作独立台账的习惯有所不同。以采购业务为例，可以将供应商、商品、采购单、采购明细分别建表，再用关系连接；采购经理查看待审批视图，仓库使用收货表单，管理者查看汇总。这一建模示例是本报告的设计建议，其实现依赖 NocoDB 已文档化的关联、表单与汇总能力。[6][9][11]

同一张表的 Grid、Kanban 或 Calendar 共享底层记录。在一个视图修改订单状态，其他视图看到的是同一条更新后的订单；筛选与隐藏字段改变展示，不会自动生成另一份数据。这有利于减少多表复制，但也意味着必须正确处理访问权限。[10]

Workspace、Project、Table 的职责也不相同。项目成员与权限可以独立管理，不能只凭“在同一个工作区”判断其访问范围。社区版的 Workspace 导航较精简，仅有 Projects、Invite Members 和 Integrations，工作区切换、Teams、Settings 等并非完整开放。[2][29][58]

**判断**：NocoDB 的主要价值在于把“建数据模型—录入—协作—展示—自动化”连接起来。它适合有明确实体、字段和状态流转的工作。若业务还没有想清楚“哪些对象、怎么关联、谁负责更新”，AI 可以协助建表，但不能代替这些业务定义。

### 2. 数据建模：关系、计算与数据库约束需要分别理解

字段类型覆盖文本、富文本、数值、金额、百分比、日期时间、时长、单选多选、附件、用户、JSON、地理位置、自动编号，以及关系和计算字段。字段决定录入和展示方式，但一个界面里的业务字段未必对应数据库里的实体列，例如连接外部数据源后增加的部分计算字段属于虚拟扩展。[4][26]

需要首先分清 **Primary Key** 与 **Display Value**。主键是更新、删除和关联记录所需的技术身份；展示值是人能读懂的名称或标题，未强制唯一。外部数据库的表若没有主键，文档说可以新增记录，但不能更新或删除；修改主键要到数据库完成，再执行 Meta Sync。不能因为界面中有一个叫“客户名称”的列，就以为它天然是稳定标识。[4][5]

新建关系使用 **Link to Another Record**，支持一对一、一对多、多对一、多对多和自关联。关系目前只能建立在同一数据库的表之间；同处一个项目不等于可以任意跨数据库关联。旧 `Links` 字段已经弃用，升级不可逆：原来显示关联数量的字段转成 Rollup，同时新增显示关联记录的字段，原有数据保持。[6]

| 能力 | 解决的问题 | 例子 | 关键边界 |
|---|---|---|---|
| Link to Another Record | 连接实体与记录 | 订单关联客户、明细关联商品 | 只能同一数据库内关联 [6] |
| Lookup | 展示关联表字段 | 订单显示客户地址 | 计算结果只读 [8] |
| Rollup | 聚合关联记录 | 客户累计订单金额 | 可做计数、求和、平均等 [9] |
| Formula | 根据字段计算值 | `{数量} * {单价}` | 使用 NocoDB 公式语法，结果不能手改 [7] |

条件 Lookup、条件 Rollup 从 Cloud Plus、自托管 Business 开始；Lookup 排序与限制结果数量还要求 PostgreSQL 项目。Unique Field 也有部署和套餐边界，不能在外部表上通过该功能直接加唯一约束。实际数据库已有约束和 NocoDB 界面配置应分别核验。[4][8][9]

“限制关联记录选择”主要约束界面的选择器，不会自动约束 API、复制粘贴或已有链接。因此它适合减少误选，不能当成业务授权或数据库完整性规则。对订单金额、库存扣减、资金状态等关键一致性需求，本报告建议保留明确的数据库约束与业务服务，并验证所有写入路径。[6]

### 3. 视图、表单与协作：展示灵活，细节影响落地

官方当前列出 Grid、Form、Gallery、Kanban、Calendar、List、Map、Timeline、Gantt 九类视图。基础视图适合台账、图片内容、状态流转和日期安排；List、Timeline、Gantt 的细页要求 Cloud Business 或付费自托管 Business 起。不同视图并非只换个外观，也各有字段前提和限制。[10][13][14][15]

Map 是一个容易被旧资料误读的例子。细页明确包括 Community Edition，要求 GeoData 字段；Cloud 仅绘制前 100 条、自托管默认前 1,000 条记录，Cloud 升套餐不提高这个上限。自托管可通过查询上限设置改变，但影响范围不只地图。若用于成千上万门店或设备定位，必须先验证筛选和显示策略。[12]

Timeline 用于时间区间、分组与资源安排；Gantt 增加依赖关系、里程碑和日期传播配置，且不支持手机。List 的外部数据库支持也有限制，细页说明外部源为 PostgreSQL。不能只看“支持甘特图/层级列表”就假设所有数据源与移动端体验一致。[13][14][15]

Form 是面向录入者的入口，可以控制字段、条件显隐、预填、附件和提交后行为；付费能力还包括校验、排期、多列布局、去标识和自定义提交文字等。表单可在手机上传附件，多列布局会自适应为单列。它适合报修、报名、信息采集和新增业务记录。[11]

但表单不是一整套授权系统。URL 预填参数即使被设为隐藏或锁定，访问者仍可能修改 URL；这些设置不能承载“可信客户编号”“不能更改的金额”之类的安全含义。Shared Form、Interface Form、Apps 中的表单还属于不同产品上下文，操作能力与权益不能混用。[11][18][19]

协作上，Collaborative、Locked、Personal 主要区分谁能改视图配置。**Personal View 不是本人私有数据空间**：文档明确项目成员仍能看到视图。对字段的隐藏也不能替代记录或字段访问控制。涉及工资、客户归属、跨部门隔离时，应转到第 5 节的权限模型设计。[10][31][32]

项目 Snapshot 与普通导出也不同。Snapshot 恢复会创建新项目，不覆盖原项目，但不带审计/修订历史、项目权限与共享设置；两次快照最短间隔三小时，仅项目 Owner 可用，Cloud Plus、自托管 Business 起。不能把它视为包含全部访问配置的实例级灾备。[57]

### 4. 自动化、Interfaces、Apps 与 AI：四种能力不要混淆

**Workflows** 以触发器、动作与流程节点组成。记录变化、人工、按钮、定时、表单、进入视图或匹配条件等可以启动流程；动作处理记录或发送邮件，If/Else、Iterate、Delay、Wait Until 控制分支与等待。一次触发算一次运行，并非每个节点算一次，但节点可用性、运行额度和日志保留按套餐而异。[16]

Community Edition 已包含每项目两个工作流，只开放记录和人工触发器、记录动作、If 和 Iterate。需要定时、邮件或更多集成时，应查看具体节点的权益。JavaScript Scripts 可处理更复杂逻辑和 HTTP 请求，但 Scripts 细页要求 Cloud Plus、自托管 Enterprise；定价页对自托管 Business 的描述更宽泛，本报告将其列为需确认的官方冲突。[16][17][46]

**Interfaces** 用预设布局构造业务操作页面，例如记录审批、工作队列、表单或概览。它有草稿和已发布版本，可给没有完整 Project 权限的人使用。已发布界面适配手机，构建器限桌面。Community 文档写包含两个 Interface、每个最多两页；但定价页的额度单位写法存在差异，具体见后面的冲突登记。[18][46]

**Apps（Beta）** 则通过 NocoAI 编写页面、动作和访问规则，部署成独立地址的应用，带团队、API、MCP、预览与版本恢复。它不局限于 Interface 的固定布局。当前 Cloud Plus 起，自托管仍为 private beta；每项目最多一个 App。环境、按用户连接和 App 团队的 RLS 需要 Scale，不能将其当成社区版现成功能。[19]

| 层次 | 主要用户 | 核心目的 | 应如何理解 |
|---|---|---|---|
| 表与视图 | 日常数据协作者 | 查看、录入、整理记录 | 直接操作共享数据 [3][10] |
| Workflows | 业务流程设计者 | 事件发生后自动执行 | 触发器与节点编排 [16] |
| Interfaces | 指定业务角色 | 聚焦少数页面与动作 | 配置业务界面 [18] |
| Apps Beta | 应用构建者和最终使用者 | 自定义应用体验 | AI 生成代码、动作及部署 [19] |

Apps 还单独定义 action runs：Plus 每账期 30,000、Business 120,000、Scale 240,000、Enterprise 600,000；外部数据、API token 调用和自定义代码动作才计数，纯项目数据读写不计。这个计量不能与普通 API 次数、Workflow runs 或 AI credits 视为同一额度。[19][47]

**NocoAI** 是内置执行助手，能建表与关系、改记录、生成视图、仪表盘、工作流、界面和文档。一次可创建最多 20 张关联表，受本人角色与套餐约束；对删除、共享、发布工作流和部分权限操作先要求 Approve。Cloud Plus 起消耗 credits，自托管 Business 起需要自行配置 AI integration。[20][21]

NocoAI 也有明确边界：尚不能邀请人员或改成员角色、配置 Sync、管理 Workspace，也没有一键 Undo；手机和只有 Interface 权限的人不能使用。外部 Agent 经 MCP 调用的能力、内置 NocoAI 的能力和 Apps 的构建助手不是完全相同的一套操作清单。[21][44]

旁边还有 NocoDocs 与 Dashboards。NocoDocs 在社区版也提供文档基础能力，高级评论、AI、导出等需逐页核对；独立 Dashboard 细页仍标 Beta，当前 Availability 仅明确 Cloud Plus/Business，而定价和其他页面范围更宽。因此报告确认它们的产品用途，但不替用户承诺未对齐的自托管权益。[22][23][46]

### 5. 权限与安全：先确认谁能看，再确认谁能改

基础角色包括 Owner、Creator、Editor、Commenter、Viewer，并支持 No Access、Inherit 等配置。Owner/Creator 负责更高层管理和结构设计，Editor 修改数据，Commenter 与 Viewer 用于反馈或只读。工作区、项目、个人和团队的配置存在优先级，并非永远简单取“最严格”。多团队授权通常取最高，项目级明确授权也会改变继承结果。[29]

| 权限能力 | 实际控制内容 | Cloud 细页起点 | 自托管细页起点 |
|---|---|---|---|
| 基础角色 | 整体管理、建结构、编辑、评论、只读 | Free | Community [29] |
| 表记录权限 | 是否可创建、删除表内记录 | Plus | Business [30] |
| 表可见性 | 是否可访问整张表 | Business | Scale [30] |
| 字段权限 | 是否可编辑某字段值 | Plus | Business [31] |
| Record-Level Security | 哪些记录对角色、团队、个人可见 | Scale | Scale [32] |
| 工作区审计 | 操作者、时间、IP、对象和事件 | Scale | Scale [33] |
| SSO | 企业身份认证接入 | Business 主套餐叙述 | Business 主套餐叙述 [34][46] |
| TOTP 2FA | 邮箱密码登录的第二步验证 | 全套餐 | Business [35] |
| SCIM | 用户与团队自动开通、停用 | Enterprise | Enterprise [36] |

**字段权限仅限编辑控制，不控制可见性。**“销售不能改合同价格”与“销售不能看到进货成本”是两个不同需求。第一类可检查字段编辑权限；第二类不能通过同一功能宣称已经解决。表隐藏也需要检查派生值：其他可见表的 Lookup、Rollup 和关联展示值仍可能带出信息。[30][31]

RLS 用筛选策略决定记录可见范围。多条匹配的 scoped policy 以 OR 合并，然后与视图筛选 AND；无策略，或者没有默认策略而用户未匹配 scoped policy 时，默认能看全部。若目标是“只有授权者能看”，应明确配置 Default Deny All，再逐组放开，并用实际身份验证。这里不是默认就拒绝一切的模型。[32]

RLS 文档明确覆盖所有视图和 API，MCP 文档也确认适用 RLS。但它主要定义记录可见性，不能仅凭名称就推导出一套完整、独立的逐行创建/更新/删除业务策略。客户归属变更、批量更新、派生字段和关系访问仍建议放入验证用例。[32][44]

身份认证方面，SSO 支持 SAML/OIDC；Cloud 域验证、自托管入口、API token 的生成会话要求都有细节。文档甚至说明自托管 SSO 隐藏邮箱密码表单后仍有 logo 双击回退入口，所以不能把“页面上没显示密码框”写成“密码登录已从后端彻底禁用”。SCIM 则补充用户生命周期管理，两者职责不同。[34][36]

自托管安全还取决于配置。外部数据库凭据加密需要连接加密密钥，未配置时环境变量文档注明凭据明文保存在主库；附件签名访问控制默认关闭；访问私网外部数据库也要显式配置。这些是自托管配置事实，不代表 Cloud 使用同样配置。[39]

官方 GitHub 有安全公告，应按部署版本逐项核对。例如公开的表单跳转存储型 XSS 影响至 2026.05.0，在 2026.05.1 修复；不能把历史漏洞写成最新版仍未修复，也不能因版本较新就宣称不存在漏洞。本轮未取得 SOC 2、ISO 27001 等可审查认证证据，因此不作已认证结论。[52]

### 6. 数据库与生态集成：直连、同步、事件是不同路径

首先区分 **NocoDB 自身主数据库** 与 **接入的外部业务数据库**。前者保存平台自己的元数据和管理的数据，当前推荐 PostgreSQL；后者是原有系统的 PostgreSQL/MySQL 等业务库。`NC_DB` 未配置回退 SQLite 的说明属于主库配置，不能据此认为当下所有外部 SQLite 数据源都受支持。[26][37][39]

普通外部连接文档重点支持 PostgreSQL 与 MySQL，推荐外部源 PostgreSQL 14+、MySQL 5.7+；SQL Server 与 Oracle 被明确列为 Enterprise add-on。Cloud Plus 不支持外部数据库连接，当前 Business 卡片包括十个外部连接。因此“自带 SQL 接入能力”也不能被概括为“所有云套餐均可直连所有数据库”。[26][46]

直连的关键是可能操作源库真实数据。Allow Data Edit 默认开启，能插入、更新、删除；Allow Schema Edit 默认关闭，开启后可以改真实表结构、字段与关系。关闭 schema 编辑仍可创建视图与虚拟计算列。**建议**：PoC 先用隔离数据库和受限账户，明确写入范围再接生产业务源。[26]

| 路径 | 数据在哪里、如何变化 | 更适合什么需求 | 不应作出的假设 |
|---|---|---|---|
| 外部 SQL 直连 | 访问源库，可按权限直接改源数据 | 给现有库加业务界面 | 不是自动复制一份数据 [26] |
| Meta Sync | 同步外部 schema 的元数据变化 | 外部改表后刷新模型 | 不是 CDC 事件流 [27] |
| NocoDB Sync | 别的项目 Grid 生成持续更新的只读表 | 项目之间复用数据 | 不是任意跨库关系 [24] |
| App Sync | 外部系统 → NocoDB 单向复制 | 汇集工单、CRM、日历等 | 不是默认双向写回 [25] |
| Webhook / Workflow | 按已定义事件调用动作 | 数据变化后联动系统 | 未验证等同源库直接写入触发 [16][45] |

App Sync 有预置结构和自动关系，来源字段只读，可扩展自己的字段；支持增量/全量、人工/定时。当前范围包括 GitHub、GitLab、Linear、Zendesk 等工单系统、部分 HRIS/CRM、文件元数据、日历和自定义 SQL 源。总体从 Cloud Plus、自托管 Business 开始，Custom 源等能力还有更高或不同的条件。[24][25]

Connection 是工作区内的凭据连接，Data Source 是项目选用连接后的数据库/schema。连接没有单独 owner，工作区内符合资格的人可以使用；管理连接通常需 Workspace Creator+。对多部门环境，凭据复用范围本身也是设计内容，不能只检查单张表的可见性。[28]

生态方面，n8n 官方提供 NocoDB 节点，支持记录新增、删除、查询和更新，也可作为 AI tool；没有覆盖的操作可用 HTTP Request 调 API。对于跨系统长流程，本报告建议比较内置 Workflows 与外部 n8n 的职责分配，而非把所有集成都堆进一种工具。[53]

### 7. API、MCP 与 Agent：既能操作数据，也能构建部分系统

REST API 分数据操作与元数据/平台操作，当前文档同时有 v2 与 v3，过滤语法等存在差异。不能只拿旧教程的路由直接推断当前返回结构。文档还对部分 Meta API 标明套餐条件，例如 Collaboration Meta API 与 View/Script Meta API 并非全套餐无条件开放。[43]

限流、分页与批量写入要分别看。REST 总览写默认每用户每秒五次请求；自托管环境变量页对 metadata token 另列每分钟额度，因此不宜概括所有接口统一五次/秒。v3 批量数据默认十条，与 MCP 常规记录工具最多一百条是不同层次；应按当前接口、部署配置和分页信息处理。[39][43][44]

所有版本的 MCP 都能读取表结构、查询/计数/聚合记录、读附件、创建更新删除记录和连接/解除链接；**Community 仅开放记录工具**。Cloud 与许可自托管扩展到建表字段、视图、工作流、Interfaces、文档、权限和审计等，但仍受套餐和调用者角色约束。[44]

2026.09.1 发布说明提到账号级 MCP 与 199 个工具；这个数字不是每个用户或每种部署都拥有的工具数。账号级连接可选项目范围和工具白名单，实际授权是选择范围与本人角色的交集。新连接默认工具级别较宽，接入业务 Agent 时应按任务收窄。[44][51]

本报告建议把 NocoDB 在 Agent 系统中的作用分成两层。第一层是业务状态存储：任务、负责人、来源、状态、输出链接、复核结果；第二层是工具执行入口：Agent 通过 MCP/API 更新任务，必要时创建视图、工作流和文档。社区版足以先验证记录层闭环，构建层则要另外核验权限与付费能力。[44]

NocoDB MCP 调用会计入工作区 API 额度，且不总是“一次 tool call 算一个 API”：部分批量操作按底层 API 单位折算。把它当高频 Agent 后端之前，应把轮询、重试、批量大小和上下文工具数量一起估算。[44]

MCP 测试工作流节点还有特殊含义：官方说明这是模拟检查，不产生实际写入或发消息；部分脚本节点必须在编辑器真实运行才能完成测试。通过了 MCP 配置检查不代表邮件、外部连接和副作用已经端到端验证。工作流启用前仍需要实际运行验收。[44]

对当前“ABS agent 实践”工作区，**建议性方案**是先建 `Tasks`、`Runs`、`Artifacts`、`Reviews` 四表，串起“任务—执行—产物—复核”，由 Agent 记录状态，由人通过看板或 Interface 复核。NocoDB 可充当可观察的业务数据层；本轮没有依据把它认定为完整替代 Agent 调度器、消息队列或执行运行时。

### 8. 部署、运维、商业模式与授权：成本不止一台服务器

当前官方 Quickstart 推荐四容器：NocoDB 提供界面和 API，worker 处理后台任务，PostgreSQL 存平台主数据与元数据，Redis 提供缓存与作业队列。单服务器方案可加 Traefik 与自动 HTTPS，也有托管 PostgreSQL、外部 Redis、自有代理与多副本参考。生产推荐 Linux。[37][38][48]

官方资源表给出最低 2 vCPU、2GB RAM、10GB 磁盘，生产建议 4 vCPU、8GB、50GB+。这是起点，不是容量承诺；关联、公式、附件、并发、同步和自动化会改变负载。生产建议固定镜像版本，先备份、验证升级，再切换，避免直接沿用 `latest` 作为不加控制的升级策略。[37][38][51]

备份至少覆盖主数据库、附件、配置。附件默认在本地卷，配置对象存储后则备份 bucket；接入外部业务库时，其备份也需独立覆盖。容器重启后数据还在，不等于已有异机灾备。恢复演练需要验证用户、关系、附件与配置，而不仅是表能打开。[40]

付费自托管许可激活要求主数据库为 PostgreSQL；SQLite 或 MySQL 主库需要先迁移，这不妨碍将 MySQL 作为外部业务源。标准许可每六小时验证，连续 48 小时无法成功验证会暂停付费功能；完全隔离或离线许可是 Enterprise 范围。自托管并不自动等于完全无外网依赖。[41][42]

AI 和脚本尤其如此：当前环境变量文档将 Webhook/Workflow Run Script 及 AI 代码分析的沙箱执行与 E2B 关联，AI 搜索/抓取使用 Exa 配置。**建议**：如果要求数据不出内网，逐项确认模型、代码执行、搜索、邮件与许可验证路径，仅把 NocoDB 服务放在内网还不足以证明该要求成立。[39][41]

以下 Cloud 价格与额度摘自调研日定价卡片。它们是不同维度的上限，席位封顶不取消记录、存储、API 或运行额度；金额不含可选服务、额外 credits 或商务条款。[46][47]

| Cloud 套餐 | 年付折月/付费座 | 月付/付费座 | 记录 | 存储 | Workflow/automation runs | API/月 |
|---|---:|---:|---:|---:|---:|---:|
| Free | $0 | $0 | 1,000 | 1GB | 100 | 1,000 |
| Plus | $12 | $15 | 50,000 | 20GB | 30,000 | 100,000 |
| Business | $24 | $30 | 300,000 | 100GB | 120,000 | 1,000,000 |
| Scale | $45 | $54 | 1,000,000 | 150GB | 240,000 | 5,000,000 |
| Enterprise | 询价 | 询价 | 按约定 | 按约定 | 按约定 | 按约定 |

表中数值来源：[46]。Free 卡片包括三个 Editor 和十个 Commenter 座。Cloud Plus 与 Business 的当前模式为前九个付费编辑座封顶：年付折月分别 $108/$216，月付分别 $135/$270；不足九座按实际座数。Owner、Creator、Editor 属于计费角色，Viewer 和 Commenter 不属于付费编辑座。不能把这个封顶直接外推给 Scale 或自托管。[46][47]

| 自托管套餐 | 年付折月/编辑座 | 月付/编辑座 | 主要说明 |
|---|---:|---:|---|
| Community | $0 | $0 | 不设席位、记录、存储套餐额度；高级能力有限 |
| Business | $24 | $30 | 从一个编辑座开始，按实际用量 |
| Scale | $45 | $54 | 购买细页明确至少三个编辑座 |
| Enterprise | 询价 | 询价 | SCIM、离线部署等按约定 |

表中数值和规则来源：[42][46]。社区版“不设套餐额度”不等于硬件性能无限；自托管还需要服务器、存储、备份、升级和运维。Cloud credits 用于 AI、脚本及搜索，按工作区或计费编辑座发放，需与 API 和自动化运行数单独计算。[37][40][47]

授权发生了重要变化。官方说明自 2026-01-09 从 AGPL-3.0 转为 **Sustainable Use License（SUL）**，GitHub 许可证文件标注更新日 2026-01-29。这两个日期意义不同。官方明确 SUL 不是 OSI-approved，当前更准确的说法是源码可用、fair-code。[49][50]

官方说明允许各种规模组织内部使用和自托管；对外提供 hosted/managed service、让客户直接使用 NocoDB 本体、商业再分发和某些嵌入模式涉及商业授权。具体边界应以所用版本许可证文本和商业协议确认，不能只凭“免费社区版”判断对外经营可行；旧版本也应读取对应 tag 的许可证，而非把当前条款自动回溯套用。[49][50]

## Synthesis｜选型判断与替代路线

基于以上证据，NocoDB 的突出组合是关系化数据、表格协作、现有 SQL 数据接入和 Agent 工具入口。它可从小型内部台账逐步增加视图、自动化与操作界面；同时，权限、运行额度、离线要求和对外商业使用会显著改变所需版本与成本。这是本报告的综合判断。[6][16][18][26][32][41][44][49]

| 你的主要问题 | 本报告建议的起点 | 需要优先核验 |
|---|---|---|
| 整理个人或小团队台账 | Community 或 Cloud Free | 记录量、附件、协作方式 |
| 无需运维的业务协作 | Cloud Plus/Business | 是否直连外部库、视图及自动化权益 |
| 给现有 PostgreSQL/MySQL 加操作界面 | 自托管或 Cloud Business 路线 | 源库写入、结构权限、索引和主键 |
| 销售只看自己的客户 | Scale 路线的 RLS 验证 | 默认拒绝、策略叠加、API与派生信息 |
| Agent 写任务与复核状态 | Community MCP 记录工具先验证 | 权限、更新幂等、批次、人工复核 |
| Agent 建业务结构和工作流 | Cloud/许可自托管 MCP 验证 | 工具范围、套餐、真实测试与发布 |
| 对外客户门户 | Apps/Interfaces 权益与商业许可专项评估 | 客户隔离、Beta状态、外部用户成本 |
| 完全隔离的企业网络 | Enterprise 与依赖链专项评估 | 许可、模型、沙箱和搜索出站路径 |

本表是建议，功能边界依据前述分析；并不是已完成的部署方案。

横向比较时，不宜把 NocoDB 的当前能力与竞品旧版功能比较。Baserow 当前官方文档也涵盖 Database、Application、Dashboard、Automation Builder、AI/MCP、权限和自托管；NocoBase 文档则围绕数据源、UI Builder、工作流、插件开发、权限和 AI 员工组织能力。它们都已超出单纯电子表格定位。[54][55]

| 路线 | 从官方材料看到的核心组织方式 | 何时纳入比较 |
|---|---|---|
| NocoDB | Project 内围绕表、视图、连接、自动化、界面与 Agent 工具组织 | 数据协作和现有 SQL 界面为起点 [1][26][44] |
| Baserow | Database/Application/Dashboard/Automation 多个 Builder | 要比较表格协作和应用构建的一体化体验 [54] |
| NocoBase | 数据源、UI Builder、工作流、插件与开发扩展 | 对定制业务系统和插件扩展要求较多 [55] |
| Airtable | 以账户、Workspace、Base 等概念组织的产品路线 | 团队已有 Airtable 使用经验时作为体验基准 [56] |

上表后列是比较建议。此次没有对竞品部署、性能、价格与全部功能进行对等实测，因此不能据此给出绝对排名；飞书多维表格等本土路线也未做同深度核查，后续可按实际协作环境加入。

**关于性能与成熟度的判断要克制**。 GitHub 有用户在 2026-09-20 报告升级后首页加载慢，该 issue 已关闭，随后正式发布说明包含静态资源缓存与压缩改进。它证明存在过可追踪问题和修复工作，不能据一个反馈推导当前版本普遍很慢，也不能把“Unlimited records”当成性能保证。[51][59]

## Limitations｜未验证事项与官方材料冲突

本轮完成的是文档和公开资料调研，没有安装 NocoDB、连接用户数据库、修改其账户或业务数据。没有执行并发压测、权限渗透测试、完整迁移、灾备恢复或真实付费结算，也没有检验所有 Beta 能力在某个 Cloud 账户是否已开放。产品能力事实以官方正文为依据，实际体验和边界需 PoC。

下列冲突值得在使用或购买前明确，报告没有自行替官方消除分歧。

| 议题 | 当前材料差异 | 本报告采用方式 |
|---|---|---|
| Scale 最低席位 | 定价卡片同时出现无最低人数与最低三座 | 自托管以购买细页三座为依据；Cloud 结算确认 [42][46] |
| Community Interface 额度 | 产品细页写两个、各两页；定价页写每工作区两个 | 不承诺可跨项目叠加；看实际版本与权益 [18][46] |
| Cloud Free Interface 额度 | 当前卡片写一个、最多三页；部分旧发布叙述更宽 | 采用当前卡片作预算，实际账户验证 [46][51] |
| 自托管 Teams/表隐藏 | Business 营销卡片泛述包含，细页写 Scale 起 | 以具体权限细页评估，并要求确认 [30][46][60] |
| 自托管 Scripts/Dashboards | 定价卡片较宽，Scripts 细页要求 Enterprise；Dashboard细页范围较窄 | 高级能力均列为权益确认项 [17][23][46] |
| 工作流数量 | FAQ 泛称不限，CE Availability 明确每项目两个 | CE 按两个处理 [16] |
| 地图可用性 | Views 总览图标含糊，Map 细页明确包括 CE | 采用具体功能页 [10][12] |
| Meta API 限流与权益 | 总览、环境配置和 MCP 的叙述需分层理解 | 不假定所有入口额度与权限相同 [39][43][44] |
| 文档与发布版本 | 官网文档更新晚于 latest release | 对安装版本逐项验证，不能反推所有功能都已在旧版上线 [43][44][51] |

尚未证实的事项包括外部数据库绕过 NocoDB 直接修改时能否触发 webhook、业务写入的跨表事务语义、复杂外部 schema 的全部兼容性、现网大数据量性能，以及国内网络下 Cloud/模型/沙箱服务的稳定性。不把 Meta Sync 描述成 CDC，不把 App Sync 描述成通用双向同步，也不把案例提示语包装成真实客户落地证明。[25][27][45]

来源方面，官方文档最适合确认已定义能力与套餐，但它们可能有营销倾向和版本滞后；GitHub 用户 issue 只代表具体报告。不同官方页面并非真正独立的第三方验证。本轮内置搜索工具未返回可用内容，因此改用直接读取网页正文完成核实；网络覆盖广度与独立测评覆盖不足已保留为限制。

## Recommendations｜一套可执行的验证顺序

建议用一个真实但非敏感的小业务验证整条链路，避免只浏览几个空表就作选型决定。以下是设计建议，尚未实际执行。

1. **先固定目标。** 选择任务跟踪、客户跟进或工单其中一个，写清实体、关系、角色、关键状态和成功标准；记录目标部署方式及版本。
2. **建立最小数据模型。** 创建三到五张有明确主键的表；测试关联、Lookup、Rollup、公式、中文、时区、附件、导入导出；外部库先用隔离副本。
3. **验证三种身份。** 管理者、普通编辑者、只读者各用独立会话；分别通过界面、API、MCP 读取与修改。涉及隔离时额外测试未匹配 RLS、关系派生值和隐藏表。
4. **跑通一个工作闭环。** 用表单提交，状态变化触发流程，记录执行结果，人员在看板或 Interface 复核；分别检查失败、重试和重复提交。
5. **接入一个 Agent。** 先只授权一个项目的记录读写；要求输出包含记录标识、修改前后状态和产物链接，再决定是否开放删除、结构和发布工具。
6. **测接近真实的规模。** 用预期记录量、关系复杂度、附件和并发验证常用操作；记录分页、过滤、聚合、导入耗时和错误率，按业务自定验收阈值。
7. **验证可恢复与费用。** 导出/备份后恢复到另一套实例，核对附件、关系和权限；使用实际席位、记录量、API、流程与 AI credits 计算总成本，确认冲突权益。

对于本工作区，建议第一轮仅验证“Tasks → Runs → Artifacts → Reviews”的数据闭环。若 Agent 只需记录状态，先用记录层工具；若目标进一步变成让 Agent 自动创建表、界面和工作流，再评估完整 MCP、对应计划与人工发布边界。没有必要先把所有 Beta 能力都纳入初始实验。

## Methodology｜方法与证据管理

采用 deep-research 的范围界定、并行资料检索、交叉核对、综合分析和质量检查流程。产品、技术集成、商业与安全三条研究线分别读取一手资料，再统一核对关键术语、版本、日期与套餐。分析顺序按读者建立认知的需要组织，而非抓取顺序。

来源等级分为：A 类官方法律文本/正式发布/安全公告，用来确认许可、版本及修复事实；B 类官方功能细页与定价，用来确认产品定义及计划边界；C 类维护者或用户原始 issue，用作问题线索。竞品与生态事实仅使用对应厂商官方文档。未用 AI 生成摘要或无法取得正文的搜索结果当证据。

研究没有把“多个官方页面重复同一句宣传”视为多份独立证实。涉及许可证时优先法律文本；涉及权益时保留定价与细页差异；涉及运行行为时标为待实测。研究过程中发现许可证变化、Apps Beta、社区版有限自动化与权限语义后，增加相应分析，防止沿用旧版 Airtable 替代品介绍框架。[16][19][31][49][50]

本地 `evidence/` 保留采集正文、主要页面 HTML、来源索引和部分 SHA-256；`sources.json` 将报告编号映射到源 URL 与本地文件。参考文献中的 2026 表示本次查阅快照年份；只有页面明确给出的发布日期，才作为事件日期使用。网页证据是动态快照，并非对未来版本的承诺。

## Bibliography

[1] NocoDB (2026). "NocoDB product capabilities and mission". https://nocodb.com/docs/product (Retrieved: 2026-10-16).

[2] NocoDB (2026). "Projects". https://nocodb.com/docs/product/projects (Retrieved: 2026-10-16).

[3] NocoDB (2026). "Tables". https://nocodb.com/docs/product/tables (Retrieved: 2026-10-16).

[4] NocoDB (2026). "Fields and unique field constraints". https://nocodb.com/docs/product/tables/fields (Retrieved: 2026-10-16).

[5] NocoDB (2026). "Primary Key". https://nocodb.com/docs/product/tables/fields/primary-key (Retrieved: 2026-10-16).

[6] NocoDB (2026). "Link to Another Record". https://nocodb.com/docs/product/tables/fields/field-types/links-based/link-to-another-record (Retrieved: 2026-10-16).

[7] NocoDB (2026). "Formula field reference". https://nocodb.com/docs/product/tables/fields/field-types/formula/formula (Retrieved: 2026-10-16).

[8] NocoDB (2026). "Lookup field reference". https://nocodb.com/docs/product/tables/fields/field-types/links-based/lookup (Retrieved: 2026-10-16).

[9] NocoDB (2026). "Rollup field reference". https://nocodb.com/docs/product/tables/fields/field-types/links-based/rollup (Retrieved: 2026-10-16).

[10] NocoDB (2026). "Views and view permissions". https://nocodb.com/docs/product/tables/views (Retrieved: 2026-10-16).

[11] NocoDB (2026). "Form view configuration". https://nocodb.com/docs/product/tables/views/view-types/form (Retrieved: 2026-10-16).

[12] NocoDB (2026). "Map view availability and limits". https://nocodb.com/docs/product/tables/views/view-types/map (Retrieved: 2026-10-16).

[13] NocoDB (2026). "List view reference". https://nocodb.com/docs/product/tables/views/view-types/list (Retrieved: 2026-10-16).

[14] NocoDB (2026). "Timeline view reference". https://nocodb.com/docs/product/tables/views/view-types/timeline (Retrieved: 2026-10-16).

[15] NocoDB (2026). "Gantt view reference". https://nocodb.com/docs/product/tables/views/view-types/gantt (Retrieved: 2026-10-16).

[16] NocoDB (2026). "Workflows and edition availability". https://nocodb.com/docs/workflows (Retrieved: 2026-10-16).

[17] NocoDB (2026). "Scripts execution and availability". https://nocodb.com/docs/workflows/scripts (Retrieved: 2026-10-16).

[18] NocoDB (2026). "Interfaces builder and availability". https://nocodb.com/docs/interfaces (Retrieved: 2026-10-16).

[19] NocoDB (2026). "Apps Beta and action usage". https://nocodb.com/docs/apps (Retrieved: 2026-10-16).

[20] NocoDB (2026). "NocoAI project assistant". https://nocodb.com/docs/product/noco-ai (Retrieved: 2026-10-16).

[21] NocoDB (2026). "NocoAI capabilities and limits". https://nocodb.com/docs/product/noco-ai/capabilities (Retrieved: 2026-10-16).

[22] NocoDB (2026). "NocoDocs project documents". https://nocodb.com/docs/product/docs (Retrieved: 2026-10-16).

[23] NocoDB (2026). "Dashboards Beta availability". https://nocodb.com/docs/product/dashboards (Retrieved: 2026-10-16).

[24] NocoDB (2026). "Sync options and availability". https://nocodb.com/docs/product/sync (Retrieved: 2026-10-16).

[25] NocoDB (2026). "App Sync direction and source systems". https://nocodb.com/docs/product/sync/app-sync (Retrieved: 2026-10-16).

[26] NocoDB (2026). "Connect to a Data Source". https://nocodb.com/docs/product/integrations/data-sources/connect-to-data-source (Retrieved: 2026-10-16).

[27] NocoDB (2026). "Sync with a Data Source". https://nocodb.com/docs/product/integrations/data-sources/sync-with-data-source (Retrieved: 2026-10-16).

[28] NocoDB (2026). "Connect to an Integration". https://nocodb.com/docs/product/integrations/create-connection (Retrieved: 2026-10-16).

[29] NocoDB (2026). "Roles and Permissions". https://nocodb.com/docs/product/collaboration/roles-and-permissions (Retrieved: 2026-10-16).

[30] NocoDB (2026). "Table permissions and visibility". https://nocodb.com/docs/product/collaboration/table-permissions (Retrieved: 2026-10-16).

[31] NocoDB (2026). "Field editing permissions". https://nocodb.com/docs/product/collaboration/field-permissions (Retrieved: 2026-10-16).

[32] NocoDB (2026). "Record Level Security policies". https://nocodb.com/docs/product/collaboration/record-level-security (Retrieved: 2026-10-16).

[33] NocoDB (2026). "Workspace audit logs". https://nocodb.com/docs/product/workspaces/workspace-audit (Retrieved: 2026-10-16).

[34] NocoDB (2026). "Authentication and SSO configuration". https://nocodb.com/docs/product/account-settings/authentication (Retrieved: 2026-10-16).

[35] NocoDB (2026). "Two-Factor Authentication". https://nocodb.com/docs/product/account-settings/authentication/two-factor-authentication (Retrieved: 2026-10-16).

[36] NocoDB (2026). "SCIM identity provisioning". https://nocodb.com/docs/product/account-settings/authentication/scim (Retrieved: 2026-10-16).

[37] NocoDB (2026). "Self-hosting requirements and licensing". https://nocodb.com/docs/self-hosting (Retrieved: 2026-10-16).

[38] NocoDB (2026). "Quickstart four-container stack". https://nocodb.com/docs/self-hosting/installation/quickstart (Retrieved: 2026-10-16).

[39] NocoDB (2026). "Environment Variables configuration". https://nocodb.com/docs/self-hosting/environment-variables (Retrieved: 2026-10-16).

[40] NocoDB (2026). "Backups and recovery". https://nocodb.com/docs/self-hosting/maintenance/backups (Retrieved: 2026-10-16).

[41] NocoDB (2026). "License activation and offline requirements". https://nocodb.com/docs/self-hosting/license-activation (Retrieved: 2026-10-16).

[42] NocoDB (2026). "Purchasing a self-hosted license". https://nocodb.com/docs/self-hosting/purchase-license (Retrieved: 2026-10-16).

[43] NocoDB (2026). "REST APIs availability and limits". https://nocodb.com/docs/apis-and-mcp/rest-apis (Retrieved: 2026-10-16).

[44] NocoDB (2026). "MCP Server tools and scopes". https://nocodb.com/docs/apis-and-mcp/mcp (Retrieved: 2026-10-16).

[45] NocoDB (2026). "Create Webhook event reference". https://nocodb.com/docs/product/tables/table-operations/webhook/create-webhook (Retrieved: 2026-10-16).

[46] NocoDB (2026). "NocoDB pricing cards". https://nocodb.com/pricing (Retrieved: 2026-10-16).

[47] NocoDB (2026). "NocoDB pricing and credits guide". https://nocodb.com/docs/product/account-settings/cloud-enterprise-edition/understanding-pricing (Retrieved: 2026-10-16).

[48] NocoDB (2026). "Custom Infrastructure and scaling". https://nocodb.com/docs/self-hosting/installation/custom-infrastructure (Retrieved: 2026-10-16).

[49] NocoDB (2026). "Sustainable Use License policy". https://nocodb.com/docs/self-hosting/license (Retrieved: 2026-10-16).

[50] NocoDB (2026). "Sustainable Use License legal text". https://github.com/nocodb/nocodb/blob/develop/LICENSE.md (Retrieved: 2026-10-16).

[51] NocoDB (2026). "NocoDB official releases". https://github.com/nocodb/nocodb/releases (Retrieved: 2026-10-16).

[52] NocoDB (2026). "Security advisory GHSA-hj85-ph9q-78jg". https://github.com/nocodb/nocodb/security/advisories/GHSA-hj85-ph9q-78jg (Retrieved: 2026-10-16).

[53] n8n (2026). "NocoDB integration node". https://docs.n8n.io/integrations/builtin/app-nodes/n8n-nodes-base.nocodb/ (Retrieved: 2026-10-16).

[54] Baserow (2026). "Baserow builder user documentation". https://baserow.io/user-docs (Retrieved: 2026-10-16).

[55] NocoBase (2026). "NocoBase platform documentation". https://docs.nocobase.com/ (Retrieved: 2026-10-16).

[56] Airtable (2026). "Getting started with Airtable". https://support.airtable.com/docs/getting-started-with-airtable (Retrieved: 2026-10-16).

[57] NocoDB (2026). "Project Snapshots restore boundaries". https://nocodb.com/docs/product/projects/snapshots (Retrieved: 2026-10-16).

[58] NocoDB (2026). "Workspaces and Community navigation". https://nocodb.com/docs/product/workspaces (Retrieved: 2026-10-16).

[59] GitHub issue author (2026). "Issue 14623 page loading feedback". https://github.com/nocodb/nocodb/issues/14623 (Retrieved: 2026-10-16).

[60] NocoDB (2026). "Teams availability and hierarchy". https://nocodb.com/docs/product/collaboration/teams (Retrieved: 2026-10-16).
