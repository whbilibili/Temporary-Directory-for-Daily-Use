# AI PM Skill OS：项目交接与实施共识 v1.0

> 更新日期：2026-10-13  
> 用途：将 ChatGPT 中的讨论迁移到本地 Codex / Claude Code 工作区，作为后续项目的统一上下文与启动依据。  
> 状态：**规划共识，非已实现或已验证的功能**。

## 0. 一页摘要

**长期目标**：建设面向 AI 产品经理的可复用 Skill OS，将场景评估、PRD、模型选型、RAG、Memory、工具设计、Agent 编排、评测、原型开发、上线复盘等流程沉淀为可执行、可验证、可迭代的技能与资产。

**近期唯一 P0**：先构建 `agent-prototype-factory`（Agent 原型工厂）v0.1，支持 **Codex + Claude Code**，基于统一核心 Skill、项目模板、脚本和验收标准，从业务需求生成可运行的 Web Agent 原型。

**首个实战项目**：`ABS AI Builder`，复刻“自然语言创建业务应用”的核心闭环；业务平台优先调研本地部署的 **NocoDB**，先审计各版本的开源许可证、社区功能、API 与部署可用性，再锁定版本。

**实施方法**：本地工作台为唯一可持续维护的项目事实来源；一个真实项目驱动一个 Skill 的产生和改进。先可运行、后扩展，避免一次性开发十余个 Skill。

---

## 1. 背景与已达成的决策

1. 使用场景：以 **AI 产品经理求职作品集** 和长期专业能力积累为导向；不把 Demo 冒充历史工作成果。
2. 先前曾计划直接开发 ABS AI Builder；现在调整为：**先建设通用 Agent 原型 Skill，再用 ABS 项目验证并持续扩展**。
3. Skill 同时兼容 **Codex 与 Claude Code**。优先遵循两者均可读取的 `SKILL.md` 核心结构；工具特有的安装路径、命令、权限与 hooks 使用适配层处理。
4. 默认技术栈建议：**Next.js + TypeScript + Tailwind/shadcn/ui（前端），LangGraph + Python + FastAPI（Agent/API），PostgreSQL（需要持久化时），Docker Compose（本地）**。
5. Agent 前端优先评估 **CopilotKit**；简单聊天场景可用 **assistant-ui**。第一版只选一套并验证兼容性，不要求同时集成。
6. 技术原则：**Agent 负责理解、规划和决策；业务 API/工具负责确定性执行**。写操作必须验证参数、权限、幂等性，并提供错误信息。
7. 模块化演进：Memory、RAG、Tools/MCP、Human Approval、Agent Loop、多 Agent、可观测性等应按需接入，而非第一版全部实现。
8. 产物形式：Markdown 文档 + 结构化 YAML/JSON + 可执行模板/脚本 + 自动化测试。报告要区分事实、推断、待验证假设。

## 2. AI Agent 产品经理工作流（能力地图）

以下是可迭代的工作流，不是必须按顺序执行的瀑布流程；评测、安全与成本分析应尽早介入。

| 阶段 | 核心任务 | 关键输出 |
| --- | --- | --- |
| 1. 场景识别 | AI 是否必要？规则、Prompt、RAG、Workflow、Agent、Multi-Agent 如何取舍？ | 场景评估与技术路径决策报告 |
| 2. 产品定义 | 用户、流程、目标、约束、需求优先级 | PRD、用户故事、验收标准 |
| 3. 模型与架构 | 模型能力、成本、延迟、隐私、部署与技术路线 | 模型选型报告、ADR |
| 4. 知识与上下文 | 数据源、抽取、切分、Embedding、检索、重排、上下文组织 | RAG/Context 设计 |
| 5. Agent 能力 | Memory、Tools、MCP、Skills、Commands、Hooks、Agent Loop、协同 | 模块设计、工具契约、实施计划 |
| 6. 原型与集成 | Web 前端、Agent 服务、业务 API、部署 | 可运行原型、测试 |
| 7. 评测与安全 | 指标、评测集、Badcase、权限、注入、回归 | Eval 数据与质量报告 |
| 8. 上线运营 | 灰度、可观测性、成本、反馈、回滚 | 发布检查、监控和优化计划 |
| 9. 经验沉淀 | 复盘、跨项目抽象、Skill 版本升级 | Skill OS、案例库 |

### 场景评估的基本决策原则

