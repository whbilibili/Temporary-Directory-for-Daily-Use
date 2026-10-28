# NocoDB 智能体助手

基于本地 NocoDB 的智能体：教程问答（RAG）+ 自然语言建表/建应用/建工作流/建仪表盘。

## 快速开始

```bash
# 1. 先验证环境（12 项检查）
python verify_env.py

# 2. 解决网络隔离（当前唯一阻塞项）
docker network connect abs-agent-lab_default abs-agent-hermes

# 3. 再次验证，应全部通过
python verify_env.py
```

## 项目状态

| 阶段 | 状态 |
|------|------|
| 环境验证 | ✅ 已完成（11/12 通过，唯一失败项是网络隔离） |
| 网络打通 | ⬜ 待执行（一条命令） |
| MCP 客户端封装 | ⬜ 待开始 |
| RAG 教程问答 | ⬜ 待开始（需文档） |
| 安全护栏 | ⬜ 待开始（**与客户端同步，不可省**） |

## 文档

- **[交接文档](docs/交接文档.md)** —— 完整的技术细节、已验证事实、开发路线
- `verify_env.py` —— 环境连通性验证脚本

## 核心事实速查

| 项 | 值 |
|----|-----|
| MCP 端点 | `http://localhost:8080/mcp/ncu9eusmtmt82ysu` |
| 认证头 | `x-api-key` |
| 默认工具数 | 71（读 + 记录增删改） |
| 授权工具数 | 199（含 90 个写操作） |
| 写工具机制 | 需先 `listTools(category=...)` 揭示，再 `callTool` |
| 已知限制 | Documents API 需付费套餐 → RAG 走数据表方案 |

## 安全提醒

本项目使用的 token 拥有 90 个写操作权限，包含 `deleteBase`、`deleteTable` 等**不可逆操作**。

开发时必须实现：
1. 默认只读，写操作需显式确认
2. 禁用 `deleteBase` / `deleteTable` / `deleteWorkspace`
3. 写操作审计日志
4. Schema 变更前展示 diff