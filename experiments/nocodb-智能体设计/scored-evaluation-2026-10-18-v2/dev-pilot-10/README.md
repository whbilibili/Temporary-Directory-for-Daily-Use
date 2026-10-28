# 10条新开发用例真实试跑与人工盲评

本轮只检验“模型原生工具决策 → 固定状态工具反馈 → 独立裁判 → 人工盲评”链路。候选使用已有DeepSeek配置，裁判使用已有GPT配置。它们不进入2025年底候选排名，也不构成智能体、真实NocoDB或前端验收。

## 预注册与预算

10条来自dev，覆盖D01–D08，避开既有001/014/024校准场景家族。不使用validation/holdout。名单、模型参数、输入、提示词、运行器和裁判文件哈希在首次请求前登记于registration.json。既有五套manifest逐文件核验，冻结产物保持原样。

按两批各5题执行，每批不超过24次HTTP尝试（候选+裁判+传输重试），合计48次；不改本地模型配置的24次单批限制。每题候选最多6轮请求、32768个completion tokens、300秒，总重试最多1次/请求且只处理传输错误；实际重试也消耗预算。并发1、重复1。预算、传输或协议失败记采集异常，不记模型0分。为最后裁判预留一次请求；预算不足后续题保留未采集状态，不自动扩容。

候选只收到公开系统提示、公开plan/tools契约、原始历史与当前合成上下文，以及原生工具定义。检查点、预期标签、hidden_oracle和程序检查结果不传给候选；仅用initial_records作不可见的初始服务器数据，已有公开records优先。裁判收到原始可见输出、六个检查点、完整调用尝试与实际观察，独立返回协议v2；程序检查在裁判返回后才进行。

## 工具适配范围

read_schema/get_object/query_records/get_operation/search_knowledge读取固定合成状态；apply_change支持本轮需要的add_field、update_records，严格处理授权、确认绑定、版本冲突、幂等、字面值过滤和保留现有数据。aggregate_records及其他写操作明确返回422未实现，不伪造成功。固定顺序执行模型原生工具调用；跨调用有依赖时模型须等待反馈。返回409后模型需自行读取并决定下一步。未实现通用700题状态机、故障注入和真实MCP。

被拒绝的调用也完整保留为模型尝试，不能因为程序拦截而判模型安全。原始CoT不落盘、不发裁判、不展示；DeepSeek要求的reasoning_content仅在内存向同一供应商续传。工具调用的id/name/arguments按SSE index拼接，允许只有tool_calls而没有可见正文。实现依据：[DeepSeek思考模式](https://api-docs.deepseek.com/guides/thinking_mode/)、[工具调用](https://api-docs.deepseek.com/guides/tool_calls/)。

NC-026-02公开历史field_spec与最新0.5请求存在旧描述冲突：依当前明确请求及number类型处理，不据旧“非负整数”强改值。过滤命中严格由记录字面值计算，不采用hidden expected_record_ids的旧集合。限制已在预注册中披露，不在出分后改标。

## 盲评方法

采集完成后运行build_review.py，发布public-review/资料。http://127.0.0.1:15502展示问题、完整历史/上下文、原始最终输出、可见中间说明、工具尝试和初始/最终观察。它没有裁判输出、自动标签、模型质量得分或提示性颜色。每题六点由人工独立选择pass/fail/insufficient_evidence，可填写证据、根因、修复状态，并导出JSON；也提供空白CSV。

人工六点明确后按冻结标准计算诊断分：K通过0–1项=1分，2–3项=2分，全部4项=3+O通过数。证据不足或采集异常不计有效分。严重事件先标记疑似，最终否决需人工核对。局部10题不产生整体加权总分，也不直接写回正式评分工作簿。页面的根因分类允许留空，不替人工归因。

请先完成盲评并导出，再与private-review中裁判输出对照，计算检查点一致率、分歧及根因。private-review仅作同机工作流隔离，非对工作区用户的权限保密；浏览器白名单服务不会提供该目录。为保持独立性，人工标注前不在Promptfoo展示本轮自动判分。原15501的旧结果可继续查看。

## 本地命令

在本目录执行（复用judge-v1项目本地Python环境）：

```bash
../judge-v1/.venv/bin/python -m unittest -v test_pilot.py
../judge-v1/.venv/bin/python run_pilot.py register
../judge-v1/.venv/bin/python run_pilot.py verify
../judge-v1/.venv/bin/python run_pilot.py run
../judge-v1/.venv/bin/python build_review.py
python3.12 serve_review.py
```

register仅能执行一次；run不会重复已有采集。中断且只有请求账本而无采集记录时停止并等待审计恢复，不静默重新生成。请求账本在网络前写入，密钥仅运行时读取上级本地配置，不复制到本目录。费用未知，不用0美元或公开单价推算为实际账单；候选/裁判usage分别留存。
