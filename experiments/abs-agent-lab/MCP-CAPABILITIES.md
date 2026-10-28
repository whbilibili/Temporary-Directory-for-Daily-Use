# NocoDB 云端 MCP 连接与能力核验

核验日期：2026-10-10。此文不含连接密钥。

## 已完成

- 将用户提供的 HTTP MCP 配置加入本机 Codex 配置，保留原配置并创建受保护备份。
- TOML 解析校验通过。
- 对云端 Endpoint 完成 initialize、notifications/initialized、tools/list。
- 服务：NocoDB MCP Server 1.0.0；协商协议：2024-11-05。
- 初始工具清单为 73 个；whoami 返回的连接授权工具名为 199 个。
- 调用只读 listTools，确认表、字段、视图、仪表盘、工作流与工作流节点的工具定义。
- 连接覆盖一个 Base，实际权限仍是连接授权与账号角色的交集。
- 没有执行创建、修改、删除、发布或向官方提交反馈。

## 能力矩阵

| 领域 | 已发现工具示例 | 验证程度 |
|---|---|---|
| 应用/Base | listBases、getBase、getBaseSchema | 工具清单存在 |
| 表 | createTable、updateTable、deleteTable | 按需工具定义返回成功 |
| 字段 | createField、updateField、deleteField | 按需工具定义返回成功 |
| 视图 | createView、updateView、deleteView | 按需工具定义返回成功 |
| 数据 | queryRecords、createRecords、updateRecords、deleteRecords、linkRecords | 工具清单存在 |
| 分析 | aggregate、groupByRecords、countRecords | 工具清单存在 |
| 仪表盘 | createDashboard、createWidget；getWidgetConfigSchema、getWidgetData | 写工具定义返回成功；未实际创建 |
| 工作流 | createWorkflow、updateWorkflow、publishWorkflow | 写工具定义返回成功；未实际创建/发布 |
| 工作流节点 | addWorkflowNode、connectWorkflowNodes、validateWorkflowNode | 按需工具定义返回成功 |
| 操作说明 | generateSkillGuide、getWorkflowAuthoringInstructions | 工具清单存在 |

## 解释与限制

73 是首次暴露的工具数量，不是完整业务能力数量。其他工具通过 listTools(category) 获取定义，再由 callTool(name, arguments) 调用。199 个授权工具名不意味着每个操作都已执行验证，也不证明所有资源/套餐允许实际写入。

一次工具发现发生 TLS 断连；重试后成功。这是单次观测，不足以推断故障率，但后续工具层需要分类处理网络错误。读取可有限重试；写入超时需要先核验对象状态。

当前聊天的工具集合不会因为写入配置自动更新。本次使用独立协议探针完成核验；需要 Codex 重载 MCP 配置后检查连接，必要时重启应用或开启新会话。

## 下一步

先只读读取实验 Base 的结构，确认可用字段类型和视图类型；再在用户允许的实验对象中实测创建表格、仪表盘组件与工作流草稿。每项检查最终对象与数据，不以工具存在或返回成功文字作为端到端成功。

探针 `probe_mcp.py` 仅做协议初始化、身份/权限与工具发现，读取 `.local/nocodb-mcp.toml` 中的本地凭据；原始结果留在被忽略的 `.local/` 下，不入库。
