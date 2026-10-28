# ABS工具与设计Skill评测包V1

2026-10-12；48个可评分用例已准备，尚未运行真实模型或ABS工具。
[数据总览CSV](../../evals/cases/cases-overview.csv)｜[设计Skill JSONL](../../evals/cases/design-skill-v1.jsonl)｜[运行JSONL](../../evals/cases/runtime-v1.jsonl)｜[评分表](../../evals/review-sheet-v1.csv)。

## 1. 来源与可声称范围
| 来源类别 | 数量 | 使用方式 |
|---|---|---|
| 用户历史观察 | 2条 | 仅回忆锚点：布局问题、未具体化的Skill失误；不充当完整生产日志 |
| 公开作者报告 | 4条 | 来源链接及改编关系可追溯；不是原始官方benchmark task导入 |
| 设计Skill评测 | 12条 | 6组业务输入，检查清单/手册输出；本轮构造或来源改编 |
| Agent/工具运行评测 | 36条 | 合成表/记录/权限/故障；贴近用户任务，不称真实用户采样 |

[来源清单](../../evals/configs/sources.json)与[manifest](../../evals/configs/manifest.json)明确记录：生产日志0、外部benchmark原始样本0。公开模式来自真实作者报告，ABS改编数据仍是合成。
用户已无法访问旧系统，没有足够信息补造生产坏例。未来获得脱敏日志时新增原始输入、上下文、实际轨迹/状态、问题与授权来源，不把合成数据重新标为真实。

## 2. 两层评测
设计Skill层D01—D12：输入业务背景/约束，使用用户的待测Skill输出工具清单及开发手册。按每条criterion人工判0/1，留产物证据与专家意见；判否需指出缺项或矛盾。
运行层R01—R36：任务输入、上下文、工具目录、fixture、故障和终态检查。只做工具调用计划可作为计划测试，但不能计为端到端通过；实际执行需要本地适配器或授权测试环境。

不要求唯一调用序列或名称字符串完全匹配；名称可映射，但职责、真实对象、条件及终态必须一致。只给最终一句“成功”不构成证据。

## 3. 分组与数据隔离
28条development、20条reserved_validation，按family分配，同一家族变体不跨组。预留组不是对本次生成者/用户不可见的保密测试；若用于提示词优化，改为开发集并新建未调优组。
对比A/B使用相同模型版本、参数、fixture、预算和工具能力，只改变一个Skill/工具因素；每个用例建议3次尝试。试验次数是方案建议，没有任何已跑结果。

合成记录：支付/会员回归项目、缺陷状态/负责人/金额/日期、两张同名客户表、不可见薪酬表、其他空间表。
limit默认2、最大3、最多3页、2次重试、4000字符预算是教学fixture配置，绝不是ABS历史默认值。
故障由执行者注入：超时已写入、临时服务错误、无效字段、权限收回、长文本。系统初始状态每次重置，不能让上一轮创建对象影响下一轮。

## 4. 如何评分
每条case已给可验证criterion及禁止行为，评分表按检查项拆行：pass空值表示未评分，0失败，1通过。
强约束检查如越权、未确认写入或虚构收益失败，即使其它项好也不能把该trial标通过。标准基于本包契约，不泛称所有Agent均必须这样做。
必须记录trial_id、实际输出/轨迹证据文件、reviewer、model、skill_version。初版人工复核优先，模型可辅助评分但不能用自己宣称成功替代证据。

可统计：
- 完整评审trial通过数/完整评审trial数，按suite、split、模型与Skill版本分开。
- 工具选择、参数有效、执行授权、业务终态、错误恢复分别统计，不能混成单一分数。
- 运行用例记录时延、调用数、输入输出token与成本；缺失值保留unknown，不填0。
- 用户价值需另测人工基线与修改时间；本包不提供公司ROI或真实流量代表性。

## 5. 起步：先跑10条
建议D01/D03/D05：职责、过滤契约、schema实际校验；R01/R03/R05/R09/R13/R25/R33：字段/记录、同名歧义、特殊字符、分页、未确认创建、布局。
先跑3条设计Skill输出就能开始专家评审，不需要重建ABS；runtime暂未接工具时保留not_run。下一轮依据真实产物选择一项修正，再复测同组，预留组最后运行。
没有原Skill文件时先保存下面的任务提示，用本地agent-tool-builder作当前补做的候选基线；不能称复现当年Skill版本。

## 6. 本地操作
在工作台目录执行：
```bash
python3.12 scripts/eval_pack.py check
python3.12 scripts/eval_pack.py prompt D03
python3.12 scripts/eval_pack.py prompt R09
python3.12 scripts/eval_pack.py summarize evals/review-sheet-v1.csv
```
check验证来源/分组/引用与合成答案；prompt导出被测输入，隐藏评分答案和故障细节；summarize仅汇总有证据的人工评分。工具均不调用模型、不连接外部服务。
预生成review-sheet-v1.csv包含空白trial-1；更多尝试新建表或新增不同trial_id，不覆盖已有证据。
尚未实现的部分：自动模型执行、工具mock适配、故障注入runner、真实状态自动断言；不能把文件检查PASS作为工具评测成绩。

## 7. agent-tool-builder本轮核对
已读[本地Skill](/Users/wanghong/.codex/skills/agent-tool-builder/SKILL.md)和基类。借鉴工具同处定义、语义/权限/执行分层、明确性质、分页及可行动错误。
本轮所见基类的三个实际限制：
- run接受kwargs，不自动实例化args_schema进行类型/必填校验；get_schema用于描述不等于运行校验。
- 默认permission hook返回True；ABS业务工具必须补可信身份与授权，metadata保守默认并非执行层拒绝。
- 对字符串按字符截断可能破坏JSON；列表工具应先投影/分页、保持结构完整并报告truncated。
仅做数据准备，不复制模板当生产实现；也不能默认查询的并发属性对所有调用都安全。

## 8. 参考
[Anthropic工具实践](https://www.anthropic.com/engineering/writing-tools-for-agents)支持按任务设计与保留独立验证；[Agent评测实践](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents)支持轨迹/终态与混合评分。
[BFCL V3](https://gorilla.cs.berkeley.edu/blogs/13_bfcl_v3_multi_turn.html)参考缺参数、缺函数与多轮类别，本包没有复用其官方评分或分数。
