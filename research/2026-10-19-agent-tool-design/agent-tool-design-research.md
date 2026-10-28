# 2026 年企业智能体工具设计调研：从传统 API 到 Agent Tool

> 调研日期：2026-10-19（Asia/Shanghai）  
> 研究模式：标准深度调研  
> 核心问题：MVP 阶段应选择单 API 语义薄封装，还是把多个原子 API 组合成任务工具？

## Executive Summary（执行摘要）

截至 2026 年，公开的一手工程实践并不支持两个极端：既不建议把现有 OpenAPI/REST 端点全部一对一暴露给智能体，也不建议在缺少真实使用数据时，先闭门设计一套大型组合工具。Anthropic 明确把“只是包装现有 API endpoint”列为常见错误，并建议从少量高价值工作流开始；其内部做法是先做原型和真实任务评测，再读取工具轨迹、调用数、token、延迟和错误，最后合并高频稳定链路。[1] Ramp、Shopify、OpenAI 内部数据智能体和 Intercom 的公开实践也呈现相同演进：小范围接入与只读能力起步，依据真实流量收敛工具边界，再逐步增加任务级 workflow 和受控写操作。[9][10][11][12]

**对当前项目的直接结论是：MVP 应采用“精选 API 的语义薄封装为主，基于 trace/eval 的少量组合工具为辅”。** 这里“薄”是实现层薄，而不是语义层薄。适配层仍需完成业务化命名、严格输入/输出 schema、运行时注入身份与权限、返回裁剪、统一错误、超时与幂等控制。只有当若干 API 在真实轨迹中稳定共现、中间结果无需模型判断、且事务和权限边界一致时，才升级为组合型任务工具。

建议第一阶段只选 3–5 个高频、可验收的用户任务，暴露约 5–10 个工具，并优先只读。先建立 30–100 条来自真实表达的评测任务，检查最终业务状态而非只看回复文案。上线顺序采用“建议/预览 → 用户确认 → 有限写入 → 小比例自治”，并将鉴权、金额/合规规则、幂等、事务和回滚放在确定性代码层，而不是交给模型决定。[5][8][13][18]

## Introduction（研究范围与方法）

本调研关注已有企业系统接入对话式智能体时，如何把面向前端或系统集成的传统 API 改造成 agent-facing tools。重点覆盖工具粒度、实际开发流程、评测、权限与副作用控制、失败恢复和 MVP 路线；不讨论模型训练、通用多智能体理论或纯学术式架构分类。

证据优先级为：公司官方工程复盘和生产案例、官方开发文档、官方协议规范、带公开实现的真实任务评测。核心结论至少由三类来源交叉支持。报告中的“事实”均对应来源；“建议”是对多项事实的综合判断，不冒充任何一家公司的原话。

## Main Analysis（真实团队实际采用的工作流程）

### 1. 从用户任务和业务结果出发，而不是从 API 目录出发

Anthropic 的内部实践先搭建快速工具原型，再用真实工作场景生成复杂任务。好的评测任务通常需要多次工具调用，并且必须有可验证结果；团队还记录总耗时、调用次数、token 和工具错误，人工阅读原始轨迹后再调整边界。[1] Intercom 给出的落地路径同样先从高频、可重复、责任系统明确、已有 API 的流程入手，逐步标出读取点、动作点和最小字段集合。[12]

这和传统“把 OpenAPI 导入框架就完成接入”有本质区别。传统 API 的资源粒度通常服务于前端页面或微服务边界，而用户表达的是业务目标。`GET /customers/{id}`、`GET /transactions`、`GET /notes` 对后端合理，但用户实际问的是“这个客户最近发生了什么”。Anthropic 因而举例把三者组合成 `get_customer_context`，也把 list users/events 与 create event 收敛为 `schedule_event`。[1]

MVP 的第一份产物应该是“任务—成功标准—所需数据/动作”表，而不是 endpoint 清单。每个候选任务至少要回答：用户会怎么说、完成后系统状态是什么、缺少什么必须追问、哪些动作必须确认、失败时能否回退给人工。

### 2. 先做语义适配器，跑通真实闭环

各厂商都允许把已有函数或 OpenAPI 接入 agent，但都强调工具定义本身是模型的决策界面。OpenAI 要求标准化、充分文档化和可复用；Anthropic 要求名称、参数和输入输出消除歧义；Google、Microsoft 也要求清晰的用途、参数和返回约束。[1][3][6][7]

