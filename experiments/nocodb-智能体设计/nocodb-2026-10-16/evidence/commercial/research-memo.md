# NocoDB 商业模式、授权与安全证据备忘

核查日：2026-10-16（Asia/Shanghai）。以下来源均为官方网页完整正文的直接抓取；HTML 和去除导航/脚本后的文本保存在本目录，URL 清单见 `sources.json`。`web.run` 返回空结果，故没有可用 web citation ref IDs。可通过源 URL 和本地证据复核。未将搜索摘要用作证据。

## 1. 当前正式版本

- URL：https://github.com/nocodb/nocodb/releases
- 正文：最前 release 为 **2026.09.1 : MCP for Your Whole Account**，有 `Latest` 标签。HTML `datetime="2026-09-29T14:39:07Z"`；Asia/Shanghai 为 2026-09-29 22:39:07。
- 本地：`releases.html`、`releases.txt`。
- 版本重点：账号级 MCP 可连接所选多 bases；199 tools，比 2026.09.0 多 50；每调用受用户自身角色约束。可用性矩阵中 Account-Wide MCP Connections：Community 为否、Cloud Free 和付费 Cloud/On-Prem 为是。Community MCP 仍是 record tools，不应写所有自托管版本都有 199 tools。
- 安全硬化：审计访问更严格、文件名清洗、依赖更新；2026.09.0 还提及 CE 拒绝禁用/过期 API tokens、共享视图隐藏字段保护、评论限定 base、各路由落实 table visibility。
- 限制：GitHub latest 是软件发布事实，不代表用户本地已升级，也不保证特定 Cloud 实例上线时间。

## 2. 许可证：2026 年变化

### 2.1 官方说明

- URL：https://nocodb.com/docs/self-hosting/license
- 本地：`faircode.html`、`faircode.txt`；文档最后更新 2026-10-03。
- 正文开头明确 **From January 09, 2026**，从 AGPL-3.0 改为 Sustainable Use License，遵循 Fair-Code。
- FAQ 明确 source-available；SUL **not OSI-approved**。推荐称“源码可用 / fair-code 的低代码协作数据库”，不宜直接沿用“AGPL 开源替代品”标签描述当前版。
- 内部自托管允许所有规模组织；可为自己的组织做应用或内部工作流，不要求商业许可证。
- 官方说明列明商用授权情形：提供 hosted/managed service；外部客户直接访问 NocoDB；作为付费产品再销售/分发；嵌入平台让客户与 NocoDB 本体交互。

### 2.2 法律文本优先

- URL：https://github.com/nocodb/nocodb/blob/develop/LICENSE.md
- 本地：`license.html`、`license.txt`。
- 文件标注 **Updated on: January 29, 2026**，这是许可证文件更新日，不应混同为上述 1 月 9 日政策变更日。
- `master` 与 `develop` 使用 SUL；其他 branches 文本表述为 not licensed；第三方依赖保留各自原始许可。
- Limitations 原文边界：仅 own internal business / non-commercial / personal use；distribution/providing others 限免费且非商业；不得去除许可与版权声明；修改版需显著说明已修改并附带许可。
- 限制：这是许可事实摘要，不作具体商业方案法律结论。对早期版本应检查那个具体 tag 的许可证，不能把当前 SUL 自动追溯套到全部旧版。

## 3. 当前定价（美元，per seat per month）

来源：https://nocodb.com/pricing；本地 `pricing.html`、`pricing.txt`。以下优先采用套餐卡片，不采用页面旧 FAQ 或冲突比较表标题。

| 部署 | 套餐 | 年付折月 | 按月支付 | 主要限制/权益 |
|---|---|---:|---:|---|
| Cloud | Free | 0 | 0 | 3 editor、10 commenter，1,000 records、1GB、100 automation runs、1,000 API calls/月 |
| Cloud | Plus | 12 | 15 | 前9付费编辑座封顶108/135美元，50k records、20GB、30k runs、100k API/月 |
| Cloud | Business | 24 | 30 | 前9付费编辑座封顶216/270美元，300k records、100GB、120k runs、1m API/月，10 external DB connections、SSO |
| Cloud | Scale | 45 | 54 | 1m records、150GB、240k runs、5m API/月、RLS、审计 |
| Cloud | Enterprise | 询价 | 询价 | SCIM、组织功能、支持等 |
| Self-hosted | Community | 0 | 0 | Unlimited seats/records/storage；1 workspace；2 workflows/base；2 interfaces/workspace，付费能力并非全部包含 |
| Self-hosted | Business | 24 | 30 | 从1编辑座；SSO、表/字段编辑权限、同步、单AI provider等 |
| Self-hosted | Scale | 45 | 54 | 3编辑座最低；多workspace、RLS、审计、团队层级、多AI provider |
| Self-hosted | Enterprise | 询价 | 询价 | SCIM、airgap、staging、支持等 |

“Unlimited”是套餐不设记录/存储/席位额度，不代表硬件性能、运维成本、免费高级能力无限。

计费核实来源：

- https://nocodb.com/docs/product/account-settings/cloud-enterprise-edition/understanding-pricing （2026-10-09）；`pricingguide.txt`：Owner/Creator/Editor付费，Commenter/Viewer不收费；Plus/Business 的9编辑座封顶例子，按实际少于9座计费；Cloud credits 另有额度。
- https://nocodb.com/docs/self-hosting/purchase-license （2026-10-03）；`purchase.txt`：自托管Business从1座、Scale最低3座；自托管实际 editor及以上按用量自动计费。激活付费版本的 NocoDB 自身数据库必须 PostgreSQL；SQLite/MySQL需先迁移。需Cloud账号购买/管理许可证。
- 不应把Cloud Plus/Business的9座封顶外推到Cloud Scale或付费自托管。

