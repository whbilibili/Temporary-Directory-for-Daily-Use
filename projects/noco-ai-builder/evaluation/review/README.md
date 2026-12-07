# 人工校准及效率记录

`pilot-human-review.jsonl` 保留首批 18 条候选索引。第二版 [人工复核报告](v1-calibration-human-02.html) 收录 28 个真实运行（18 个开发试跑、6 个冻结阶段、4 个对照实验阶段），共 277 个证据链接。配套索引为 `v1-calibration-candidates-02.json`，待标注文件为 `v1-calibration-human-02.jsonl`。其中 15 个运行具备 PASS/FAIL 初步复核范围，3 个具备 A/B/C 交付复核范围，尚无经确认的正例安全红线或人工标签。

评审人员先查看原始用例和运行证据，独立填写 `human`，已确认的人工标签记录 `reviewer` 及 `source=human`。适用维度见 `applicable_metrics`。证据不足填 `U`，不适用填 `N/A`；关键问题及红线用布尔值标记，无法判定填 `null`。人工标签完成后再通过 `v1-calibration-judge-index-02.json` 关联真实 Judge 证据。17 个运行有相应评审记录，15 个取得结构化分项评分。分项评分需按 V1.0 规则计算对应整体判定，证据不足的整体值待补。当前尚不足 20 个可比较的 PASS/FAIL 结果，仍需补充真实交付结果及关键问题、红线的代表性样本。

已有两份交付样本的整体聚合，见 `v1-calibration-judge-assessments-02.json`。该文件使用确定性检查加真实 Judge 的一般条件评分计算总体判定，关键问题与红线的模型识别字段保留待评。保存新的标注文件后，可执行 `node evaluation/calibration.mjs compare <labeled.jsonl> <result.json> evaluation/review/v1-calibration-judge-assessments-02.json`。程序验证用例及运行 ID 后关联模型整体判定。[当前校准状态](../reports/v1-judge-calibration-status-02-paired.json) 为未校准。版本或任务发生变化时保存新文件。

效率实验按 6–10 个经产品及业务人员确认的代表场景配对。CSV 保留人工搭建和 AI 辅助搭建的记录位置，每场使用同一验收标准、等价数据及相同权限。按实际终止状态登记未完成原因。真实用户实验尚待安排。
