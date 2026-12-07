# ABS AI Builder

ABS AI Builder 将多轮对话中的业务需求整理为结构化方案。正式搭建须在工作台确认版本与授权测试目标。当前功能及后续任务见 [交接记录](docs/exec-plans/progress.txt) 和 [执行清单](docs/exec-plans/feature-list.json)。

## 本机启动

需要 Python 3.12、uv、Node.js 20.19+ 和 npm 10+。从项目根执行以下命令，安装锁定的依赖并验证本机环境。

```sh
./init.sh
```

通过根目录 `.env.local` 设置非空 `ABS_OPERATOR_ACCESS_CODE`，再用 `openssl rand -hex 32` 生成 `ABS_SESSION_SECRET`。全部可配置项见 [.env.example](.env.example)。选择 NocoDB 测试目标时填写 `ABS_NOCODB_ORIGIN`、`ABS_NOCODB_TOKEN` 和对应的 Workspace 或 Base ID。`create_base` 模式若也要验证现有表结构，需额外填写已授权的测试 Base ID。

在后端终端启动本机 API。

```sh
cd backend
uv run --locked alembic upgrade head
uv run --locked uvicorn abs_builder.api:app --host 127.0.0.1 --port 8000
```

在另一个终端从项目根启动工作台，再访问 `http://127.0.0.1:3000`。

```sh
npm --prefix web run dev -- --hostname 127.0.0.1 --port 3000
```

本机默认将同源 `/api/v1/` 转发到 `http://127.0.0.1:8000`。自定义代理地址需向 Web 进程提供 `ABS_BACKEND_ORIGIN`，自定义工作台来源需在后端设置 `ABS_WEB_ORIGIN`。

模型规划接入支持 `ABS_MODEL_PROVIDER=openai` 和 `openai-compatible`。后者需填写兼容服务的 `ABS_MODEL_BASE_URL`。工作台对已保存的结构化方案做版本展示，并从同一版本提供 Markdown 预览。

搭建使用 NocoDB Meta API v3。`ABS_ENABLE_NOCODB_WRITE` 默认为 `0`。授权测试目标就绪后，可以在服务端设为 `1` 并重启，实际写入仍由工作台对具体版本和目标的确认触发。指定 Base 模式只新增本次方案的表，遇到同名表会暂停或失败并保留原表。v2 目标支持只读探测。方案存在当前 Meta API 无法验证的必填字段约束时，确认会明确拒绝，方便操作者调整方案。

## 验证

`./init.sh` 在临时 SQLite 上验证迁移、前端类型、离线测试和构建。pytest 默认选择离线用例。

### NocoDB 只读预检

配置已授权的 NocoDB 测试目标后，在 `backend/` 中运行。

```sh
uv run --locked pytest -q -m nocodb_live
```

### 模型预检

配置已授权的模型服务后，在 `backend/` 中运行。此检查将仓库盘点样例发送到模型，验证结构化输出和受控工具调用，并使用临时 SQLite 保存模型检查点。

```sh
uv run --locked pytest -q -m model_live
```

### 浏览器离线验证

从项目根运行浏览器离线验证，Playwright 启动实际 FastAPI 和 Next.js 进程，使用临时 SQLite 与明确预置的测试数据。

```sh
npm --prefix web exec -- playwright install chromium
npm --prefix web run test:e2e -- --grep-invert @live
```

本机已安装 Chrome 时，设置 `ABS_PLAYWRIGHT_USE_CHROME=1` 可用其运行上述测试。

修改 FastAPI 路由或数据模型后，运行 `npm --prefix web run api:generate` 更新 Web 接口类型。`init.sh` 会检测契约漂移。

真实端到端验收依据 [Spec](docs/SPEC.md#6-测试策略与验收标准)，实测证据汇总在 [真实集成验收记录](docs/references/live-acceptance.md)。
