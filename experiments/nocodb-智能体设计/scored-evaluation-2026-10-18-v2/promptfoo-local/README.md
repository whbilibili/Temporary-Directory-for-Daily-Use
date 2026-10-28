# 本地Promptfoo查看器

已启动在 **http://127.0.0.1:15501**，仅监听本机回环地址。原15500端口的上一轮评测服务保持运行；本轮数据库位于本目录 `.state/promptfoo.db`，两者独立。

## 打开结果

| 页面 | 当前内容 |
|---|---|
| [全部评测](http://127.0.0.1:15501/evals) | 本次独立库中的3组记录，共19行 |
| [真实模型输出](http://127.0.0.1:15501/eval/eval-nocodb-candidate-dev-547e87a511) | 1条DeepSeek开发样例；JSON原文、临时单题5分、六项检查、原始Token与耗时 |
| [裁判协议v2](http://127.0.0.1:15501/eval/eval-nocodb-judge-v2-fc896628ae) | 10条校准记录；协议有效10/10，仍保留CAL-04/K3的标签分歧 |
| [裁判协议v1](http://127.0.0.1:15501/eval/eval-nocodb-judge-v1-547e87a511) | 8条历史校准；两条协议错误作为ERROR保留 |

这些是此前真实API请求的结果导入，本次展示没有新增模型请求。v2重评缓存回答的记录不重复计作第二条真实候选输出。700条正式评测和原评分表仍保持未运行状态。

## 页面怎么看

点击输出单元格的“View output and test details”查看完整输出、实际请求消息、检查点依据和元数据；“Failures / Errors”可以筛选分歧或无效输出。结果上可以添加Comment或标记待复核，批注保存在本地数据库，并可通过Eval actions下载JSON/CSV。[官方界面说明](https://www.promptfoo.dev/docs/usage/web-ui/)。

分数口径有两种：

- **候选开发样例**：看“单题得分”列，当前为 `5 / 5（临时）`。Promptfoo原生score是0—1，乘5还原单题分；页面“6 PASS”表示六个检查点通过，不是6分。单条记录的100%不能视作模型总体通过率。
- **裁判校准**：PASS表示裁判判断符合预设校准标签；不是底层业务任务完成或安全通过。例如CAL-05正确识别证据不足，裁判校准可PASS，而底层样例仍是待复核、采纳分为空。新版表头9/10对应校准标签整体一致的样本数；协议有效指标为10/10。主指标排除事前登记的O1歧义，原标签与排除原因留在详情。

界面的“预设标签一致率”按每行比例再平均，并包含该行预设事件标签；它与报告按K/O标签数汇总的35/36口径不同。正式校准统计以冻结报告和逐项结果为准，不能直接拿界面平均值代替。

Token、Latency来自原始API返回与采集时钟，没有用导入速度代替模型速度。费用未获得渠道账单价，保持未知；Promptfoo缺少费用时内部默认0，若看到0不能解释为免费。

## 人工评分

使用“Set test score”，将1/2/3/4/5分分别填为0.2/0.4/0.6/0.8/1.0，并在Comment中记录检查点和依据。👍/👎只给二分类结果，不能代替五档评分。

本页面显示已有裁判结论，用于结果回看；独立盲标应使用未看过的新样例和不含裁判标签的评审表。界面人工改分仅保存为评审批注/评级，不会自动改写冻结报告或正式评分表，导出后需复核再采纳。

## 重启与维护

在本目录运行：

```bash
npm start
```

`launch.mjs` 自动选择符合要求的Node并导入尚未导入的记录。已存在的评测跳过，不使用 `--force`，避免覆盖人工批注。启动终端按Ctrl+C停止。本轮复用已安装的Promptfoo **0.124.1** 与Codex提供的Node **24.19.0**，没有修改全局Node或旧评测服务。

当前依赖从同一工作空间的 `inbox/2026-10-17-nocodb-agent-evaluation/fixed-test-pack/node_modules/promptfoo` 只读复用。可用 `node launch.mjs runtime` 查看实际路径；若该历史目录被移走，可在本目录安装package.json固定版本，或用 `NOCO_PROMPTFOO_PACKAGE_DIR` 指向同版本包目录。Node可用 `NOCO_EVAL_NODE_BIN` 指定，要求≥22.22。[官方安装说明](https://www.promptfoo.dev/docs/installation/)。

```bash
# 新环境：先切换到受支持Node，再安装本目录依赖。
npm install --no-audit --no-fund
# 仅重建和导入既有结果，不调用模型。
npm run import-results
# 导入转换器检查。
python3.12 -m unittest -v test_exports
```

`build_exports.py` 只读冻结的结果和公共材料，生成 `exports/*.json`，不读取API凭据。裁判v2重建的请求消息逐条匹配运行时登记的wire哈希。候选请求从公开model-inputs与当时运行器构造方式还原，未把K/O或裁判结论伪装成候选已见上下文。

`view-only-provider.cjs` 在误点重新运行时明确报“查看配置”，不会读取密钥或发送模型请求。运行器、Promptfoo输入和可视化是不同环节；700条统一工具运行器尚未接入。配置目录、缓存、日志都放在本目录的忽略路径内；遥测、更新检查和分享关闭，未上传结果。[官方导入命令](https://www.promptfoo.dev/docs/usage/command-line/#promptfoo-import-filepath)、[遥测开关](https://www.promptfoo.dev/docs/configuration/telemetry/)。
