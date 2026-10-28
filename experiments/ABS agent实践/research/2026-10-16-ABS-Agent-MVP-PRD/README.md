# ABS Agent V1.0 MVP PRD 交付包

先读 [AgentPRD-V1.0-MVP.md](AgentPRD-V1.0-MVP.md)，再按职责阅读四个附录。本文按用户提供模板组织，已纳入后续确认：企业自研界面与 Codex 本地项目双入口、必须完成创建闭环、业务质量允许人工治理、程序创建准确性为硬门槛、交付时间无硬性要求。

应用初稿指完整表格、工作流和仪表盘均创建成功的应用。当前首轮仅验证表格搭建与修改；完整应用验收尚待工作流和仪表盘阶段补齐。

## 文件清单

| 文件 | 用途 |
| --- | --- |
| AgentPRD-V1.0-MVP.md | 按模板第 0–11 节完成的主 PRD，含指标、功能、权限、验收与里程碑 |
| appendices/01-Skills与知识设计.md | 8 个 Skill、NocoDB 设计指南、MD/JSON 设计、13 类脚本入口、领域包、AGENTS.md 正文 |
| appendices/02-执行契约与状态.md | S00–S18 全闭环、每步输入输出/校验/异常、JSON 类型、状态机、恢复和能力归属矩阵 |
| appendices/03-工具集设计.md | 25 个企业拟建工具、参数、结果、权限、副作用、超时、错误与适配验收 |
| appendices/04-表格修改与分阶段验收.md | 最新范围澄清、已有表格修改流程、差异契约、新增工具和分阶段验收 |
| reference/schemas/app-plan.schema.json | JSON Schema 2020-12，约束参考计划结构 |
| reference/examples/semantic-plan.json | 编译输入；steps 空、hash 占位，不能作为有效执行计划 |
| reference/examples/app-plan.json | 固定模板编译出的 20 步离线计划，含 2+5 合成数据 |
| reference/examples/app-plan.md | 从同一 JSON 生成的安全审阅 Markdown |
| reference/examples/sample-data.json | 独立 2 条项目、5 条缺陷数据 |
| reference/examples/boundary-fixtures.json | 状态、关联、排序、日期的隔离反例规范 |
| reference/scripts/plan_tool.py | compile/check/render/schedule 本地参考入口，无第三方依赖 |
| reference/scripts/check_reference.py | 正常与错误计划检查，不连接外部系统 |
| reference/validation.json | 本次离线验证结果 |

## 当前可运行的参考内容

在此交付目录执行（Python 3.12）：

```bash
python3.12 reference/scripts/plan_tool.py compile --input reference/examples/semantic-plan.json --output reference/examples/app-plan.json
python3.12 reference/scripts/plan_tool.py check --input reference/examples/app-plan.json
python3.12 reference/scripts/plan_tool.py render --input reference/examples/app-plan.json --output reference/examples/app-plan.md
python3.12 reference/scripts/plan_tool.py schedule --input reference/examples/app-plan.json
python3.12 reference/scripts/check_reference.py
```

`schedule` 仅返回离线可就绪步骤，可用 `--state <file>` 传 `{ "stop_requested": false, "steps": { "app:demo_app": "SUCCEEDED" } }`。停止标志为 true 返回空派发列表，UNKNOWN 依赖不就绪。**不验证服务授权、租约或真实平台状态，不得用于直接派发外部写入。**

脚本使用随包 Schema 中出现的关键字进行轻量校验，包含结构、枚举、引用、日历日期、时区、完整操作模板、DAG 与 hash；不是通用 JSON Schema 实现。生产交付必须使用完整 2020-12 校验器，并补齐能力快照校验、服务状态与真实平台验收。示例能力快照明确为合成值，计划中的 confirmed 仅代表示范决策，不能授予写权限。

参考 Schema、脚本和示例目前仅覆盖创建路径，不支持修改计划；修改契约见附录 4，相关编译、校验及适配仍为待开发项。

本次验证包含 18 项本地检查和 20 个可达的模板步骤；这不能证明 NocoDB 实例已适配，不能证明真实应用创建准确性，也不能替代人工业务质量评审。

## 未来实施目录（设计，不是本次已建产品）

```text
abs-app-builder/
├── AGENTS.md
├── README.md
├── AgentPRD.md
├── pyproject.toml / uv.lock
├── .agents/skills/
│   ├── abs-orchestrate/{SKILL.md,references/,scripts/}
│   ├── abs-task-plan/{SKILL.md,references/,scripts/}
│   ├── abs-nocodb-design/{SKILL.md,references/nocodb-app-design.md,scripts/}
│   ├── abs-plan-md/{SKILL.md,assets/,scripts/}
│   ├── abs-plan-json/{SKILL.md,references/,scripts/}
│   ├── abs-execute/{SKILL.md,references/,scripts/}
│   ├── abs-domain-defect/{SKILL.md,references/project-defect/v1/,scripts/}
│   └── abs-verify/{SKILL.md,references/,scripts/}
├── schemas/{app-plan,confirmation,execution-package,step-result,task-state,acceptance}.schema.json
├── src/
│   ├── contracts/
│   ├── orchestrator/
│   ├── services/{task,scope,operation,lease}/
│   └── adapters/{AGENTS.md,nocodb/}
├── frontend/{clarification,plan-review,task-progress,acceptance}/
├── config/{environment.example.json,mcp.example.toml,permissions.example.json}
├── examples/{normal,boundary,failure}/
├── evaluations/{cases,results}/
└── outputs/<task_id>/vNN/
```

配置样例不得包含 token。实际 MCP 配置格式和激活方法在 M0 按选定客户端验证，示例文件存在不等于连接生效。服务存储应独立于 outputs 产物目录，后者只是脱敏导出。

## 需求覆盖索引

| 用户要求 | 对应内容 |
| --- | --- |
| 任务规划、NocoDB 指南、前端 MD 与内部 JSON Skill 和脚本 | 附录 1 第 1–4、6 节及 reference |
| 执行调度、状态、逐步契约、JSON、能力归属、全流程、校验、脚本、示例 | 附录 2 全文；附录 1 第 6 节；reference |
| 业务场景 Skill 和参考数据 | 附录 1 第 5 节；sample-data/boundary-fixtures |
| 整体规划调度 Skill | abs-orchestrate 与主文第 2、5、6 节 |
| 工具类别、清单、每工具具体设计 | 附录 3 |
| AGENTS.md 等 | 附录 1 第 7 节及本页未来交付目录 |
| 双入口、完整闭环、人工质量治理、程序准确性 | 主文第 0、1、3、9 节；附录 2 S16–S18 |

待开发的脚本、Skill 和服务均明确标识；此次未安装生效技能、未改当前项目 AGENTS.md、未连接真实实例或创建外部应用。
