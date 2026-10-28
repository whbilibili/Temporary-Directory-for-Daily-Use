# ABS 智能体本地实验环境

当前主线已调整为云端 MCP 验证。完整结果见 [全量测试报告](MCP-TEST-REPORT.md)、[203 项工具覆盖矩阵](MCP-TOOL-COVERAGE.csv) 和 [详细测试计划](MCP-TEST-PLAN.md)；[第一轮验证报告](CLOUD-VALIDATION-REPORT.md) 保留为早期快照。下面的本地部署保留作备用环境。

## 访问与范围

地址：http://localhost:8080

本阶段先运行 NocoDB，再验证 API。尚未接入 Hermes、Claude Agent SDK 或 Open WebUI。NocoDB 的 Base 暂作 ABS 应用的实验映射，不能假定功能完全等同。

采用 Docker 而非源码：当前主要验证开放接口，无需修改 NocoDB 产品源码；镜像部署可隔离依赖并保留数据。需要修改产品 UI 或内部接口时再考虑源码开发。

## 启停

先启动 Docker Desktop，在本目录执行：

```bash
docker compose up -d
docker compose ps
docker compose logs --tail=80 nocodb worker
docker compose stop
docker compose start
```

`.env` 包含本地数据库随机密码，不入库；`nocodb_data`、`postgres_data`、`redis_data` 是 Docker 命名卷。停止容器不会删除数据。不要运行 `docker compose down -v`，该命令会删除卷。

仅 NocoDB 端口绑定 `127.0.0.1:8080`；PostgreSQL 和 Redis 不暴露宿主机端口。

## 初次使用

首次进入界面需要初始化管理员。本地账号无需使用公司身份或真实业务数据。完成后，在实验 Base 中验证表、字段、视图和记录操作，再配置专用 API Token。

## 下一阶段验收

以本机实际版本的 API 文档和测试结果为准。每项记录请求、响应、最终对象状态、许可限制和异常结果。首先验证创建表及读写记录；仪表盘、工作流、跨表聚合暂不承诺原生支持。

后续工具层持有 API Token，模型仅传业务参数；不得把 `.env` 内容注入模型。重试必须区分读取和写入，写入前考虑重复创建。

## 参考

- 官方部署：https://nocodb.com/docs/self-hosting/installation/quickstart
- 官方 Compose 示例：https://github.com/nocodb/nocodb/blob/develop/docker-compose/examples/quickstart-demo/docker-compose.yml
- API：https://nocodb.com/docs/apis-and-mcp
- 许可证：https://github.com/nocodb/nocodb/blob/develop/LICENSE.md

当前版本使用 Sustainable Use License，免费本地实验不意味着所有企业功能已开放。

完整阶段计划见 [PLAN.md](PLAN.md)。

## 本次启动验收（2026-10-10）

- 实际版本：NocoDB 2026.09.1，CE 模式。
- NocoDB、PostgreSQL、Redis 容器健康；worker 启动日志确认成功。
- 容器内 `/` 和 `/api/v1/health` 返回 HTTP 200；宿主机访问 `127.0.0.1:8080/api/v1/health` 也返回 HTTP 200。
- 三类镜像摘要已固定在本地 `.env`。
- 已请求在 Codex 打开 localhost:8080，UI 返回 queued。尚未初始化管理员、测试认证业务 API 或核验异步任务。
