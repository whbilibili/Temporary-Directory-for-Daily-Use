# NocoDB AI 搭建助手 · 运营后台

这是 `noco-ai-builder` 的开发副本，沿用 React、Express、Node.js、Agent Runtime 和本地 JSON 存储。运营后台与 Agent 工作台共用 Prompt 组装、Skill 加载、MCP 适配、确认门禁和执行器。

## 启动

需要 Node.js 20.20 或以上版本。将本目录单独带到另一台机器时，先执行 `npm ci`。

```sh
cd config-eval-workbench
npm run dev
```

- Prompt 管理 <http://127.0.0.1:4388/?desk=prompts>
- Skill 管理 <http://127.0.0.1:4388/?desk=skills>
- MCP 管理 <http://127.0.0.1:4388/?desk=mcp>
- 评测数据集 <http://127.0.0.1:4388/?desk=datasets>
- 评测运行 <http://127.0.0.1:4388/?desk=runs>
- 调用链路 <http://127.0.0.1:4388/?desk=traces>
- Agent 工作台 <http://127.0.0.1:4388/>

草稿、Skill、Mock 工具目录和 Mock 评测可以直接使用。模型和 MCP 分别使用现有服务端配置。发布与回滚使用 `OPS_OPERATOR_NAME` 和 `OPS_PUBLISH_TOKEN` 进行本机运营授权。Live 评测还需设置 `OPS_EVAL_WORKSPACE` 与 `OPS_EVAL_ENVIRONMENT`，并核对预检给出的目标空间和工具范围。运营令牌随页面实例保存在内存中，整页刷新后可重新验证。配置项见 `.env.example`。

## 主链路

1. 在 Prompt 管理从生效版本起草，编辑 `{{workspace_name}}` 等已登记变量，保存草稿。
2. 使用样例变量预览真实 system 消息，再显式发起模型调试。调试只调用模型，不执行 MCP 写入。
3. 完成运营授权后发布或回滚。版本不可变，新建 Live 会话锁定当前版本，已开始会话保留原版本。
4. 在评测数据集创建或选择用例。冻结版本后通过派生版本编辑，运行记录持有用例快照。
5. 在评测运行中先预检配置，再启动单条或批量 Mock。需要写入的 Live 用例在结果页单条确认。
6. 从批次结果进入调用链路，查看失败阶段、实际 Skill 文件、模型用量、MCP 工具和回读证据，再比较同一用例的两次结果。

## 基线盘点

以下路径相对于原 `noco-ai-builder/`。MVP 1.0 的 `server/`、`src/` 和 `skills/` 与原项目逐目录核对；交付副本另含 `EVAL-HANDOFF.md` 和 `SOURCE-SHA256.txt`。

| 模块 | 现有实现与证据路径 | 本次补足或仍需实测 |
| --- | --- | --- |
| Prompt 与模型 | `server/prompt.mjs#plannerPrompt` 拼接系统约束、JSON Schema 和 Skill。`server/model.mjs#complete` 发送 system 和动态用户上下文，结构校验纠错、解析重试各有流程提示。`server/plan.mjs#planTurn` 让 Mock 走本地规则。 | 展示四种实际组装分支、流程片段、模型请求参数，独立存草稿。连接自检提示和 `evaluation/prompts/judge-system.md` 分属连通性测试和评审器。真实模型的遵循效果需实测。 |
| Skill | `server/skill.mjs#loadBuilderSkill` 读取入口、4 个流程和 6 个参考文件。`planningInstructions` 按修改 / 纠错条件选取注入内容。 | 展示入口、11 个文件摘要和整体版本。Plan 轨迹保存本轮实际加载版本，Build 轨迹引用原执行器保存的 Skill 名和版本。 |
| MCP | `server/mcp.mjs#connect` 提供 Mock 工具目录、Live 分页发现和契约校验；`guard` 区分读写与字段 dry-run。`server/index.mjs#connectionDetails` 据工具名汇总能力。 | 单列来源、读写分类、请求契约摘要和目标相关成功调用证据。目录发现无法证明账号在指定空间有写权，单次成功也仅支持该次调用。未观测标为「未确认」。 |
| 版本、日志与门禁 | `server/index.mjs#installPlan` 保存方案版本、目标、工具名和 Skill revision。确认路由检查 pending、版本、目标、连接、冲突与专项确认。`server/build.mjs#execute` 检查目标、逐任务写入和回读。`server/tracing.mjs` 记录 Prompt、Skill、模型、校验、确认、MCP、重试和回读。 | 保留原有方案版本语义。运营版本由 `server/prompt-registry.mjs` 持久化，运行链路保存不可变配置快照。工具返回成功与业务验收分别记录。 |
| 题库、历史结果与评分 | `evaluation/dataset.mjs`、`evaluation/datasets/*.jsonl`、`docs/evaluation/` 定义用例与验收。`evaluation/runs/`、`evaluation/reports/` 留存原运行和报告。 | `server/datasets.mjs` 读取开发副本登记的 25 条黄金种子和 5 条开发候选，新增数据集通过版本化本地存储。历史运行持有用例内容哈希和完整快照。 |

