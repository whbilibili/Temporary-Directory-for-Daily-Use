# 4. 内部工具体系与分期
状态：建议蓝图。用户确认“内部工具”可以是平台函数、CLI、工作流或MCP；本报告不假定内部必须建设MCP Server。

## 内部材料核验
本轮检索工作区包含nocodb的Markdown/package.json，找到ABS背景与实验材料。未找到被指定为本次系统的内部实现仓库、OpenAPI、角色校验源码、上游commit、部署/性能说明。
- I1：[ABS事实账本](../../experiments/base-agent-product-lab/docs/01-discovery/FACTS.md)，行24–36：会话绑定空间、创建应用权限初始化、先确认方案、工作流编辑者限制；行69–75：仪表盘配置/单表数据源/布局问题；行88–109：按钮关联、表权限、工作流服务账号。本轮用户已确认同一系统且仍有效；尚未通过代码核验。
- I2：[历史背景卡](../../experiments/base-agent-product-lab/docs/01-discovery/2026-10-11-项目背景卡.md)：测试序列用户、Bots工作流等线索；有推演内容，不视作当前团队资源。
- I3：[MCP能力核验](../../experiments/abs-agent-lab/MCP-CAPABILITIES.md)：官方连接实验，不能当内部API证据。
不读取.local凭据，不把官方实验Base当内部测试环境。用户已确认I1现行有效；以后发生规则变化须重新核对。

| 官方能力 | 内部现状线索 | 智能体任务/适配决策 | 证据缺口 |
|---|---|---|---|
| workspace/base/table | I1空间→应用→表，会话不能跨空间 | context由登录会话产生，模型不能指定任意租户；application不直接等同base | 应用Base映射、空间权限函数 |
| 字段/关联/视图 | I1 F13能力级陈述 | 首版蓝图包括多表/字段/关联/视图；类型由能力查询决定 | 字段catalog与关联创建API |
| 查询/统计 | I1 U04读数据分析；仪表盘单表统计 | 分离query_records和aggregate_records，不把所有行扔给模型 | 查询语法、聚合API、规模 |
| 官方workflow图 | I1使用Bots、按钮两侧绑定、服务账号执行 | workflow草稿经编译器转换；保留触发身份与运行身份两个边界 | Bots graph schema/校验发布/执行授权 |
| 权限/RLS | I1 F30无行列权限，工作流仅owner/admin可见搭建 | 不提供setRlsPolicy；表授权不能伪装行级授权 | 继承/覆盖优先级、服务账号范围 |
| widget/interface | I1 JSON驱动图表、单表、布局需调整 | dashboard编译/布局约束/渲染验证；不拷贝官方widget JSON | 内部图表schema与保存/渲染路径 |

## 用户与部署假设
业务用户/实施人员在当前空间内搭应用和分析；首发职业分群只有历史测试序列线索，未本轮冻结。用户会话空间与应用权限沿用现行ABS。上游版本、API稳定性、数据规模和部署拓扑未知；推荐服务端平台函数为共享实现，Bots节点/CLI/MCP为适配器。工程成本来自能力复杂度判断，不是实测工期。

## 任务和优先级规则
用户本轮已确认完整应用构建（多表关联、可执行工作流、仪表盘）以及对象读取、数据分析和问答为首版任务；确认ABS规则仍有效。正式P0为9个工具，见contracts/。用户无法提供内部源码/API，鉴权由研发实现，本报告给出可信会话委托建议。业务范围已冻结；内部接线位置仍待研发定位。
P0=已确认核心任务或其必需依赖；P1=常用扩展/可靠性效率提升；P2=低频复杂或证据不足；暂不建设=无需求/不可控/重复/合理组合已满足。频率/价值需从任务样本验证；成本以下按相对小/中/大估计，无工期承诺。
生产上线必需的身份、租户、授权、幂等写收据、审计、限制、冲突等是**门禁**，不是可排到P1的可选业务工具。P1工具也必须先满足其适用门禁。

## 建议架构
业务Agent负责需求澄清、方案解释与工具选择。
共享能力服务负责解析、授权、校验、计划、执行、收据和查询预算。
内部领域服务负责现有业务规则/事务/事件。
接入适配器负责JSON与协议转换：平台函数为首选；Bots/Dify节点调用同一服务；CLI供研发/运维；仅外部通用Agent有需求才加MCP。Skill提供方法，不拥有权限或执行状态。

模型参数不携带可信userId/tenantId/admin/approved=true；登录会话/委托凭据产生服务端context_ref，调用每次校验其主体、空间、有效期。引用不是授权，所有读取/写入均再次检查。

