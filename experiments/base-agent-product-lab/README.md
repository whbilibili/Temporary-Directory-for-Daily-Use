# ABS AI Agent 求职与实战工作台

当前目标：复盘参与过的 ABS 平台智能助手，快速形成可投递的项目材料，再通过本地最小闭环补充产品、Agent 与评测能力。
更新：2026-10-13。基础 Agent 运行时已启动并接入真实模型；PRD 草案、完整业务 Demo、评测和简历终稿仍待推进。

## 从这里开始
1. [当前状态](docs/00-project/STATUS.md)与[下一步](tasks/active.md)。
2. [事实与证据](docs/01-discovery/FACTS.md)与[待确认问题](docs/01-discovery/OPEN-QUESTIONS.md)。
3. [求职推进计划](docs/00-project/PLAN.md)。
4. [PRD V1.0可评审草案](docs/03-product/PRD.md)与[Demo候选范围](docs/02-initiation/DEMO-SCOPE.md)。
5. [产物索引](docs/INDEX.md)与[新会话接续](prompts/continue-project.md)。

## 工作台怎样使用
后续讨论就在这里继续：新增事实、方案、任务与验证证据落到对应文件；新聊天先读入口和状态即可接续。
`bash scripts/init.sh` 从任何目录执行该脚本可检查工作台文档；根目录 `bash init.sh --skip-test` 进一步检查工程 harness、锁定依赖和编译状态。两者都不启动服务、不调用模型、不连接 NocoDB。

保留 experiments/base-agent-product-lab：已有目录适合原型与求职实战，暂无必要搬迁或重建。
原背景与七阶段路线保留为历史资料；当前求职路线见 PLAN.md，不能把情境推演读作已发生的履历。

## 存放地图
- docs/00-project/：计划、状态、历史计划。
- docs/01-discovery/：事实、问题、背景与后续调研。
- docs/02-initiation/、03-product/、04-engineering/：范围、PRD、接口与架构。
- docs/05-evaluation/、evals/：评测设计、用例与实测结果。
- docs/07-career/：个人贡献、简历表达、面试和岗位匹配材料。
- references/：原始交接快照、官方harness参考；原技术资料只索引，不推定为ABS实现。
- tasks/、sessions/、docs/decisions/：任务、交接与取舍。
- app/、data/、prototypes/、assets/：后续代码、合成数据、原型和演示。

规则入口：[AGENTS.md](AGENTS.md)。本工作台借鉴官方实践并做产品求职适配，不是官方完整模板或已实现的Agent运行时。

## 本地 Agent 已启动

访问 http://127.0.0.1:3100 ，操作与边界见 [应用说明](app/agent-runtime/README.md)。当前模型为 deepseek-flash，支持流式、有限工具循环与合成商机只读统计。实施计划见 [本轮计划](docs/plans/2026-10-13-agent-runtime.md)。这不是原 ABS 生产实现，也不是已完成的 Prototype Factory Skill。
