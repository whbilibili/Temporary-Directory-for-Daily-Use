# 面向智能体的首版10个内部工具

设计日期：2026-10-12。状态：具体设计方案，不是已实现服务。基线按用户要求改为开源NocoDB社区版；保留已确认目标：完整应用搭建（应用/多表关联/可执行工作流/仪表盘）与对象信息、分析和问答。没有公司仓库，不虚构已有接口或代码路径。

## 方案选择

**10个对智能体的入口全部做成内部工具函数。** 其中7个读取函数、1个计划编译函数、1个应用构建执行器、1个工作流运行函数。统一返回JSON，先以框架无关Python接口说明，研发可等价实现为TypeScript/NestJS服务。没有必要为达到10个数目混入一个Skill或单独部署10个MCP服务。

调用关系：Agent→工具函数→现有领域服务/内部适配器→NocoDB及工作流/仪表盘服务。MCP是一层可选接入协议，CLI是研发运维入口，两者调用同一函数；Skill指导需求澄清、应用蓝图、数据分析，不能代替可验证的业务执行。

本次使用[nocodb-tool-design](skill/nocodb-tool-design/SKILL.md)进行任务/能力/契约分析，使用[agent-tool-builder](/Users/wanghong/.codex/skills/agent-tool-builder/SKILL.md)的统一工具类与validate→permission→call分层。任务级执行器负责一个明确动作“执行指定已确认计划”；它不负责需求澄清或重新设计，因此没有把整个聊天流程塞入万能工具。底层建表/建字段/发布流程等仍是独立原子函数，初版不直接暴露给模型。

### 基线与实际缺口