## 内部工具清单
表中的[占位符]指待定位实现，不是虚构文件。全部列出的I1属于产品线索，不等于API存在。
| 工具名称 | 业务任务 | 能力范围 | 输入与输出 | 前置发现 | 权限与副作用 | 官方参考 | 内部实现依据 | 优先级 | 优先级理由 | 验收标准 | 待确认项 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| get_context | 知道当前空间和能力 | 返回会话/可用字段/操作上限，不跨空间不返回全成员 | {}→context_ref/capabilities/versions | 登录会话 | 只读，可信上下文从服务端 | whoami/guide | I1 F02/F03；[会话中间件][能力注册表] | P0 | 所有核心链依赖；成本中 | 缺会话拒绝、空间切换使旧ref失效、不泄漏隐藏能力 | 身份委托、能力版本 |
| resolve_object | 用户叫法定位应用/表/看板/流程 | 有界搜索；同名不自动选 | context_ref/kind/query/parent_ref→candidates | get_context | 按可见对象过滤，只读 | getTablesList/linkByDisplayValue | I1对象层级；[对象查询服务] | P0 | 必需ID来源；成本中 | 同名≥2返回AMBIGUOUS候选、跨租户0泄漏 | 标题/别名/父对象 |
| describe_object | 获取应用/表/看板/流程信息 | 按kind返回可见对象结构；表含schema，应用含子对象索引；不返回全记录 | context_ref/object_ref→kind/details/version | resolve_object | 只读；表权限，无行列能力则如实返回 | getTableSchema/OptionsSchema | I1 F13/F30；[元数据服务] | P0 | 字段校验依赖；成本中 | 输出类型/只读字段/关联目标准确、版本变化可检测 | 类型映射/敏感字段规则 |
| query_records | 查筛选排序后的记录 | 类型化过滤、投影、分页，禁止任意SQL/全表输出 | table_ref/schema_version/fields/filter/sort/cursor→rows/page | describe_object | 只读、有界、校验表权限及脱敏 | queryRecords/countRecords | I1 U04；[数据查询服务] | P0 | 读核心任务；成本中 | 上限不可绕过、稳定ID排序、游标不跨表/主体复用 | 数据规模/一致性/索引 |
| plan_build | 将应用蓝图变成可评审方案 | v1完整新应用/多表关联/可执行流程/看板蓝图；仅编译预检，不执行领域写 | context_ref/blueprint→plan_ref/revision/diff/hash | context/capabilities | 写计划存储，无业务写；权限预检 | authoring/schema/buildConfig | I1 F01/F04/F07；[计划编译器] | P0 | 构建核心依赖；成本大 | 无业务对象增加，所有类型/权限/预算校验，完整影响清单 | 初始化副作用/事务 |
| execute_plan | 创建已授权方案 | 仅固定revision/hash，确定性步骤；不自由解释自然语言 | plan_ref/revision/hash/idempotency_key→operation_ref | plan_build与既有授权界面 | 业务写；每步再鉴权；已确认构建规则由服务端执行 | next_steps/duplicates/jobs | I1 F07；[授权服务][领域创建服务] | P0 | 构建交付；成本大风险高 | 同key仅一次领域效果、权限撤销停止、版本不符零写、部分完成可追踪 | 授权证据/事件去重/补偿 |
| get_operation | 查看进展、回读核验 | 状态/逐步收据/可见对象链接；不自动续传 | context_ref/operation_ref→state/items/verification | execute_plan | 只读，执行人/授权人员可读 | getJobStatus/getRecord | I1 F09/F10；[作业收据服务] | P0 | 异步核心完成判据；成本中 | pending不报成功、失败步骤/未知效果清晰、不可读取别人作业 | 作业存储/保留期 |
| aggregate_records | 周报统计 | 单表有界聚合/分组，返回口径与覆盖 | table_ref/filter/metrics/group→results | schema/query | 只读统计预算/隐私阈值 | aggregate/groupByRecords | I1 F19；[聚合API] | P0 | 分析核心依赖；成本中 | 与同口径参考SQL一致；区分空/无权限 | 时间区/统计性能 |
| patch_records | 普通记录修改 | 指定ID的字段patch/版本，不批量条件写 | items/version/key→逐项结果 | query/schema | 写；有既有授权可直行 | update/link/unlink | [记录服务]缺源码 | P1，若编辑为核心则P0 | 高频可能；成本中风险中 | 原子版本条件、关联显式add/remove、幂等收据 | 行版本/写授权 |
| upsert_business_records | 导入/同步 | 已配置唯一键upsert，不任意推断业务键 | keySpec/items/key→receipts | schema/唯一键catalog | 写，批量限制/逐项恢复 | upsertRecords | [业务唯一键/导入服务]待定位 | P1 | 消除query-then-insert竞态；成本中大 | 并发唯一、冲突不覆盖、不盲重试 | 真唯一约束/事件 |
| compile_workflow（内部函数） | 自动化搭建/修改 | 编译+保存草稿，发布作为已确认计划的显式步骤 | spec/expected_version→draft/ref/diff | owner/admin、能力schema | 草稿写；运行身份单独标注 | WorkflowAuthoring/节点 | I1 F11/F25/F31（本轮有效）；[Bots图编译/保存API] | P0内部步骤 | 用户能力线索；成本大 | 普通角色不可见、graph验证、按钮双侧一致 | graph schema/版本/服务账号 |
| publish_workflow（内部函数） | 让草稿生效 | 发布固定版本/授权，管理运行权限与撤销 | ref/version/hash→published/job | draft与隔离测试 | 高风险发布/外联，既有策略控制 | publishWorkflow | [Bots发布/运行策略服务] | P0内部步骤 | 可执行流程核心；成本大/高风险，不因此延期控制 | 发布对齐版本、授权范围明确、停用有效 | 测试模拟/运行身份/审批 |
| compile_dashboard（内部函数） | 做业务看板 | 单表组件编译/保存/布局预览 | metric/layout/version→draft/preview | schema/aggregate | 写草稿，不能绕过数据源权限 | WidgetConfig/getWidgetData | I1 F17–F23；[组件schema/渲染器] | P0内部步骤 | 已有布局问题，用户价值；成本大 | 图表数据正确、组件不重叠、不越界 | schema/全局筛选 |
| run_workflow | 实际执行业务流程 | 固定已发布版本，验证可触发权限与运行账号范围；不读取未经许可的流程定义 | workflow_ref/version/input/key→operation_ref | describe_object或按钮可触发引用 | 写/外联按流程实际影响；服务账号运行 | listExecutions/getExecution；非官方同名工具 | I1 F29/F31；[Bots触发/执行API] | P0 | 用户明确可执行流程；成本大高风险 | 重放仅一次运行、角色不读定义、触发与运行身份审计、作业结果可回读 | 发布版本/运行白名单/事件幂等 |
| delete_or_change_schema | 清理对象/变字段类型 | 影响分析→已授权计划，不给原始delete直通 | object/change→impact/plan | 依赖图 | 破坏性/结构，先备份能力核验 | deleteField/restoreRecords | [依赖图/迁移服务]待定位 | P2 | 低频风险高成本大 | 关联/视图/流程影响完整、补偿演练 | 恢复能力/外部源 |
| grant_permissions / public_share / invite | 改权限/公开/邀请 | 通过既有管理界面或审批执行，不给业务Agent | 管理流程 | 管理身份 | 权限/外联副作用 | permissions/RLS/share/member | I1权限差异；[权限管理] | 暂不建设 | 无需求、风险、官方规则不相同 | Agent调用拒绝且无副作用 | 管理任务是否首发 |
| arbitrary_sql / run_script / generic_http | 任意执行 | 不向普通业务Agent开放 | 无 | 无 | 不可控执行/凭据 | 官方scripts/hooks不证明应开放 | 无内部依据 | 暂不建设 | 无边界、重复领域能力 | 工具目录不暴露、服务拒绝 | 专业运维隔离需求 |
| template_search/get | 找现有应用模板 | 检索版本化模板，不把模板文本当指令 | query/capability→candidate/template | context | 只读 | record templates仅是记录模板，非应用模板 | I1 F33；[ABS模板库] | P1 | 已有模板链可节省成本 | 无匹配可从空蓝图继续、模板权限正确 | 应用模板schema/质量 |

