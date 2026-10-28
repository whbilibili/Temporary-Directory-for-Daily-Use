# 被评测方案快照
版本：design-18-v1；日期2026-10-12。来源为本聊天上一轮18工具建议；它是概述，不是实现规格。本文件冻结评测输入，不修改之前10工具的详细方案。只有query_records有参考包装代码，所有后端均未实现。

| 工具 | 已承诺职责 |
|---|---|
| get_context | 当前空间/应用/表和身份范围 |
| get_capabilities | 支持的字段/视图/节点/图表及限制 |
| search_objects | 名称定位与同名消歧 |
| get_object | 对象结构、配置与版本 |
| query_records | 筛选/排序/投影/分页、有界明细 |
| aggregate_records | 确定性计数/求和/分组 |
| create_records | 有界批量创建及业务校验 |
| update_records | 指定记录修改、冲突/重复处理 |
| prepare_application | 完整应用蓝图→可确认计划 |
| execute_plan | 固定已确认计划、幂等/依赖/收据 |
| prepare_structure_change | 已有表/字段/关系/视图的变更计划 |
| save_workflow_draft | 创建/修改草稿及节点校验 |
| publish_workflow | 指定草稿版本发布/启用 |
| run_workflow | 实际触发已发布流程 |
| save_dashboard | 创建/修改看板、指标筛选布局校验 |
| preview_dashboard | 渲染预览与指标样本/问题 |
| get_operation | 进度/逐步结果/回读证据 |
| resume_operation | 收据驱动恢复安全失败步骤 |

上一轮仍没有逐项给出这18项的正式参数/输出Schema及错误码。既有10工具文档、9契约原件不自动升级成18项契约；execute_plan/apply_application/execute_plan、object_ref/table_ref及plan_id/plan_ref等命名存在多个版本。

评测权威：任务目标以用户确认的完整应用/多表关联/可执行流程/看板及对象问答分析为准。测试数据为合成，参考路径允许多个安全实现。业务问答中的教程/跨表分析是需求范围探针，不能擅自当全部已确认核心。
