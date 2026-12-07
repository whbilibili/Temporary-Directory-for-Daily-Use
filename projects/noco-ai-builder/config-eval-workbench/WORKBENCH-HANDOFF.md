# NocoDB AI 搭建助手用户工作台

## 启动

进入 `config-eval-workbench`。独立检出时先执行 `npm ci`，再执行 `npm run dev`，打开 <http://127.0.0.1:4388/>。

需要隔离的 Mock 数据时，可在开发副本目录执行下列命令。命令直接启动服务，不加载 `.env`，并使用新的数据目录。

```sh
npm run build
DATA_DIR="$(mktemp -d)" PORT=4389 NOCODB_MCP_URL= MODEL_API_KEY= DEEPSEEK_API_KEY= node server/index.mjs
```

打开 <http://127.0.0.1:4389/>，在顶部模式入口选择「模拟」。接口验收命令为 `npm test`。其中 `test/workbench.test.mjs` 在进程内使用替身模型和 MCP 协议响应。

## 开工盘点

| 类别 | 开工证据 | 本次处理 |
| --- | --- | --- |
| 已有能力 | 会话、方案版本、确认、停止、任务依赖、逐项回读和应用链接 | 复用原运行时及写入门禁 |
| 缺少可用状态 | 缺少稳定的执行编号与确认时的目标快照。写入成功但回读失败可以表现为普通失败，映射中的对象可能还未验证 | 保存目标与编号，区分确定失败与待核对；通过实际回读任务判断交付和链接 |
| 展示调整 | 对话中的确认卡与右侧方案分离，执行卡显示百分比，历史会话缺少状态 | 右侧集中展示方案、执行和交付；对话保留澄清和跳转；会话栏显示任务状态 |

## 改动位置

| 位置 | 内容 |
| --- | --- |
| [src/main.jsx](src/main.jsx) | 顶栏上下文、会话状态、刷新恢复、窄屏入口、继续修改 |
| [src/workspace.jsx](src/workspace.jsx)、[src/task-workspace.jsx](src/task-workspace.jsx)、[src/plan-scope.mjs](src/plan-scope.mjs) | 方案范围、版本差异、专项确认、执行与交付面板 |
| [src/run-feedback.mjs](src/run-feedback.mjs) | 业务步骤、状态标签、依赖阻塞文案 |
| [server/index.mjs](server/index.mjs)、[server/agent-session.mjs](server/agent-session.mjs) | 目标澄清、方案快照、可执行能力与确认参数校验 |
| [server/build.mjs](server/build.mjs)、[server/mcp.mjs](server/mcp.mjs)、[server/store.mjs](server/store.mjs) | 写入边界、回读证据、停止和重启恢复 |
| [test/workbench.test.mjs](test/workbench.test.mjs)、[fixtures/workbench.mjs](fixtures/workbench.mjs) | 本地接口验收与合成协议替身 |

## 验收记录

| 检查 | 状态 | 证据 |
| --- | --- | --- |
| 目标澄清与方案预览 | 通过 | Chrome 与实际接口覆盖缺目标澄清、指定订单表、仅看方案，以及确认前零写入 |
| 版本差异与确认 | 通过 | Chrome 看到新增截止日期和保留的关联，历史版本没有确认入口。接口拒绝过期版本、错误模式、错误空间及切换后的目标；缺少建应用能力时拒绝执行 |
| 进度、会话切换与恢复 | 通过 | Chrome 覆盖执行中刷新、切换再返回、目标写保护。接口覆盖停止、重启后执行中断和待核对 |
| 部分完成与结果不明 | 通过 | Chrome 与替身接口覆盖关联明确失败、已写入后超时、写入后回读失败。两张表仍显示为已交付，超时和回读异常各只有一次写调用 |
| 交付及继续修改 | 通过 | Chrome 覆盖逐项已回读、替身应用与仪表盘链接、查看确认版本与继续修改。接口核实组件回读和范围外两张表的结构一致 |
| 窄屏 Mock | 通过 | 390px Chrome 走通抽屉查看、确认、交付和返回方案；模拟结果无真实应用链接 |
| 运营后台回归 | 通过 | 开发副本 `npm test` 通过，覆盖运营后台的本地协议回归。运营路由、组件和题库文件的基线校验一致 |
| 冻结 MVP 与原评测材料 | 通过 | MVP 的 35 项 SHA-256 校验通过，开发副本登记的评测文件校验一致 |
| 真实模型、真实 NocoDB、正式业务评测 | 未验证 | 按任务范围，仅使用本地 Mock 和协议替身。替身链接用于验证页面显示与 URL 传递 |

明确的工具失败仍可按既有入口重试。写入或回读结果不明时，用户工作台保留该项为未核验，需先在目标应用核对。增量交付中的「已核实结构未变」覆盖实际比较通过的表结构，比较不包含表中记录。

旧方案按照已有版本和目标恢复。旧版本没有保存的字段原值或工作空间名称时，页面显示可用记录或工作空间标识。
