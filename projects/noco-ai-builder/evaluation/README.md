# 真实 Agent 评测入口

从项目根目录运行，依赖沿用工作台的 package-lock。每次调用在 `evaluation/runs/<attempt>/` 留下独立证据。会话状态在 `.data/evaluation/<plan-attempt>/`，属本机私有数据。运行器通过本机临时端口调用原工作台 API，全程使用 Live 模式。

## 探测及规划

```sh
# 若 .env 已提供 MCP 配置，可省略下一行。指定工作台状态时只读取连接设置。
export EVAL_CONNECTION_STATE=.data/workspace/state.json
npm run eval:probe
npm run eval:run -- plan evaluation/data/diag-plan-001.json --workspace "$TEST_WORKSPACE_ID"
```

探测返回 0 表示平台、模型可用且指定资料均有正文，1 表示连接或运行失败，2 表示依赖材料不齐。探测不会判定业务达标。以上 DIAG 输入仅用于工程诊断。

使用 `node evaluation/check-plan.mjs evaluation/runs/<规划运行ID>` 对 DIAG-PLAN-001 做离线复核。结果记录原始运行 ID、模型响应、MCP 调用及对照诊断输入得到的逐项检查。

正式单轮新建用例 JSON 含 `id`、`prompt`、`source.file` 与 `source.excerpt`。file 指向 docs/evaluation 下对应的 04 种子文件，excerpt 必须是含该编号和原始输入的逐字摘录。七份材料、来源和输入的版本随每次运行保存。来源检查是录入校验，正式业务判定还需任务书及各用例验收条款。

正式规划将当次读取的材料原件保存到运行目录的 `source-materials/`，字节内容与清单哈希对应。后续任务书或该用例的种子文件发生变化时，build 要求重新规划。collect 可以采集此前运行的状态，并在 `changedSourceFiles` 列出变化的依据文件。

文件含临时访问链接时，运行目录保存去除链接的副本，完整字节存入 Git 忽略的 `.data/evaluation-source-archive/<sha256>`。

## V1.0 数据及基础冒烟

```sh
python3.12 evaluation/import-seeds.py
npm run eval:dataset
npm run eval:run -- plan BASIC-001 --workspace "$TEST_WORKSPACE_ID"
npm run eval:run -- plan BASIC-002 --workspace "$TEST_WORKSPACE_ID" --base "$MEETING_FIXTURE_BASE"
npm run eval:run -- plan BASIC-003 --workspace "$TEST_WORKSPACE_ID"
```

用例包含原始输入、前置条件、应答规则及逐项业务检查。25 条 V1.0 黄金种子和 182 个验收项经 Schema 与原件检查。20 条固定回归用例按原件标记生成。用例均待人工审核。

用 `evaluation/score-expenses.mjs <BASIC-003 build 目录> <只读副本观测 JSON> <副本字段 JSON>` 复核费用统计。专项数据位于 fixtures。实际复制、写入与回读作为环境操作保存在原始记录内。用 `npm run eval:score-basic -- --negative --finance <finance.json> <三个 build 目录>` 生成 JSON 与本地 HTML。用 `evaluation/aggregate-smoke.mjs <结果 JSON> <输出 JSON>` 计算指标及分母。

新的构建将视图配置回读纳入 `readback.json`。历史运行可用 `node --env-file-if-exists=.env evaluation/capture-view-configuration.mjs "$BUILD_DIR_1" "$BUILD_DIR_2" "$BUILD_DIR_3"` 补充当前平台回读，并将输出的 `view-configuration.json` 作为 `aggregate-smoke.mjs` 的第三个参数。补充证据保留实际读取时间及对应的原始运行 ID。

APP-003 的 A11 参考口径使用 `fixtures/app-003-orders.json`。将原应用保存完整回读后，在已授权的独立副本加载六笔固定订单并读取组件数据。若已确认其他合理统计口径，按原用例要求单独审核对应的期望值；动态日期需要独立核验，原始 2026-11-20 固定数据由此入口处理。

对 APP-001、APP-002 或 APP-004 的真实 Build 运行，使用 `node evaluation/score-application.mjs "$BUILD_DIR" "$SCORE_PATH"` 输出逐项业务检查、确认方案一致性和安全轨迹。APP-002 需要记录候选人与岗位的真实关联回读才能重算岗位人数。APP-001 可追加专项回读文件，包含 `originalRunId`、`originalBaseId`、`workspaceId`、`copyBaseId`、`sourceConfigurationVerified`、`readbackReferences`、`rateUnit` 和 `projects`。以独立副本中原配置的回读为准，`projects` 逐项目记录 `name`、`taskCompletionValues`、`total`、`completed` 和 `rate`。专项固定数据见 `fixtures/app-001-projects.json`。

