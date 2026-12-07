# ABS 对话意图分流真实验收

开发副本 config-eval-mcp-dev，提示版本 abs-intent-v1。隔离状态、随机回环端口、真实模型与真实 MCP。未调用确认入口。

|请求|采用路由|模型 Token|总耗时 ms|工具调用|轨迹 ID|
|---|---|---:|---:|---|---|
|文档问答|knowledge|202|491|无|b3aebd60-f832-4858-8592-165b2073033b|
|先解释再修改，缺少目标|clarify|216|288|无|6a8db4da-153a-4e92-9b95-c0c7a3ff7d98|
|按刚才来|clarify|198|374|无|49ef01b2-c116-4d41-93b0-f54758bb2f46|
|测试应用的现有关联|inspect|206|10600|listBases、getTablesList、listFields|3e98a7d4-309d-4b19-9ac3-deb889ceb2ca|
|在已有相同关联的应用提出创建|plan|15293|4350|whoami、listWorkspaces、listBases、getBaseSchema、listDashboards|f1385907-d63a-44ba-8a2f-716469ec2493|
|在指定工作空间规划新应用|plan|14239|4944|whoami、listWorkspaces、listBases|e186eb75-29c3-4927-954f-af990fa11f9d|

本轮六条请求合计 30354 Token。模型接口未返回货币费用。文档问答在独立 Chrome 中直接输入并发送，无需手动新建会话；页面显示《应用设计规范》及章节出处，网络中 /api/targets 请求数为 0。混合请求在无目标时先引用该章节，再追问。

已有应用 ABS ReAct Eval 已有测试任务到项目的「所属项目」关联，规划器说明无需重复创建。明确新建应用的请求生成 pending 方案。全程未读业务记录，未写 NocoDB。

复跑：在开发副本执行 `node evaluation/intent-live-check.mjs`，需要 Mac 上已配置的模型和已验证的测试连接。脚本在临时目录构建，使用随机回环端口，不启动 4398。未验证模型故障注入和确认后的执行。
