# Tech Debt Tracker — 技术债追踪

| 优先级 | 描述 | 根因 | 预计影响 | 状态 |
|---|---|---|---|---|
| P1 | RAG-PRD 的中文语料/Q0/Q1 前提与本轮官方 Markdown 方案冲突 | 研究结论晚于 PRD | Coding Agent 可能沿旧方案实现 | 待同步 |
| P2 | 当前 chat graph 与 NocoDB planning graph 分开初始化，RAG 路由接入点需实测 | 运行时分阶段演进 | 接入时可能重复维护 system prompt | 待 RAG-007 处理 |
