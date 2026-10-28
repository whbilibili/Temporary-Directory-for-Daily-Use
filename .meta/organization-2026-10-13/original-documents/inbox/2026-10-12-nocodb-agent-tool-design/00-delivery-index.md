# NocoDB官方工具研究与ABS内部工具设计
研究日期：2026-10-12。官方研究与设计交付已完成；生产工具代码尚未实施。

## 核心判断
内部工具先定义共享能力服务，再选择平台函数、Bots工作流节点、CLI或MCP入口。完整应用构建由“蓝图→可评审计划→用户确认→确定性执行→逐步收据/回读”完成；工作流实际运行单独调用，不能把发布称为执行成功。

本轮发现当前连接可见203项工具（73常驻+130按需），遍历32类别；4次传输错误重试成功。官方只读链已实测；没有写/删/发布/邀请/反馈。当前应用版本未确认；固定源码tag2026.09.1仅用于对照。服务指南与validateWorkflowNode定义的行为冲突已保留。

用户已确认首版完整应用搭建、多表关联、可执行工作流、仪表盘及对象信息/数据分析/问答；ABS历史权限规则仍有效。正式P0共9项：get_context、resolve_object、describe_object、query_records、aggregate_records、plan_build、execute_plan、get_operation、run_workflow。共享内部编译/发布/布局函数属于P0实施步骤，不额外增加重复Agent工具。

## 按验收顺序阅读
1. [核心结论与覆盖范围](01-research-scope-and-findings.md)
2. [官方工具目录](02-official-tool-inventory.md)：逐项完整字段在[CSV](official-tool-inventory.csv)与[JSON](official-tool-inventory.json)，共203项；代表链在第3份文档。
3. [官方设计原则、局限及工具链](03-official-design-and-chains.md)：F/I/R区分事实、推导、建议；定义/文档/源码定位。
4. [内部工具清单、优先级与分期](04-internal-tool-system.md)：官方—内部—任务映射及12列清单。
5. [9项P0完整契约与实例](05-p0-contracts.md)：每项[contracts/](contracts/)包含inputSchema/outputSchema、成功/错误/调用例子。内部Options/graph扩展点按真实catalog二级验证；不假装已知公司schema。
6. [生产行为与研发指南](06-production-guidelines.md)：要求、对象、层级、触发、执行、禁止与验证；服务端控制不交给提示词。
7. [可复用Skill入口](skill/nocodb-tool-design/SKILL.md)：references、4类模板与[完整应用示例](skill/nocodb-tool-design/examples/abs-full-build.md)，未安装全局。
8. [待定位项、实施任务及自检](08-open-questions-and-tasks.md)：不再要求用户提供离职后无法访问的资料，转为研发接线任务。

## 证据与验证
[研究manifest](evidence/research-manifest.json)｜[发现原件](evidence/discovery-complete.json)｜[最小只读链](evidence/read-verification.json)｜[服务生成指南](evidence/server-guide/SKILL.md)｜[验证结果](validation-results.json)。不保存连接令牌、用户邮箱或真实自由文本记录。

结构检查通过：203唯一工具、32类别成功、9契约27个正例、5个负例、蓝图引用/布局边界、Skill引用与基本frontmatter。检查器只覆盖示例使用的JSON Schema关键字；完整标准验证器及Skill自带quick_validate因本机缺jsonschema/PyYAML未运行，已写入验证结果。没有内部API/权限/并发/写入实测；这些属于实施验收，不能把文档检查当生产验证。

## 合理身份方案（建议）
浏览器/平台登录会话→后端验证身份→短效主体/空间委托→共享能力服务。模型只收到opaque context_ref；每次调用重新核验会话、对象归属与现有表/应用权限。工作流运行用现有平台服务账号，独立限制运行目标并记录触发者/运行者；不能声称随创建者撤权自动失效。所有入口共用同一控制层。

## 直接交给研发的第一步
按implementation-task模板定位会话/对象/权限初始化/字段关系/Bots发布执行/图表schema与领域API，填真实代码路径/commit。先建立接口与能力矩阵，再实现P0共享handler及编译执行器；无现成API的核心能力作为明确研发缺口，不能退化成任意HTTP/脚本工具。
