# ABS 智能助手

一个面向 AI 产品经理求职作品集的可运行实践项目：把用户对“项目 + 缺陷管理”的业务需求，转成可审阅、可确认、可执行、可验收的 ABS 应用方案。

## 当前可演示能力

- 显式采集状态、待处理口径、严重度顺序、日期和关联约束，不用隐藏默认值替用户决策。
- 生成包含两表、字段、枚举、多对一关系、待处理视图和 2+5 合成数据的版本化计划。
- 从同一结构化计划输出可审阅的 Markdown 详细规划，覆盖产品判断、范围、模型、步骤、验收和风险控制。
- 对计划做规范化 SHA-256 Hash；只有人工确认当前 Hash 后才能执行。
- 使用持久化操作账本保证相同步骤幂等，写后回读实际状态。
- 分层验收字段、关系、记录数和待处理视图排序，区分程序准确性与人工业务质量审阅。
- 通过 NocoDB MCP 运行脱敏只读能力探测，并在隔离测试 Base 中完成受控写入金丝雀。
- 确认计划后，可在隔离 NocoDB Base 真实创建两张关联表、待处理视图和 2+5 条合成数据并回读验收。
- 提供 Web 演示页、REST API、本地运行和 Docker 容器启动方式。

## 重要边界

任务生成—确认—执行—验收主链路支持两种执行目标：`local-simulator` 用于低成本演示，`nocodb-mcp-live-application` 用于隔离测试 Base 的真实表格层应用创建。所有真实写入只发生在 `ABS_AGENT_LAB_` Base，使用合成数据；不能作为历史在职结果或生产上线成绩。工作流、仪表盘、企业身份隔离和生产发布尚未完成。

## 本地启动

需要 Python 3.12 和 `uv`。

```bash
uv sync --extra dev
.venv/bin/uvicorn abs_agent.api:app --host 127.0.0.1 --port 8000
```

打开 <http://127.0.0.1:8000>。API 文档位于 <http://127.0.0.1:8000/docs>，健康检查位于 `/api/health`。

默认运行数据写入 `.runtime/`；可通过 `ABS_DATA_DIR` 指定其他目录。

如需在演示页运行实时只读探测，同时展示已经生成的脱敏金丝雀证据：

```bash
ABS_NOCODB_MCP_CONFIG=/path/to/nocodb-mcp.toml \
ABS_NOCODB_BASE_ID=your_test_base_id \
ABS_NOCODB_EXPECTED_BASE_TITLE=ABS_AGENT_LAB_YYYYMMDD \
ABS_ENABLE_NOCODB_WRITE=YES \
ABS_NOCODB_CANARY_EVIDENCE=evidence/nocodb-write-canary-2026-10-28.json \
ABS_NOCODB_REAL_APP_EVIDENCE=evidence/real-application-execution-2026-10-29.json \
.venv/bin/uvicorn abs_agent.api:app --host 127.0.0.1 --port 8000
```

凭据文件不进入项目。真实写入还要求当前计划 Hash 的有效确认记录，以及在页面输入授权短语“创建真实应用”。

## 自动验证

```bash
.venv/bin/pytest -q
```

当前覆盖：

- 生成 → 确认 → 执行 → 验收主链路。
- 未确认时拒绝执行。
- 旧计划 Hash 拒绝确认。
- 同严重度缺陷的创建时间升序/降序行为验收。
- NocoDB 写入双重开关、目标 Base/表名前缀、写前日志和 `UNKNOWN` 不重试。
- 受控写入后表结构和合成记录回读验收。
- 真实应用执行的计划防篡改、两表、关系、视图、记录链接和行为验收。

## 真实 NocoDB 金丝雀

真实写入使用命令行双重开关，且必须显式给出预期 Base 标题：

```bash
ABS_ENABLE_NOCODB_WRITE=YES \
.venv/bin/abs-nocodb-canary \
  --config /path/to/nocodb-mcp.toml \
  --base-id your_test_base_id \
  --expected-base-title ABS_AGENT_LAB_YYYYMMDD \
  --enable-write \
  --output evidence/nocodb-write-canary.json
```

该命令只允许 `ABS_AGENT_LAB_` Base 和 `ABS_AGENT_DEMO_` 新表；先登记写入意图，再创建 1 张表和 3 条合成记录，最后按平台返回的资源 ID 回读验收。写操作不会自动重试，表已存在时拒绝覆盖，运行后不自动删除证据资源。

## Docker 启动

```bash
docker build -t abs-app-builder:0.1.0 .
docker run --rm -p 8000:8000 -v abs_agent_data:/data abs-app-builder:0.1.0
```

容器方案可用于本地或支持持久化卷的云容器平台。正式公网部署前还需要增加登录、HTTPS、用户隔离、密钥管理和真实平台权限映射。

## 架构与接口

架构和证据链说明见 [docs/architecture.md](docs/architecture.md)。开发进度、已验证和未验证项见 [docs/development-state.md](docs/development-state.md)。

| 接口 | 用途 |
| --- | --- |
| `GET /api/platform/probe` | 读取脱敏的 NocoDB 实时能力快照，不写平台 |
| `GET /api/evidence/nocodb-canary` | 读取已保存的脱敏真实写入证据，不触发写入 |
| `GET /api/evidence/real-application` | 读取已保存的脱敏真实应用证据 |
| `POST /api/tasks` | 提交需求与六类关键决策，生成可审阅计划 |
| `GET /api/tasks/{task_id}` | 读取任务、版本、事件、资源和验收结果 |
| `GET /api/tasks/{task_id}/plan.md` | 从同一结构化计划输出 Markdown 详细规划 |
| `POST /api/tasks/{task_id}/confirm` | 确认当前计划 Hash |
| `POST /api/tasks/{task_id}/execute` | 在本地模拟器执行已确认方案 |
| `POST /api/tasks/{task_id}/execute/nocodb` | 在隔离 NocoDB Base 真实执行并回读验收 |

## 已完成的真实应用证据

- [详细规划](evidence/real-application-plan-2026-10-29.md)
- [脱敏执行证据](evidence/real-application-execution-2026-10-29.json)
- 实际对象：`ABS_AGENT_APP_D5F15A6B_项目`、`ABS_AGENT_APP_D5F15A6B_缺陷` 和“待处理缺陷”视图。
- 验收：2 条项目、5 条缺陷、5 条关系链接和 3 条待处理记录全部回读通过。

## 下一里程碑

1. 加入基线快照、受控修改、计划新版本与旧确认失效。
2. 加入停止、恢复、超时对账和部分失败实验。
3. 用独立评测集比较人工搭建基线、首次完成率、人工修改比例、耗时与成本。
4. 表格层稳定后，再分别实现工作流和仪表盘，最后完成跨层联调。

