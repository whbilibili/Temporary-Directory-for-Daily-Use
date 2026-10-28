---
name: pm-orchestrate
description: "在AI产品经理工作台受理、路由、续接跨阶段任务；维护证据、产物和交接，不代替阶段专业方法。"
---

# PM 工作调度

先读项目 AGENTS.md，运行 doctor、list 与 show，定位用户正在推进的项目。用 context 读取当前任务、阶段和资料引用；不要把整个项目资料塞进上下文。

自然语言路由：发现业务机会→pm-discover；访谈/调研→pm-research；产品需求/PRD→pm-define；方案/交互/Agent架构→pm-design；排期/拆任务/研发交接→pm-delivery；验收/测试/评测→pm-acceptance；上线准备→pm-launch；指标/复盘→pm-learn。用户指定任务或阶段优先于自动当前阶段，不把用户拉回无关流程。

将任务拆成一个可检查的增量，登记输入、产物和done_when。只问影响范围、正确性或决策的缺失项；不重新索取已获授权。先读资料与状态，后调用具体Skill；不默认启用多Agent。

事实写证据台账，业务选择写决定台账，草稿写阶段Markdown，进度写任务与事件。完成任务必须提供实际证据。内容变更后旧批准自动失效；不要人工篡改数据库维持“已通过”。

CLI与网页共用同一状态。网页负责人工审阅，模型执行仍在Codex。结束生成handoff，报告真实进展、遗留、下一步及所用产物。外部写入、企业连接、NocoDB执行工具均需目标环境与用户授权，不以本工作台存在为授权。

命令和契约见 docs/tool-registry.md，阶段约定见 docs/workflow.md。
