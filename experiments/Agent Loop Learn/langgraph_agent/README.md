# LangGraph + Open WebUI 智能体原型

把 **LangGraph 1.x** 的 ReAct 智能体通过一层 OpenAI 兼容网关接入 **Open WebUI**，得到带完整前端界面的可用智能体。

---

## 一、架构与选型说明

```
┌──────────────────┐  OpenAI 协议   ┌────────────────────────┐  内部调用  ┌────────────┐
│  Open WebUI      │───────────────→│  server.py（网关）      │───────────→│ LangGraph  │
│  容器 :3000      │  HTTP/SSE      │  FastAPI :8200         │  in-proc  │ StateGraph │
└──────────────────┘                └────────────────────────┘            │ + tools.py │
                                                                    └────────────┘
                                                                              │
                                                                    ┌─────────▼────────┐
                                                                    │ DeepSeek API     │
                                                                    │ deepseek-v4-pro  │
                                                                    │ deepseek-flash   │
                                                                    └──────────────────┘
```

### 为什么需要这层网关

**这是本项目最关键的技术决策，理由如下：**

LangGraph 官方**没有**可免费自托管的 `langgraph serve` 命令。`langgraph-api` 包及其 CLI 属于 **LangGraph Platform 商业版**，自托管需要 License Key（官方文档明确说明 CLI 依赖商业授权）。所以社区通行的 LangGraph + Web 前端集成方案，都是自己包一层 OpenAI 兼容接口。

Open WebUI 内置了 "OpenAI-compatible" 连接类型，只要接口满足 `/v1/models` 和 `/v1/chat/completions` 两个端点即可挂载，无需改动 Open WebUI 任何代码或镜像。

### 为什么不用 MCP

项目原有 `mcp_server.py` 用 stdio JSON-RPC 挂工具，需要 agent 自己管子进程。本原型改用 LangChain 的 `@tool` 同进程注册：

| 维度 | MCP stdio（原方案） | @tool（本方案） |
|------|---------------------|-----------------|
| IPC | JSON-RPC over stdio，进程间 | 无，同进程函数调用 |
| 部署 | 需保证子进程生命周期 | 零运维 |
| Schema 生成 | 需 MCP SDK 转换 | 类型注解自动生成 |
| 适用时机 | 工具跨进程/跨团队共享 | 单体智能体 |

LangGraph 原生支持挂载 MCP（`langchain-mcp-adapters`），等工具需要独立部署时可平滑迁移。

---

## 二、目录结构

```
langgraph_agent/
├── tools.py         # 工具层：天气 / 时间 / 计算器
├── agent_graph.py   # 图定义：StateGraph + ReAct 循环 + 记忆
├── server.py        # OpenAI 兼容网关（FastAPI）
├── start.sh         # 启动脚本
├── .env             # 实际配置（含 API Key，勿提交）
└── .env.example     # 配置模板
```

---

## 三、核心机制说明

### 3.1 ReAct 循环（`agent_graph.py`）

```
START → agent ──有 tool_calls?──→ tools ──→ agent（回灌结果）
           │                                      │
           └──无 tool_calls?──→ END              └──（循环，recursion_limit 兜底）
```

对应本项目原 `agent.py` 手写的 `while` 循环，LangGraph 把它变成声明式拓扑。

关键点：**system prompt 只在首轮注入**。若每轮都追加，历史里会堆积重复的 system message，浪费 token 且可能让模型行为漂移。

### 3.2 记忆隔离（`server.py`）

用 Open WebUI 的 `chat id`（请求体的 `user` 字段）作为 LangGraph 的 `thread_id`，配合 `InMemorySaver` 实现多轮记忆。

**这带来一个明确的取舍**：请求里传的历史消息会被忽略，以 checkpointer 中的为准。对前端直连场景是合理的（服务端有完整记忆），但如果你想把同一网关接到无状态客户端上，需要改成读 `req.messages`。

已验证的隔离效果：

| 请求 | 结果 |
|------|------|
| thread=A 第一轮问「深圳天气」→ 第二轮问「刚才哪个城市」 | ✅ 答「深圳」 |
| thread=B 新会话问「刚才哪个城市」 | ✅ 答「不知道」（无污染） |

### 3.3 计算器的安全性（`tools.py`）

`calculator` **没有用 `eval()`**，而是用 AST 白名单递归求值，只放行四则运算和 `abs/round/min/max/sum`。

理由：`eval()` 是明确的 RCE 漏洞。即使输入来自模型，也存在**间接提示注入**风险（网页内容/工具返回值可能诱导模型生成恶意表达式）。这不是理论风险，是必须从架构上堵死的。

**幂运算已实测复现并拦截。** 首版把 `ast.Pow` 放进了白名单，实测 `9**9**9` 会尝试构造约 3.8 亿位整数，卡死超过 5 秒（此前项目版本的同类代码曾因此被 SIGKILL）。修复手段是三层：

1. 从 `_ALLOWED_BINOPS` 移除 `ast.Pow`，并从 `_ALLOWED_FUNCS` 移除 `pow()`（防等价绕过）
2. `_safe_eval` 内对 `ast.Pow` 显式 `raise`——即使将来有人误加回白名单也能兜住
3. 加 `MAX_MAGNITUDE = 10^100` 上限，拦截乘法连乘等组合爆炸