一个合格的“薄封装”至少完成六件事：

1. 将 REST/CRUD 名称改成业务动作，例如 `find_order_for_support`，而不是 `get_data`。
2. 描述“何时用、何时不用、前置条件和副作用”，而不只是重复函数名。
3. 用强类型、枚举、required 和禁止额外字段来压缩参数空间。
4. 从可信运行时注入 `user_id`、tenant、scope 等身份信息，不让模型自己填写。
5. 把分页、内部 UUID、协议元数据和敏感字段藏在适配器内，只返回高信号字段。[1]
6. 把错误转换成可行动结果，例如 `missing_input`、`not_authorized`、`conflict`、`retryable`，而不是只回 500 和堆栈。

Ramp 的 MCP 实践就是这种演进的例子：早期用 FastMCP 和轻量 API client 快速增加数据工具；遇到分页、token、上下文膨胀和计算错误后，再把过滤、聚合和计算下沉到服务端 SQL/任务接口。[9] 这证明薄封装适合作为探索工具，但生产边界必须从轨迹中学习。

### 3. 用真实轨迹决定何时组合，而不是凭架构直觉

最可靠的组合信号来自实际调用轨迹。Anthropic 明确建议统计调用数、冗余调用、参数错误和 token；这些数据可以揭示哪些调用应合并。[1] OpenAI 内部数据智能体最初暴露更完整的工具集合，后来因工具重叠而限制和合并调用；上线后发现用户反复做相同分析，才把周报、表校验等抽成 reusable workflows。[11] 这是一条非常直接的证据：组合工具是使用数据的结果，不应完全是前置设计。

适合组合的链路通常同时满足：调用顺序稳定；API 经常共同出现；中间结果不需要用户或模型作判断；组合能显著减少上下文、失败点或延迟；事务、权限和审计边界一致。典型例子是“检查库存→计算价格→创建预订单”中的确定性部分，或者“读取客户、交易、工单并返回精简上下文”。

不应组合的情况包括：每一步需要开放判断；中间结果决定不同分支；各 API 风险或权限不同；能力本身需要在多种流程中独立复用。尤其不要把“查询”和“不可逆写入”塞进一个模糊的万能工具，否则确认、审计和重试都会失去清晰边界。

### 4. 工具数量增长后，采用域分组和动态暴露

Shopify Sidekick 的生产经验显示，0–20 个工具时边界相对清晰，20–50 个时开始出现边界模糊和意外组合，50 个以上同一任务的多条路径会更难推理。[10] 这不是普适硬阈值，但说明工具总量本身会制造路由问题。Microsoft 的 contextual function selection 和 OpenAI 的 tool search 都采用运行时只暴露相关子集的方式，避免把完整工具目录塞入上下文。[4][19]

因此 MVP 不需要先建设复杂的工具检索系统，但应从第一天保留 namespace/domain 字段，例如 `orders.*`、`billing.*`、`support.*`。常用小集合可 eager load；目录变大后，再做意图路由、权限过滤或 deferred loading。动态筛选仍需评测，因为筛选太少会漏掉必需工具，太多又会增加混淆、token 和延迟。[4]

### 5. 写操作采用分阶段自治，安全边界放在运行时

Intercom 公开建议的演进顺序是：无集成的排障/分流 → 单系统只读 → 退款、取消、更新等写操作。[12] Ramp 的信任设计则总结为“先给建议，再升级为动作”，并用 approve/reject/needs review、金额阈值、黑名单和类别限制等确定性规则覆盖模型判断。[13] Salesforce 区分“必须执行的确定性 action”和“适合模型自行选择的 tool”，并支持用户确认。[14]

MCP 的 readOnly、destructive、idempotent、openWorld 注解可以帮助宿主决定确认和重试策略，但规范明确指出这些只是提示，不是执行保障，也不能抵抗 prompt injection。[8] 真正的控制必须在工具执行层：每次调用重新鉴权、最小权限 token、tenant 隔离、参数来源校验、写操作确认、幂等键、乐观锁/expected version、事务或补偿、完整审计。

