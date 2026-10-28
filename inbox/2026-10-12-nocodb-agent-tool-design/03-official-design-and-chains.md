# 3. 官方设计原则、局限与工具链
标签：F=官方直接证据，I=由证据推导，R=内部建议。服务定义精确位置用文件+name定位，不虚构源码行号。

## 可追溯来源
| ID | 来源 | 本轮用途/限制 |
|---|---|---|
| D1 | [官方MCP文档](https://nocodb.com/docs/apis-and-mcp/mcp)，页面更新2026-10-10 | 版本/许可差异、授权交集、服务复用；不得视作当前部署配置 |
| D2 | [官方App API/MCP](https://nocodb.com/docs/apps/api-and-mcp) | App action工具与平台MCP分开；不是本轮调用面 |
| S1 | [tag 2026.09.1 主服务](https://github.com/nocodb/nocodb/blob/2026.09.1/packages/nocodb/src/mcp/mcp.service.ts) | 代码一基行号如下；web文本行号从0开始，已加1 |
| T1 | [常驻定义](evidence/direct-tool-definitions.json) | 按工具名搜索；调用适配器声明，不是原始JSON Schema |
| T2 | [按需定义](evidence/dynamic-tools.json) | 按name搜索；含inputSchema、annotations |
| G1 | [服务指南](evidence/server-guide/SKILL.md)及同目录各分区 | 官方服务自述，不是执行证明；保留冲突 |
| V1 | [本轮只读验证](evidence/read-verification.json) | 只有4类读取行为，未负测权限 |
| I1 | 工作区ABS FACTS.md，见内部设计来源 | 历史用户陈述，未经代码验证 |

## 逐项分析
| 问题 | 官方直接事实 F 与定位 | 推导 I | 内部建议 R / 适用条件 |
|---|---|---|---|
| 粒度 | T2:upsertRecords按1–3业务键、最多100项；updateRecordsByCondition必需条件且无100项上限；同时保留CRUD、link/unlink | 官方兼有任务捷径与原子能力，不能归纳成纯任务级设计 | 常见任务封装业务校验；内部原子函数留给确定性执行器。条件写需预算/冻结目标集合，不能照抄无限量 |
| 发现成本 | T1:listTools/category与callTool；G1分区指南与stamp；T1:listWorkflowNodeTypes要求full时指定nodeIds | Schema和行为说明分阶段获取；降低常驻上下文但增加发现往返 | 常驻只给身份/发现/常见任务；工具卡+版本缓存按需加载，测发现成功率和token成本 |
| 领域模型 | V1展示base/table/field/view/relation；T1:getBaseSchema含字段选项但不含每视图过滤/排序 | 摘要与细节分层，单个schema快照不能替代视图配置读取 | 能力快照+对象解析，保留内部应用与Base关系映射 |
| 参数 | T2 additionalProperties=false；T1 getFieldOptionsSchema/getInterfacePageConfigSchema/getWidgetConfigSchema；T2:linkRecordsByDisplayValue精确匹配歧义不链接 | 参数校验与解释工具共同防止猜配置；名字不是可靠ID | 引用token/作用域上下文+typed schema；同名候选列表交由用户选择 |
| 读写边界 | T2 annotations逐项区分readOnly/destructive；validateWorkflowNode readOnlyHint=false | hint不能代替鉴权，也不能只按工具名分类风险 | 服务端风险表：普通写、批量、结构、权限、发布、外联各自策略 |
| 组合 | T1:getRecord描述输出与updateRecords兼容；创建工具next_steps；T1:buildInterfacePageConfigFromView不写入但存在默认选字段 | 中间结构有利于衔接，但读回整对象再写可能破坏未知字段 | 只发明确patch，回读校验changed字段；渲染预览要核验默认绑定 |
| 失败恢复 | T1:linkRecords逐记录ok/error；duplicate工具+getJobStatus；T2:updateDocument可选version；T1:getWorkflow last-write-wins | 官方并发策略按对象不同，不能推定全平台支持CAS/事务 | 统一冲突码、job/item receipt；无CAS后端需改服务层，不能用读后写冒充原子检查 |
| 生产控制 | D1说明MCP复用REST服务的验证/权限/审计；S1行48–68调用scopeAuditFieldsPerCall并使用StreamableHTTP；S1行80–86版本字面量1.0.0 | 复用既有领域服务可减少双套规则；源码审计作用域hook不证明完整并发安全 | 身份/租户/授权、审计字段隔离在服务层测试；不根据hook名宣称已经安全 |

源码补充：S1行228–259、271–295：queryRecords默认50，page默认1，程序限制200并再受部署上限限制，返回实际page_size。这是固定源码版本事实；当前集成声明没有完整参数描述，不能声称实时部署上限就是200。S1行698–715使用DataV3Service写记录并将异常包装成text+isError；这种字符串错误不满足内部稳定机器错误码需求。

## 代表工具链
### A. 已实测：看Tasks状态并分页
用户目标 → whoami核验范围 → getTablesList获得tableId → getTableSchema获得Status/Id及视图/关联 → queryRecords(fields=[Status],sort=[Id asc],pageSize=2,page=1) → 返回next和page_size=2 → page=2 → 无next结束 → countRecords=4核对数量。
证据V1。查询期间没有快照约束，count核对只是同一短时读取的一致观察，不是数据库证明。若用户指定同名“表格-2”，需根据source/父Base/元信息消歧；不能取第一项。

### B. 定义研究：用业务键同步任务
发现表与schema → 确认业务键和唯一性 → listTools(records) → callTool(upsertRecords,{baseId,tableId,fieldsToMergeOn,records}) → 检查逐项inserted/updated → queryRecords按业务键回读。
T2保证参数上限/字段限制；唯一键约束、并发upsert、外部事件重复副作用尚未实测。idempotentHint=true只为提示，不等于exactly-once。
若业务标题有重复，linkRecordsByDisplayValue返回无匹配/歧义；用发现所得ID执行linkRecords并listLinkedRecords验证，不重放整关联集合。

### C. 定义研究：制作仪表盘
getTableSchema → listTools(dashboards) → getWidgetConfigSchema指定组件类型 → createDashboard/createWidget → getWidget(problems) → getWidgetData。
T1/T2：widget options使用snake_case；接口页面使用camelCase。工具名字相近不能共用未核实配置。实际展示需要数据和布局验收，创建成功不足以证明可用。

### D. 定义研究：改工作流
listWorkflows → getWorkflow（draft优先） → getWorkflowAuthoringInstructions/listWorkflowNodeTypes(compact→指定node full) → 修改草稿或原子节点 → getWorkflow核对 → 测试方案/隔离环境 → 发布授权 → publishWorkflow → getWorkflow及执行记录。
指南与定义对测试副作用冲突，链中测试/发布没有本轮执行。getWorkflow说明整图替换last-write-wins；建议内部使用版本化patch+发布审批绑定graph hash，不能从官方推断有并发保护。

### E. 定义研究：权限变更
listBaseMembers提供subjects/role候选 → listPermissions/listRlsPolicies → listTools(permissions/rls) → 影响分析 → 现有权限流程授权 → 写入 → read-back。
G1明确移除最后RLS可能恢复无限制；继承成员被移除显式角色不一定失去访问。内部目前历史资料称无行列权限，不移植官方RLS工具。权限修改工具暂不直接给业务Agent。

## 局限和不宜照搬的部分
- **证据冲突与陈旧指南**：validateWorkflowNode冲突不能被stamp掩盖；当前stamp一致也不保证文字正确。保留待验证，不向官方自动提交反馈。
- **缺少统一输出/错误Schema**：定义未返回outputSchema；大量工具只通过描述/指南解释输出。源码text错误影响自动恢复。内部需稳定结构化结果。
- **跨工具命名/配置方言不同**：field/field_id，camelCase/snake_case；增加转换层，不让模型记忆多套约定。
- **整量覆盖与内容损失**：工作流/页面/widget全量替换，文档Markdown往返会损失富文本。T2:updateDocument提供warnings与可选version；不能忽略。
- **风险并不等于请求大小**：updateRecordsByCondition不受100限制；模板可创建关联记录；date dependency可联动变更。内部预览需覆盖间接影响。
- **恢复能力有限**：外部数据源删除不可用restoreRecords恢复，publishInterface在此MCP不可撤销；补偿不等于回滚。
- **权限/许可适用范围**：当前203是凭据视角；CE只开放部分记录能力。开放目录、授予连接工具许可、对象可写三者不同。
- **粒度权衡**：基础get/list对机器必要，但getBase/getBaseInfo等语义相近；不能仅凭命名宣布重复，须比较schema、作用范围、调用任务后决定。
- **未知**：全产品隐藏工具、实时应用版本、全局限流/timeout、批量原子性、事务、写入CAS、端到端SLO均待验证。