修复后安全回归测试（11 项全通过）：

| 输入 | 结果 | 耗时 |
|------|------|------|
| `9**9**9` | 拒绝：不支持幂运算 | 0.009s（修复前超时 5s+） |
| `pow(9,99999999)` | 拒绝：不支持的函数 | 0.000s |
| `__import__("os").system(...)` | 拒绝 | 0.000s |
| `open("/etc/passwd").read()` | 拒绝 | 0.000s |
| `1/0` | 友好提示「除数不能为 0」 | 0.000s |
| `(128*3+56)/8` | `55` | 0.000s |

### 3.4 工具失败策略

所有工具**返回错误字符串而非抛异常**。抛异常会中断整个 ReAct 循环；返回错误文本则让 agent 看到原因后自行调整策略。

---

## 四、使用说明

### 4.1 启动

```bash
cd langgraph_agent
./start.sh              # 前台
./start.sh daemon       # 后台
./start.sh test         # 冒烟测试
./start.sh stop         # 停止
```

### 4.2 在 Open WebUI 中接入（3 步）

1. 打开 <http://localhost:3000>
2. 左侧边栏 → **设置**（齿轮图标）→ **连接** → **+ 添加连接**
3. 填写：

| 字段 | 填写内容 |
|------|---------|
| 连接名称 | `LangGraph Agent` |
| 接口类型 | **OpenAI-compatible** |
| Base URL | `http://host.docker.internal:8200/v1` |
| API Key | 随便填非空字符串，如 `local`（网关不校验） |
| 模型 ID | 留空（自动从 `/v1/models` 拉取） |

保存后在聊天页顶部模型下拉框中选择 `deepseek-v4-pro` 或 `deepseek-flash`。

> **Base URL 用 `host.docker.internal` 而非 `localhost`**：Open WebUI 的后端运行在容器内，`localhost` 指向容器自身，不是你的 Mac。这是容器化部署最常见的坑。
> 在同一 docker 网络内也可直接用网关容器 IP，但 `host.docker.internal` 更稳定。

### 4.3 已内置的能力

| 工具 | 触发场景 | 说明 |
|------|---------|------|
| `get_current_time` | 「现在几点」「今天几号」 | UTC+8 |
| `get_weather` | 天气查询 | 离线模拟数据，支持北京/上海/深圳/杭州/成都 |
| `calculator` | 算术计算 | AST 安全求值 |

`get_weather` 是模拟数据。接真实天气 API 只需替换 `tools.py` 里的 `mock` dict，工具签名和图结构都不用动。

---

## 五、实测结果

| 测试项 | 结果 |
|--------|------|
| `/v1/models` 返回模型列表 | ✅ |
| 单轮多工具（天气 + 计算） | ✅ 一次请求内完成 2 次工具调用 |
| 多轮记忆（thread 复用） | ✅ |
| 会话隔离（不同 thread） | ✅ |
| SSE 流式输出（含 `[DONE]`） | ✅ |
| Open WebUI 容器 → 网关链路 | ✅ HTTP 200 |
| 计算器安全回归（11 项） | ✅ 含幂运算/RCE/除零/超上限 |

---

## 六、已知限制与后续演进

**必须说明的局限，不要在生产环境误用：**

| 限制 | 影响 | 解决方向 |
|------|------|----------|
| `InMemorySaver` 进程内存储 | 网关重启后所有会话记忆丢失 | 换 `PostgresSaver` / `RedisSaver` |
| **无鉴权 + CORS 全开** | 任何本机进程/网页可调用，会消耗 API 额度 | 加 Bearer Token 校验，收紧 `allow_origins` |
| 单进程单副本 | 无法水平扩展，记忆不共享 | Redis checkpoint + 多 worker |
| 忽略客户端传入的 `tools` | 前端自带工具（如联网搜索）不会生效 | 如需支持要合并工具集 |
| 模型执行是同步阻塞 | 长任务会占满 worker | 改异步队列 + SSE 增量回传 |
| 无 token 用量精确统计 | 界面显示的是估算值 | 接 `token_usage` API 或 usage 回调 |

**演进路线建议：**
1. 先加鉴权（当前任何网页都能调你的 DeepSeek Key，是最紧迫的问题）
2. 记忆持久化（Postgres 或 Redis）
3. 工具扩展：接真实天气/搜索 API，或迁到 MCP server 复用现有 `mcp_server.py`
4. 可观测性：LangSmith 或自建 trace 记录每轮的工具调用与耗时

---

## 七、与项目原有实现的关系

| 文件 | 关系 |
|------|------|
| `agent.py` | 手写 Agent Loop，本原型用 LangGraph 声明式重写，逻辑等价 |
| `mcp_server.py` | 原独立进程 MCP，本原型改同进程 `@tool`（理由见 1.3） |
| `.venv`（原） | 保持不动，本原型用独立的 `.venv-langgraph` |
| `skills/weather-assistant` | 行为规范可作为 system prompt 的延伸，目前逻辑已硬编码在 `tools.py` docstring 中 |

两个虚拟环境共存是有意为之：原 `.venv` 是 Python 3.14.7，LangGraph 生态在 3.14 上的兼容性尚有风险，故用 3.13.12 建独立环境，避免破坏你已有的依赖锁定。