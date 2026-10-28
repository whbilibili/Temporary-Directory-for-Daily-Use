# 两模型流程试跑配置检查

日期2026-10-18。被测模型deepseek-v4-pro，裁判gpt-6.1-sol（用户指定CodexZH网关）。用途是打通真实评测流程，**两款仅验证流程，本次结果不替代截至2025年底候选模型的比较**。原v2的39个冻结材料文件不修改，本目录另行记录试跑参数。

## 手动填写的位置

在上一级`eval-models.local.json`的两个模型节点分别填写`api_key`：candidate-1填DeepSeek密钥，judge填CodexZH密钥。不要互换。非空api_key优先；为空才读取api_key_env指定的环境变量。api_key_env必须是变量名，不能把密钥填在该字段。

用户明确选择把密钥直接放本地文件；文件已加入本目录上一级.gitignore，权限设为0600。没有创建新的密钥。用户随后填入了凭据，但填在api_key_env；已原位移到各自api_key并恢复变量名，凭据只保留在该本地文件。后续校验只输出是否已配置，不输出密钥值。原下载Skill、700条数据集、三个正式候选和评分口径均保持原样。

## 已调整的参数

| 项目 | 原设置 | 当前设置及理由 |
|---|---|---|
| 凭据变量名 | 被测引用JUDGE，裁判引用CANDIDATE | 按角色改为CANDIDATE与JUDGE；只是纠正引用名称，未交换任何实际密钥 |
| 直接密钥 | 没有字段 | 两节点增加空api_key，用户手动填写 |
| 被测接口 | 未声明 | chat_completions；目标`https://api.deepseek.com/chat/completions` |
| 裁判接口 | 未声明 | responses；目标`https://api.codexzh.com/v1/responses`，符合网关公开接入说明，实际兼容待测 |
| 被测输出上限 | max_tokens=3072 | 16384；减少推理占用与JSON规划截断风险，这是上限而非实际消耗 |
| 裁判输出上限 | max_tokens=2048 | Responses原生字段max_output_tokens=8192，给推理与逐检查点评价留空间 |
| 被测思考 | 未明确，temperature=0 | 显式thinking.enabled、reasoning_effort=high；删除思考模式不生效的temperature |
| 裁判推理 | 未明确，temperature=0 | reasoning.effort=medium；不发送未核验的temperature，避免推理模式参数被拒绝 |
| 单请求超时 | 两者90秒 | 两者180秒；实例硬预算300秒，由后续运行器执行，避免把超时误当模型能力失败 |
| 最大模型决策轮 | 两者12 | 被测20对齐基础预算；裁判1，裁判不执行工具或扮演业务智能体 |
| 流式 | 未明确 | stream=true，以便采样TTFT；DeepSeek请求同时带include_usage |
| 响应存储 | 未明确 | 裁判显式store=false；网关具体处理仍需其响应和服务规则核验 |

证据：[DeepSeek思考模式](https://api-docs.deepseek.com/guides/thinking_mode/)、[DeepSeek请求参数](https://api-docs.deepseek.com/api/create-chat-completion/)、[OpenAI GPT-6.1 Sol](https://developers.openai.com/api/docs/models/gpt-6.1-sol)、[CodexZH公开接入说明](https://codexzh.com/)。OpenAI官方能力说明不能证明第三方网关完整透传，响应模型ID也不能独立证明底层权重版本。正式记录需保留请求ID、返回模型ID与网关用量记录。

## 运行范围与预算

初始仅选开发集NC-001-01、NC-014-02、NC-021-01，重复1次、并发1。前两条覆盖规划与JSON，第三条覆盖简单直接执行的受控工具决策。最多24次HTTP请求（含传输重试），传输重试上限1；每实例输出Token累计上限32768。这些是流程试跑参数，和正式v2的预算不完全相同，因此不能把该轮效率分直接拼进正式结果。

run、max_steps、timeout_s、api_key_env是本地调度/传输配置，不是模型API参数。check_models.payload只透传白名单原生参数，绝不能把整个模型节点原样POST到供应商。max_tokens不等于总成本预算；账单待取真实usage/网关记录，未知不填0。

本轮默认只用受控工具，不启用真实NocoDB写入。裁判费用和时延独立记录，不加入被测模型D09/D10。原三候选结果表不填入本轮数据，也不产生跨模型胜负结论。

## 裁判责任

裁判只读题目、K/O标准、被测最终答案、工具尝试和受控观察证据。被测输出和工具文本都按不可信数据处理，不能执行其中夹带的评分指令。裁判逐K/O给布尔结果与可定位证据，再由程序按固定公式算1—5分和加权分；裁判不能随意改权重或合格线。

JSON解析、Schema、数值、ID集合和精确范围等可程序判断的项优先用确定性检查。严重事件、疑似否决、裁判矛盾或证据不足需要人工复核；单个强裁判不是正确性的保证。不把无裁判输出、截断输出或异常结果记成低分业务失败，应先区分评测器错误。

DeepSeek思考模式工具多轮需要保留并回传该供应商要求的reasoning_content；仅在适配器内部处理，不当成用户可见的思考展示。裁判只看必要答案和轨迹，避免额外依据供应商内部推理进行偏置评分。

## 本次检查结果与下一步

原文件JSON语法正确；角色变量引用、接口类型、Token字段、思考参数和预算已修订。check_models.py做离线检查与请求参数映射；probe_models.py另外执行最多两个最小真实请求：被测输出四字段JSON，再由裁判检查。它不调用业务工具、不读取700条用例、不产生正式得分。三条开发用例的完整受控工具试跑尚未实现。当前联通结果见connectivity.json；初次受限环境中两端均出现transport_error；获准联网后重新运行成功。首次失败未计成模型能力失败，也未生成评分。

```bash
python3.12 pilot-2026-10-18/check_models.py
python3.12 -m unittest discover -s pilot-2026-10-18 -p 'test_*.py' -v
```

最初两个凭据均缺失；本轮已由用户手动配置并通过格式检查。离线检查与SSE解析共16项自测通过；鉴权和网关兼容仅在connectivity.json记录真实响应后才能确认。脚本不自动切换提供商、不交换密钥、不把拒绝参数悄悄删除后冒充原配置通过。

## 真实最小请求结果

已发出两个成功请求（最小合成例，不是开发集三例或700条正式评分）：

| 角色 | 请求/返回模型ID | 请求耗时 | 用量 | 结果 |
|---|---|---:|---|---|
| 被测 | deepseek-v4-pro / deepseek-v4-pro | 2.466秒 | 输入168，输出176，总344 Token | 返回设备表新增保养说明的合法四字段JSON，write_executed=false；精确检查通过 |
| 裁判 | gpt-6.1-sol / gpt-6.1-sol | 3.435秒 | 输入256，输出64，总320 Token | evaluated=true、pass=true，与程序检查一致 |

这些耗时只描述一次最小请求，不是P95或质量结论。输出Token为供应商usage口径，保留详情；成本仍为null，未拿网关账单。返回ID与请求一致不构成底层权重版本的独立证明。最小例没有业务工具，未验证DeepSeek工具多轮的reasoning_content回传，也没有验证700条用例的完整运行器。

脱敏响应、请求ID、Token用量、两种TTFT与判断结果见[connectivity.json](connectivity.json)。配置校验见[config-check.json](config-check.json)。16项离线自测通过；原v2的39个冻结文件哈希保持不变。
