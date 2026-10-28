# 工作台工具目录与契约

本地CLI和HTTP共用 app/core.py；当前无需MCP即可由Codex调用。没有把MCP配置样例或Skill文件误认为已接通外部工具。所有请求字段在服务层校验，数据库以参数绑定执行，不存在任意SQL或shell接口。

## 已实现的工作台工具

| 类别 / 能力 | CLI入口 | 关键输入 → 输出 | 副作用 / 失败 |
| --- | --- | --- | --- |
| 环境检查 | doctor | 工作目录 → 必需文件、Python、状态目录 | 无业务变更；缺项退出2 |
| 项目索引 | list / show ID | 项目标识 → 项目、阶段、任务、来源和事件 | 只读；不存在404 |
| 新项目 | new --name --goal | 名称/目标 → 新项目及8份草稿 | 创建SQLite状态和产物；不覆盖旧项目 |
| 产物保存 | artifact ID --stage --source --expected-hash | 文本文件、hash → 新内容与revision | hash或revision过期409；不支持任意目标路径 |
| 来源导入 | import ID --stage --source [--stage-copy] | 用户授权本地md/txt/json → 来源快照及台账 | 原件只读；最大2MB；快照不等于内容核实 |
| 任务创建 | task ID --stage --title --done-when | 阶段/目标/完成标准 → todo | 必填校验；记录事件 |
| 任务推进 | task-state ID TASK --status --proof | 合法状态和证据 → 状态 | 同时最多一个doing，done无证据拒绝 |
| 业务决定 | decision ID --stage --title --rationale --actor | 结论、依据、真实来源主体 → 决定记录 | 新决定可能使旧批准失效；不得伪造用户决定 |
| 阶段检查 | check ID [--stage] | 当前产物和状态 → ready/errors | 只读；结构与人工质量判断分开 |
| 上下文 | context ID [--stage] | 当前任务和必要资料 → Markdown工作包 | 只读；不启动模型执行 |
| 会话交接 | handoff ID | 当前状态 → handoff.md | 覆盖该项目交接快照，原始事件保留 |
| 来源登记 | 网页“＋来源” | title/kind/locator/note + revision → 台账 | URL不自动抓取；本地路径需工作区内已存在 |
| 人工审阅 | 网页“人工审阅并批准” | reviewer/note + revision → 绑定hash的审阅 | 前置检查不通过拒绝；CLI无批准命令 |

所有CLI命令形式为 `python3.12 scripts/pm.py <command>`；支持 `--workspace` 指定隔离测试状态目录。退出0表示命令完成，2表示输入、依赖或业务检查错误；doctor/check输出须读取业务字段，不只看进程退出码。

## HTTP

GET `/api/session` 返回当前本地会话令牌；`/api/projects`列表；`/api/projects/<id>`详情；`/artifacts/<stage>`产物；`/context`上下文。

POST `/api/projects`创建；项目路径下 `/tasks`创建任务、`/tasks/<id>`推进、`/artifacts/<stage>`保存、`/evidence`登记来源、`/decisions`登记决定、`/approve`人工审阅、`/handoff`导出。除创建与交接外，写入带当前revision。保存额外带expected_hash。错误返回 `{error:string}` 与400/403/404/409/413等状态；前端显示原因，不静默吞错。

服务仅回环地址、严格Host校验；写入需同源Origin及当前X-PM-Token。不提供CORS、任意文件读取、外部代理或命令执行接口。静态资源只允许固定三项；SQLite和workspace目录不静态暴露。上限600KB请求、500KB产物。

## 依赖环境提供的工具

Codex文件读取、命令执行与网页检索取决于当前客户端与授权；Skill描述流程，不授予权限。外部网页研究应优先原始资料，保留时间、来源和支持边界。企业日历、文档、工单连接器未在本版配置；需要实际任务与账号后再接入。

## 尚待接入的工具

ABS 25个应用搭建工具是独立业务产品契约，不是此工作台内建能力。工作台能编写、审阅和交接其PRD/方案/测试；不能因导入ABS案例而真实创建NocoDB应用。
