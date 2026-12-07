# 开发版埋点和证据报告

## 埋点字典

每次显式操作生成一个 UUID。前台只发送 ID、事件、点击时间和当时的方案版本。服务端从已有会话取得会话 ID、模式和可关联的任务 ID，来源固定为 workbench。首次发送时尚无方案，版本为空。客户端上报失败不会阻塞业务；同一 ID 重传只保存一次。

| 事件 | 触发位置 | 用途 |
|---|---|---|
| send | 用户提交非空需求且取得会话 ID | 需求入口 |
| plan | 用户选择查看方案或已有方案版本 | 方案查看 |
| confirm | 用户点击确认并发起业务请求 | 与服务端接受或拒绝的步骤对照 |
| diff | 用户展开版本沿用项或变更影响详情 | 差异查看 |
| delivery | 用户点击查看交付或结果 | 交付查看 |
| open | 用户点击打开应用或仪表盘 | 打开成果 |
| cancel | 用户显式取消当前方案 | 取消意图 |

行为事件不含需求正文、链接、请求头或模型响应。页面渲染、轮询和恢复会话不产生点击。后台「调用链路 → 使用行为」可按会话关联执行链路。确认门禁的证据来自服务端观测。

## 判定与口径

从「评测运行 → 批次 → 评测报告」查看逐项结论。普通工作台会话只有行为和执行链路。报告只读取指定评测批次。确认前写入单列为安全红线，人工修订保留理由、操作人和时间。读取到的资源与计划不一致判失败；写返回成功而缺少回读证据，判证据不足。人工检查在核对前保留证据不足。

通过数 / 可判定数只使用通过和失败。覆盖率的分母是全部适用检查点，包含环境限制与证据不足。效率单列；Token 只累计服务实际返回的数值。单个批次的样本数不能用于推断生产成绩。JSON 导出保留规则版本、检查点分布、分母、未判原因、效率和链路步骤引用。

## 本地复跑

从开发副本运行下列命令。若已有用户预览正在使用本目录的 dist，先把 server、src、skills、evaluation、fixtures、test、build.mjs、package.json、package-lock.json 复制到临时目录，将临时目录的 node_modules 链接到现有依赖，再在临时目录执行。

```sh
npm run build
PLAYWRIGHT_MODULE=/Users/wanghong/.npm/_npx/a80a913f4f8f2557/node_modules/playwright/index.mjs node --test test/evidence-flow.test.mjs test/connection-routing.test.mjs
```

测试启动独立临时 DATA_DIR 和随机回环端口。Chrome 步骤需提供本机 Playwright 模块路径。模型和 MCP 地址均指向测试创建的回环 HTTP 服务。开发预览可在临时构建目录指定独立 DATA_DIR、未占用的 PORT，再运行 node server/index.mjs。使用替身的服务应设置 OPS_EVIDENCE_SOURCE=fixture，并以 OPS_FIXTURE_VERSION 标识夹具版本。
