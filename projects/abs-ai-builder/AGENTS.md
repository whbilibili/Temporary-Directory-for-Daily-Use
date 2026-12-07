# ABS AI Builder 工程入口

本目录是独立项目。产品依据为 `docs/REQUIREMENTS.md` 和 `docs/SPEC.md`，实施契约见 `ARCHITECTURE.md`。首版串行执行。

## 上下文加载顺序（Coding Worker 启动时严格遵守）

> 严禁无序全量扫描代码库。按以下优先级顺序加载上下文，找到足够信息后立即停止。

| 优先级 | 文件 | 作用 | 最大行数 |
|--------|------|------|---------|
| 1 | `AGENTS.md`（本文件） | 导航地图，定位其他文件 | ≤100 行 |
| 2 | `ARCHITECTURE.md` | 架构约束全集（含数据层+设计系统约束），红线不得违反 | 无限制 |
| 3 | `docs/SECURITY.md` | 安全红线，P0 零容忍 | 无限制 |
| 4 | `docs/DESIGN.md` | 设计语言约定，视觉实现依据（如有 UI 层） | 无限制 |
| 5 | `docs/caveats.md` | 已知陷阱，避免重蹈覆辙 | 无限制 |
| 6 | `docs/exec-plans/feature-list.json` | 全局索引或完整清单（取决于模式） | 单体无限制 / 模块化≤200行 |
| 6.1 | `docs/exec-plans/modules/[module].json` 当前 Task 的 `contracts` | 模块级任务契约（仅模块化模式） | 按需 |
| 7 | `docs/exec-plans/active/[task_id]/plan.md` | 并行工作区执行计划（仅并行模式下存在） | 按需 |
| 8 | `metadata.files_affected` 列出的具体文件 | 最后才读源码 | 按需 |

**规则**：优先级 1-4 能定位所有信息时，不主动读取优先级 8 的源码文件。每多读一个无关文件 = 给本次 Session 增加一份幻觉风险。

## 文档索引

| 文件 | 职责 | 读取及维护 |
| --- | --- | --- |
| `AGENTS.md` | 工程入口 | 启动必读；Worker 更新导航 |
| `ARCHITECTURE.md` | API、数据、运行和设计约束 | 启动必读；随架构决策更新 |
| `PLANS.md` | 里程碑和验收门槛 | 规划读取；里程碑更新 |
| `README.md` | 本机启动、配置与验证 | 开发和验收时读取 |
| `docs/REQUIREMENTS.md` | 原始需求 | 按需读取；保留原文 |
| `docs/SPEC.md` | 产品与验收规格 | 按任务引用读取；规格评审后更新变更 |
| `docs/SECURITY.md` | 身份、外部写入与凭证约束 | 启动必读；随安全决策更新 |
| `docs/DESIGN.md` | 工作台设计与视觉验收 | UI 任务必读；设计变更更新 |
| `docs/caveats.md` | 实测陷阱 | 按需读；发现后追加 |
| `docs/QUALITY_SCORE.md` | 质量检查记录 | 验证和发布读取；按证据填充 |
| `docs/RELIABILITY.md` | 恢复目标及演练记录 | 运行任务读取；按证据填充 |
| `docs/PRODUCT_SENSE.md` | 产品判断和用户价值 | 产品决策读取；按反馈填充 |
| `docs/design-docs/index.md` | 设计文档索引 | 按需读写 |
| `docs/product-specs/index.md` | 产品需求和规格索引 | 按需读写 |
| `docs/generated/` | 将来的自动生成契约产物 | 按需读取；由生成命令写入 |
| `docs/references/` | 外部资料与脱敏验证报告 | 按需读写 |
| `docs/CHANGELOG/` | 决策和迭代记录 | 收尾按需读写 |
| `docs/exec-plans/feature-list.json` | 完整任务和验收契约 | 读取本 Task 与直接依赖；Worker 更新状态 |
| `docs/exec-plans/progress.txt` | 交接和 Dead Ends | 启动和结束必读；上限 200 行 |
| `docs/exec-plans/issues.json` | 全局缺陷池 | 排期与修复按需读写 |
| `docs/exec-plans/tech-debt-tracker.md` | 技术债 | 按需读取；发现后登记 |
| `docs/exec-plans/active/` | 并行工作区占位 | 串行阶段空置 |
| `docs/exec-plans/completed/` | 已归档迭代 | 收尾按需读写 |
| `init.sh` | 项目工具链、临时 SQLite 与离线验证 | 验证入口；按工具链变更维护 |

## 启动工作流

1. 读取交接的 `[Current Focus]`、`[Blockers & Solutions]` 和 `[Dead Ends]`。
2. 按加载顺序读取当前任务、已完成依赖和对应需求条目。
3. 检查任务文件的工作区状态，运行 `bash ./init.sh --skip-test` 核对可用环境。
4. 将选定任务标为 `in_progress`，按该任务 API、数据、UI 契约实施。
5. 运行任务验证、登记结果并更新任务和交接。真实写入须由授权操作者在 Web 确认版本和目标。

## 完成定义与验证

- [ ] 自动检查使用任务的 `verification.auto`。前端 TypeScript 编译通过，相关 pytest 与 Vitest 用例通过。骨架完成前，缺失的检查明确记录。
- [ ] 数据层使用 `verification.data` 及 `bash ./init.sh --skip-test` 在临时 SQLite 执行迁移、Schema 一致性和外键检查。
- [ ] API 端点通过所属路由的鉴权、数据写入和回读验证，覆盖过期版本与重复请求等任务约束。
- [ ] 涉及 UI 的变更结合 `verification.visual` 在实际页面检查 375px 与桌面、键盘、错误和加载反馈。
- [ ] 真实环境以明确授权的测试实例和实测证据验收。只读探测命令为 `(cd backend && uv run --locked pytest -q -m nocodb_live)`，A–E 按 Spec 的浏览器操作验收。

## 会话收尾

- 更新任务状态、验证证据、阻塞和下一条可执行命令。将超出本次范围的缺陷或债务登记到对应索引。
- 更新 `progress.txt` 并保留最近三条关键决定。新规范文档同步更新本入口。
- 核对凭证、个人数据和平台响应的可见性。提交前确认任务范围及实际运行过的检查。
