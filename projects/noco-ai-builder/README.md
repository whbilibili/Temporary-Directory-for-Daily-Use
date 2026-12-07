# 多维表格智能助手

三栏式 NocoDB AI 工作台。应用规划、人工确认、MCP 执行与回读校验均走同一套方案和任务契约。

## 本机运行

需要 Node.js 20.20 或更新版本。

```sh
npm ci
npm run dev
```

浏览器打开 [http://127.0.0.1:4386](http://127.0.0.1:4386)。`npm run dev` 构建前端并启动服务，`npm start` 使用已有前端构建。可用 `PORT` 更换端口。服务默认仅监听本机。

## Mock Mode

在首页选择「客户关系管理系统」并发送。右侧可查看字段、关系图、数据、视图、仪表盘和执行依赖。试着发送「增加一张风险管理表」或「不需要模拟数据」，然后确认对应的方案版本。Mock 应用、数据和交付结果均保存在本机，并标记为模拟执行。

搭建后可以在当前会话发送「在客户表增加预算金额字段」或「在当前应用中增加一张风险管理表，并在仪表盘中展示风险分布」。执行中可停止后续任务，恢复时会保留已通过校验的结果。

## Live Mode

1. 将 `.env.example` 复制为 `.env`，在服务端填入 `MODEL_API_KEY`。默认使用 DeepSeek 的 `deepseek-flash`。可改 `MODEL_BASE_URL`、`MODEL_NAME` 和 `MODEL_THINKING` 接入其他提供 JSON 输出的 OpenAI 兼容接口。
2. 在 NocoDB 创建 MCP 连接，使用 NocoDB 提供的 Streamable HTTP 地址与凭据。在「连接设置」保存并测试，选择有相应访问和写入权限的工作空间。如果 Codex 配置在 `http_headers` 中提供 `x-api-key`，在认证方式中选择「NocoDB API Key（x-api-key）」。也可使用 `NOCODB_MCP_URL`、`NOCODB_MCP_TOKEN`、`NOCODB_MCP_AUTH_HEADER` 和 `NOCODB_WORKSPACE_ID` 配置。
3. 切换至 Live 并开始会话。确认前仅调用列举、读取与预检查工具。执行结果以 MCP 回读为准，打开应用使用 `getAppUrl` 返回的入口。工具未开放时，对应任务会显示为跳过，并保留其预览。

[NocoDB MCP 文档](https://nocodb.com/docs/mcp) · [DeepSeek 模型文档](https://api-docs.deepseek.com/quick_start/pricing/)

每次任务均绑定确认时的工作空间、应用、方案版本与 MCP 连接。删除、批量覆盖与可能丢失值的类型或选项变更需要专项确认。真实记录写入结果无法安全核对时，任务会停在未校验状态，等待核对。模拟批次通过「模拟数据标识」字段追踪，可按记录回读和恢复。

## 代码与验证

- `src/` 提供 React 三栏工作台、方案预览和执行日志。
- `server/plan.mjs`、`server/build.mjs`、`server/modify.mjs` 分别实现 Plan、Build、Modify。`prompt.mjs` 和 `model.mjs` 维护规划提示词与模型调用，`mcp.mjs` 负责连接、工具发现和调用。
- `skills/abs-app-builder/` 保存原始 Skill 与 NocoDB 运行适配。规划时加载相关流程和领域资料。执行或重试前重新加载 Skill，方案和执行日志会显示名称与修订标识。
- `server/schema.mjs` 定义结构化方案、字段和关系校验。单机状态和设置保存到 `DATA_DIR`，默认 `.data`，目录和文件均仅向当前系统用户开放。
- `npm test` 在临时目录执行方案校验、Mock 停止与恢复、修改审批、Live MCP 协议和故障恢复测试。测试使用本机 MCP 测试服务。
