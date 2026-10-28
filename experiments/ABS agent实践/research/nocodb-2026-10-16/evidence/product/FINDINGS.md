# 产品能力核实（2026-10-16）

依据 INDEX.md 的 P01-P38 官方页面实时采集。页面通常标注最后更新 2026-10-09，不能等同该日正式发布，亦不能保证旧自托管版本具备全部功能。web.run 空白，故没有可用 web citation ref IDs；引用请使用官方 URL/证据编号。

## 定位与对象模型

- NocoDB 目前已是 no-code 数据库 + 协作 + 自动化 + AI 应用构建平台，不应只介绍成 Airtable 替代品（P04）。
- Workspace → Projects → Tables → Records/Fields；View 是同一表的展示/输入配置，修改记录会影响同表全部 View。Project 还包含 Docs、Dashboards、Workflows、Interfaces；Apps 每个 project 最多 1 个（P14/P19/P28/P35/P01）。
- 官网当前使用 Project，仍留有 Bases 标签、baseId、脚本 base 对象，旧教程称 Base 的内容需理解为当前 Project，不能机械替换 API 参数名（P14/P38）。
- CE workspace 仅 Projects/Invite Members/Integrations，无 workspace switcher/Teams/Settings（P35）。

## 字段与关系

- 文本、rich/smart text、数值、日期时间、duration、select、附件、barcode/QR、JSON、GeoData、UUID/autonumber、formula，以及关联字段（P20）。
- Primary key 是技术身份，display value 是可读标签，后者不强制唯一（P20/P26）。外部表无 PK 可以新增但不能更新/删除；不能在 UI 改 PK，需在 DB 改后 meta sync（P26）。
- 新 Link to Another Record 支持 1:1、1:N、N:1、N:M、自关联，只能同一 database 的表互链；自动生成反向关系（P22）。
- 旧 Links 已 deprecated；升级不可逆，原计数字段转为 Rollup，旁边新增 LTAR，数据不变（P22/P23）。
- Lookup 展示关联数据且只读；Rollup 聚合 count/min/max/avg/sum/distinct；Formula 引用 {字段名}，支持嵌套公式，生成值不能直接改，非任意 SQL 或 Excel 完全兼容承诺（P21/P24/P25，最后一句为解释）。
- 条件 Lookup/Rollup：Cloud Plus+ / licensed self-hosted Business+。Lookup 排序限量仅 PostgreSQL 项目（P24/P25）。
- Unique field：Cloud Business+ / licensed self-hosted Business+，只 NC-DB 表，外部表不支持加约束；可空、不能同时有默认值，已有重复无法启用（P20）。

## 视图与表单

- 九种：Grid/Form/Gallery/Kanban/Calendar/List/Map/Timeline/Gantt（P28）。
- Timeline/Gantt/List：Cloud Business+ / licensed self-hosted Business+；List 外部源仅 PostgreSQL；层级仅 HM，最多三层 linked table grouping；同表嵌套至多七层。Gantt 不支持手机（P31/P32/P34）。
- Map 细页明确所有 Cloud 和 self-hosted 含 CE，要求 GeoData；Cloud 仅前 100 条、自托管前 1000 条。Cloud 升套餐不提高，self-hosted 可用 NC_DB_QUERY_LIMIT_MAX 改，但影响所有 view（P33）。总览 Map 旁 ☁ 不应理解为仅 Cloud。
- Collaborative/Locked/Personal 是配置编辑方式；所有项目成员可见 view，Personal 不是隐私隔离。Personal：Cloud Plus+ / self-hosted Business+（P28）。
- Form 支持收集记录、必填、条件显隐、预填、调查一题一页、附件、成功信息/跳转、邮件给选中 project collaborators；邮件要 SMTP（P30）。
- Form 多列每行最多 5 fields，手机自动单列；Long Text/Attachment/JSON 独占行。多列、验证、排期、自定义提交文案、去 branding：Cloud Plus+ / self-hosted Business+（P30）。
- Form 浏览器草稿保存 30 天，不恢复附件、关联和隐藏/锁定字段。预填 URL 上限 8000 chars；即使 Hide/Lock prefilled，访问者仍可改 URL，因此不能当授权边界（P30）。

## 自动化、Interfaces、Apps

