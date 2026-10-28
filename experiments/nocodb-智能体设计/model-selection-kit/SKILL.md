---
name: model-selection-kit
description: Guide practical model selection when business tools, model APIs, and automated judges are unavailable, using manual candidate chats, task-specific cases, human scoring, and local calculations. Produces a scoped trial decision rather than validating real tool execution.
---

# 无工具模型初选

适用：用户有两个或更多可访问的候选聊天入口，但尚无业务工具或API，希望选出适合需求理解、方案设计与多轮修改的模型配置。

本包随项目分发，尚未安装到全局技能目录。用户可提供本文件路径让Codex按其引导。不要求另外安装Skill才能完成评测。

## 引导流程

1. 读[操作指南](README.md)第1—3节。复用对话里已知的任务和边界，只询问缺失信息：候选型号/入口、合成数据可否使用、延迟与成本目标、能否关闭工具与记忆。第一轮集中问不超过3组，不要求用户重复整份资料。
2. 明确结论范围：无工具阶段只能选出理解/设计/多轮对话候选；不能证明真实调用、权限和并发。仅一个候选时先做可用性验收，不虚构比较对象。
3. 按需读[理论依据](references/basis.md)，解释产品与技术维度及来源。将默认权重、样本数量和80分等标成可调整经验值，不当成事实标准。
4. 用`scripts/evaluate_models.py init`创建新的独立实验；不覆盖历史实验，不在用户未授权时发送数据到外部模型。模板用例都是合成数据，原始对话保存在用户允许的独立目录，不提交到项目。
5. 帮用户填写配置。未知准入保持pending，未知费用留空，网页不公开版本就如实记未知。不要自动填pass、选模型、购买或设置API。
6. 先用开发用例试跑与校准，再冻结配置/案例/提示词。实际运行遵照cards，由用户手工在候选入口执行；有明确授权与可用界面工具时可协助，但不可假装有模型API或编造输出。
7. 按[评分规则](references/scoring.md)逐案例、逐重复人工判分。不给被测模型看到答案或rubric；留出集不用于调提示词。如果没有真实回复，就停在待运行状态，并继续准备不依赖回复的材料。
8. 检查全部计划行、对话文件与评分证据后运行report。严禁用自写的理想回复冒充模型实测；脚本自测的合成数据只用于验证计算。
9. 先看准入、硬违规、缺测和留出门槛，再比较质量、延迟与完整成本。差异接近或证据不足时说明具体缺口，提出最小追加测试；不强选赢家。
10. 输出五句决策：版本/渠道/日期和范围；样本与分数；延迟成本状态；主要失败；真实工具阶段待测事项。没有工具证据永不升级为生产执行验收。

## 命令

脚本需Python3.12标准库，无网络、无API Key：

```bash
python3.12 scripts/evaluate_models.py init --out <新实验目录> --prompt <提示词文件>
python3.12 scripts/evaluate_models.py freeze --run <实验目录>
python3.12 scripts/evaluate_models.py report --run <实验目录>
python3.12 scripts/evaluate_models.py stats --successes 6 --total 6
```

调用时将相对脚本路径解析到本Skill目录。freeze后若需要改变任务、门槛、提示词、候选配置或评分标准，应新建实验；不混算旧结果。新增独立留出案例也开启新实验。
