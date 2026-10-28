# 最佳实践依据与本地取舍

核实日期：2026-10-16。使用原始官方来源；“最佳实践”表示适用的设计经验，不代表厂商认证或通用性能保证。八阶段 PM 流程与具体门槛为本项目设计。

- O1 [OpenAI · A practical guide to building agents](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)：官方PDF取得并提取正文；采用模型/工具/指引分工、标准化工具、先简单编排、可退出及人工介入。。取得状态：verified_primary_source。
- A1 [Anthropic · Effective harnesses for long-running agents](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)：官方正文取得；采用初始化与增量执行分离、任务进度、可复现验证和交接。。取得状态：verified_primary_source。
- A2 [Anthropic · Building effective agents](https://www.anthropic.com/engineering/building-effective-agents)：官方正文取得；采用简单可组合流程、工具真实反馈与停止条件；文章提示工具生态随时间变化。。取得状态：verified_primary_source。
- A3 [Anthropic · Effective context engineering for AI agents](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)：官方正文取得；采用按需加载、结构化笔记与最小上下文。。取得状态：verified_primary_source。
- I1 [GitHub · Spec Kit](https://github.com/github/spec-kit)：官方仓库正文取得；采用原则、需求、方案、任务及一致性检查的产物链。。取得状态：verified_primary_source。
- O2 [OpenAI Harness Engineering](https://openai.com/index/harness-engineering/)：未取得正文，不作为已核验依据。取得状态：blocked_403。
- O3 [Codex skills documentation](https://developers.openai.com/codex/skills)：发现兼容性需目标客户端新会话验收。取得状态：blocked_403。

## 来源原则到实现的映射

| 依据 | 原则（归纳） | 工作台实现 | 验证 |
| --- | --- | --- | --- |
| O1 | 模型推理、指引约束与工具动作分开；工具契约标准化 | Codex+Skills 处理 PM 推理，CLI/HTTP 统一持久化与验证 | API/CLI 集成测试，输入校验 |
| O1 / A2 | 从简单编排开始，明确退出和人工介入 | 一个执行入口、一个当前任务；人工阶段批准；无后台自运行假象 | 无证据不完成、无前序不批准 |
| A1 | 长任务需要增量进展与明确接续产物 | 持久任务、事件、上下文包、handoff.md | 服务重启续接、上下文导出 |
| A3 | 上下文有限，应按需取资料和状态 | 只导出当前阶段与任务、相关证据/决定和文件路径 | 工作包不会把全部资料正文塞入上下文 |
| I1 | 从明确规格到计划和任务，保留一致性验证 | 八阶段产物、完成标准、审阅绑定内容 hash，上游变化失效 | 旧 hash 保存拒绝，上游变更撤销批准 |
| 本项目 PM 设计 | 产品判断需要证据与人工决定 | 事实/用户陈述/假设标签，自动结构检查与人工质量评审分开 | 模板不通过；未经接受的业务质量不冒充事实 |

## 不照搬的部分

技术文章主要讨论编码 Agent，不能直接证明 PM 全流程自治有效。本实现将增量任务、状态、证据和交接迁移到 PM 场景；机会价值、研究充分性、业务质量、上线决定由人工评审，自动校验只证明可检查的结构与一致性。

本次没有做无 Harness 对照试验，不宣称节省百分比或质量提升；工作台的效果需用后续真实 PM 任务评估。网页运行不依赖外部来源持续在线，来源 registry 保存核查状态与取得内容摘要 hash，未把受限网页标为核实。