## 4. 官方文档中的权限层级和安全语义

均来源官方文档，roles/table/field/rls/audit 最后更新 2026-10-09。

| 能力 | 精确含义 | Cloud最低 | 自托管最低 | URL |
|---|---|---|---|---|
| 基础角色 | Owner/Creator/Editor/Commenter/Viewer，另No Access/Inherit | Free | Community | https://nocodb.com/docs/product/collaboration/roles-and-permissions |
| 表记录权限 | 控制该表记录创建、删除，不是行可见性 | Plus | Business | https://nocodb.com/docs/product/collaboration/table-permissions |
| 表可见性 | 隐藏整个表；适用于API、自动化、脚本等入口 | Business | Scale | 同上 |
| 字段权限 | 控制字段值编辑，不控制字段可见性 | Plus | Business | https://nocodb.com/docs/product/collaboration/field-permissions |
| RLS | 行可见性，按角色、团队、用户和动态当前用户条件 | Scale | Scale | https://nocodb.com/docs/product/collaboration/record-level-security |
| 工作区审计 | 用户、IP、OS/browser、时间、JSON payload，多类操作 | Scale | Scale | https://nocodb.com/docs/product/workspaces/workspace-audit |
| 2FA | 邮箱密码登录后的TOTP；第三方IdP登录由IdP负责 | 全部 | Business | https://nocodb.com/docs/product/account-settings/authentication/two-factor-authentication |
| SCIM | IdP管理组织用户/团队与离职停用 | Enterprise | Enterprise | https://nocodb.com/docs/product/account-settings/authentication/scim |

重要语义：

- 基础角色有效优先级：Individual Base > Team Base > Individual Workspace > Team Workspace > No Access。多个team取权限最高者；Org角色和workspace/base角色是独立管理层。
- 字段编辑权限适用于 API 和 shared forms；**不能把不可编辑字段当成保密字段**。定价页 Field Visibility 仍标 Soon，且字段权限说明明确所有可访问用户仍能看到数据。
- 表隐藏时，Lookup/Rollup仍能显示来自隐藏表的值；关系字段仍可显示 linked record display values，Editor+可能可从源表link/unlink。保护敏感值需审查派生字段与关系显示，不应假设隐藏表完全切断所有信息流。
- RLS多匹配 scoped policies 用 **OR** 合并，再和视图筛选用 **AND**。无策略，或无默认策略且用户未匹配时，可见全部；若想默认拒绝，要显式设 Default Deny all。策略计算异常为fail-closed；作用所有views和API。不要将RLS自动等同于完整逐操作行写入策略，正文主要定义记录可见性。
- 工作区审计只有Owner可查看；记录修订历史和workspace audit是不同能力。
- SSO：https://nocodb.com/docs/product/account-settings/authentication （2026-10-03），SAML2/OIDC，Cloud要先DNS验证域，On-prem不需域验证。SSO workspace的API token需在SSO认证会话生成。自托管隐藏密码登录框可通过double-click logo显示fallback，因此不要只据“隐藏表单”声称密码路径被彻底禁用。
- 2FA文档（2026-10-06）：TOTP、10次性恢复码、5次失败锁15分钟；Cloud全套餐，自托管Business+。
- SCIM重新启用离职成员不会恢复旧workspace/base/team memberships，默认赋当前org role，再显式邀请。

## 5. 安全公告与不能确认的声明

- URL：https://github.com/nocodb/nocodb/security；本地 `security.html`/`security.txt`：官方安全报告邮箱security@nocodb.com，存在2026年公开安全公告。
- 示例：https://github.com/nocodb/nocodb/security/advisories/GHSA-hj85-ph9q-78jg；`cve.html`/`cve.txt`：2026-06-04公开，CVE-2026-47387，高危，form redirect stored XSS；影响 <=2026.05.0，patched 2026.05.1。说明要对部署实际版本核对安全公告，不能把过去漏洞当最新版本仍未修复。
- 本次抓取的官方材料中没有确认SOC2/ISO27001/HIPAA等证书，不应写成已认证。部署在自有网络不自动证明合规。

## 6. 官方材料冲突清单（务必在主报告保留）

1. Scale卡片同时写“No seat minimums”和“3 minimum seats”；自托管purchase doc清楚说minimum3。Cloud应核实结算/商务。
2. Pricing年度卡片Plus12/Business24，但比较表年付标题仍写15/30；以当前卡片与pricing guide一致结果为主。
3. Cloud Free卡片写1 interface / up to3 pages；2026.08.2 release说Cloud Free unlimited interfaces/pages，pricing比较表也呈现差异。免费界面额度需实际账号核实。
4. Pricing自托管Business卡片含Teams和Table visibility泛述；最新细文档写self-hosted Teams Scale+、Table visibility Scale+。应按具体能力文档说明差异并标需确认，不将Business粗粒“table permissions”直接解释为table visibility。
5. Pricing FAQ写Plus includes SSO；当前Business卡片与auth文档以Business及以上为配置叙述，故不向读者承诺Plus SSO。
6. Pricing白标/Base sandbox标soon，但CE/EE对比文档说企业白标add-on；描述为商务确认项。
7. CE/EE对比页10月11日说interface collaborators可用；pricing表仍coming soon，不能无条件承诺。