- 无明显 AI 增益：优先确定性软件或规则。
- 以文本生成、分类、提取为主：优先 Prompt + 结构化输出。
- 以可信知识问答为主：优先检索/RAG + LLM。
- 固定步骤、稳定分支：优先 Workflow + 有限 LLM 节点。
- 动态决策、需要调用工具：考虑 Agent + Tools + 约束。
- 多角色协作确有收益且可验证：再考虑 Multi-Agent。
- 以上方案可以组合；必须提供备选方案、成本与风险，而不是默认一律 Agent 化。

## 3. Skill OS 规划清单与优先级

| 优先级 | Skill 标识 | 作用 / 核心交付 |
| --- | --- | --- |
| P0 | `agent-prototype-factory` | 生成可运行 Agent Web 原型、测试与部署说明 |
| P1 | `agent-scenario-assessor` | 场景适配性、架构决策报告 |
| P1 | `agent-prd-writer` | AI Agent PRD、验收标准 |
| P1 | `agent-toolkit-designer` | 工具清单、Schema、权限、建设规划 |
| P1 | `agent-eval-designer` | 指标、数据集、Badcase、回归测试 |
| P2 | `model-selector` | 实时资料检索、模型候选、业务评测、成本分析 |
| P2 | `rag-architect` | 数据源、抽取、切分、索引、检索、重排、调优 |
| P2 | `agent-memory-architect` | 短期/长期记忆、写入/召回/更新/删除 |
| P2 | `agent-orchestration-designer` | Agent Loop、状态机、多 Agent 设计 |
| P2 | `agent-security-reviewer` | 授权、敏感操作、提示注入、审计 |
| P2 | `agent-observability` | Trace、成本、延迟、运行指标 |
| P3 | `agent-release-reviewer` | 上线检查、灰度、回滚、运营 |

**开发原则**：Skill 不能只是大段 Prompt。应由 `SKILL.md`、参考知识、模板、可选模块、执行脚本、评测案例组成。每个 Skill 至少在两个不同场景中测试后才考虑标记为稳定版。

## 4. Agent Prototype Factory v0.1 详细约定

### 4.1 用户体验

输入：自然语言业务需求，可选技术偏好、模型供应商、运行环境。  
输出：可启动的 Agent Web 项目、架构说明、环境变量模板、测试结果、扩展建议。  
执行：分析需求 → 选择默认模板 → 创建项目 → 装配基础能力 → 运行检查 → 报告结果。

### 4.2 v0.1 必须实现

- 可在 Codex 和 Claude Code 中调用的 Skill 核心与安装说明。
- 默认 Next.js + LangGraph + FastAPI 前后端模板；UI 库集成须先验证版本兼容性。
- 模型配置通过环境变量管理；不把密钥写入代码、日志或提交到仓库。
- 基础对话、流式反馈、一个可验证的示例工具调用。
- 工具注册接口和未来模块扩展点。
- 项目生成脚本、启动说明、lint/typecheck、后端测试、端到端 smoke test。
- 生成 README、架构图/说明和后续扩展清单。

### 4.3 暂不实现

- 完整长期记忆、多 Agent、复杂 RAG、生产级多租户、完整低代码平台。
- 同时支持多种 Agent 框架和多套前端 UI 的自动切换。
- 无限制的自主 Agent Loop。

### 4.4 验收标准

1. 从空目录生成项目，按照 README 可在本地启动。
2. 配置有效模型密钥后，网页可发起对话并收到流式反馈。
3. 能调用至少一个示例工具，结果在界面可见。
4. 同一 Skill 在两个不同业务需求下生成项目，无须大量手工改写底层代码。
5. 失败时输出可定位的错误，自动测试真实执行并保留记录；未执行的测试不得声称通过。
6. Codex、Claude Code 分别完成一次安装和执行验证。

### 4.5 推荐的扩展接口

- `ModelAdapter`：模型供应商及配置。
- `ToolRegistry`：工具 Schema、授权与执行。
- `MemoryProvider`：会话与长期记忆分离。
- `KnowledgeProvider`：检索/RAG。
- `ApprovalPolicy`：高风险动作人工审批。
- `AgentRuntime`：状态图、步数上限、超时、终止条件。
- `ObservabilitySink`：Trace、成本、延迟与失败记录。

**提示**：接口名称只是架构建议，具体 API 应在模板开发时确定，不必过度抽象。

## 5. ABS AI Builder：第一个实战案例

### 5.1 场景定义

用户输入“创建一个 CRM，包含客户和商机管理”等自然语言需求；Agent 解析需求并生成结构化 `AppSpec`，用户预览、修改和确认后，调用业务工具创建应用、表、视图和初始数据，最后校验并展示结果。