OpenAI 的安全指南还要求将工具输出视为不可信数据，避免外部文本直接驱动后续敏感调用。[5] AgentDojo 的实证进一步表明，模型没有可靠的形式机制区分“外部数据”和“指令”，读取邮件、网页或文档后再拥有发送、转账、删除等工具，会形成间接提示注入链路。[18]

### 6. 评测围绕最终状态和完整轨迹，而不是 demo 观感

Anthropic 的流程使用真实复杂任务、held-out test 和原始轨迹分析。[1] OpenAI 内部数据智能体把业务问题与人工 golden SQL 配对，同时比较生成 SQL 和执行结果，并持续运行作为回归测试。[11] Salesforce 将测试拆为 topic 路由、action 选择和 outcome。[15]

Motorway 与 AWS 的生产案例更量化：其车辆搜索 agent 暴露 8 个工具，建立 tool usage、reasoning、output 三层评测和发布门禁，并把错误查询从约 1/8 降到 1/50。[16] 他们建议从 20–50 条真实测试开始，经历 build-time、staging、shadow、A/B 和生产监控，并把生产失败转成回归用例。[16]

公开基准也说明单次成功会高估可靠性。τ-bench 用最终数据库状态和领域政策评估多轮零售/航空任务，而不是相信 agent 自称完成；其早期最强 function-calling agent 仍低于 50% 任务成功率。[17] BFCL 则分别测试“不该调用工具”、缺函数、缺参数、长上下文、多工具和并行调用，说明 schema 正确只覆盖失败面的一部分。[20]

## Synthesis & Insights（两种路线的综合判断）

| 场景 | 选择 | 原因 |
|---|---|---|
| 单个 API 已对应用户可理解的业务动作 | 语义薄封装 | 实现快、可观察、便于复用 |
| API 是内部 CRUD、用户不会直接表达 | 不单独暴露 | 会增加工具数和无意义选择 |
| 多 API 高频、固定顺序共同出现 | 组合工具 | 降低调用数、token 和中间错误 |
| 中间返回巨大、含内部 ID 或敏感元数据 | 组合/服务端聚合 | 避免污染上下文与泄漏 |
| 写操作要求事务、幂等、审批或回滚 | 确定性 workflow/组合工具 | 不能把一致性交给模型 |
| 路径高度开放、每步结果决定下一步 | 保留原子工具 | 让 agent 在受控范围内编排 |
| 两个工具职责重叠、模型经常选错 | 重划边界、改名或合并 | 描述补丁通常无法长期掩盖边界问题 |
| 工具目录很大、每次只需少数能力 | 域路由/动态加载 | 减少上下文和选择混淆 |

## Recommendations（推荐的 MVP 落地流程）

### 阶段 0：选任务，不选 API

选择 3–5 个高频、重复、结果可验证、业务 owner 清晰的用户任务。优先选择读操作或可预览动作。定义任务成功的最终系统状态、拒绝条件、人工升级点和业务指标。

### 阶段 1：建立最小评测集

建议先准备 30–100 条任务，覆盖真实说法、同义改写、缺参、歧义、不应调用工具、越权、后端失败、重复提交和长对话。记录允许的工具路径和最终状态，不要把唯一调用顺序写死，因为一个任务可能存在多条正确路径。[1]

### 阶段 2：盘点并分级底层 API

对每个 API 标注：读/写、可逆性、幂等性、权限范围、敏感字段、超时、限流、重试条件、事务与补偿。身份和授权上下文由宿主注入。把“业务规则”和“模型策略”分开：金额、库存、角色、合规和状态机由代码校验。

### 阶段 3：构建 5–10 个 agent-facing 工具

优先选择少量 API 做语义薄封装，不全量导入。每个工具包含独特名称、用途/禁用条件、严格 schema、短而稳定的结构化输出、可行动错误和风险元数据。读写分离；高风险写入拆成 `preview_*` 与 `commit_*` 或显式 confirm。

### 阶段 4：端到端运行与 trace

记录每轮：候选工具集、被选工具、参数、参数来源、结果大小、错误、重试、延迟、token、用户确认、最终状态。给调用轮数、总时长和成本设置上限。慢任务返回 job/status，再轮询，不让一次工具调用长时间阻塞。

### 阶段 5：按失败类型迭代

每周把失败归为 wrong-tool、wrong-args、missing-clarification、policy、auth、stale-state、duplicate-write、output-overflow、timeout、injection。先修名称、描述、schema 和返回值；若仍出现固定的 2–4 步高频链或中间上下文膨胀，再做组合工具。

