# Agent Playground 真实验收

本机 [Playground](http://127.0.0.1:4390) 使用测试空间 `w8qchllj`、DeepSeek 官方 `deepseek-flash`、业务 System Prompt V1.0、11 个原始 Skill 文件。协议文件为 `protocol/playground-v1.md`。每条记录独立保存实际 system 文本、版本、校验过的工具 Schema、逐步工具绑定、发起方、授权与读写结果。以下链接由正在运行的实验台提供。

## 实际搭建结果

[打开验收会话](http://127.0.0.1:4390/?session=0cd03c20-eaa6-4c53-8808-bbc6adecdaca) · [打开实际 CRM](https://app.nocodb.com/w8qchllj/p9ppd2qwtzuzuqd)

V1 由真实模型提交。V2 只修改描述，确认绑定 `31b7bd6f-a114-47e7-bac6-f08b5bd939be`、当前会话和原连接。第一次执行创建四表、8 个业务字段、3 个关系及 20 条合成记录。首次独立回读发现四个默认 Grid 的名称与方案不符。按同一 V2 授权续建后，22 个 Runtime 只读调用取得最终证据，54 项检查全部通过，包括 15 组记录间链接。权威访问 URL 来自 getAppUrl。另有一条专项测试的客户记录，保留在真实测试表中。专用字段「验收临时状态」经历创建、修改和删除，删除后 listFields 已无该字段。

## 工具与权限

旧实现 `executionAccess` 仅将固定 47 个读工具及 5 个特定创建工具送往执行分支，其余 188 个直接拒绝。当前从受信任 MCP 连接注册 240 个业务工具。Full 的新会话提供 240 个 MCP 工具及 1 个方案工具。实测原生 Discovery 提供 58 个 MCP 目录项，其中只有 listTools 与 callTool 常驻给模型，动作时按需展开。普通修订轮另有 1 个方案修订工具。数量以每次模型 HTTP 请求审计为准。连接自报 MCP Server 1.0.0，未取得产品具体部署版本与 Edition。[官方端点说明](https://nocodb.com/docs/mcp/connections)

当前较宽凭据采用 workspaceOnly。listWorkspaces、listRoadmapItems、getRoadmapItem、listRoadmapComments 缺少可核验的测试空间参数，仍依赖实际参数与资源归属；whoami 已改为连接时由 Runtime 采样一次的身份预检，不向模型暴露。真正隔离的凭据可走原生权限路径。其他工具仍依赖实际参数、资源归属、服务端授权和平台权限。完整清单在 Full Run 的 mcp.catalog。未对每个工具执行真实业务操作。

## 原因与实验观察

问候旧 Run 的模型响应包含 listBases，未出现 Runtime 主动 scope_check。Skill 的 NocoDB Plan 参考提到预读应用名称，完整工具目录也包含带先查询倾向的原始描述。单条旧轨迹无法单独归因给某一段文本。本轮保留 V1.0 和 Skill 原文，单列运行协议说明目录及空间绑定的含义和 Skill 流程的适用范围，未实现关键词路由。普通问候、感谢、能力介绍与纯设计原则样本均未发起业务调用。单选 Schema 的 Discovery 样本仍出现一次多余的应用清单查询。

## 逐轮依据

绑定数含本地协议工具。发现次数为模型调用 listTools 的次数；业务派发数为模型动作真正发往 MCP 的次数。Runtime 的归属核验及独立结束回读另记在原始事件。每个对照使用独立新会话，成对读任务没有改变业务状态。耗时含握手和发现；样本不足以选定全局最优策略。

| 任务与 Run | 策略 | 首请求工具数 | 工具发现 | 业务派发 | 模型请求 | 输入 Token | 输出 Token | 秒 | 循环终态 |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| [原始问候复现](http://127.0.0.1:4390/api/runs/0a85f98d-3f46-4c91-8537-91850878fe2e) | 旧版 | — | 0 | — | 2 | 66329 | 405 | 43.08 | completed |
| [问候 Full](http://127.0.0.1:4390/api/runs/77801594-723e-4585-b50d-a8f1fdd35701) | full | 241 | 0 | 0 | 1 | 111668 | 159 | 42.26 | completed |
| [问候 Discovery](http://127.0.0.1:4390/api/runs/92f18ab9-12f7-4c43-a9a0-d778a5f7ebca) | discovery | 59 | 0 | 0 | 1 | 38217 | 182 | 50.06 | completed |
| [能力介绍](http://127.0.0.1:4390/api/runs/ecb4a4f0-cfe6-48fe-a717-ec727ccf5fe3) | discovery | 59 | 0 | 0 | 1 | 38220 | 333 | 53.52 | completed |
| [感谢 Full](http://127.0.0.1:4390/api/runs/d3e0648d-8366-4d06-9e89-b113fcab61e1) | full | 241 | 0 | 0 | 1 | 111739 | 56 | 17.52 | completed |
| [感谢 Discovery](http://127.0.0.1:4390/api/runs/5e300628-5b58-4df8-82fb-648a06cfee4e) | discovery | 59 | 0 | 0 | 1 | 38288 | 29 | 46.09 | completed |
| [设计原则讨论](http://127.0.0.1:4390/api/runs/142f509b-665f-469e-86ff-5c863aa9338b) | discovery | 59 | 0 | 0 | 1 | 38300 | 482 | 37.56 | completed |
| [CRM 设计咨询](http://127.0.0.1:4390/api/runs/11522171-11f2-48f7-b7e2-ca802612f3d1) | full | 241 | 0 | 1 | 2 | 224523 | 1034 | 48.0 | completed |
| [工作空间应用查询](http://127.0.0.1:4390/api/runs/a007b5c8-95a2-4030-b62e-f9f6f66f3bf1) | discovery | 59 | 0 | 1 | 2 | 77588 | 330 | 48.19 | completed |
| [指定应用结构](http://127.0.0.1:4390/api/runs/b0a1c1aa-b1fe-4e6e-81c4-31dc84bf163f) | discovery | 59 | 0 | 2 | 2 | 80773 | 1796 | 108.27 | completed |
| [CRM V1 提交](http://127.0.0.1:4390/api/runs/9e001d39-f906-47d4-8a47-97a06dbb1af6) | discovery | 59 | 0 | 1 | 3 | 119179 | 2373 | 62.73 | completed |
| [增量修订为 V2](http://127.0.0.1:4390/api/runs/bd3340c3-b478-497a-9be8-218c9853b3f7) | discovery | 60 | 0 | 0 | 2 | 87485 | 476 | 66.75 | completed |
| [确认并搭建 V2](http://127.0.0.1:4390/api/runs/e3cb15c0-f0f2-44ed-ab9e-b5e1c6e7aad3) | discovery | 59 | 3 | 26 | 19 | 1045419 | 4102 | 123.63 | completed |
| [沿用 V2 续建与逐项回读](http://127.0.0.1:4390/api/runs/2f570154-8cd7-44f5-835a-5d4624550120) | discovery | 59 | 1 | 23 | 9 | 435671 | 2512 | 83.87 | completed |
| [单选字段创建](http://127.0.0.1:4390/api/runs/a85a82e8-66b4-4ef8-8bf4-0c06a3783438) | discovery | 59 | 1 | 4 | 6 | 249203 | 726 | 45.84 | completed |
| [独立模拟记录创建和回读](http://127.0.0.1:4390/api/runs/be1fd818-9fe6-47a8-962b-f6e3f9e1ea36) | discovery | 59 | 0 | 7 | 8 | 314838 | 706 | 43.53 | budget_exceeded |
| [单选字段修改](http://127.0.0.1:4390/api/runs/3c949397-05c7-40c3-838b-4863cc70864e) | discovery | 59 | 1 | 3 | 5 | 203166 | 480 | 42.7 | completed |
| [专用字段删除及核实](http://127.0.0.1:4390/api/runs/1a1191da-3465-4dca-99c3-37dc8fcb4400) | discovery | 59 | 1 | 5 | 8 | 325986 | 751 | 51.22 | completed |
| [单选 Schema Full](http://127.0.0.1:4390/api/runs/474b63ca-eada-4b47-9c1d-060bd95627bb) | full | 241 | 0 | 1 | 2 | 223659 | 429 | 43.8 | completed |
| [单选 Schema Discovery](http://127.0.0.1:4390/api/runs/fa7f462f-9512-415f-9bee-bf17883444e9) | discovery | 59 | 1 | 2 | 3 | 123588 | 743 | 52.8 | completed |
| [大方案达到预算](http://127.0.0.1:4390/api/runs/b4053406-6415-497e-8006-34c3bef9b455) | discovery | 59 | 0 | 1 | 8 | 405469 | 27430 | 131.55 | budget_exceeded |
| [发现阶段连接失败](http://127.0.0.1:4390/api/runs/e7e6af6b-3283-4b19-a21b-141e9531d0da) | discovery | — | 0 | 0 | 0 | — | — | 10.47 | failed |

## 验收边界

- 大型 CRM 第一次在默认每请求 4096 输出 Token 下生成不完整工具参数，多次修正后耗尽模型预算。缩小验收范围后四表方案通过。现支持分段暂存、完整校验后提交，已做本地契约测试，超长方案仍需另行实测。
- 独立记录专项在写入后已通过 getRecord、countRecords 回读；当轮达到 8 次模型调用预算，未产生最终助手答复。首轮 CRM 的助手结尾也只有一个字。业务结论使用真实回读。模型链接和文字偶有错误，应对照系统验证区。
- 核验器会保守标记复杂视图配置、计算字段选项与组件内部配置，当前矩阵没有验证高级仪表盘、权限变更、外部执行或所有 MCP 操作。对结果未知的写入，先核对资源再考虑续建。
- Chrome 已检查真实方案卡片、表结构 Tab、关系图、非模态聊天与窄窗布局。原 MVP 测试与 Agent Next 契约测试分别运行。
