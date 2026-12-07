# NocoDB 运行适配

本工作台使用 NocoDB MCP。ABS 的空间、应用分别对应 NocoDB workspace、base。原 Skill 提供业务规划、建模、执行、验证与恢复的做法。资源能力、参数、工具调用与写入授权以工作台的方案规范、探测到的 MCP 工具和用户确认记录为准。

当前工作台没有 ABS 模板搜索服务。使用应用设计参考里的业务模型作为参考；需要其他设计时依据用户需求自主规划。不要假设找到外部模板或虚构工具。

## Plan

工作台通过 listBases 取得当前工作空间的应用名称，并将它们放入 existingApplicationNames。生成新应用计划时，plan.name 使用用户意图中的候选原名，工作台负责校验同名情况并给出可用名称。用户明确新建时继续生成完整方案。若用户想在已有应用中操作，应取得明确目标，避免仅凭候选名称切换应用。

plan.tables 的每个元素内嵌 fields、views 和 records。表间关联位于 plan.relations，仪表盘位于 plan.dashboards。单表形状如下，正式方案按要求补齐记录和业务配置。

```json
{"key":"clients","title":"客户","description":"维护业务客户","fields":[{"key":"name","title":"客户名称","type":"SingleLineText"},{"key":"status","title":"状态","type":"SingleSelect","choices":["待联系","已联系"]}],"views":[{"key":"all","title":"全部客户","type":"grid"},{"key":"board","title":"状态看板","type":"kanban","field":"status"}],"records":[{"key":"r1","values":{"name":"青禾示例客户","status":"待联系"}}]}
```

- 新建应用时按业务需求规划核心业务表，通常为 3–5 张。简单业务可少一些。表、字段、视图、关联和记录各自使用稳定的 ASCII key。每张表的首字段使用 SingleLineText，标题说明真实的显示内容。枚举字段给出可用选项，公式以 {字段标题} 引用基础字段，Lookup 和 Rollup 使用关系和源字段的逻辑 key。
- 新表默认规划一个查看全部记录的主 Grid。若方案需要为它命名或排序，在 views 中声明它，先列主 Grid，再列独立的筛选视图。有独立筛选或明确业务用途时可新增 Grid。NocoDB 的 list 类型用于层级关系。修改已有应用时读取真实视图，优先复用或通过 updateView 更新适用的既有视图。
- 新建应用默认给每张业务表安排 5–10 条模拟记录。扩展已有应用时按用户要求决定是否生成。用户明确不要模拟数据时，设置 generateSamples=false，records 和 links 留空，继续规划视图及仪表盘。records.values 使用字段 key，日期使用 YYYY-MM-DD，模拟邮箱和网址使用 example.com、example.org 或 example.net，模拟电话使用 +1-202-555-0100 至 +1-202-555-0199 或留空，计算字段由系统计算。关联用 from/to 表 key、mo/om/mm/oo 及逻辑记录 key。CRM 示例需要联系人→客户、商机→客户、跟进记录→商机或客户三条多对一关联，启用模拟数据时要有对应记录关联。
- 看板使用单选字段，日历使用 Date 或 DateTime。仪表盘组件使用表 key、指标字段 field、分组字段 group 和 count/sum/avg/min/max 聚合。指定已筛选视图作为数据源时用 view key。图表统计含义与数据源、维度和聚合规则一致。
- 新建方案使用空的 changes 数组，仪表盘省略 targetId。修订同一待确认方案时输出完整版本，保留未受影响的配置及 key。可选属性缺省时省略。规划基于当前工作空间和应用快照，资源名称应可区分，重要设计假设记录在 assumptions。

## Modify

- 预览已有应用的最新结构，核对用户的操作目标。tables、relations 和 dashboards 表示新增设计。给已有仪表盘添加组件时用真实 title 和 targetId，仅列新增组件。变更已有资源使用 changes，table 为已有表的逻辑 key，resourceId 使用真实资源 ID，payload 不携带 baseId、tableId 或 workspaceId。
- 新增字段的 payload 形状为 {field:{title,type,description,options:{choices:[{title}]}}}。更新字段用相同的 field 结构并保留未变更选项的 ID。修改或删除记录使用已读取的实际记录 ID。
- 权限管理、公开分享、外部自动化和脚本超出此搭建流程的能力。工作台已有的删除、字段类型转换及批量数据变更流程用于用户明确请求的对应改动，以风险说明和专项确认为前置条件。

## Build 与结果验证

- 执行器读取已确认方案和实时 MCP 能力，按资源依赖解析实际 ID。工具被禁用或发现套餐限制时，记录受影响的任务并保留可用的预览。
- 新建表的主 Grid 通过 listViews 定位真实 ID。名称需要调整时通过 updateView 在同一 ID 上变更。后续排序和使用该视图的组件复用此 ID。只在归属明确时才修改，遇到歧义或冲突时报告实际情况。
- 通过真实资源回读验证配置。视图目录不包含所需选项时读视图详情。对隐式创建的默认 Grid 验证 ID 和配置是否对应已确认方案，避免重复创建全量 Grid。无法验证、失败和部分完成按实际任务状态交付。
- 修复和重试复查已经发生的写入，保留成功资源和任务映射。计划和目标受既有用户确认约束。