### 阶段 6：受控扩大

先 shadow/read-only，再建议/预览，再要求确认的写入，最后才考虑低风险自治。每次模型、prompt、工具描述、schema 或工具集合变化，都运行相同回归集。生产失败必须进入测试集。

## 五、最常见的坑

1. **全量一对一包装 OpenAPI。** 工具数量爆炸、语义重叠，模型承担了原本应由服务端承担的 API 编排。
2. **把“薄”理解为原样透传。** REST path、UUID、分页对象、状态码和巨型 payload 会消耗上下文并增加幻觉。
3. **过早构建大型组合工具。** 未经真实轨迹验证的流程会被过早固化，难复用、难调试。
4. **描述只写“做什么”，不写“何时不用”。** 重叠工具下，负向边界和决策规则非常重要。
5. **参数含糊且 schema 宽松。** `user`、`data`、任意字符串和大量 optional 字段容易制造错参。
6. **原样返回后端数据。** 会泄漏敏感字段、引入 prompt injection，并让模型处理无用技术元数据。
7. **身份和权限由模型传递。** `user_id`、tenant、token 和 scope 应来自经过验证的会话，而不是模型参数。
8. **写操作没有幂等和版本检查。** 重试、并行或超时会造成重复下单、发信或写库。
9. **把确认当成唯一安全措施。** 频繁确认会形成点击疲劳；应结合风险分级、最小权限和确定性策略。
10. **只看最终回答，不看轨迹和最终数据库状态。** 漂亮文案可能掩盖错误工具、错误参数或没有真正完成动作。
11. **只测 happy path 和单次运行。** 多轮缺参、歧义、越权、重复执行和 pass^k 才暴露真实可靠性。
12. **错误只返回异常。** agent 需要知道是补参、换工具、重试、等待还是转人工。
13. **工具太多常驻上下文。** 工具检索/域路由本身也必须被评测，不能假设语义搜索一定正确。
14. **把提示注入检测器当完整防线。** 工具输出必须视为不可信；敏感动作要在 runtime 做数据来源和策略校验。[5][18]
15. **没有版本化与回归门禁。** 工具描述也是行为代码；描述变化会改变路由，应像代码一样评审和测试。

## 六、最终建议

对当前 MVP，我建议采用以下默认决策：

**第一版以语义薄封装为主，但绝不机械一对一。** 围绕 3–5 个用户任务，只暴露 5–10 个边界清晰的工具。查询型能力尽量保持可组合；把分页、聚合、内部 ID 转换和返回裁剪放在适配器里。对写操作，优先提供预览/建议；必须写入时，用任务级确定性 workflow 承载事务、权限、幂等和确认。

**组合工具由证据触发。** 如果真实 trace 表明一组 API 总是按固定顺序出现，组合后能减少 token、延迟或错误，并且中间结果无决策价值、风险边界一致，就把它升级为任务工具。否则保留原子工具，避免把开放流程硬编码。

**第一天就建设最小 eval 与 trace。** 这不是生产后再补的基础设施，而是决定工具边界的主要输入。MVP 的核心资产不只是工具代码，更是任务集、最终状态断言、失败分类和生产回归用例。

## Bibliography（来源与可信度）

[1] Anthropic (2025). “Writing effective tools for agents — with agents.” 官方工程复盘，高可信。https://www.anthropic.com/engineering/writing-tools-for-agents

[2] Anthropic (2024). “Building effective agents.” 官方跨客户实践，高可信。https://www.anthropic.com/engineering/building-effective-agents

[3] OpenAI (2026). “A practical guide to building agents.” 官方指南，高可信。https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/

[4] Microsoft (2026). “Contextual Function Selection with Agents.” 官方文档，功能标记为 experimental。https://learn.microsoft.com/en-us/semantic-kernel/frameworks/agent/agent-contextual-function-selection

[5] OpenAI (2026). “Safety in building agents.” 官方安全文档，高可信。https://developers.openai.com/api/docs/guides/agent-builder-safety

[6] Google Cloud (持续更新，访问 2026-10-19). “Introduction to function calling.” 官方产品文档，高可信。https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/tools/function-calling

