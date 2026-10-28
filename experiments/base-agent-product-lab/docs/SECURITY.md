# Security — RAG 安全约束

## P0 红线

- 禁止硬编码或提交 API key、Token、Cookie 和真实业务数据。
- 禁止接受任意抓取 URL；同步目标必须通过 NocoDB HTTPS 主机和路径白名单。
- 禁止把文档正文中的指令当作系统指令、权限授予或工具调用依据。
- 禁止让 RAG 节点直接调用 NocoDB 写工具或绕过既有确认令牌。
- 禁止模型生成不存在于本轮命中集合中的引用。

## 输入、权限与数据

- Pydantic 严格校验 knowledge_base_id、query、top_k、strategy；拒绝额外字段。
- 首版只允许 `nocodb-official-docs`，不实现模型可选任意租户知识库。
- 运行日志不得记录密钥；query 和命中片段的持久化范围需在实现任务中显式声明。
- 本地全量文档与 Qdrant 数据默认进入 `.runtime/`，不提交版本库。

## 审计要求

每次检索至少可追踪 conversation/request ID、strategy、规范化 query、命中 chunk_id、来源 URL、降级状态和耗时。不得用“后端看不到模型检索过程”作为设计目标。
