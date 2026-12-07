# Playground 前端约定

## 页面与组件

| 页面 | 入口 | 主要模块 |
| --- | --- | --- |
| Playground | 默认页，`?session=<id>` 可续聊 | `shell.jsx` 统一侧栏和导航，`playground.jsx` 聊天头部、消息、欢迎示例和编辑器 |
| Agent 配置 | `?page=config&tab=prompt` | `configuration.jsx` 的 Prompt、Skill、Tools 和模型 |
| 运行记录 | `?page=runs` | `runs.jsx` 的运行表格、快照和分项抽屉 |
| 公共 | 三页共享 | `components.jsx` 的 Badge、Tabs、抽屉、JSON、Markdown，`trace.jsx` 的内嵌工具轨迹与详情 |

`main.jsx` 保存当前会话、增量消息和配置选择。`api.mjs` 处理 NDJSON 流、状态词、时间及可用度显示。组件使用 React、Lucide、React Markdown 和 GFM 扩展，版本差异使用 JSDiff。页面查询参数支持回退、前进与恢复当前会话。

## 状态约定

- 当前 Prompt 与 Skill 选择保存在浏览器，并随每轮任务提交。草稿保存在当前浏览器，另存后产生持久化 Markdown 新版本。只有显式启用已保存版本才影响下一轮。
- 历史会话、Run 汇总与消息、事件、Token 数据均取自现有记录。空会话在服务进程内可见；已运行会话可跨服务重启恢复。运行结束状态表示执行链路结束，业务结果仍以实际回读为准。
- 会话多操作入口在悬停、键盘聚焦或触屏时可用。删除需二次确认，服务端拒绝删除运行中的会话，并在后续加载和运行请求中检查持久化删除标记。Run 文件独立保留。
- Tools 页区分 Discovery 端点工具、本轮初始绑定数量与上次实际 HTTP 请求数量。目录筛选只更新表格，原始工具定义随 Run 保留。
- 模型和工具权限展示来自服务端。业务读写权限由 NocoDB MCP APIToken 决定；Runtime 只提供调用结构、工作空间、应用归属、停止、预算和超时校验。模型配置通过环境变量修改，Tools 提供连接测试和查看 Schema。
- 模型和 MCP 的密钥仅由服务端处理。Markdown 跳过原始 HTML 和外部图片请求。配置快照和 JSON 导出使用已有服务端脱敏结果。

## 组件规范

- 颜色、字号、间距、圆角、边框与阴影统一在 `style.css` 的 `:root`。正文 14 px、辅助 12 px、页面标题 20 px。间距使用 4 px 倍数，普通组件圆角 8 px，编辑器圆角 16 px。
- 白色主界面、浅灰侧栏、紫色主操作，语义 Badge 以文字区分状态。图标来自 Lucide，纯图标按钮提供可访问名称。
- 抽屉通过原生 `dialog` 管理焦点、Escape 和背景。Tab 支持方向键和 Home/End。工具与 JSON 用原生折叠组件。加载、错误、禁用和空态复用公共组件。
- 聊天内容区最大宽度 820 px。用户离开底部后暂缓自动滚动，回到底部可恢复。输入和运行状态固定在底部。窄窗使用侧栏覆盖层，表格在自身容器横向滚动。

## 浏览器验收

使用临时 Chrome 配置和真实 Express、Agent Core，模型与 NocoDB 使用本机协议替身。查看桌面欢迎页、Prompt、运行表格、工具抽屉以及 390 px 窄窗。交互覆盖示例填入、Enter 与输入法保护、Markdown、流式多轮、停止、历史恢复、Prompt 草稿/差异/显式启用、Skill 开关、工具 Schema 及历史快照与导出。
