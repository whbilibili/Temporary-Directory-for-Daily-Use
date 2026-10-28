# 决策 0004：在既有实验目录先启动通用 Agent 架构

日期：2026-10-13。状态：已实施基础运行时。

用户本轮明确暂停 NocoDB 讨论，在 base-agent-product-lab 内先计划并逐步实现本地 Agent 架构。沿用交接共识的 Next.js + TypeScript、FastAPI + LangGraph，采用本地双进程；使用用户提供的 DeepSeek 接口，默认 deepseek-flash。

选择普通聊天页面以快速验证流式与工具事件；完整 CopilotKit/assistant-ui 集成留待必要时评估。纯 FastAPI 页面更少依赖但偏离默认前端，Docker 首次构建增加启动时间，因此未选。

本轮目标是运行时，而非通用 Skill 生成器或完整 ABS Demo。新增独立任务 T106，依赖工作台 T100；原 T103 的真实业务写入、确认与幂等验收不降低，也不标记完成。先以只读合成商机工具验证模型—工具循环，随后再做 AppSpec 与确认写入。

用户给出两种模型名称后核验官方文档及 GET /models，均可用。真实模型流式和工具两轮验证见 evals/results/agent-runtime-smoke-2026-10-13.json。密钥只放本地 backend/.env，权限 600 且 Git 忽略。

初次 TypeScript 7 与 typescript-eslint 不兼容，改为已验证的 TypeScript 6；移除非必要的 Next 专用检查依赖，采用 ESLint + TypeScript 检查。首版以 uv.lock/package-lock.json 固定实际依赖。