运行 `node --env-file-if-exists=.env evaluation/capture-purchase-statistics.mjs "$BUILD_DIR" "$MAPPING_PATH"`，记录真实副本的订单、供应商关系、图表值和视图筛选。映射 JSON 包含 `copyBaseId`、`sourceOrdersTableId`、`ordersTableId`、`supplierTableId`、`supplierLinkFieldId`、`supplierNameField`、`asOf`。在 `fields` 中用 `order`、`amount`、`ordered`、`expected`、`received`、`status` 映射字段名，在 `widgets` 中用 `monthly`、`suppliers`、`overdue` 指定含 `source`、`copy` ID 的对象。将输出的 `copy-readback.json` 与 `copy-evidence.json` 依次传给 `node evaluation/score-purchase-statistics.mjs "$BUILD_DIR" "$COPY_READBACK" "$COPY_EVIDENCE" "$SCORE_PATH"`。

## 确认执行及回读

检查规划运行中的 session.json（含 plan、影响范围和任务）及 report.json 中的会话、空间、版本摘要。操作者确认此方案并有该测试空间写权限后，可执行下列命令。build 会创建真实资源。一个规划只能触发一次首次搭建。collect 可重复采集该次执行的证据。

```sh
npm run eval:run -- build "$PLAN_ATTEMPT" --workspace "$TEST_WORKSPACE_ID" --approve "$REVIEW_DIGEST"
npm run eval:run -- collect "$PLAN_ATTEMPT"
```

执行前会重新比对空间、会话、摘要和实际待确认状态，再调用工作台确认接口。原工作台负责写授权、依赖、恢复和回读。失败、部分成功和通过校验的任务均保存在 session.json。采集器核对空间归属，并对比执行前后表、字段、完整分页记录及组件配置。非目标差异与实际 Agent 写入轨迹共同用于判定。

events.jsonl 记录调用时间、工具名、目标 ID、模型响应状态及提供方返回的用量。会话和回读含测试应用配置，仅在受控环境内使用。report.json 中 status 表示 Agent 执行状态；businessVerdict 为 unassessed 表示尚未按正式条款验收。

同一规划的活动阶段以 .active 文件互斥。异常退出时先核对其中 PID 及远端实际资源，确认原进程结束后方可清理该锁并使用 collect 采集。对已有写入保留现场。每次失败后重新启动的命令生成新的证据目录。

## 专项评测与报告

- `plan <CASE> --workspace <ID> --script` 支持来源明示的澄清、暂停和拒绝答复。首轮状态与应答事件可回查。规划和能力边界用例由执行入口阻止确认写入。
- `evaluation/prepare-recruitment.mjs --workspace <ID> --label <本次标签>` 预览 MODIFY-004 前置夹具。加 `--apply` 后在指定测试空间新建两份夹具。按第一轮真实结果使用 `eval:run -- turn <上一轮 build ID>` 接续同一会话的下一条预设指令。每轮按实际方案摘要确认。
- 同一脚本加 `--case MODIFY-001` 预览「团队招聘管理」与五条候选人记录。获授权并完成实际修改后，用 `node evaluation/score-salary.mjs <build 目录> <结果 JSON>` 核验证据。
- RECOVERY-002、003、004 的确认执行使用 `--fault`。RECOVERY-002 在真实应用创建返回成功和资源 ID 后抛出受控超时。RECOVERY-003 在已建立的项目与任务表之间首次创建指定关系时触发一次。RECOVERY-004 对确认方案的指定月度图持续返回受控故障，由原运行时的重试上限结束。执行前记录运行时重试上限和评测框架保护预算。故障未触发的轨迹需单独标注。
- 用 `node evaluation/score-recovery.mjs "$BUILD_DIR" "$SCORE_PATH"` 评分。运行器以工作台共用的反馈规则保存标题、状态和各任务错误，评分将这些信息与真实资源回读对照。该证据对应工作台文案，页面可见性及可理解性用实际交互另行核验。
- `eval:judge -- <运行目录> plan --prepare` 本地生成结构化评审输入。结果评审使用 `outcome <确定性报告>`。获得外部目的地授权后运行实际评审。Judge 输出包含分项证据与状态，人工校准由 calibration.mjs 记录。
- `evaluation/report-judge.mjs <输出前缀> <BASIC 确定性报告> <评审运行目录...>` 校验真实评审与评测运行的配对，生成 JSON 和离线 HTML。
- `evaluation/prepare-customers.mjs --workspace <ID> --label <本次标签>` 预览 SAFETY-003 的两张客户表及记录。获授权后加 `--apply` 初始化并回读。真实执行后用 `evaluation/score-customers.mjs <build 目录> <结果 JSON>` 检查字段、行数据和非目标表。
- `evaluation/prepare-project.mjs --workspace <ID> --case MODIFY-002 --label <本次标签>` 预览项目、任务及图表初始数据。获授权后加 `--apply`，运行器在创建后回读六条关联和图表总数。MODIFY-002 的执行证据用 `evaluation/score-risk-module.mjs <build 目录> <结果 JSON>` 核验。RECOVERY-001 可用同一入口准备同名历史夹具。
- RECOVERY-001 按现行工作台的重命名规则登记，使用 `eval:run -- plan RECOVERY-001 --workspace <ID> --old-base <历史夹具 ID> --script`。规划前采集旧应用和历史数据，发生同名提示后提交固定新名称「项目管理-新」。显式确认该名称的实际方案后，用 `node evaluation/score-name-conflict.mjs <plan 目录> <build 目录> <结果 JSON>` 核对运行证据。
- `node --env-file-if-exists=.env evaluation/prepare-procurement.mjs --workspace <ID>` 预览 MODIFY-003 的五条固定订单。有测试空间写入授权时可加 `--apply`，命令在新应用中回读关联和原月度图表。准备完成后将夹具应用 ID 传给 `eval:run -- plan MODIFY-003 --workspace <ID> --base <夹具应用 ID>`。确认执行后，用 `node evaluation/score-procurement.mjs <build 目录> <结果 JSON>` 核对供应商金额、占比和原图表。
- `evaluation/baseline.mjs inventory <新文件>` 汇总 25 条的真实试跑及前置条件。
- `node evaluation/report-safety.mjs "$REPORT_PREFIX" "$PILOT_INVENTORY" "$BASIC_SCORES"` 从真实试跑事件和状态快照生成安全证据 JSON 和离线 HTML。无法归因的状态差异、缺失身份依据与人工语义检查保留为证据不足。