### 5.2 既有讨论中的 ABS 业务事实（待与真实历史资料核对）

- 创建应用包含名称、描述和当前空间，跨空间操作通过切换空间完成。
- 权限存在空间向应用的继承与覆盖，例如空间管理员默认获得新应用的管理权限。
- Agent 先向用户展示规划方案，再等待确认。
- 历史 Agent 采用类似编码代理的工具/Skill 组合，能够生成初始数据、配置视图等。
- 工作流创建与可见性存在独立权限约束，需与应用权限区分。

这些信息来自讨论中的产品层面描述，**不能自动视为经过源码或生产环境验证的底层实现事实**。

### 5.3 MVP 范围

`需求输入 → AppSpec 规划 → 用户确认 → 创建应用 → 创建表/字段 → 创建视图 → 写入示例数据 → 结果验证`

暂缓复杂工作流、仪表盘、完整权限模型和多 Agent。若使用 NocoDB，应由 Adapter 隔离平台能力，不能让模型直接操作底层数据库。

### 5.4 NocoDB 版本调研与约束

- 目标：本地部署、尽可能使用社区可用功能，并通过 API 创建表、字段、视图、记录。
- **未确认**哪一个旧版本同时支持免费本地 Dashboard 和 Workflow；旧版可能根本不具备这些功能。
- 在选版本前逐一检查：Git Tag、许可证、镜像可用性、Docker 部署、API、表/视图/关联、Dashboard、Workflow、数量限制。
- 不根据历史讨论直接认定某版本具备免费功能；需要实际部署与功能验证，并记录证据。
- 如果 Dashboard/Workflow 无法满足需求，考虑独立组件（例如图表层、外部工作流引擎），但要明确增加的集成成本。
- 官方入口：https://github.com/nocodb/nocodb/releases

## 6. 共享文档、上下文与决策机制

建议每个项目维护：

- `project-context.yaml`：目标、用户、业务事实、约束、技术偏好、当前状态。
- `docs/PRD.md`：产品范围和验收标准。
- `docs/architecture.md`：系统设计。
- `decisions/ADR-*.md`：重大决策、备选方案、证据、取舍与日期。
- `evaluations/`：测试集、Badcase、指标与结果。
- `handoff.md`：当前进度、下一步、风险和阻塞项。

所有 Skill 输出须区分：**已确认事实 / 合理推断 / 待验证假设**；涉及最新模型排行榜、价格、框架版本、许可证时必须联网获取并标记查询日期和来源。通用排行榜仅用于初筛，最终需业务数据评测。

## 7. 建议的本地仓库骨架

```text
ai-pm-skill-os/
├── README.md
├── ROADMAP.md
├── AGENTS.md                      # Codex 等通用项目协作说明
├── CLAUDE.md                      # Claude Code 项目级说明
├── shared/
│   ├── project-context.schema.json
│   ├── decision-record.schema.json
│   ├── quality-standards.md
│   └── sources.md
├── skills/
│   ├── agent-prototype-factory/
│   │   ├── SKILL.md
│   │   ├── references/
│   │   ├── templates/
│   │   │   └── langgraph-nextjs/
│   │   ├── scripts/
│   │   ├── tests/
│   │   └── adapters/
│   ├── agent-scenario-assessor/
│   ├── agent-prd-writer/
│   └── agent-eval-designer/
├── projects/
│   └── abs-ai-builder/
│       ├── context/
│       ├── docs/
│       ├── decisions/
│       └── evaluations/
└── tests/
    ├── skill-evals/
    └── integration/
```

**注意**：上面是目标目录结构，不代表目录或代码已经创建。Skill 的安装发现路径与配置需要分别遵循 Codex 和 Claude Code 当前官方文档；不要假设仅创建 `skills/` 就会自动被两者识别。

## 8. 分阶段实施路线

