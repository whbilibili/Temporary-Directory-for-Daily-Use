# 48条缓存回答，统一改用DeepSeek裁判

用户于2026-10-21要求被测模型与裁判都使用DeepSeek。被测仍为DeepSeek-v4-pro；仅将裁判从GPT-6.1-sol切换为DeepSeek-v4-pro。复用已采集的全部48条回答，不重新调用候选，不执行业务工具。

评分标准、维度权重、九条否决规则、裁判提示词、每题裁判输入全部沿用原冻结版本。原GPT记录保留，本轮分数独立汇总。

先用SEED-001的真实判题验证接口，结果保留为本轮第一条；验证通过后继续47条。单线程，48次初始请求；仅传输故障允许最多一次补评，共最多12次，上限60次。低分和内容协议错误不重抽。连续三次采集错误停止。

通过Chat Completions调用同一个DeepSeek接口；思考开启、high、max_tokens=16384、单次超时180秒。裁判没有工具。只存可见JSON判词、用量、证据和请求绑定；不存内部思考或密钥。价格未知时费用为null。

同一模型作答和评分可能共享偏差。本轮只用于开发业务基线与流程验证，不能单独支撑模型选型验收。技术核实的否决与裁判分数分开记录，独立人工采纳另列。

执行环境沿用项目judge-v1/.venv/bin/python：

```sh
python -m unittest -v test_rejudge.py
python rejudge.py register
python rejudge.py run --limit 1
python rejudge.py run
python rejudge.py verify
```

公开结果：http://127.0.0.1:15503/baseline-48-deepseek/ 。服务只暴露public-review，密钥和私有请求均不在服务目录。