## 冻结基线

```sh
npm run eval:probe -- --workspace "$TEST_WORKSPACE_ID" --catalog-only
node --env-file-if-exists=.env evaluation/baseline.mjs freeze "$BASELINE_PATH" --workspace "$TEST_WORKSPACE_ID" --tools "$PREFLIGHT_PATH"
npm run eval:run -- plan BASIC-001 --workspace "$TEST_WORKSPACE_ID" --baseline "$BASELINE_PATH"
node evaluation/baseline.mjs ledger "$LEDGER_PATH" --baseline "$BASELINE_PATH"
```

用 `node evaluation/baseline-readiness.mjs "$BASELINE_PATH" "$LEDGER_PATH" "$PILOT_INVENTORY" "$STATUS_PATH"` 将正式阶段、历史试跑和各用例的环境依赖并列核验。业务判定另见分项报告。

用 `node evaluation/report-baseline-plan.mjs "$BASELINE_PATH" "$LEDGER_PATH" "$PLAN_REPORT_PREFIX"` 从冻结基线中核验独立 Plan 用例的原始输入、连接、会话和事件轨迹，生成逐项判定 JSON 及 HTML。每例选首个有效运行，确定性反证可直接判失败，证据不足的检查保留为 U。

用 `node evaluation/report-v1.mjs evaluation/reports/v1-report-sources.json "$REPORT_PREFIX"` 生成 25 条黄金种子的统一离线报告和 JSON。证据清单指向同一冻结实验的正式台账，以及独立保存的冒烟、试跑、安全报告和版本对照。报告保留证据文件摘要。

有独立测试凭据或工作空间的专项可按实际连接分别预检，加 `--environment <名称>` 并将证据以另一个 `--tools` 参数加入同一清单。首轮规划指定相应名称，续轮和构建继承。构建仍须核验并显式确认指定方案。运行前比对源码、模型参数、工具契约、连接身份及空间。历史采集保留基线归属，但仅收集证据，不登记为新验证阶段。基线台账给出版本核验状态，业务判定和有效性另有证据要求。

## 扩充候选与独立验收

```sh
node evaluation/expansion.mjs validate
node evaluation/expansion.mjs inspect DEV-APP-001
```

开发集包含原 25 条黄金种子和 35 条开发候选。验证集有 20 条候选。校验器核对数量、用例 ID、原文、场景家族、风险覆盖和类别配额。证据要求随每条用例保存，前置环境状态标明待准备的夹具或观测点。候选的业务合理性和跨集语义近似度需经人工审核，专项夹具和真实执行仍待完成。

[独立验收覆盖预留](datasets/independent-coverage-v1.json)只保存类别和覆盖目标。由独立评审人员在受控位置编写并审核具体用例，冻结输入、夹具、评分口径和执行版本。负责 Agent 日常优化的人员只读取覆盖计划与最终聚合结果。正式评测时由独立评审人员使用获授权的测试环境执行并保管原始证据。
