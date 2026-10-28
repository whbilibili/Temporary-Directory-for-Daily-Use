import json
from pathlib import Path
R=Path(__file__).resolve().parent
skill=R/'skill/nocodb-tool-design'
(skill/'references').mkdir(exist_ok=True)
(skill/'examples').mkdir(exist_ok=True)
production=(R/'06-production-guidelines.md').read_text()
production=production.replace('若I1 F31仍适用','I1 F31已由用户确认有效，').replace('I1构建规则若有效','已确认I1构建规则').replace('待业务重试窗口确认','待研发按业务重试窗口配置')
(R/'06-production-guidelines.md').write_text(production)
production=production.replace('Skill/templates/implementation-task.md','../templates/implementation-task.md')
(skill/'references/production-guidelines.md').write_text(production)
official='''# 官方研究快照与版本边界
日期2026-10-12。来源：用户集成的官方NocoDB MCP，当前凭据视角73常驻+130动态=203唯一工具、32类别，4次传输错误各重试成功。所有写工具仅研究定义。本轮实时initialize/app版本未知；历史探针2026-10-10服务1.0.0不能当产品版本。服务指南format2/instance0107401f91da/corpuse43ad11fdf19。

## 来源与已证实结论
- [官方MCP文档](https://nocodb.com/docs/apis-and-mcp/mcp)；[官方App API/MCP](https://nocodb.com/docs/apps/api-and-mcp)是另一种action工具服务，不能混同。
- 固定源码[tag2026.09.1/packages/nocodb/src/mcp/mcp.service.ts](https://github.com/nocodb/nocodb/blob/2026.09.1/packages/nocodb/src/mcp/mcp.service.ts)：行80–86服务版本字面量1.0.0、注册包装器；行228–259、271–295查询默认50/page1并限制有效页大小、输出page_size；行698–715写复用DataV3Service并返回字符串错误。只适用于该源码tag，不代表当前托管全量实现。
- 实际定义listTools.category列32类，callTool按发现schema验证；常驻适配器只有TS声明，动态返回原始inputSchema+annotations。未发现outputSchema，不补造。
- 实际定义upsertRecords最多100项、1–3业务键；updateRecordsByCondition必须条件、无100项限制、只返回数量；getWorkflow整图替换last-write-wins；updateDocument提供可选version、warnings；link/unlink逐记录结果。
- getFieldOptionsSchema/getWidgetConfigSchema/getInterfacePageConfigSchema提供配置schema；widget snake_case、interface camelCase；不能用相近工具名推定相同配置。
- 只读实测list表→schema→Status投影两页各2→count4；出现多张同名表，名称不能作ID。没有权限负测或写/删除/节点测试。

## 冲突与不应固化的结论
服务指南automation.md称validateWorkflowNode真实执行；实际定义及官网称模拟检查。该工具readOnlyHint=false，会存测试状态；本轮未运行。需对实际部署核验，不能把测试名称当只读，也不能把多数证据当行为证明。
隐藏工具可能因scope/allowlist/plan而不可见；203不是全产品总数。官方授权/配置/恢复语义不能直接移植ABS。更新时重新获取定义/stamp/scope、核源码tag与应用版本、做diff，保留冲突历史。

## 推导与内部建议（不是官方事实）
领域原子读写+任务辅助+按需配置schema降低猜测与上下文成本，但增加往返；整量覆盖和不统一错误增加生产风险。内部使用共享能力服务，按核心任务精简对Agent工具，权限/幂等/并发/审计由服务端保证，Skill只指导行为。
'''
(skill/'references/official-tool-design.md').write_text(official)
plan=json.loads((R/'contracts/plan_build.json').read_text())
run=json.loads((R/'contracts/run_workflow.json').read_text())
example='''# ABS完整应用构建示例
日期2026-10-12。用户本轮确认：ABS同系统且规则有效；首版需应用/多表关联/可执行工作流/仪表盘及对象查询分析问答。历史事实原始索引：experiments/base-agent-product-lab/docs/01-discovery/FACTS.md，F02/F03/F07/F11/F19/F25/F30/F31；这是产品规则依据，未经代码核验。
以下工具/ID/结果为建议契约与合成示例，不是官方同名工具，不是已运行成功。不具备内部仓库/API，接线需研发定位。

## 用户需求
“创建项目和任务管理应用；任务关联项目，点击完成按钮将任务设为完成；显示任务总数看板。”
## 工具集合及优先级
get_context→plan_build→展示方案并确认固定revision/hash（现有规则）→execute_plan→get_operation→run_workflow→get_operation；信息问答使用resolve_object/describe_object，数据分析用query_records/aggregate_records。共9P0；普通编辑/同步P1；破坏性结构变更P2；公开/权限管理暂不建设。

## 完整构建输入
```json
'''+json.dumps(plan['callExample'],ensure_ascii=False,indent=2)+'''
```
按钮声明由编译器生成Button字段、流程监听以及字段绑定；所有业务key是局部符号，后端ID由执行收据映射。多表先创建再关联；工作流静态校验/隔离效果校验后按用户已确认enabled发布；看板单表组件数据与12列布局校验。用户确认覆盖发布，不覆盖自动实跑。

## 实跑输入
```json
'''+json.dumps(run['callExample'],ensure_ascii=False,indent=2)+'''
```
运行身份由平台配置，非模型参数。触发者有表/按钮访问可触发；非owner/admin不能读流程定义。trigger_ref只从可信按钮元数据发现，不能猜。服务端校验已发布版本、绑定、运行账号白名单，返回run operation。

## 执行/恢复与验收
- execute_plan提交前验证授权hash、角色、capability/schema版本，权限初始化完成前应用不可见。
- 断在关联步骤时作业partial，已成功表不重复建；同key查收据恢复，不能重新创建全应用。
- 工作流运行响应丢失时先get_operation；不能换key再点击。查看结果需权限裁剪。
- 验收用隔离应用：2表关系正确、Button双侧绑定、发布版本一致、一次实际触发只改目标任务、执行日志actor/runtime_actor正确、看板count等于参考数据、不越界不重叠。后台作业成功还需UI/数据回读。
- 如果内部没有发布/执行接口，该核心任务是实现阻塞；不能以草稿保存替代“工作流可执行”。

## 实施卡
读取[上游commit与二开diff][应用/表/字段API][Bots schema和发布触发][图表schema][权限初始化/运行账号策略]。
在[能力服务待定位]实现计划编译/执行/receipt；[Bots适配器待定位]实现图转换、按钮绑定、运行；[图表适配器待定位]实现布局/指标。未定位不得虚构路径。
证据必须包含代码commit/行号、契约验证、两租户/角色负测、响应丢失/重放/部分失败、领域回读、UI验收与清理。示例作为需求样本，不作为实施证明。
'''
(skill/'examples/abs-full-build.md').write_text(example)
print('Created self-contained references and full task example.')
