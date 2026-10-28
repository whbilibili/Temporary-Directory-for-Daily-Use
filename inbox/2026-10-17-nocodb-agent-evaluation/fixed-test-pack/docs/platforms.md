# 自动化评测平台选择

查阅日期：2026-10-17。以下依据官方文档，不是本轮对所有平台的部署实测。

| 平台 | 与本需求相关的能力 | 仍需准备的部分 | 本次选择 |
| --- | --- | --- | --- |
| Promptfoo | 批量数据集、Python自定义provider/断言、原生工具接口扩展、Web查看与对比 | 本地配置、Agent工具循环、固定mock、业务断言/裁判 | 已对接；本机控制台保存连接并启动/停止评测，实际评分和结果查看由Promptfoo承担 |
| Langfuse | UI中配置LLM连接、prompt管理、数据集和prompt实验，支持模型裁判与代码评估 | 完整Agent/自定义运行时通常使用SDK或外部执行器，不能把prompt实验当完整Agent验收 | 后续需要团队在线管理时可迁移 |
| DeepEval | Python数据集、工具正确性和多轮/Agent评估指标，可配合Confident AI | 测试代码、工具轨迹、模型/裁判配置及业务断言 | 适合后续扩大Python指标库 |

## 为什么本轮不自建平台

用户已选择“对接现有平台，优先Promptfoo”。它的Python provider可以承接本地上下文和mock工具，Web viewer承担实验对比。只补一个离线配置生成表单即可满足本次API可视化输入，无需重新实现账号、实验存储或排行榜。

## 官方资料

- [Promptfoo Python provider](https://www.promptfoo.dev/docs/providers/python/)：`call_api(prompt, options, context)`、自定义逻辑、Python解释器和返回结构。
- [Promptfoo Python assertions](https://www.promptfoo.dev/docs/configuration/expected-outputs/python/)：自定义`get_assert`和结构化判分。
- [Promptfoo测试数据](https://www.promptfoo.dev/docs/configuration/test-cases/)：JSON/JSONL及变量。
- [Promptfoo Web viewer](https://www.promptfoo.dev/docs/usage/web-ui/)：查看结果、比较、人工标注和导出。
- [Promptfoo缓存](https://www.promptfoo.dev/docs/configuration/caching/)：独立重复应关闭缓存。
- [Langfuse UI实验](https://langfuse.com/docs/evaluation/experiments/experiments-via-ui)：模型/prompt数据集实验；完整应用使用SDK路径。
- [Langfuse模型连接](https://langfuse.com/docs/administration/llm-connection)：UI中设置连接及兼容网关。
- [DeepEval工具正确性](https://deepeval.com/docs/metrics-tool-correctness)：预期工具与实际工具、参数及结果匹配。
- [DeepEval数据集](https://deepeval.com/docs/evaluation-datasets)：golden与运行时测试结果的区分。
