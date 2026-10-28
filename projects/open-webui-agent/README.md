# ABS Agent 本地实验栈

这个项目把三部分连接成一个可验证的本地智能体：

```text
浏览器
  │ http://localhost:3000
  ▼
Open WebUI v0.11.4（Docker）
  │ OpenAI Chat Completions / SSE
  ▼
Hermes Agent API Server（Docker :8642）
  │ Agent Loop / Memory / Skills / Approval
  ▼
NocoDB Cloud MCP（模拟 ABS 工具层）
```

Hermes 是真正的 Agent Runtime，负责模型调用、工具选择、多步执行、记忆和 Skills。Open WebUI 只负责聊天界面、会话和用户管理。NocoDB MCP 提供平台操作能力。

这套结构采用 Hermes 和 Open WebUI 官方支持的 OpenAI 兼容接口，不需要修改 Open WebUI 源码，也不需要用 Pipe Function 重新实现 Agent Loop。`functions/agent_pipe.py` 仅保留为早期方案参考。

## 当前边界

- Hermes 和 Open WebUI 都使用官方 Docker 镜像，在同一个内部网络通信。
- Hermes 的配置、记忆、Skills 和运行数据保存在项目的 `.local/hermes/`。
- NocoDB MCP 被标记为 `untrusted`，写工具需要经过 Hermes 审批。
- NocoDB 和 Hermes API 密钥只保存在忽略提交且权限为 `0600` 的文件里。
- 首次搭建暂不安装 Hermes 的浏览器控制和桌面控制组件。

## 文件

| 文件 | 用途 |
|---|---|
| `docker-compose.yml` | 启动 Hermes Agent 和固定版本的 Open WebUI |
| `scripts/configure_local.py` | 生成本地密钥并配置 Hermes、NocoDB MCP |
| `scripts/health_check.sh` | 验证 Hermes API、模型目录和 Open WebUI |
| `.env` | Open WebUI 与 Hermes 间的本地密钥，不提交 |
| `.local/hermes/.env` | Hermes API、模型供应商和 MCP 密钥，不提交 |
| `.local/hermes/config.yaml` | Hermes 配置和 MCP 工具策略，不提交 |

## 安装与启动

先生成本地密钥并接入已经验证过的 NocoDB Cloud MCP：

```bash
python3.12 scripts/configure_local.py
```

启动 Hermes Agent 和 Open WebUI：

```bash
docker compose pull
docker compose up -d
scripts/health_check.sh
```

Hermes 还需要一个模型供应商才能实际对话。基础服务启动后，可以进入容器完成官方交互式配置：

```bash
docker exec -it abs-agent-hermes hermes setup
```

也可以把供应商密钥写进 `.local/hermes/.env`，再重启 `hermes` 服务。不要把密钥提交到 Git。

浏览器访问 <http://localhost:3000>。首次注册的账号成为管理员，模型列表中应出现 `abs-agent`。

当前环境已验证 NocoDB MCP 握手成功，共发现 73 个工具，包括 Base、表格、字段、视图、记录、仪表盘、工作流和 Interface 的读能力，以及通过 `listTools` / `callTool` 按需揭示的写能力。

如果尚未配置模型供应商，`abs-agent` 仍会出现在模型列表里，但发送消息时会提示 `Provider authentication failed`。这是预期状态；完成 `hermes model` 后重启 Hermes 即可：

```bash
docker exec -it abs-agent-hermes /opt/hermes/bin/hermes model
docker compose restart hermes
scripts/health_check.sh
```

## 运维

```bash
docker compose ps
docker compose logs -f hermes
docker compose logs -f open-webui
docker compose restart hermes open-webui
docker exec abs-agent-hermes hermes doctor
docker exec abs-agent-hermes /opt/hermes/bin/hermes mcp test nocodb_abs_lab
```

停止整套服务不会删除数据：

```bash
docker compose stop
```

不要执行 `docker compose down -v`，它会删除 Open WebUI 的账号、对话和设置。

## 安全与稳定性设计

1. Open WebUI 与 Hermes 使用独立随机 Bearer Token。
2. NocoDB Token 由 `${NOCODB_MCP_API_KEY}` 引用，不写进 `config.yaml`。
3. MCP `trust: untrusted`，服务端没有声明只读的工具需要审批。
4. NocoDB 不允许并行工具调用，避免多个结构写操作竞争。
5. 写操作遇到网络中断时不能直接重放，必须先读回对象状态。
6. 成员列表和反馈提交工具在 MCP 配置中排除。

## 下一阶段

基础设施健康后，第一条端到端任务是“通过自然语言创建项目管理应用”：

1. Hermes 澄清用途和约束。
2. 生成表、字段、关系和视图的结构化计划。
3. 在 Open WebUI 中展示预览并等待确认。
4. 调用 NocoDB MCP 创建对象。
5. 每一步读回验证，失败时停止或补偿。
6. 返回创建结果和应用入口。

完整的 NocoDB MCP 能力与套餐限制见 `../../experiments/abs-agent-lab/MCP-TEST-REPORT.md`。

## 官方资料

- Hermes Agent Open WebUI 集成：https://github.com/NousResearch/hermes-agent/blob/main/website/docs/user-guide/messaging/open-webui.md
- Hermes Agent MCP 配置：https://hermes-agent.nousresearch.com/docs/reference/mcp-config-reference
- Open WebUI OpenAI 兼容连接：https://docs.openwebui.com/getting-started/quick-start/connect-a-provider/starting-with-openai-compatible/
