# 官方研究快照与版本边界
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
