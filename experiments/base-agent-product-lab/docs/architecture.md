# 本地 Agent 架构

2026-10-13。基础运行时见 [应用说明](../app/agent-runtime/README.md)，实施计划见 [本轮计划](plans/2026-10-13-agent-runtime.md)。这是本地补做原型，与公司原 ABS 实现分开。

```mermaid
flowchart LR
  Web[Next.js 对话与执行过程] -->|POST /api/chat SSE| API[FastAPI]
  API --> Graph[LangGraph 有限循环]
  Graph --> Model[DeepSeek 兼容模型适配器]
  Model --> Graph
  Graph --> Tools[工具白名单与参数校验]
  Tools --> Data[合成商机数据]
  Tools --> Graph
  Graph -->|文本与工具事件| Web
```

## 模块

- backend/agent_server/main.py：配置、会话、请求校验、流式 API、错误边界。
- model.py：演示 / 兼容接口适配、文本和工具调用片段组装；DeepSeek 首版关闭 thinking，不展示或保存思考内容。
- runtime.py：agent → tools → agent，有工具调用就执行并反馈；没有调用结束，预算触顶停止。
- tools.py：summarize_sales 参数校验和确定性统计，数据明确为合成数据。
- frontend/app：对话、模式、执行过程、Markdown 回答、停止与新会话；密钥不送前端。
- scripts/manage.py / smoke.py：本地生命周期管理和真实模型两轮验证。

每请求最多 4 轮模型 / 每轮 4 工具 / 60 秒；输入最多 4000 字符；每会话最近 10 个完整轮次，最多 100 会话、空闲 1 小时回收。全为本机开发边界，不提供生产认证、持久化、分布式或多租户能力。

写操作、人审、幂等、AppSpec、NocoDB、RAG、长期记忆与多 Agent 尚未实现。工具扩展从 Tool Schema + 白名单执行函数开始，按业务需要再拆 Adapter，不提前抽象全部接口。

## 官方资料（2026-10-13 查询）

- [LangGraph 状态与节点](https://docs.langchain.com/oss/python/langgraph/graph-api)
- [FastAPI 流式响应](https://fastapi.tiangolo.com/advanced/custom-response/)
- [Next.js 安装与环境](https://nextjs.org/docs/app/getting-started/installation)
- [DeepSeek 接口与模型](https://api-docs.deepseek.com/guides/codex)
- [DeepSeek thinking 配置](https://api-docs.deepseek.com/guides/thinking_mode/)

安装成功不能单独证明兼容性；实际构建与运行证据见 sessions/2026-10-13-01.md。