| 时间建议 | 实战任务 | Skill 交付 | 阶段验收 |
| --- | --- | --- | --- |
| 第 1–2 周 | 构建通用 Agent Web 原型 | Prototype Factory v0.1 | 两个场景生成与启动成功，双客户端验证 |
| 第 3 周 | ABS 场景与架构判断 | Scenario Assessor v0.1 | 决策报告可解释并可复核 |
| 第 4 周 | ABS PRD / AppSpec / 权限设计 | PRD Writer v0.1 | PRD 与 API/数据契约一致 |
| 第 5–6 周 | NocoDB 版本审计与 API 集成 | Toolkit Designer v0.1 | 本地 API 实际执行、权限/幂等测试 |
| 第 7 周 | 构建场景评测和 Badcase | Eval Designer v0.1 | 可复跑的评测数据与报告 |
| 第 8 周 | 业务模型对比 | Model Selector v0.1 | 来源可查、成本可算、业务测试可复现 |
| 第 9–10 周 | 视需求扩展 RAG / Memory | 对应 Skill 初版 | 不增加无业务收益的复杂度 |
| 第 11–12 周 | 完善 Demo 与求职包装 | Skill OS 迭代 | 可演示、可解释、可追溯 |

时间为规划估算，取决于开发经验、AI 编码效率、模型额度及第三方兼容性。

## 9. 立即执行的本地任务（建议依次完成）

### Task 0：初始化 Skill OS 工作台

- 创建 Git 仓库与第 7 节的必要目录；不必一次创建全部空 Skill。
- 添加 README、ROADMAP、AGENTS.md、CLAUDE.md。
- 把本文放到 `docs/PROJECT-HANDOFF.md`，作为首个上下文来源。
- 建立 `projects/abs-ai-builder/context/project-context.yaml`，区分历史事实和新 Demo 假设。
- 建立 ADR-0001：先 Skill 工厂、后 ABS 业务集成。

### Task 1：编写 Prototype Factory Skill 契约

- 定义 `SKILL.md` 的触发条件、输入、输出、工作步骤和失败处理。
- 确定默认技术模板的依赖版本及兼容性。
- 定义生成项目的配置文件和模板变量。
- 定义 `scaffold`、`validate`、`smoke_test` 脚本接口。

### Task 2：实现最小可运行模板

- Next.js 页面 + Agent 聊天界面。
- FastAPI + LangGraph 简单 Agent。
- 一个示例工具、模型配置、流式事件传输。
- Docker Compose 或清晰的本地双进程启动方案。

### Task 3：跨工具验收

- 在 Codex、Claude Code 各生成一个项目。
- 测试不同场景、工具调用、流式输出、异常提示。
- 记录失败案例与修复，并形成 v0.1 发布说明。

### Task 4：进入 ABS 实战

- 先完成 NocoDB 版本能力审计。
- 用 Prototype Factory 生成 ABS Agent 项目。
- 接入 `NocoDBAdapter` 与 `AppSpec`，实现最小业务闭环。

## 10. 本地新会话启动提示词（可直接复制）

> 我正在构建一个本地项目 `AI PM Skill OS`。请先阅读 `docs/PROJECT-HANDOFF.md`，不要直接开始大规模编码。长期目标是建设 AI 产品经理工作流 Skills；当前唯一 P0 是兼容 Codex 与 Claude Code 的 `agent-prototype-factory` v0.1。请先检查当前仓库实际状态，对照交接文档列出已存在文件、缺失文件、风险和最小实施计划。然后只执行 Task 0（工作台骨架初始化），完成后运行适当检查、总结实际变更并等待我确认。不要把规划中的能力描述成已经实现。重大技术选型需给出备选与取舍，并记录 ADR。

## 11. 待决事项与风险清单

1. **Skill 发现与安装**：Codex / Claude Code 的最新目录与配置规范需在实际开发时验证。
2. **前端集成**：CopilotKit 与选定 LangGraph、Next.js 版本的兼容性、授权及升级风险待验证。
3. **模型供应商**：本地可用模型、预算、API Key 和网络环境尚未确定；必须允许配置替换。
4. **NocoDB**：旧版本 Dashboard / Workflow 能力、许可证及安全维护状态未验证；不要提前锁版本。
5. **求职叙事**：原 ABS 工作经历与独立 Demo 需分别陈述，不混淆职责和指标。
6. **范围控制**：先完成一个稳定模板，不为架构通用性过早引入大量抽象。
7. **质量**：生成的代码必须实际启动和测试，报告不得编造测试通过率。

## 12. 项目管理与版本更新约定

- 本文为 v1.0 初始交接；后续变更在 `CHANGELOG.md` 或 ADR 中记录。
- 每个工作阶段结束更新 `handoff.md`：已完成、证据、待办、阻塞、下一步。
- 每个 Skill 版本附带至少两个测试场景、失败案例和可复现步骤。
- 关键技术文档附官方链接与核验日期；不把聊天中的未经核实判断当作最终事实。

---

**当前建议的下一步：在本地启动新会话，先执行 Task 0。**