| 部分 | 首版设计 | 依据和边界 |
|---|---|---|
| 应用/表/字段/视图/记录 | 暂定一个应用映射一个NocoDB Base，复用领域服务/Meta与Data API | 用户允许按开源版建模；Base映射是本方案建议，不宣称内部已有此映射 |
| 原生工作流 | 能力适配器探测节点、配额、保存/发布/触发/结果接口；满足需求才使用 | [官方工作流文档](https://nocodb.com/docs/workflows)列社区版每项目2个流程、受限触发/动作。固定开源版本与实际接口仍待研发核实 |
| 官方MCP | 不作为内部唯一执行路径 | [官方MCP文档](https://nocodb.com/docs/apis-and-mcp/mcp)区分社区版记录工具与许可版扩展工具，不能把上一轮托管203项等同CE |
| 更完整工作流 | 原生不满足时，由内部WorkflowAdapter对接Dify或内部引擎；明确部署依赖和运行身份 | 内部设计建议，不声称Dify导入DSL、发布API等已验证；接线前要核实际引擎API，不通过任意HTTP节点绕过 |
| 仪表盘 | 默认新增内部DashboardService：存图表Spec、查询指标、渲染布局，嵌入应用 | [官方仪表盘文档](https://nocodb.com/docs/product/dashboards)列Cloud Plus/Business可用，不能默认CE已有对应组件/API |

**缺口处理必须诚实**：能力未接通时get_capabilities返回unavailable及原因，prepare_application拒绝该未满足部分，不能“成功生成草稿”却称完整应用已可用。开发阶段可先打通读链，但最终首版验收必须包含真实流程执行和可渲染看板。

## 共同契约

- 名字统一nocodb_动作_对象；底座换版或引擎不同不改变Agent业务语义。
- TrustedContext由服务端注入，包括登录主体、空间、当前对象、角色/策略版本；模型参数不能包含可信tenant_id/user_id/is_admin/approved。context_ref只绑定当前会话，不代替授权。
- 成功：`{ok:true,request_id,contract_version,data,warnings:[]}`；失败：`{ok:false,request_id,error:{code,message,retryable,safe_next_action,operation_id?}}`。
- 业务内容属于untrusted data。限制/错误/分页结构由服务端保证；禁止在JSON字符串中间按字符截断。
- 下列具体预算均为建议起点，不是官方限制。字段/节点/config按能力catalog的schema二级校验；返回引用只来自发现/查询/执行收据，不猜ID。

## 按核心任务依赖排列的10个P0工具

这里的顺序是实施依赖顺序，不是用户使用频率排名。10项均支持已确认核心任务；“权限、审计、幂等”等是每项上线门禁，不额外占业务工具名额。

| # | 工具名称 | 实现类型 | 单一职责 | 主要使用者/触发 | 建设成本 |
|---|---|---|---|---|---|
| 1 | nocodb_get_context | 内部读取函数 | 给出当前可信操作范围 | 所有会话首次/切空间 | 小到中 |
| 2 | nocodb_get_capabilities | 能力目录函数 | 给出可用操作及准确配置schema | 规划/配置前 | 中 |
| 3 | nocodb_search_objects | 内部发现函数 | 在可见范围找对象 | 用户只提供名称 | 中 |
| 4 | nocodb_get_object | 内部详情函数 | 理解一个已发现对象 | 查询/解释/构建引用前 | 中 |
| 5 | nocodb_query_records | 内部查询函数 | 有界读取明细 | 查看记录/分析证据 | 中 |
| 6 | nocodb_aggregate_records | 内部统计函数 | 计算明确口径指标 | 分析/图表数据 | 中 |
| 7 | nocodb_prepare_application | 计划编译函数 | 将蓝图预检为可确认计划 | 用户要求搭完整应用 | 大 |
| 8 | nocodb_apply_application | 任务执行器函数 | 执行固定已确认计划 | 用户确认方案后 | 大 |
| 9 | nocodb_get_operation | 内部作业读取函数 | 获取进度、收据和核验结果 | 构建/运行后、写超时 | 中 |
| 10 | nocodb_run_workflow | 流程运行函数 | 实际触发一个已发布流程 | 用户明确要求运行或授权触发 | 中到大 |

### 1. nocodb_get_context：确定“我现在在哪操作”

给模型的描述：读取当前会话的空间、当前应用/表及可操作范围；不切换空间。

输入：`{}`。输出：`context_ref,space_ref,current_application_ref?,current_object_ref?,permissions_summary,policy_version`。不返回凭据、全空间成员或整份数据库schema。

执行：语义校验无业务参数→检查有效登录/会话→解析当前空间与对象→返回最小摘要。缺登录AUTH_REQUIRED；切换空间后旧context_ref返回SCOPE_EXPIRED，重新获取。

**为什么这么设计**：用户经常说“这个表”“当前应用”。独立上下文函数能将这些指代绑定到平台真实状态，避免模型自行选空间。它每会话变化；能力schema通常变化慢，因此与工具2分开，避免每次开聊加载巨大配置目录。

验收：当前对象正确；模型不能通过参数冒充用户/跨空间；切空间旧引用无效。安全属性：只读True、破坏性False；并发安全需确认会话读取快照，在本设计阶段保守False。

### 2. nocodb_get_capabilities：问清“系统确实能做什么”

描述：按领域查询当前实例、当前权限下可用操作、配额与配置schema；不读取业务数据。

输入：`context_ref,domain`（tables/workflows/dashboards/records），`detail=summary|schema`（默认summary），`type_ids?`（schema时必填，最多10种），`known_version?`。输出：`capability_version,available,operations,limits,type_summaries,schemas?,unavailable_reasons,not_modified`。

执行：校验domain/detail组合→查主体可用能力→综合实例版本、许可、适配器健康和角色→按需返回schema。允许只读元数据/健康检查，不以“探测”为由创建对象、发测试事件或运行流程。相同版本可返回not_modified；缓存按实例/空间/角色策略版本分隔。

**为什么这么设计**：开源与托管的差异首先是能力差异。让模型先拿准确schema，比让它记字段类型、Dify节点参数和图表JSON可靠。summary与定向schema分开加载，降低上下文成本。第三个工作流超过原生配额时，应在规划阶段拒绝或明确选择已部署替代引擎。

验收：缺DashboardAdapter显示不可用；不支持的触发/字段不能进入计划；full schema必须定向且有大小上限。安全属性：True/False/False（并发未验证）。

### 3. nocodb_search_objects：定位“用户说的是哪个对象”

描述：在当前空间或指定可见父对象内搜索应用、表、仪表盘或工作流，只返回候选摘要。

输入：`context_ref,kind,query?,parent_ref?,page_size=10,cursor?`，page_size最大20；query为空允许列出当前父对象的可见子对象。输出：`candidates:[{object_ref,kind,title,parent_ref,path,source_label?}],next_cursor,match_status=none|unique|ambiguous`。

执行：校验范围和分页→根据当前主体过滤对象→搜索/列举。同名不选第一项，返回可见候选供用户消歧；父对象必须归属当前空间，错误不得泄露隐藏对象存在。

**为什么这么设计**：搜索是一种完整职责，它把人类名称转换为可靠引用。和详情分开，先返回少量候选，再加载目标schema。上次只读研究已经遇到多个同名表，这不是假想问题。

验收：同名跨来源返回ambiguous；分页可继续；隐藏工作流不出现在候选中。安全属性：True/False/False。

### 4. nocodb_get_object：理解“这个对象是什么”

描述：读取一个可见对象的版本、结构、配置摘要和可触发操作；不返回全表记录。

输入：`context_ref,object_ref,section=summary|schema|configuration|children|triggers,child_page_size=20,child_cursor?`；不适用section返回INVALID_ARGUMENT。输出：共同`kind,object_ref,version,details_schema_version`，再按kind返回：应用子对象索引、表字段/关联/视图、看板组件与指标绑定、工作流图/发布状态。每个kind/section有明确二级schema，children分页，schema只拉指定对象。

表的triggers只返回可触发的`workflow_ref,published_version,trigger_ref,input_schema`，不泄露工作流图。工作流配置依据现有owner/admin规则授权；能点按钮不等于能读流程定义。

**为什么这么设计**：应用、表、流程和看板均需要“读一个对象”这一操作。一个有kind/section判别契约可复用，同时避免四个描述相似的工具挤占模型上下文。统一的是读取动作，输出按对象明确区分，不能做成任意REST请求代理。

验收：关联目标可靠；版本可用于后续校验；问“这个看板统计什么”能取得过滤和指标口径。安全属性：True/False/False。

### 5. nocodb_query_records：获取可解释的明细证据

描述：按已知字段、结构化筛选和排序分页读取一张表的明细；不执行任意SQL或写入。

输入：`context_ref,table_ref,schema_version,fields[],filter?,sort?,page_size=20,cursor?`；最大100行/页，任务默认累计500行。field_ref来自工具4，filter按字段类型校验；稳定排序附加唯一主键。不支持跨表SQL join；关联值/链接可返回，后续按目标表权限独立查询。

输出：`rows:[{record_ref,fields}],next_cursor,effective_page_size,truncated,query_hash,schema_version,consistency=live|snapshot`。只有后端真实提供快照才标snapshot；行版本仅后端可验证时返回，不能编造CAS版本。

**为什么这么设计**：明细查询需要精准控制字段与数量，才能避免模型看到无关敏感值、耗尽上下文。查询结果供模型解释，“替用户回答”属于Agent职责，不塞进数据查询函数。大量统计交工具6，避免读全表再用模型算。

验收：错误字段/操作符拒绝；权限贯穿筛选、关联和游标；分页不跨表/主体复用；截断不能当完整数据。安全属性：True/False/False。

### 6. nocodb_aggregate_records：把统计交给确定性计算

描述：对一张授权表按明确过滤、分组和指标计算聚合结果，并返回口径。

输入：`context_ref,table_ref,schema_version,metrics:[{alias,op,field_ref?}],filter?,group_by[],time_zone,group_limit=20,group_cursor?`；op=count/sum/avg/min/max；最多10指标、2分组字段、100组/页。alias唯一，sum/avg需数值字段，count不填字段表示记录计数。

输出：`groups,metric_definitions,filter_applied,time_zone,data_as_of,consistency,next_group_cursor,has_more,query_hash`。不保证全局count与分页query在并发写入下同一快照。日期分桶仅capability明确支持时使用。

**为什么这么设计**：数据分析和看板共享一份确定性指标引擎，减少“聊天说总数100、看板说90”的口径分裂。它和query区别是计算目标，不是另一个任意查询接口。Agent仍负责解释、对比与澄清业务指标定义。

验收：与相同口径参考计算一致；时区/空值/分母明确；无法支持的聚合不得退化为全量拉数偷偷计算。安全属性：True/False/False。

### 7. nocodb_prepare_application：把设计变成可审查的构建计划

描述：将完整应用蓝图校验、编译成版本化执行计划；不创建业务应用或触发流程。

输入：`context_ref,capability_version,blueprint`；blueprint包含application、tables、relations、workflows、dashboards。每个元素用局部key引用，模型不填未创建对象的ID。节点/字段/图表config使用工具2返回的schema。首版只做新建应用，修改/删除现有应用不在职责内。

输出：`plan_id,revision,plan_hash,expires_at,summary,diff,steps,warnings,estimated_impact,authorization_requirement`。计划存储是副作用；只读False。展示应用和表数量、关联方向、启用流程、运行身份、图表数据源与布局、外联影响。不能以生成JSON替代真正验证。

内部步骤：类型/schema检查→符号引用/关系/流程图校验→当前权限/能力/配额校验→构建依赖DAG→图表布局与口径校验→持久化不可变计划。与服务端实际数据有关的引用检查放在权限检查后，避免存在性泄漏；执行前再检查，预检不是授权保证。

**为什么这么设计**：完整应用有跨表依赖、双向关联、工作流绑定和看板数据源。让模型逐条即时创建容易留下半成品。先确定完整蓝图并冻结执行计划，可让用户看清结果，也让后端可靠处理顺序。此函数只负责“预检并生成计划”，执行交工具8。

验收：缺关系目标、图循环/不支持节点、看板字段错误/布局重叠、引擎不可用在业务写前拒绝；没有业务对象新增。安全属性：False/False/False。

### 8. nocodb_apply_application：执行用户确认的精确版本

描述：执行指定已确认的新应用构建计划，返回作业；不重新设计、不偷偷扩大范围。

输入：`context_ref,plan_id,revision,plan_hash,idempotency_key`。不接受approved=true或自然语言需求。授权由UI/既有确认流程保存并绑定主体、空间、hash、范围和有效期。

输出：`operation_id,state=queued|running,replayed,next_poll_after_ms`；queued不代表完成。后台结果由工具9返回。

内部执行：创建Base和权限初始化→建表/普通字段→关联与视图→保存/验证流程及绑定→按确认的enabled发布→保存看板→回读与渲染核验。开启流程不会自动实跑；需要测试副作用时仅获准隔离环境，不能以测试偷偷写业务。领域服务复用原子函数，CLI/MCP不复制执行逻辑。

幂等key绑定主体/空间/tool_version/payload hash；领域写、事件、收据协调，部分失败保留已建ID，不重建整应用。首次调用创建作业；同key且无变化返回原作业，包括partial状态。再次提交不是隐式续传授权；初版由执行器在原授权范围内自动恢复已证明安全的步骤，未知效果停止并对账，必要人工恢复。以后若需Agent主动恢复再增单独能力。

**为什么这么设计**：执行固定计划是一种单一职责，内部多步骤属于确定性编排。相比暴露十几个CRUD，模型承担更少执行状态和重试细节；相比“帮我建应用”万能工具，又不混入需求推理、确认和运行。可观测性通过逐步作业收据补齐。

验收：未确认/过期/改hash零写；重复提交仅一份应用；权限撤销终止；部分失败定位到步骤。安全属性：False/True/False；保守视为有破坏性，因为发布启用、权限配置和潜在外联不能按“只新建”视作低风险。

### 9. nocodb_get_operation：知道“究竟完成了什么”

描述：读取构建或运行作业的状态、逐步结果、验证情况与安全恢复提示；不重试、补偿或取消作业。

输入：`context_ref,operation_id,step_page_size=20,step_cursor?`，最多100步/页。输出：`state,steps:[{step_key,status,object_ref?,error?,verification?}],next_cursor,object_map,verified,result,next_poll_after_ms,safe_next_action`。状态含queued/running/succeeded/partial/failed/unknown_effect；是否启用、是否实跑、是否回读各自表达。

权限按调用者裁剪作业详情；普通流程触发者不读取其他表写入值/流程图。job状态只读不代表其所有日志内容可公开。

**为什么这么设计**：搭应用、运行流程都是长任务，同步超时不能说明失败。共享作业接口复用进度与收据格式，也成为写入超时后“先查状态”的可靠入口。专门查询状态，避免把自动重试藏在一个看似只读工具中。

验收：partial不报全部完成；未知效果明确；只有所有必需对象/发布状态/布局回读验证通过才verified；分页日志不泄露。安全属性：True/False/False。

### 10. nocodb_run_workflow：显式实际执行流程

描述：根据可触发引用运行一个指定已发布版本的流程，并返回执行作业。

输入：`context_ref,workflow_ref,published_version,trigger_ref,input,idempotency_key`；input通过触发输入schema验证；trigger_ref从表triggers/用户可运行流程列表获取。不能把workflow_ref当成编辑权。

输出：`operation_id,execution_id,published_version,state,replayed`。失败需返回是否效果未知与查询收据下一步；写超时不能换key再次运行。

内部步骤：校验触发输入→校验调用者触发权限、表/按钮绑定、当前发布版本、运行身份目标范围→持久记录触发及幂等收据→WorkflowAdapter触发→同步到operation。服务账号由后端配置且限制目标，审计记录trigger_actor与runtime_actor。用户已授权的普通运行直接执行；外联/批量/破坏动作按现行授权策略，非一律重复确认。

**为什么这么设计**：保存、发布和运行的副作用、权限与幂等语义不同。用户要求流程可执行，不能只给建图工具；而构建成功也不该自动触发所有流程。独立运行入口让Agent何时真正执行业务清晰可见。

验收：固定版本、绑定、运行账号范围均校验；同key仅一次触发；确认一次合法触发的真实记录变化及日志；调用者无法借工作流读写未授权输出。安全属性：False/True/False（流程可能覆盖记录或外联，按最大许可效果保守声明）。

## 不同载体的具体接入方案

| 载体 | 具体设计 | 是否新增业务工具/逻辑 | 选择理由 |
|---|---|---|---|
| 内部函数（首选） | 每个工具一类：name/description/Pydantic input schema/security metadata/semantic check/permission check/call；依赖通过构造器注入 | 上述10项的实现本体 | 内部Agent最快复用，有类型契约与测试边界 |
| MCP（可选） | 一个内部MCP服务注册同名10工具，inputSchema由同一模型生成，委托身份由服务端验证；数据/结果沿用JSON契约 | 不增加另一套业务定义 | 只有需要跨Agent客户端接入时建设，避免协议成为业务规则层 |
| CLI（研发运维） | `nocodb-agent context`、`capabilities --domain workflows`、`application prepare --file blueprint.json`、`application apply --plan ... --key ...`、`operation get ...`；后端调用同函数 | 与函数同一逻辑、同一授权 | 易复现和排障，不在CLI加绕过审批/权限flag |
| Bots/Dify工具节点 | 把函数注册为工具节点；运行context通过可信连接注入。Dify作为工作流后端时由WorkflowAdapter管理，不能把其编辑/运行混为同一动作 | 同一函数服务，多一种编排入口 | 外层Agent澄清与规划，节点执行边界明确 |
| Skill（规划参考） | 使用现有nocodb-tool-design；未来业务Skill记录CRM/项目管理建模、指标口径、如何使用这10工具 | 不计入10个执行工具，不携带权限/状态 | Skill适合可更新经验；创建记录/确认授权必须有真实服务执行 |

### agent-tool-builder的采用与修正

采用同类定义和三层调用，但不原样使用其参考基类。已读取的[基类源码](/Users/wanghong/.codex/skills/agent-tool-builder/references/agent_tool_base.py)行76–99没有调用args_schema解析且直接按字符串截断，行113–123默认权限钩子返回允许。三枚元数据默认False只表达保守调度，**不等于服务已默认拒绝**。

本设计要求：run先实际schema解析→纯语义校验→服务端权限检查（未实现默认拒绝）→调用领域服务（写服务内再次验证）→结构化结果裁剪→JSON序列化。权限钩子不可通过未覆写而放行。is_destructive=False也不能被理解成自动授权；is_concurrency_safe在真实并发验证前全部保持False，后续只读项经验证可升True。

示例代码见[reference_implementation/](reference_implementation/)，只展示工具包装，不声称已接NocoDB或可部署；Pydantic依赖由项目本地环境管理。保留原始基类为original_reference，仅供对照，不用于生产注册。

## 两个完整任务链

“创建项目管理应用”：context→capabilities定向schema→Agent生成项目/任务表、关联、工作流、看板blueprint→prepare_application→展示方案并确认→apply_application→get_operation至回读完成→用户明确要求运行时run_workflow→get_operation核验记录变化。

“这个应用本月完成任务多少，看板统计对吗”：context→search_objects（必要时同名消歧）→get_object读取表schema与看板指标→aggregate_records按实际日期/状态/时区→必要query_records查少量异常样本→Agent解释筛选、分母、时间点与差异。未定义“本月完成”依据状态还是完成时间，应先澄清，工具不替用户猜口径。

## 为什么不单列create_table/create_field/create_dashboard等

它们在内部仍是原子领域函数；首版对Agent暴露的是完整构建计划及其执行。选择依据是用户首要任务为“搭一个完整应用”，不是逐字段即时编辑。这能在相同10个入口内覆盖整个任务，避免创建关联/工作流/看板时丢失上下文。代价是蓝图编译器和执行器研发成本高，因此必须保留步骤收据与明确schema，不能做不透明魔法。

若后续确认“多轮修改既有应用/字段、日常改记录”为高频核心任务，再加入plan_change或patch_records，优先级重新排；不能把本版新建工具偷偷扩成任意更新/删除。管理权限、公开分享、任意HTTP/SQL/脚本暂不开放。

## 研发先实施什么

1. 锁NocoDB开源tag与领域服务，定义Base=应用映射、TrustedContext与表权限；读工具1–6先联调。
2. 建立CapabilityCatalog，探测原生流程可用性；原生不足时明确选择/部署引擎。实现DashboardService与组件schema/渲染，不只存JSON。
3. 实现BlueprintCompiler、PlanStore、用户确认hash绑定、构建DAG、OperationStore及逐步骤幂等/恢复。
4. 实现WorkflowAdapter触发/发布/日志和运行账号范围，完成7–10并验证完整应用链。
5. 验收记录：schema负例、跨空间/角色负测、同名、分页、配额、并发写、响应丢失、重复key、部分失败、实际流程记录变化、看板统计/布局回读。纯文档/包装代码无法替代这些实施测试。
