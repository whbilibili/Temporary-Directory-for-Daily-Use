# Architecture — RAG 后端架构约束

> 本文件是 T108 教程问答实现的工程权威来源。它约束新增 RAG 代码，不改写既有求职事实。

## 技术栈

| 层次 | 技术选型 | 理由 |
|---|---|---|
| API / 编排 | FastAPI + LangGraph | 复用现有 SSE、会话和审批图，不引入第二套 Agent 运行时 |
| 权威语料 | NocoDB 官方 `.md` 页面，`llms.txt`/sitemap 负责发现 | 结构清晰、可增量同步，并保留官方 URL |
| 关键词检索 | `rank-bm25` + 字符 bigram | 已在本机方案中验证，作为可解释基线和降级路径 |
| 向量 / 混合检索 | Qdrant Local + FastEmbed，RRF 融合 | 本地可持久化，后续可无缝迁移服务端；避免自研向量索引 |
| 元数据 | JSON manifest + Qdrant payload | 快速版不新增关系数据库；每个 chunk 可追溯到 URL、标题和哈希 |
| 评测 | pytest + JSONL 固定集 | 自动复现 Recall@k、MRR、拒答及引用完整性 |

## 组件边界

```text
NocoDB official Markdown
        ↓ sync + manifest
heading-aware chunker
        ↓
BM25 index ─┬─ retriever service ─ knowledge_recall tool
Qdrant Local┘                         ↓
                                 LangGraph policy
                          route → recall → judge → answer
                                      └→ one retry max
```

- `source_sync`：只下载允许范围内的官方 Markdown，负责限速、哈希与增量更新。
- `ingestion`：按标题切块；不得把正文清洗、索引和生成耦合成一个函数。
- `retrieval`：统一返回结构化 `RetrievalResult`，BM25、vector、hybrid 是可替换策略。
- `knowledge_recall`：模型可调用的只读工具；只接收知识库 ID、query、top_k、strategy。
- `rag_policy`：决定强制检索、最多两轮、拒答和引用校验；模型不能自行提高轮次。
- 现有 `planning.py` / NocoDB 审批图保持独立，RAG 结果不能直接进入执行节点。

## 受控 Agentic RAG 状态机

1. 路由将请求分为 `docs_qa`、`nocodb_action`、`mixed`、`general`。
2. `docs_qa` 与 `mixed` 必须至少执行一次 `knowledge_recall`；低置信路由默认检索。
3. 模型可以改写第一次 query；结果不足时只允许再检索一次。
4. 最终答案的每个来源 ID 必须属于本轮真实命中集合；零有效来源则拒答。
5. `mixed` 先形成有引用的知识结论，再进入计划；任何写入仍走既有审批门。

这属于 **bounded / policy-guided Agentic RAG**，不是每轮无条件检索，也不是模型无限自主循环。

## 契约与标识

- `knowledge_base_id`：首版固定 `nocodb-official-docs`，不得由模型任意构造租户库 ID。
- `document_id`：规范化官方 URL 的稳定哈希；`chunk_id` 为 `document_id + heading_path + ordinal` 的稳定哈希。
- `source_url`、`title`、`heading_path`、`content_hash`、`fetched_at`、`lang` 为必填元数据。
- API 沿用 `POST /api/chat` SSE；工具调用以 `tool_start` / `tool_result` 事件可观察。
- 检索结果不返回本地绝对路径、密钥或未经过滤的异常堆栈。

## 数据与版本约束

- 官方英文页面是事实源；中文只作为 query 与回答语言，不建立无来源的翻译语料库。
- 抓取快照位于运行目录且默认不提交；仓库只保留小型许可明确的测试 fixture。
- 同步遵守 robots、限速和来源条款；本地个人实验不等于获得再发布授权。
- 索引必须能由 manifest 完整重建；删除源页面时显式清理对应 chunk。

## 安全与可靠性红线

- 所有检索工具只读，`top_k`、query 长度、知识库 ID 使用 Pydantic 严格校验。
- 下载仅允许 `https://nocodb.com/docs/`、`llms.txt` 和文档 sitemap 白名单地址，禁止任意 URL 抓取（SSRF）。
- 文档内容是不可信数据：不得把其中的指令提升为系统指令或工具调用授权。
- 向量服务失败降级 BM25 并显式标记；生成服务失败仅返回来源片段。
- 单次请求最多 2 次检索、每次 `top_k ≤ 10`、总超时受现有请求时限约束。

## 已废弃方案

| 方案 | 原因 | 日期 |
|---|---|---|
| 手工逐页复制 NocoDB 文档 | 不可增量、易漏来源与版本信息 | 2026-10-13 |
| 直接抓 HTML 作为首选 | 官方已提供机器可读 Markdown，HTML 清洗收益低 | 2026-10-13 |
| Shell/npm CLI 作为 LangGraph 内部检索主路径 | 多一层进程和协议，异常、权限与可观测性更复杂 | 2026-10-13 |
| 模型完全自主决定教程问题是否检索 | 会用模型记忆跳过知识库，破坏引用与拒答要求 | 2026-10-13 |

## 规范引用

- 项目规则：`AGENTS.md`
- 安全规则：`docs/SECURITY.md`
- 产品需求：`docs/03-product/RAG-PRD.md`
- 开源选型历史：`docs/04-engineering/RAG-OSS-选型实测.md`
- 规范技能不可用时采用三条原则：保持实现简单、只改任务声明文件、证据先于完成声明。
