# ABS 智能助手架构与证据链

## 运行链路

```text
Web / REST API
     |
     v
ABSAgentService
  |-- Planner: 关键决策 -> 版本化计划 + plan_hash
  |-- Confirmation gate: 校验展示 hash 和有效期
  |-- Executor: 按计划执行，不从 Markdown 反解析动作
  |-- Verifier: 元数据、记录数和视图行为验收
  |
  +--> JsonTaskStore: 持久化任务、事件、确认和验收结果
  +--> Platform Adapter
         |-- LocalABSAdapter: 当前可运行的持久化模拟平台
         |-- NocoDBMCPProbe: 真实平台只读能力快照
         |-- NocoDBWriteCanary: 隔离 Base 的受控单表新建与回读
         +-- NocoDBApplicationBuilder: 已确认计划的真实应用创建与验收
```

## 产品判断

- 用户确认的对象是业务方案和计划 Hash，不是一段可被模型任意解释的文本。
- 执行器只读已确认的结构化计划；任何语义变化都应产生新版本并使旧确认失效。
- 平台写入和验收分层：接口成功、元数据一致、业务行为正确是三个不同结论。
- 程序准确性 PASS 不等于业务方案已被用户接受；人工质量审阅保持 PENDING。
- 本地模拟器与真实适配器使用同一计划和验收语义，但它的通过数据不能推广成 ABS 生产效果。

## 当前幂等机制

本地适配器将 `task_id + plan_hash + action + target_ref` 作为操作账本键。相同键再次执行时复用已存结果，不重复创建资源。保存采用同目录临时文件 + `os.replace`，降低进程中断造成半写文件的风险。

它尚不等于多进程/多实例安全的分布式幂等服务。云端横向扩容前，需将任务状态、操作账本和锁迁移到具有事务和唯一约束的共享数据库。

## 可核验证据

| 证据 | 当前产物 | 结论边界 |
| --- | --- | --- |
| 规划证据 | 任务 JSON 中的 `plan`、`plan_version`、`plan_hash` | 证明方案可复现，不证明已写平台 |
| 确认证据 | `confirmation_id`、确认人、时间与有效期 | 本地演示门禁，尚非企业可信身份 |
| 执行证据 | `platform.json` 操作账本和 `resource_map` | 只证明本地模拟写入 |
| 验收证据 | `acceptance` 中的 metadata / behavior / execution_accuracy | 只对当前样例和模拟适配器有效 |
| 测试证据 | `tests/test_workflow.py` 及 pytest 输出 | 不代表真实平台、用户或长期稳定性 |
| NocoDB 只读证据 | `evidence/nocodb-probe-2026-10-28.json` | 证明当次身份/Base/表结构可读；原始标识已哈希 |
| NocoDB 写入证据 | `evidence/nocodb-write-canary-2026-10-28.json` | 证明隔离测试 Base 当次新表与 3 条合成记录创建、回读通过；不代表生产上线 |
| 真实应用详细规划 | `evidence/real-application-plan-2026-10-29.md` | 与确认计划 Hash 对应，覆盖范围、模型、步骤、验收和风险 |
| 真实应用执行证据 | `evidence/real-application-execution-2026-10-29.json` | 证明隔离 Base 当次两表、关系、视图与 2+5 合成数据回读通过 |

## 真实写入安全模型

金丝雀写入要求环境变量和 CLI 参数双重启用，同时校验 Base 的完整标题与 `ABS_AGENT_LAB_` 前缀、目标表的 `ABS_AGENT_DEMO_` 前缀。写前将意图写入权限为 `0600` 的本地日志，平台回包后保存实际资源 ID，再回读结构与记录。读请求允许有限重试；写请求只发送一次。建表传输结果未知时状态停在 `UNKNOWN`，不按名称推测资源 ID，也不自动重放。

公开证据只保留资源 ID 摘要；含原始资源 ID 的操作日志位于 `.runtime/`，不用于公开作品集。Web 端不暴露写入入口，只展示已生成的脱敏证据。

