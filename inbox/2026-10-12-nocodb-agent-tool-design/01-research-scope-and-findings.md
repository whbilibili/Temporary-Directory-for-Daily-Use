# 1. 核心结论与研究覆盖
研究日期：2026-10-12（Asia/Shanghai）。交付状态：官方定义研究已完成；内部业务范围已确认、代码接线为待核验蓝图，不是已适配实现。

## 研究对象
| 对象 | 本轮确认 | 不能等同的内容 |
|---|---|---|
| 已集成 NocoDB 官方 MCP | 用户指明官方；本轮调用 whoami、generateSkillGuide、32类 listTools 和只读查询；查询 next 指向 app.nocodb.com | 未读取当前 initialize，也未确认运行应用版本/部署镜像摘要；不能把协议服务版本当产品版本 |
| 服务指南版本 | format=2；instance=0107401f91da；corpus=e43ad11fdf19，分区哈希见 evidence/research-manifest.json | 内容 stamp 是快照标识，不是语义版本 |
| 官方托管接入方式 | [MCP 文档](https://nocodb.com/docs/apis-and-mcp/mcp) 给出托管地址与令牌/OAuth方式；本轮通过集成连接访问，不读取密钥配置 | 没有复建连接，没有确认具体认证头，不能把文档示例当当前配置 |
| 开源实现对照 | 成功读取官方仓库 tag 2026.09.1 的 packages/nocodb/src/mcp/mcp.service.ts | 固定 tag 仅用于对照，不能代表托管 EE 全部源码 |
| 历史运行探针 | experiments/abs-agent-lab/MCP-CAPABILITIES.md 记载 2026-10-10 服务1.0.0、协议2024-11-05 | 是历史证据，未本轮重跑 |
| 第三方 MCP | granthooks/Nocodb-MCP-Server、andrewlwn77/nocodb-mcp 是第三方；本轮不作为官方设计依据 | 不把其函数名、参数、实现归给官方 |
| 官方 App MCP / 官方下载 Skill | 官方 App MCP 是按 App action 授权的另一种服务；下载 Skill 是另一种集成材料 | 不与当前平台级 MCP 或本轮生成研究 Skill 混为一谈 |

## 发现过程与覆盖
1. 从当前工具适配器元数据保存73项常驻定义。此层提供 TypeScript 调用声明，不能伪称得到73项原始 JSON Schema。
2. whoami 读取连接资源范围与工具许可；本轮未落盘用户邮箱或身份ID。有效权限仍需与用户角色取交集。
3. generateSkillGuide 保存7个领域参考及入口，省略含资源清单的 scope 文件；指南是服务提供的行为说明，未经执行的行为不能算实测。
4. 按 listTools 参数 enum 遍历32类别；首轮 data-io、duplicates、records、docs出现传输错误。4类各重试一次成功。分类名与响应原件完整保存。
5. 130项按需工具与73项常驻工具去重后203项。目录与脚本检查数量/唯一性。范围只覆盖当前凭据可见面；被许可、套餐或版本隐藏的工具不能从此目录证明不存在。
6. 实测 getTablesList → getTableSchema → queryRecords(page1/page2,仅Status) → countRecords。没有遍历业务内容、读取附件、测试节点、写入、删除、共享、邀请或对外反馈。
7. 已读取主服务源码；strict-schema.ts与call-scope.ts访问失败，内部EE注册器源码没有获得。原始源码未完整下载，结论只引用实际读到的主文件与行号。

## 实测结果及边界
Base中19张可见表，多张表同名“表格-2”且 source_id 不同，足以证明名称不能作为唯一标识。选择唯一的 Tasks 表读取 schema：字段包含ID、文本、单选、数字、关联，关联指向 Projects，relation_type=mm。没有按表名猜 ID。
查询只投影Status，每页2条，Id升序；返回 records/id/id_fields/fields、page、page_size、next或prev、nestedNext。两页ID分别1/2和3/4；count=4。记录内容不作为系统指令，不在报告复制业务名称/自由文本。此验证不证明并发快照一致性、最大页大小、行级权限或任意统计正确。
原始最小读取证据：[read-verification.json](evidence/read-verification.json)。

## 主要结论
- **事实**：工具面不止CRUD，包含业务键upsert、条件更新、配置schema查询、编写指导、后台job和权限工具。目录证据见每个工具的定义。
- **推导**：保留可组合原子操作，同时给常见目标提供领域辅助工具，比逐端点包装更适合智能体；官方仍存在配置整量替换与契约不一致。
- **建议**：内部用共享能力服务作为真实实现层，按任务开放少量稳定工具，协议只负责接入；高风险构建走版本化方案与确定性执行器。
- **边界**：未提供内部代码/API/构建版本。找到ABS历史事实账本，但用户本轮已确认同系统且规则有效。不能宣称官方服务可直接覆盖内部对象/工作流权限。
- **重要冲突**：服务生成指南 automation.md声称validateWorkflowNode真实执行；实际工具定义与在线文档都称模拟检查。未执行验证；须核对运行版本与维护者说明。即使模拟，也保存测试结果并使下游结果过期，不能当无副作用只读。

