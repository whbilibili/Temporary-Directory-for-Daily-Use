# 0004 框架路线：LangGraph 为编排内核，hermes 暂缓

日期：2026-10-13
状态：已决定
依据：本工作台 T103 验收要求、用户求职目标（产品经理，需要可演示作品与架构判断深度）

## 背景

用户希望使用 hermes 框架，但同时提出「LangGraph 更适合定制化开发」「RAG 想做深一点」，
且明确「可演示作品很关键」。三者之间存在张力，需要一次明确取舍。

## 关键事实（已实测，非推测）

| 项 | 结论 | 依据 |
| --- | --- | --- |
| hermes 版本 | Hermes Agent v0.21.6（2026.9.24） | 容器内 `hermes --version` |
| hermes 底层 | **不是 LangGraph / LangChain**，自研同步编排引擎 | 容器 pip 依赖无 langgraph/langchain；架构文档标注 `run_agent.py` 为自研 AIAgent |
| hermes 检索 | SQLite FTS5，已内置 CJK 分词扩展 | `/opt/hermes/hermes_state.py` 引用 `load_fts5_cjk_extension` |
| hermes 定制点 | `tools/registry.py` 注册表 + `plugins/` 三类发现来源 + `MemoryProvider` / `ContextEngine` 两个 ABC | 官方架构文档与容器内 `plugins/memory/`（byterover / holographic / retaindb） |
| hermes 审批 | 仅覆盖危险命令检测（`tools/approval.py`） | 不覆盖「语义级 plan 审批后恢复执行」 |
| LangGraph 版本 | 1.2.15，`interrupt` / `Command(resume=)` / `InMemorySaver` 均可用 | `.venv/bin/python` 验证 |
| hermes MCP 现况 | 已注册 NocoDB，但指向**云端** `app.nocodb.com`（trust: untrusted） | 容器内 `/opt/data/config.yaml` |

## 被否决的方案

### 方案 A：hermes 作为 agent 内核，NocoDB 助手挂上去
否决理由：
- NocoDB 助手的核心是「受控业务编排 + 写前审批 + Schema diff」，而 hermes 的世界观是
  通用自主 agent，会不断与其自动执行倾向搏斗。
- 面试可讲性弱。hermes 是他人实现，使用者回答不了「为什么这么设计编排、状态如何流转、
  中断如何恢复」，而这正是产品经理岗位的考点。
- 需额外维护 Open WebUI 前端（已在 3000 端口运行）与第二套模型配置。

### 方案 B：hermes 做独立对照项目，与 LangGraph 并行
否决理由：**分散精力会让两个项目都讲不到深度**。在「可演示作品关键」的目标下，
两个各能演示但都不足以支撑深度追问的作品，弱于一个能演示且能深讲的作品。

### 方案 C：接入 hermes 但不解网络隔离
不成立。WorkBuddy 侧已装 NocoDB MCP 连接器，走宿主机 `localhost:8080`，不经容器网络。
交接文档所称「阶段 0 网络隔离」仅阻塞 hermes 直连路径，对本方案不构成阻塞。

## 决定

| 层 | 选型 | 依据 |
| --- | --- | --- |
| 编排内核 | LangGraph | 状态图、人审中断、逐节点可评测 |
| NocoDB 业务 | 自建 MCP 客户端 + 安全护栏 | 199 授权工具需自行管控写操作 |
| RAG 检索 | 自建，节点化以便做对比实验 | 深度来自 A/B 对照而非单点效果 |
| hermes | **暂缓** | 主体作品完成后再评估，不并行 |

hermes 的价值在于其不擅长的部分（20+ 平台 gateway、cron、浏览器自动化、70+ 工具、子 agent
委托）。这些自研成本极高，但不应承载核心叙事。若后续要展示广度，可作为独立补充，
但优先级低于把当前作品做深。

## 代价与边界

- `projects/nocodb-agent/` 目录当前仅有 `verify_env.py` 与文档，本路线下基本空置。
  教程问答 RAG 与本工作台的 T103 业务闭环是两件事，不应混入同一作品。
- hermes 容器与 NocoDB 的网络隔离**未解决**，也**不打算解决**。若日后启用 hermes，
  需先改其 `config.yaml` 指向本地而非云端，并执行 `docker network connect`。
- 存在第二个 NocoDB 实例 `ai-pm-nocodb-ce-poc-nocodb-1`（端口 8081，镜像 2026.08.2），
  与本方案使用的 8080 实例无关，注意不要混用 Base ID。

## 备选与回退

若面试反馈显示目标岗位更看重「快速交付成品」而非「架构深度」，可切换为：
hermes 出成品、LangGraph 的 RAG 实验作为技术细节附录。切换成本是新增一套前端与配置，
不需要重写已完成的护栏与审批门。
