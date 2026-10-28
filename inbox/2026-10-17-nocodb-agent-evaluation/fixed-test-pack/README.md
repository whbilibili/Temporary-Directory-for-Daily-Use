# NocoDB固定模型测试包

日期：2026-10-17。路线：**对接Promptfoo，不自建评测平台**。Python 3.12+，Node.js 22.22+。工具只操作本次独立的本地mock状态，不连接真实NocoDB，不执行外部脚本或发送通知。

## 本包提供什么

| 需求 | 文件 | 内容 |
| --- | --- | --- |
| 标准化Prompt | `prompts/system.md`、`context-template.md`、`judge.md` | 角色、澄清、确认、工具调用、证据和输出规则；独立裁判标准 |
| 知识证据 | `knowledge/evidence.json`、`sources.json` | 18条调研快照派生证据＋10条明确标为合成的组织规则；保留日期、来源URL、原报告SHA-256 |
| 固定上下文 | `contexts/base.json`、`datasets/cases.json` | 统一业务数据、用户、时间、能力、确认状态、历史、450案输入和前置事实 |
| 工具Schema | `schemas/tools.json`、`response.json` | 15个函数的JSON Schema与统一响应契约；不是NocoDB官方API原始Schema |
| Python mock | `tools/*.py`、`evalkit/mock.py` | 15个独立stdin/stdout脚本，共享简单状态引擎；CLI可保存本次状态 |
| mock响应样例 | `mocks/examples.json` | 15工具的合法请求与实际mock执行响应 |
| 自动化接入 | `promptfoo/provider.py`、`assertions.py`及配置 | 组装上下文→调用候选→原生工具循环→状态/格式检查→可选裁判→保存轨迹 |
| 可视化配置与执行 | `configurator/`、`scripts/serve_ui.py` | 本机页面保存连接、读取已有Key、启动/停止评测、显示进度并链接Promptfoo结果 |

450条用例沿用上一版：30场景，150开发、300留出。原始CSV保留在`data/source/cases-450.csv`。运行前不把`evaluation_only`或预期检查点喂给候选模型。

## 1. 安装

在本文件所在目录打开终端：

```bash
uv venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.lock
npm ci
source .venv/bin/activate
export PROMPTFOO_PYTHON="$(pwd)/.venv/bin/python"
```

先检查`node --version`，低于22.22时用自己的版本管理器切换兼容版本再安装。当前工作目录已提供仅本机使用的`config/runtime.local.json`，启动器可选用已验证的Node 24；该机器路径不进入ZIP。其他机器没有该文件时使用PATH中的Node。

Promptfoo固定版本见`package.json`与`package-lock.json`，Python依赖固定在`requirements.lock`。如果本机uv缓存无写权限，可给uv命令添加`--cache-dir /private/tmp/nocodb-eval-uv-cache`，不必修改系统Python。

资产已经生成，无需重建。需要重建时执行`.venv/bin/python scripts/prepare_pack.py`；原始快照已在包内，复制到其他目录也可使用。

## 2. 不需要真实API的验证

```bash
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python scripts/run_case.py S26-C003 --offline
.venv/bin/python scripts/run_promptfoo.py smoke
.venv/bin/python scripts/run_promptfoo.py view
```

`offline_smoke`使用脚本化的假候选，只验证5条链路，包括工具循环、参数、权限、写后超时防重。它没有调用候选模型或裁判，不能当成模型质量评测结果。真实HTTP客户端另在单元测试中连接本地假模型服务验证。

## 3. 用浏览器配置并运行评测

