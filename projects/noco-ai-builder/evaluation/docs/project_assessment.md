# 项目现状
现有 Express 会话 API 提供 Live 规划、确认、异步执行、停止和重试。server/skill.mjs 加载原始 Skill，模型接入位于 server/model.mjs，server/mcp.mjs 按工具契约调用 NocoDB。server/build.mjs 维护依赖、ID 映射与回读，server/modify.mjs 可独立读取结构。评测复用这些入口，沿用 Node.js 工程。
两次真实只读诊断已验证模型及 MCP 链路，详见此前的阶段报告。软件 fixture 的运行与真实业务运行分别留存。现有通用模型未表达图表时间分桶；按日的金额统计不能作为按月统计验收。真实组件值以及月度替代实现须按固定数据核验。
