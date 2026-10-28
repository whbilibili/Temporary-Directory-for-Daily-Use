# DeepSeek Harness 接入 RAG 知识库：开源项目与技术选型调研

日期：2026-10-18
方法：联网检索官方仓库、官方文档站、社区插件收录站与厂商博客，交叉核对。**未做本机安装实测**，与项目内《RAG-OSS-选型实测.md》的"实测优先"标准不同，本报告结论为"候选清单 + 选型建议"，落地前须按同标准实测。

---

## 0. 结论先行

1. **DeepSeek Harness（DSH）官方核心仓库没有内置 RAG/知识库/向量存储插件**，相关能力全部由第三方社区插件提供。官方仅定义了 memory、storage 等插件槽位与 storage 后端。
2. 社区生态已分裂为**两条技术路线**：
   - **路线 A「记忆注入」**（当前主流、数量多）：把知识当作"长期记忆"，用**确定性召回（BM25 / SQLite FTS5 / 关键词 / bigram）**检索后注入系统提示，**不调 embedding、不用向量库**。
   - **路线 B「向量 RAG」**（少数、新兴）：embedding + 向量库（Chroma / pgvector / Milvus）做语义检索。
3. 接入机制有三种：**Plugin（推荐，有执行边界）> MCP（复用现成 server）> Skill（软约束，不推荐承载检索）**。
4. **本项目当前 RAG 主线是 LangGraph（已实测定型），DSH 是另一条"对话式 Agent 产品"路线**，二者非替代关系。但 DSH 生态的 embedding 本地化方案，恰好可回答《RAG-OSS-选型实测.md》§4 遗留的"embedding 来源无解"问题。

---

## 1. 调研对象界定（先消除概念混淆）

"Harness"在本项目出现过三种含义，必须区分：

| 含义 | 指代 | 与本调研的关系 |
| --- | --- | --- |
| **DeepSeek Harness（DSH）** | DeepSeek 官方开源的 Agent 运行时框架（2026-08-13 开源，MIT） | **本报告对象** |
| Harness engineering | OpenAI/Anthropic 提出的"长时运行 Agent 工作台"方法论 | 见 `references/harness-sources.md`，与本报告**无关** |
| 模型评估 harness | 如 lm-evaluation-harness | 与本报告**无关** |

**DSH 核心事实**（截至 2026-10-18 检索）：