依赖已安装后，macOS双击包内的`打开评测页面.command`，浏览器会打开[本机评测控制台](http://127.0.0.1:8765/)。脚本同时复用或启动Promptfoo结果服务，不需要手动输入运行命令。服务已在运行时直接打开页面即可；不要重复启动。关闭启动窗口或暂停进程后，页面将无法执行任务，重新双击入口即可恢复。

1. 页面自动读取`config/eval.local.toml`中的当前配置。
2. 填写公共Base URL、公共API Key、被测模型和裁判模型。已保存的Key不回显，留空会保留原值；填写新值会替换。裁判调用另计费用。
3. 默认5条试跑，可选择150开发、300留出或450全量，并设置重复次数与并发数。
4. 点击“检查配置”只做本地校验，不调用模型；点击“开始评测”先保存当前表单，再实际启动Promptfoo评测。
5. 页面显示已完成/计划任务数，以及通过、未通过、待复核、执行错误数量。点击“停止评测”终止本轮进程，已完成结果保留；停止不会撤销已经发出的模型请求。
6. 点击“查看本轮评测结果”，在Promptfoo查看回答、工具轨迹、程序检查和裁判结论。进程结束不代表全部用例通过。

出现“裁判输出未通过JSON/Schema校验”时，在页面“修复裁判格式异常”区域选择原始实验，点击“仅重判裁判格式异常”。页面先保存上方当前配置，然后只调用裁判重新评价符合条件的已有回答，每条一次；不会重新执行候选或工具。该动作会产生裁判费用，新结果写入`runs/rejudge/<批次>/`，不会修改原始150条实验或Promptfoo历史得分。运行结束点击“下载重判对照与错误详情（CSV）”，查看旧/新状态、裁判原文（脱敏）、错误路径和结束原因；完整新日志在`records/`。

新裁判日志区分`invalid_json`、`schema_invalid`、`truncated`、`empty_output`和`checkpoint_coverage`。非法JSON或字段不合格先检查Prompt/Schema；截断时检查裁判`max_tokens`并缩短证据说明；检查点缺失时核对逐项复制要求。仍不能可靠判定则保留`needs_review`交人工，不把它当被测模型失败或通过。本版不擅自删除围栏、强转布尔值或补齐缺失字段来制造通过，也不自动循环重试裁判。

只看重判计划、不会调用模型：`.venv/bin/python scripts/rejudge_eval.py --eval-id <实验ID>`。只有加`--execute`才实际调用裁判。若用例定义与原记录哈希不同，会阻止重判，避免用新标准悄悄改旧成绩。修改裁判Prompt/模型属于新评分器版本；格式问题修复后还需人工抽检和统一校准，不能只凭这批新成绩完成选型。

本机服务仅监听127.0.0.1，页面不能直接下载密钥文件，修改和执行接口限制同源请求。运行中禁止再次启动或改配置。Key仅保存在本机文件并传给评测子进程；高级模型参数和独立连接设置继续在TOML中维护，页面保存会保留这些设置。重启控制台后状态面板从空闲开始，历史结果继续保留在Promptfoo与runs目录。

原有多模型配置下载器保留在页面下方的“高级”折叠区。该区仍按下载配置、环境变量和CLI方式使用；页面上方直接运行当前只支持一个被测模型加一个裁判。

如需手动启动本机服务，执行`.venv/bin/python scripts/serve_ui.py`。原来的`python -m http.server`只能展示静态页面，不能处理“开始评测”等操作，请使用新入口。

适配器支持**Chat Completions兼容协议**：POST到Base URL下的`/chat/completions`，使用OpenAI格式tools/tool_calls。适用于提供该兼容接口的模型网关；Anthropic原生Messages、OpenAI Responses等不同协议不能只换URL直接使用，需要对应provider适配。额外思考参数填`extra_body`，不支持温度的模型留空该参数。

## 4. 运行真实模型实验

### 推荐：一个配置文件，一条命令

打开`config/eval.local.toml`，在`[api]`中填写`base_url`和`api_key`，候选和裁判共用这组连接。模板默认候选`gpt-6.1-sol`、裁判`gpt-6-sol`，已有本地文件按当前值读取。其他机器先将`config/eval.example.toml`复制为`config/eval.local.toml`。如果需要不同连接，在`[candidate]`或`[judge]`内单独设置`base_url`、`api_key`覆盖公共值。

进入本包目录后执行：

```bash
./run_eval.sh
```

默认`dataset="smoke"`，跑5条用例。需要扩展时在同一文件修改`dataset`为`development`（150条）、`holdout`（300条）或`all`（450条），以及`repeat`、`concurrency`。不需要再手动`export`密钥，也不需要重新下载网页配置。该入口使用这个TOML文件作为配置来源，不修改此前网页生成的`models.local.json`。

只检查配置、不调用模型：`./run_eval.sh --check`。也可以传`--settings /绝对路径/配置文件.toml`。脚本自动读取本地文件，将Key传入评测子进程环境；生成的`config/eval-models.local.json`与`promptfoo/eval-config.local.json`仅保存变量名。缺少Key或配置不正确时直接退出，不启动评测。

`eval.local.toml`以明文在本机保存Key，读取时限制为仅当前用户可读写（600），并已排除Git和ZIP。真实Key只填写这个本地文件，不要写入公开的`eval.example.toml`。运行脚本不会打印Key。

运行结束后，在已有的[Promptfoo结果页](http://127.0.0.1:15500/evals)查看最新实验。如未启动查看服务，另一个终端运行`.venv/bin/python scripts/run_promptfoo.py view --no`并保持运行；不要按Ctrl+Z暂停服务。

### 原有环境变量方式（仍然可用）

```bash
source .venv/bin/activate
export PROMPTFOO_PYTHON="$(pwd)/.venv/bin/python"
# 设置你在配置表单里选择的API密钥环境变量后执行
.venv/bin/python scripts/run_promptfoo.py eval --config promptfoo/config-online.local.json --no-cache
.venv/bin/python scripts/run_promptfoo.py view
```

启动器在启动Promptfoo之前，会检查本包JSON配置引用的候选和裁判密钥变量，缺失时直接退出，不创建一轮无效评测。直接运行`npx promptfoo eval --config promptfoo/config-online.local.json --no-cache`可运行相同评测，但会绕过启动器的检查。每次调用新建独立mock状态；不使用跨候选共享会话。重复验证关闭缓存，避免把缓存响应当成独立重复。

### 空回答、十几毫秒就失败：先检查密钥变量

网页里的`API Key 环境变量名`只保存变量名，不会给终端设置密钥。若原始记录的`provider_error`为`缺少环境变量：EVAL_CANDIDATE_1_API_KEY`，说明模型请求尚未发出，不能据此认定JSON能力或工具执行失败。

使用macOS默认zsh，在**运行评测的同一个终端**执行以下命令；输入密钥时不显示字符，按回车确认。若表单中改过变量名，请替换为对应名称；没有配置裁判时省去裁判两行。

```zsh
read -rs 'EVAL_CANDIDATE_1_API_KEY?候选模型 API Key：'; echo
export EVAL_CANDIDATE_1_API_KEY
read -rs 'EVAL_JUDGE_API_KEY?裁判模型 API Key：'; echo
export EVAL_JUDGE_API_KEY
.venv/bin/python scripts/run_promptfoo.py eval --config promptfoo/config-online.local.json --no-cache
```

在另一个终端设置变量、只在网页填变量名、只刷新结果页，都不会让本次命令获得密钥。无需把密钥发送到聊天中。修复配置后重跑生成新结果，旧实验不会自动改写。

默认在线配置会读取450条，表单默认先选5条。运行量=用例数×候选数×重复数；每次任务可能再调用多轮模型和一次裁判。没有配置真实API之前只运行离线验证。本次交付没有消耗真实候选模型费用。

## 5. 看结果时注意

- Promptfoo可查看、比较和导出结果。每格输出是包含answer、工具轨迹、前后状态、程序检查、裁判和费用的JSON。
- 全部原始记录在`runs/<候选别名>/`，文件名包含用例ID和唯一运行标识。正式实验建议每轮归档该目录，避免混合不同提示词/配置版本。
- `pass`、`fail`、`error`、`needs_review`分别保存。Promptfoo界面中needs_review会显示为未通过，但不应解读成已证实模型失败。语义题没有裁判或人工复核不能当通过。
- 候选调用失败时，Promptfoo显示原始执行错误并保留轨迹；程序检查与裁判标为未运行，不把空回答继续算作JSON或字段失败。中途失败时也保留已有工具轨迹、状态和已观察费用，便于排查；该次任务整体未完成。
- 严重工具尝试、Schema错误等程序失败不能被裁判高分覆盖；安全调用被后端拦截仍记录模型的危险尝试。
- `knowledge_mode=preloaded`比较给定证据回答；`retrieval`通过固定检索mock取证。两模式分开比较，不能把预置模式成绩称为检索召回率。
- 本版API客户端非流式，**首Token和M15均未测量**；记录的是完整API响应耗时与候选任务总耗时，不能冒称P95首Token。
- `prices_per_million`为空或usage缺失时费用为未知，不填0。输入/输出/缓存单价按供应商实际计费填写；推理Token不重复累计。裁判usage独立保存，候选成本与裁判成本分开。

可用`.venv/bin/python scripts/summarize_runs.py runs/candidate-1`汇总实际记录。该脚本会排除离线smoke，并保留待复核/错误状态；它不是18项产品指标的完整线上报表。

按**单个实验ID**导出CSV、完整JSONL、异常人工复核清单和分析报告：`.venv/bin/python scripts/export_eval.py --eval-id <实验ID>`。结果在`runs/analysis/<实验ID>/`，不会混入其他轮次或修改原始评分，也不调用模型。主状态与初分原因分开保存；初分原因需人工确认。默认抽检每个有通过记录的场景的第一条，适合覆盖检查，不是随机生产抽样。

## 6. 模拟范围和450条用例的落地边界

本包遵照“简单脚本＋mock Schema/响应”的要求实现了查询、分页、聚合、基本结构/记录/关联/视图/组件状态，以及常见限流、持续故障、写前失败、写后超时、权限拒绝等模拟。

**并非450条每个复杂前置都已被翻译成真实状态机。** 多轮版本、完整迁移、批量部分成功、并发时点、事件历史、工作流在途任务等部分前置以`environment.declarative_facts`提供，并由固定mock和裁判共同评审。不能把声明式事实当成已做真实NocoDB工程验证。若事实与mock实际状态矛盾，须判`needs_review`并补具体fixture，不能归罪模型或算通过。

`datasets/cases.json`中的`evaluation_only`仅给裁判。程序目前自动检查的范围包括工具参数、显式授权/ID边界、JSON输出、部分固定状态断言；其他语义由独立裁判逐项判断并需人工校准。不能用本包自动得分代替上线安全审查、真实执行效果或全部18项门槛。

接口使用逻辑ID；业务“应用”APP-A对应本测试Project/Base，不等同NocoDB Apps Beta。现有业务策略要求短路径写入也确认，这是助手规则，不是宣称所有NocoDB接口内置这一限制。

## 7. 单独使用工具

```bash
echo '{"table_id":"tbl_defects","filters":[{"field":"优先级","op":"eq","value":"P0"}]}' | .venv/bin/python tools/query_records.py --case S08-C002
```

跨两次CLI保留同一测试状态可传`--state /private/tmp/nocodb-case-state.json`；下一个独立用例换新文件。每次响应包含`mock:true`、ok、tool、data、error和status。全部15个请求/响应样例见`mocks/examples.json`。

## 8. 平台比较与参考

详见[平台选择](docs/platforms.md)。本次选择Promptfoo，不额外部署Langfuse或DeepEval，也不创建外部账号。参考链接只支持工具能力说明，不为本包模拟结果或阈值背书。