- Workflows：trigger → action → flow。触发有 record CRUD/manual/schedule/form/view conditions/comment/button；动作 CRUD/find/list/email，流有 if/else/iterate/delay/wait。一个 trigger 算一次 run，不按 action 数；运行数、log 保留、node 可用性按套餐（P36）。
- CE 已含每 project 2 workflows，只支持 record/manual triggers、record actions、If/Iterate。FAQ 无 workflow 数限制与 CE 条款有冲突，以具体 CE 条款为准，避免笼统无限（P36）。
- Integration nodes 有 AI、Slack、Gmail，node 套餐以子页为准（P37）。Scripts 是 JavaScript + SDK、HTTP、NPM imports：Cloud Plus+，self-hosted Enterprise；Cloud 按执行时间消耗 credits（P38）。
- Interface 是配置布局页，草稿/发布分离；可按 interface/page 给无 project role 人使用。Table/Record review/Dashboard/Form/Overview/Record detail。页面说七布局但实际列六个，报告建议不写精确数量。已发布界面响应式，builder 桌面限定；public sharing 尚未可用（P03）。
- CE 含 2 interfaces，每个最多 2 pages；所有 Cloud/self-hosted 有，细能力按套餐（P03）。
- Apps Beta 是 AI 写代码的独立 web app，包含 actions/teams/access/API/MCP/部署和版本回退；不是固定 Interface 布局。每 project 一 app，最多访问项目及 action 连接数据。Cloud Plus+，self-hosted private beta 需 sales（P01/P02）。
- Apps Scale+ 才有 environments、per-user connections、team RLS；Enterprise clean URL。action run 每 billing cycle Plus 30k/Business120k/Scale240k/Enterprise600k；仅 external data/API token/custom code 算，纯 project CRUD 不算（P01）。
- Apps 页面说无 record limit，但不能推广成整个 Cloud workspace/table 不限记录；这是 app 访问 project data 的上下文（P01/P02）。

## AI、Docs、Dashboards、Sync

- NocoAI 不只是建议公式，能创建至多20关联表、CRUD、视图、报表、workflow、interface、docs、权限；遵守用户权限/套餐，对删除、共享、发布 workflow、变 webhook/permission 等要求 Approve。Cloud Plus+ 消耗 credits；self-hosted Business+ 自配 AI integration（P12/P13）。
- AI 单次 record create/update 最多50，delete最多10；最多5附件每个10MB。不能邀请改角色、配置sync、管理workspace、share project；手机与 interface-only users 不支持，没有一键 undo（P12/P13）。
- NocoDocs 所有 Cloud/self-hosted 包括 CE；rich editor/collaboration/version/export；inline comments、AI writing、PDF export 标 Enterprise，Public Share Cloud/self-hosted Business+（P10）。
- 独立 Dashboards Beta 细页目前写 Cloud Plus/Business，未明确 self-hosted/Scale；不要自行延伸。支持 metric、bar/line/pie/donut/text/iframe、密码公开链接（P09）。
- Sync Cloud Plus+ / self-hosted Business+。NocoDB Sync 是他项目 Grid 的只读镜像；App Sync 是 source → NocoDB 单向，只读源字段、可加自定义字段（P17/P18）。
- App Sync 源包括 ticketing/HRIS/CRM/file/calendar/custom DB；预置 schema、自动关系、增量/全量、manual/hourly/daily；15min 仅 self-hosted Enterprise。每 project 每 category 一源，Custom 可多个；未来 multi-source 尚未推出（P18）。
- 直接连接外部 DB 是 live read/write，不是复制同步；不能与 App Sync 混为一谈。Postgres/MySQL，SQL Server/Oracle Enterprise add-ons（P02）。

## 权限与协作

- Workspace/Project roles：Owner/Creator/Editor/Commenter/Viewer，另可 App User/No Access/Inherit。个人优于 team，project 优于 workspace，多 team 取最高；No Access 用于明确阻断（P15）。
- Workspace Teams Cloud Business+ / self-hosted Scale+；Org Teams Cloud Enterprise / self-hosted Scale+（P08）。
- Table Record Permissions 只 create/delete，Cloud Plus+ / self-hosted Business+；Table Visibility Cloud Business+ / self-hosted Scale/Enterprise，Owner配置（P07）。
- Field permissions 控制编辑，不控制可见；Cloud Plus+ / self-hosted Business+，同样施加 API/shared forms（P05）。
- RLS Cloud/Self-hosted Scale+：scoped policies OR 合并，与 view filter AND；无policy/default 未匹配默认看全表，错误 fail-closed，覆盖API/all views（P06）。需要业务访问隔离时必须用正确权限/RLS，不用隐藏列/Personal view代替（解释）。
- 关联记录选择 view/filter 限制只影响 picker，API/copypaste 不受限，不改已有链接（P22）。隐藏表仍可透出 display value/lookup/rollup，必要时评估派生信息（P07）。
- Snapshot Cloud Plus+/self-hosted Business+，仅Owner，两次最少3小时；restore生成新project，不带audit/revision/项目权限/share settings，须重配（P16）。

## 场景与旧教程差异

- 官方示例（并非已验证客户案例）：CRM与销售漏斗、support triage、采购库存、项目排期与资源利用、客户portal、clinic booking、event check-in（P01/P03/P06/P13/P34）。
- 旧教程易错：Base/Project命名、Links被LTAR替代、CE已有有限workflows/interfaces、Map已含CE、NocoAI为可执行助手、Apps与Interfaces不同、sync并非双向、Personal/hidden字段并非权限隔离。现有自托管部署应先核版本与许可证。
