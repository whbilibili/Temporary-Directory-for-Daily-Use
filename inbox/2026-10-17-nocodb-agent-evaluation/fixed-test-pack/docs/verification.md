# 交付验证记录

日期：2026-10-17。以下验证针对代码、固定资产和自动化接线，不是候选大模型质量评测。

| 项目 | 本轮结果 | 证据 |
| --- | --- | --- |
| 数据与Schema | 450案、30场景、15工具、28知识证据；Schema合法且来源SHA匹配 | `data/verification.json`、`schemas/`、`knowledge/sources.json` |
| Python测试 | 40项全部通过，新增裁判原文/结束原因/Schema路径、脱敏、检查点覆盖，以及仅重判而不运行候选/工具的验证 | `tests/test_judge_diagnostics.py`、`tests/test_rejudge.py`、`tests/test_ui.py`及原有测试 |
| 15个CLI工具 | 全部以stdin JSON调用成功，响应通过统一Schema | `mocks/examples.json`及CLI测试 |
| 故障与权限 | 分页、未授权拒绝、显式ID范围、写后超时防重、状态隔离通过 | 单元测试及离线脚本 |
| 真实HTTP代码路径 | 客户端连接127.0.0.1假模型，完成模型→工具→模型循环 | `test_real_http_client_against_local_fake_model` |
| Promptfoo实际执行 | 固定0.124.1；5条离线smoke全部通过，0失败、0错误 | 本轮CLI eval ID `eval-Weg-2026-10-17T09:38:29`；结果保留在本机`.promptfoo`，不进入ZIP |
| API配置页面 | 候选/裁判配置预览通过；关键字段覆盖被拒绝；models.local.json可下载且无密钥值 | `configurator/index.html`、`docs/config-preview.png` |
| 可视化执行页面 | 真实8765页面加载本地配置与检查成功；隔离8766页面通过开始→5/5完成及停止验证，没有调用真实模型 | `configurator/runner.js`、`scripts/serve_ui.py`及本轮浏览器验证 |
| 仅裁判重判 | 本轮150条中计划命中16条格式异常（15条needs_review与1条同时有程序错误的fail）；默认计划0调用，原始评分保持不变 | `scripts/rejudge_eval.py --eval-id eval-pdQ-2026-10-17T11:24:37`；本轮未实际执行付费重判 |
| 运行时 | Python 3.12.14；验证用Node 24.19.0；终端默认Node20低于要求，提供本机启动配置与版本校验 | `scripts/run_promptfoo.py` |

未进行：真实候选模型API调用、真实裁判调用、真实NocoDB写入、生产并发/首Token测试、全部450案的真实模型质量评分。本次mock工具不证明NocoDB真实工程能力。

为验证本地Python provider路径，已安装并验证Promptfoo核心依赖、Hono peer及本机libsql绑定。其余非必要的可选供应商组件没有逐个验证。ZIP不包含node_modules或虚拟环境，其他机器按lockfile安装并满足Node版本要求。

故障复盘：用户试跑的5条在线记录均为`缺少环境变量：EVAL_CANDIDATE_1_API_KEY`，回答为空，未成功调用候选。旧版先展示程序检查，掩盖原始错误；现已优先返回Promptfoo执行错误、跳过未完成任务的质量检查和裁判，并在启动前检查本包JSON配置引用的密钥变量。回归验证使用本地假服务和模拟异常，没有调用用户配置的外部API。旧Promptfoo实验结果保持原样，需要重新运行才会产生新结果。
