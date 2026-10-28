# ABS工具评测包

V1：12条设计Skill+36条运行用例，28开发/20预留验证。已准备并检查结构，尚未进行真实模型/工具评测。

先读[评测说明](../docs/05-evaluation/EVAL-PACK-V1.md)，浏览[CSV总览](cases/cases-overview.csv)。
- cases/：JSONL用例、用户回忆锚点、公开案例改编记录。
- configs/：合成fixture、建议工具目录、来源、manifest、运行计划。
- review-sheet-v1.csv：空白人工评分表，无历史成绩。
- results/：只放实际运行输出、轨迹与报告，不预填成功结论。

执行 `python3.12 scripts/eval_pack.py check` 验证数据；`prompt D03`导出输入；`summarize evals/review-sheet-v1.csv`汇总人工评分。
生产日志与外部benchmark原始样本均未取得；合成badcase代表待验证风险，不能称真实公司事故。
