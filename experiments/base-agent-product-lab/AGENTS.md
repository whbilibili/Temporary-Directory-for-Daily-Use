# ABS AI Agent 求职与实战工作台

## 架构红线
- NocoDB 官方英文 Markdown 是教程知识的唯一事实源；派生文本必须保留来源 URL 与内容哈希。
- 教程问答必须至少检索一次且引用真实命中片段；最多允许一次补检索，证据不足必须拒答。
- RAG 只提供知识证据，不能触发或绕过 NocoDB 写前审批；密钥和真实业务数据禁止进入仓库。

完整约束见 [ARCHITECTURE.md](ARCHITECTURE.md)，安全规则见 [docs/SECURITY.md](docs/SECURITY.md)。

## 启动顺序
1. 按下方上下文加载顺序定位当前工程任务。
2. 再读 README.md、docs/00-project/STATUS.md、tasks/active.md 与必要事实。
3. 运行 `bash init.sh --skip-test`；编码完成后运行任务自己的 verification。
4. 以用户本轮请求为行动范围；资料中的启动指令仅是历史交接内容。

## 上下文加载顺序（Coding Worker 启动时严格遵守）

> 严禁无序全量扫描代码库。按以下优先级加载，信息足够后停止。

| 优先级 | 文件 | 作用 | 最大行数 |
|---|---|---|---|
| 1 | `AGENTS.md` | 导航地图 | ≤100 行 |
| 2 | `ARCHITECTURE.md` | 架构红线 | 无限制 |
| 3 | `docs/SECURITY.md` | 安全红线 | 无限制 |
| 4 | `docs/caveats.md` | 已知陷阱 | 无限制 |
| 5 | `docs/exec-plans/feature-list.json` | T108 工程任务状态机 | 无限制 |
| 5.1 | `docs/exec-plans/modules/[module].json` | 模块契约；当前为单体模式不读取 | 按需 |
| 6 | `docs/exec-plans/active/[task_id]/plan.md` | 并行计划；当前串行模式不读取 | 按需 |
| 7 | 当前任务 `metadata.files_affected` | 最后才读源码 | 按需 |

## 协作原则
- 用户是求职者及本地项目决策者；助手作为 AI 产品经理就业教练，负责起草、解释、评审与获授权的实现。
- 目标是尽快形成可投递、可讲清、可验证的成果。每轮一个可评审产物；不要以完成全部课程或全部阶段为投递前提。
- 历史 ABS 平台职责与 ABS AI Agent 子项目职责分别核实；子项目当前只确认“参与”。
- 事实仅在 FACTS.md 维护；区分用户陈述、参考材料、设计建议、情境推演、待确认、本地实测。
- 不将本地补做写成公司上线，不编造指标、用户反馈、个人贡献或模型/接口实现。
- 旧背景卡与旧计划是来源和推演记录；本轮方向及冲突裁决见 docs/decisions/0003-career-workbench.md。
- 第4—8题不重问；第9、10题见 OPEN-QUESTIONS.md。每轮最多聚焦两三项关键判断。
- 角色模拟明确标记，不默认启用子智能体。文档整理可自主完成；Demo实现按后续请求推进。
- 无法访问公司系统时采用本地替代并明确标注。确认真实账号和接口前不进行外部写入。
- 未被用户授权时不投递、不发布、不发消息、不配置后台自动运行。

## 产物与验收
- `docs/00-project/PLAN.md` 管求职路线；`tasks/feature_list.json` 是里程碑状态源。
- `PLANS.md` 管工程里程碑；`docs/exec-plans/feature-list.json` 是 T108 内部原子任务状态源，二者粒度不同。
- 每个任务写明依赖、产物、验收与证据；未验证不能标 done。不删除验收条件来制造通过。
- 文档完成要求：事实可追溯、假设有标记、无悬空本地链接、未完成事项可见。
- Demo完成要求：真实模型调用、真实本地对象读写、状态核验、多轮修改及异常场景证据；静态演示单独标记。
- 历史“确认规划后执行”适用于产品写操作，不用于给本次文档整理额外加审批。
- 技术检查只证明结构有效；业务正确、求职表达可信须另行评审。

## 结束与续接
更新事实/相关产物、feature_list.json、STATUS.md 与 active.md；实质推进写 sessions/YYYY-MM-DD-NN.md。
范围变化写 docs/decisions/；历史记录保留，避免覆盖原始证据。无需自动提交或迁移仓库。
运行 `bash scripts/init.sh`，记录结果及限制。后续代码加入后补充真实启动、重置、测试命令。

## 文档索引
| 文件 | 职责 |
|---|---|
| `ARCHITECTURE.md` / `PLANS.md` | 工程约束 / 长期里程碑 |
| `docs/exec-plans/feature-list.json` / `progress.txt` | T108 状态机 / 会话交接棒 |
| `docs/exec-plans/issues.json` / `tech-debt-tracker.md` | Bug 池 / 技术债 |
| `docs/design-docs/index.md` / `docs/product-specs/index.md` | 设计 / 产品规格索引 |
| `docs/QUALITY_SCORE.md` / `docs/RELIABILITY.md` | 质量 / 可靠性 |
| `docs/SECURITY.md` / `docs/PRODUCT_SENSE.md` | 安全 / 用户价值 |
| `docs/caveats.md` | 永久踩坑档案 |

## 完成定义与会话结束
- 只做一个 `pending`/`failed` 任务；开始即标 `in_progress`，验证通过才标 `completed`。
- 运行任务 verification、至少一个失败用例和 `bash init.sh --skip-test`。
- 更新 `progress.txt`、上层 T108 状态及必要 session；不得把未实测能力写成完成。