[7] Microsoft (2026). “Tool best practices for Microsoft Foundry Agent Service.” 官方产品文档，高可信。https://learn.microsoft.com/en-us/azure/foundry/agents/concepts/tool-best-practice

[8] Model Context Protocol Maintainers (2026). “Tool Annotations as Risk Vocabulary.” 官方协议博客，高可信。https://blog.modelcontextprotocol.io/posts/2026-03-16-tool-annotations/

[9] Ramp (2025). “Building Ramp’s MCP server.” 官方工程案例，高可信。https://builders.ramp.com/post/ramp-mcp

[10] Shopify Engineering (2025). “Building production-ready agentic systems: Lessons from Shopify Sidekick.” 官方生产复盘，高可信。https://shopify.engineering/building-production-ready-agentic-systems

[11] OpenAI (2026). “Inside OpenAI’s in-house data agent.” 官方内部生产案例，高可信。https://openai.com/index/inside-our-in-house-data-agent/

[12] Intercom (2026). “How to make the case for giving your AI Agent system access.” 官方客户落地流程，中高可信。https://www.intercom.com/blog/giving-your-ai-agent-system-access

[13] Ramp (2025). “How To Build Agents Users Can Trust.” 官方生产实践，高可信。https://builders.ramp.com/post/how-to-build-agents-users-can-trust

[14] Salesforce (持续更新，访问 2026-10-19). “Agent Script Reference: Actions.” 官方开发文档，高可信。https://developer.salesforce.com/docs/ai/agentforce/guide/ascript-ref-actions.html

[15] Salesforce (持续更新，访问 2026-10-19). “Run Agent Tests with Agentforce DX.” 官方开发文档，高可信。https://developer.salesforce.com/docs/einstein/genai/guide/agent-dx-test-run.html

[16] AWS & Motorway (2026). “Evaluating AI Agents: A production blueprint with Strands and AgentCore.” 联合生产案例，高可信。https://aws.amazon.com/cn/blogs/machine-learning/evaluating-ai-agents-a-production-blueprint-with-strands-and-agentcore/

[17] Yao et al. (2024/ICLR 2025). “τ-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains.” 同行评审、状态化真实任务模拟，高可信。https://arxiv.org/abs/2406.12045

[18] Debenedetti et al. (NeurIPS 2024). “AgentDojo: A Dynamic Environment to Evaluate Prompt Injection Attacks and Defenses for LLM Agents.” 同行评审、公开实现，高可信。https://papers.nips.cc/paper_files/paper/2024/file/97091a5177d8dc64b1da8bf3e1f6fb54-Paper-Datasets_and_Benchmarks_Track.pdf

[19] OpenAI (持续更新，访问 2026-10-19). “Tool search.” 官方产品文档，高可信。https://developers.openai.com/api/docs/guides/tools-tool-search

[20] UC Berkeley Gorilla (更新于 2026-04-12). “Berkeley Function Calling Leaderboard V4.” 官方动态评测，高可信。https://gorilla.cs.berkeley.edu/leaderboard

## Limitations & Caveats（限制）

限制主要有三点。第一，公司博客通常只公开成功路径，具体内部失败数据有限，因此报告没有把单一厂商的数字外推为行业平均。第二，2026 年工具搜索、MCP 和 agent runtime 仍快速变化，具体数量阈值会随模型演进而漂移，所以本报告把“20–50 个工具”视为 Shopify 的场景证据，而不是通用上限。第三，用户尚未提供现有 API 目录、风险等级和目标任务，因此 3–5 个任务、5–10 个工具、30–100 条评测是综合证据后的 MVP 起始建议，不是已经针对该系统测得的最优值。

## Appendix: Methodology（方法附录）

检索覆盖 Anthropic、OpenAI、Google、Microsoft、AWS、Ramp、Shopify、Intercom、Salesforce、GitHub、Block，以及 MCP、τ-bench、AgentDojo、BFCL 和 SWE-agent。报告最终引用 20 个最相关来源，来源类型包括官方工程博客、官方产品文档、协议维护者文章、生产联合案例和同行评审评测。

证据驱动的提纲调整：初始设想是比较“薄封装”和“组合工具”两条独立路线；检索后，多家真实团队都呈现阶段性混合路线，因此最终报告改为“语义适配起步—轨迹驱动组合—风险分阶段”的生命周期结构。