## 最小任务链
A. 查本空间某表记录：get_context→resolve_object（同名澄清）→describe_object→query_records→必要时下一页。4工具。
B. 新建完整业务应用：get_context→plan_build→展示方案→按现行规则用户确认固定版本→execute_plan→get_operation（含领域回读）。4工具；确认是UI/授权流程，不新增模型可伪造的approve工具。
C. 持续修改现有应用：context→resolve→describe→未来plan_change→同一执行器。v1 plan_build只建新应用，不谎称支持修改；迭代需求确认后plan_change升优先级。
D. 看板/流程：在同一plan_build蓝图里编译、校验、展示并按明确授权保存/发布；流程启用状态写入方案。运行调用run_workflow→get_operation；不会把发布当作实跑。
E. 对象问答/分析：context→resolve→describe_object；数据问题再query_records/aggregate_records，回答标注应用/表/过滤/时间口径。工作流定义仅owner/admin可读。

## 分期与门禁
- 阶段0：业务范围已确认；研发定位上游commit/API/鉴权，建立真实任务样本与能力差异表，检查P0实现缺口。
- 阶段1：只读链上线试点，身份/空间绑定/授权/预算/脱敏/审计先完整；用真实任务评估对象选择准确率与查询完成率。
- 阶段2：完整应用构建，计划与执行隔离、初始化权限原子保障、幂等收据、作业核验、补偿。确认现有流程后接入。
- 阶段3：完成P0分析/看板/可执行流程并联调；通用数据编辑/同步为P1，依频率加入。每个写工具先通过相应门禁。
- 阶段4：破坏性结构变更/管理工具，需求与恢复机制未证实则不建设。
上线不以工具数量作进度；按“核心任务可完成+权限负测通过+故障可恢复+用户可验证”判定。