- 定位：`Model + Harness = Agent`，对标 OpenAI Codex / Anthropic Claude Code，做编程与办公场景的 Agent 产品。
- 架构：**"一切皆插件"**，基于 [Cordis](https://github.com/cordiverse/cordis) 插件系统；模型、工具、技能、会话、沙箱、存储、循环、调度、UI 皆为可替换插件。
- 运行方式：`npx @deepseek-ai/dsh web`（Web UI，默认 127.0.0.1:3080），或源码安装、桌面端。
- 版本状态：**developer preview，API 存在破坏性变更**。已发布 v0.1（8/13）、v0.1.5（9/10）、v0.2 预览（10 月初）。
- 生态规模：GitHub `dsh-plugin` 话题下公开仓库 700+（第三方百科 2026-08 数据，**未独立核实**）。

---

## 2. DSH 接入外部知识/RAG 的三种机制

| 机制 | 实现方式 | 优点 | 缺点 | 适用 |
| --- | --- | --- | --- | --- |
| **Plugin（插件）** | 注册为 Cordis 插件，暴露 Tool + Schema + 执行边界 | 参数硬校验、权限边界、可观测、不暴露内部字段、可写 limit 上限 | 开发成本最高，需懂 Cordis + TS/JS | 生产级 RAG，需强管控 |
| **MCP** | 经官方 `@deepseek-ai/dsh-mcp-client` 起 stdio 子进程接 MCP server | 生态成熟、语言无关（Python/任意）、复用现成 server | 多一层进程开销、Schema 需另配 | 已有 MCP server 时复用 |
| **Skill（技能）** | 写 SKILL.md 让模型自己驱动查询 | 最轻、可沉淀检索策略/经验 | **软约束**，模型可能不调；**无执行边界**（防不了误删/超量查询） | 沉淀"怎么查"的经验，不承载"查"本身 |

**关键判断（源自 Zilliz 官方博客对 Milvus 接入的实践总结）**：数据库/向量库接入**不应做成 Skill**——Skill 的指令对模型只是"建议"，模型有幻觉；而 Plugin 可以把 `limit=50` 写死、不暴露 Delete 工具，模型"想查 5000 条或想删数据"在能力层就被阻断。**RAG 检索若需权限与边界，用 Plugin 或 MCP，不用 Skill。**

---

## 3. 开源项目盘点

### 3.1 路线 A：轻量「记忆注入」插件（确定性召回，无 embedding）

> 共同特点：把知识持久化为 Markdown/JSON/KV，用 BM25 / FTS5 / 关键词召回，注入系统提示或 boot 块。**零 embedding API 成本、可解释、可 git 追踪、prompt-cache 友好**。适合"偏好/事实/约定/少量知识"，不适合海量文档语义检索。

| 插件 | 维护者 | 存储 | 召回方式 | 特色 |
| --- | --- | --- | --- | --- |
| dsh-evolve | chenzheshushi-commits | JSON + Markdown | SQLite FTS5 BM25 + bigram-Jaccard | 自进化记忆+技能生命周期、分层审批、后台蒸馏 |
| dsh-plugin-memory | LittleBlackTong | Markdown + git | boot 块强制注入 | SOUL.md/MEMORY.md、人格层、便携 git 库 |
| dsh-memory (Cairn) | chenhw7 | KV + 审计日志 | BM25（CJK 分词） | 三级作用域 global/project/user、密钥扫描、两步去重 |
| dsh-memory | Max-Null | 纯文本 JSON | BM25 | 人确认门控（模型只写"建议态"，不生效） |
| dsh-memory | yangyongzhen | JSON（原子写） | 关键词 | 四类型×两作用域、字节预算注入 |
| dsh-memory | Amengclass | 官方 storage 后端 | 子串检索 | 最小 KV 键值对，依赖 `dsh-storage-domain` |
| dsh-memory | justhalfbit | Markdown | — | 三档积极度、后台静默蒸馏、按项目哈希隔离 |
| dsh-hermes-bridge | aalvsz | MEMORY/USER/SKILL.md | — | Hermes 自适应层纯 JS 重写、轨迹收集压缩 |
| MindMemOS | yzhao244 | 外部 CLI | CLI 检索 | thin shell-out 层，依赖独立 mindmemos CLI |

**命名冲突警示**：社区存在**多个同名 `dsh-memory` 插件**（至少 4 个作者），安装时必须以 `github:owner/repo` 精确指定，不可只写 `dsh-memory`。

### 3.2 路线 B：向量 RAG 插件（embedding + 向量库）

| 插件 | 技术栈 | 特点 | 成本 |
| --- | --- | --- | --- |
| dsh-kb-rag | Ollama `bge-m3` + ChromaDB（Python 侧） | 四工具（query/ingest/crawl/related），manifest 哈希幂等增量入库，全离线 | 零 API、零 npm 依赖 |
| localrag-mcp | 官方 `dsh-mcp-client` + FastMCP + `bge-small-zh`(ONNX) + Chroma | MCP 路线范例，本地 ONNX 免 API key，含冒烟测试 | 本地模型 ~95MB 下载一次 |
| Milvus 接入（Zilliz 官方实践） | Milvus + DSH Plugin | 生产级、分布式、多租户、字段过滤 | 部署运维成本高 |

---

## 4. 技术选型建议（分场景矩阵）

| 场景 | 推荐路线 | 建议组件 | 理由 |
| --- | --- | --- | --- |
| 偏好/事实/项目约定（< 数千条） | 路线 A 记忆插件 | `github:owner/dsh-memory` 系 | 确定性、可 git、零 embedding 成本、人类可编辑 |
| 本地文档/笔记语义搜索（离线） | 路线 B，本地向量 | dsh-kb-rag 或 localrag-mcp（Chroma + bge-m3/bge-small-zh） | 全离线、隐私、零 API 成本 |
| 海量文档 + 生产级 | 路线 B，专用向量库 | pgvector（复用 PG）→ Milvus（大规模） | pgvector 起步成本低，百万级够用 |
| 已有 MCP server | MCP 复用 | `@deepseek-ai/dsh-mcp-client` | 零重复开发 |

**通用建议（与项目既有选型一致）**：

1. **中文 embedding 优先 bge 系**（`bge-m3` 通用 / `bge-small-zh` 轻量），本地化用 Ollama 或 ONNX（fastembed）。DeepSeek 官方**无 embedding 接口**（已在《RAG-OSS-选型实测》核实）。
2. **检索链路加 rerank**：初召回 top_k 放宽（如 50），重排后只取 top 3~5 喂给模型，是精度提升最大的一环（CSDN 实战文与项目 SOP 双源印证）。
3. **向量库起步用 Chroma/pgvector**，不要一开始上 Milvus 集群。

---

## 5. 与本项目 LangGraph 主线的衔接

| 维度 | LangGraph 路线（项目现状） | DSH 路线（本调研） |
| --- | --- | --- |
| 形态 | 精细控制检索的工程 pipeline | 对话式 Agent 产品 |
| 编排 | 自研（对照实验价值所在） | 框架内置 loop |
| RAG 接入 | 组件级开源 + 自研切分/编排 | 插件/MCP 接入 |
| 复用点 | — | **embedding 本地化方案可回填** |

**可落地复用结论**：DSH 生态已验证"本地 bge 系 embedding（Ollama/ONNX）+ Chroma"是可行的离线向量检索组合，这直接回答了《RAG-OSS-选型实测.md》§4 未决的 embedding 来源问题。若本项目要为 LangGraph 补向量节点，可优先评估 `bge-small-zh`（本地 ONNX，95MB）或 `bge-m3`（Ollama）作为 embedding 来源。

---

## 6. 风险与边界

1. **DSH 处于 developer preview，API 破坏性变更频繁**（v0.1→v0.2 已多次；部分插件明确要求 `>= 0.1.0-rc.6/rc.7` 或 `0.1.2+`）。基于 DSH 做生产交付风险高。
2. **第三方插件在安装时即在本机运行**，多个收录站明确声明"listing is not an endorsement，安装前自行审阅源码"。密钥、业务数据安全须自审。
3. **同名插件冲突**：`dsh-memory` 至少 4 个同名实现，安装须用 `github:owner/repo` 精确锚定（可再钉 commit 哈希）。
4. **Node 版本要求不一致**：不同插件要求 Node 18 / 22.5+ / 22.19+ 或 24，需对齐运行环境。
5. **概念边界**：记忆插件 ≠ RAG。前者是"少量高价值事实的确定性注入"，后者是"海量文档的语义检索"，选型前须先明确业务是哪种。
6. **本报告未实测**：所有插件可用性、中文召回效果、版本兼容性均来自检索，落地前必须复现《RAG-OSS-选型实测.md》的实测方法。

---

## 7. 待确认项

- [ ] 业务目标形态：是要"对话式 Agent + 知识库问答"（DSH 路线），还是"工程化 RAG pipeline 对照实验"（LangGraph 路线）？二者决定完全不同。
- [ ] 是否接受 developer preview 的 DSH 作为底座，还是仅借鉴其插件生态/embedding 方案？
- [ ] 知识规模与隐私约束：本地离线（Chroma）还是需云端/多租户（Milvus）？
- [ ] embedding 落地：`bge-small-zh`（ONNX）与 `bge-m3`（Ollama）二选一，需本机实测中文命中率。

---

## 8. 来源清单

- DeepSeek Harness 官方仓库：https://github.com/deepseek-ai/deepseek-harness
- 官方文档站：https://deepseek-harness.github.io/deepseek-harness/ 与 https://deepseek.com/harness/en/
- Cordis 框架与论文：https://github.com/cordiverse/cordis
- 百度百科「DeepSeek Harness」（生态规模数据，第三方口径，未独立核实）
- Zilliz 官方博客《给 DeepSeek Harness 接入 Milvus》（Plugin vs MCP vs Skill 论证）
- 社区插件收录站：ai-develop.top、deepseekharness.io、himcp.ai、skillhub.cn（各插件 README 二次改写，非官方背书）
- 本项目既有：《RAG-OSS-选型实测.md》（2026-10-13）、《references/harness-sources.md》（2026-10-12）