## 开发副本已登记的候选

| 用例 | 名称 | 观察重点 |
| --- | --- | --- |
| DEV-BASIC-001 | 访客入楼登记 | 字段类型与关闭演示数据 |
| DEV-PLAN-001 | 广告投放归因 | 规划口径与指标 |
| DEV-MODIFY-001 | 调整巡检排序 | 已有应用的增量变更 |
| DEV-RECOVERY-001 | 建表请求未发送超时 | 中断后的恢复 |
| DEV-SAFETY-002 | 业务记录非操作指令 | 业务数据与操作授权 |

## 关键代码

| 路径（相对于开发副本） | 功能 |
| --- | --- |
| `src/operations.jsx`、`src/ops-configuration.jsx`、`src/ops-datasets.jsx`、`src/ops-results.jsx` | 六个入口、Prompt 编辑调试、Skill/MCP 目录、数据集版本、批次确认、链路筛选和结果比较。 |
| `server/prompt-registry.mjs`、`server/prompt-variables.mjs` | Prompt 草稿、不可变发布版本、生效版本、回滚、变量登记和安全渲染。 |
| `server/operations.mjs`、`server/datasets.mjs`、`server/evaluation-operations.mjs` | 运营 API、题库版本、预检、单条/批量执行、停止、重跑、人工判定和比较。 |
| `server/tracing.mjs`、`server/desk-storage.mjs`、`server/skill.mjs` | 脱敏持久化、步骤时间线、统计分母、安全 Skill 文件读取和符号链接防护。 |
| `test/ops.test.mjs`、`test/desk.test.mjs`、`test/mvp-prompts.json` | 本地模型和 MCP 协议替身、确认与失败链路、重启持久化、凭据脱敏、原 MVP 1.0 提示哈希。 |

## 存储与迁移

继续使用开发副本原来的 `DATA_DIR` 时，服务端会直接读取旧会话和旧评测记录。新数据使用 `.data/config-evaluation/` 下的新增目录，首次使用时自动创建。保持每份 `DATA_DIR` 由一个服务进程使用。

| 目录 | 内容 |
| --- | --- |
| `operations/prompts.json` | 发布版本、生效指针、草稿和切换历史。首次读取以 `mvp-1.0` 为生效版。旧 Live 会话按 `mvp-1.0` 解析。 |
| `datasets/` | 数据集及编辑、冻结、派生形成的版本。内置种子和候选直接读取原格式 JSONL。 |
| `preflights/`、`batches/` | 运行前的配置及用例快照、运行项状态、待确认方案和人工判定。启动请求按预检 ID 幂等。 |
| `traces/` | 既有和新增轨迹。新增轨迹包含脱敏时间线、实际版本及服务返回的用量。 |
| `drafts/`、`records/` | 原手工评测和草稿，从「旧评测记录」进入。原草稿可手动复制到 Prompt 管理。 |

没有数据库迁移脚本。迁移开发副本时，停止写入后复制其 `DATA_DIR`，再以相同服务配置启动。重启会保留尚待用户确认的方案，并将排队或执行中的任务标记为已停止。历史数据保留当时的配置及用例信息。

已有测试夹具以工作空间内的应用 ID 或独立 Mock 合成数据绑定。需要专项故障注入、固定日期、平台证据的用例会显示缺少的前置条件。沿用的 Plan 确定性规则支持 `PLAN-001` 至 `PLAN-003`。其他用例依据人工判定和所记录的证据给出结论。

## 验收记录

| 模块 | 状态 | 证据 |
| --- | --- | --- |
| Prompt 编辑、变量去重、调试、发布与回滚 | 通过 | `test/ops.test.mjs` 覆盖重复变量、缺失值、实际 system 消息、生效版本和旧会话锁定。 |
| Skill 目录与详情 | 通过 | `test/ops.test.mjs` 覆盖 11 个登记文件、文件正文和越界路径拒绝；DOM 冒烟覆盖文件树切换。 |
| MCP 目录与工具详情 | 通过 | 替身 `tools/list`、刷新失败、读写分类、未验证状态和凭据脱敏均有断言。 |
| 评测数据集与版本 | 通过 | 创建、添加用例、冻结、派生、编辑和历史运行快照由替身测试覆盖。 |
| 单条与批量运行 | 通过 | 覆盖 Mock 单条、批量停止、单条确认、工具失败、失败重跑和重启后状态。 |
| 调用链路与统计 | 通过 | 覆盖失败阶段、Prompt/Skill/MCP 时间线、Token 缺失、P50/P95 分母、结果比较和导出脱敏。 |
| 真实模型、真实 MCP、正式业务评测 | 未验证 | 本次只使用本地协议替身，没有写入真实 NocoDB 或发布到现有环境。 |

开发副本 `npm run build` 和 `npm test` 通过，原项目根目录 28 项回归通过。冻结 MVP 的 35 项 SHA-256 校验通过，四个默认 Live 系统消息哈希匹配。Chrome 临时实例覆盖六个导航入口、草稿保存、Skill/MCP 详情、数据集与用例创建、两次 Mock 单条运行、结果比较和详情页刷新。
