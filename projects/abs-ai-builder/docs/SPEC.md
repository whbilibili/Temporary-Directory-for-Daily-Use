# ABS AI Builder 第一阶段 Spec

**版本** v0.1 · **日期** 2026-11-23 · **状态** 待评审

本规范依据《Codex 开发任务 01：ABS AI Builder 真实业务闭环开发》和新建独立项目的要求。项目根目录为 `projects/abs-ai-builder/`。

## 1. 假设与待定项

- 暂按本机或隔离测试环境、单操作员、单后端实例定义首版。操作员身份由服务端会话绑定，Web 与 API 同源。部署环境若需要多人共享或公网访问，需另行确认鉴权和部署边界。
- 默认优先验证 NocoDB Meta API v3。目标实例的版本、API 兼容性、Base 创建能力、字段及关联能力和授权范围以实测为准。使用指定 Base 的分支须在预览中明确展示并由用户确认。
- 模型供应商、模型名称和接口配置由环境提供。实现前验证模型的工具调用和结构化输出，锁定兼容的依赖版本。模型、服务凭证和隔离资源授权当前待提供或验证。
- 本文中的目录、命令和内部契约是新项目的交付规格。客户管理案例是验收输入，规划器须能处理同范围内的其他业务需求。

## 2. 目标与范围

业务用户通过 Web 对话描述应用。Agent 理解需求并生成可审阅的结构化方案，用户可用自然语言迭代方案。用户确认某一版本和目标后，系统通过真实 NocoDB OpenAPI 创建数据结构，回读校验并提供可访问入口。执行中断时，用户能看到已创建对象、阻塞原因和可继续的步骤。

| 范围 | 首版要求 |
| --- | --- |
| 规划 | 应用名称和描述、多表、普通字段及配置、跨表关联、多轮澄清和方案改版 |
| 构建 | 在已授权工作空间创建独立测试 Base，或在已授权测试 Base 内新增本次表结构；回读验证并交付入口 |
| 运行 | 后端真实进度、步骤回执、有限重试、断点恢复和部分结果保留 |
| 后续阶段 | 自定义视图搭建、工作流、仪表盘、权限角色配置、业务样例数据生成、存量应用修改、拖拽编辑、多执行 Agent 并发、通用回滚、RAG 和长期记忆 |

ABS 应用是业务方案和交付单位。适配层将其数据结构映射为独立 NocoDB Base，或指定 Base 内的一组新表。结果页分别使用「已创建 NocoDB Base」或「已在指定 Base 创建表结构」；两种结果均提供 NocoDB 入口并标明覆盖范围。

## 3. 产品与功能要求

| 编号 | 能力 | 可观察行为 |
| --- | --- | --- |
| FR-01 | 环境探测 | 读取目标实例可获取的版本、目标 Workspace/Base、表清单和至少一张已有测试表的结构。记录 API 版本、实例能力、凭证的只读验证结果与尚待实测的写入权限。确认之前只执行读取。 |
| FR-02 | 对话规划 | 主 Agent 使用真实模型和 `app-planner` Skill。需求足够时直接生成方案；只有关键信息会改变表结构、关联语义或能力匹配时才澄清。咨询仅回复，明确修改才提交方案新版本。 |
| FR-03 | 方案版本 | 后端将候选校验为完整 `ApplicationPlan` 后保存。预览和 Markdown 从同一个已保存的 JSON 版本派生。前端可查看版本、修改摘要、表格、字段配置和关联。 |
| FR-04 | 方案确认 | 「确认搭建」展示并提交预览版本及目标。服务端在同一事务中校验、锁定快照并创建唯一构建运行，重复提交返回同一运行。版本过期或目标不匹配时提示更新预览。 |
| FR-05 | 受控构建 | 确定性调度器根据锁定版本派发顺序任务。单个执行子 Agent 通过受控工具处理当前步骤。所有业务写入经后端 Adapter 调用真实 NocoDB OpenAPI。 |
| FR-06 | 核验交付 | 使用真实资源 ID 独立回读表结构，比较已确认的字段类型、配置和关联目标、方向、基数。全部通过后才能标记完成。结果显示核验结果、实际创建数量和可打开的入口。 |
| FR-07 | 进度与恢复 | 页面显示当前阶段、在途对象、已完成及失败步骤、原因和已验证对象数量。刷新后恢复同一运行视图。可恢复阻塞消除后，从该运行的首个未验证步骤继续。 |

### 3.1 工作台交互

- 左侧为对话区，显示用户消息、Agent 回复、澄清问题、模型请求中与失败反馈。生成失败或候选校验失败时仍可查看上一有效版本。
- 右侧为方案和构建区，依次展示应用概况、表与字段、关联、版本差异及 Markdown 预览。「修改方案」引导通过对话调整。「确认搭建」提交右侧正在显示的版本及授权目标。
- 构建开始后，预览显示已锁定版本。首版同一会话存在未终结构建时，限制对该运行的修改；用户可另开会话编写独立方案。恢复操作显示原运行、原目标和已创建资源。
- 初始加载、空态、生成中、执行中、连接中断、暂停和完成均反映当前后端状态。执行区可查看失败步骤及恢复条件；完成后可打开 NocoDB 入口。

### 3.2 ApplicationPlan 与改版

| 对象 | 最小契约 |
| --- | --- |
| 方案信封 | `schema_version`、`plan_id`、`version`、`status`、`app`、`tables`、`relations`。`plan_id`、`version`、`status` 和用于确认的 `plan_hash` 由服务端管理。 |
| 应用与表 | 应用包含 `name`、`description`；表包含稳定 `ref`、`name`、`description`、`fields`，以及适用时的显示字段引用。 |
| 普通字段 | `ref`、`name`、`type`、类型专属 `config`。首版范围内支持短文本、长文本、电话、数值或十进制、日期时间和单选；人员等类型按实际能力启用。单选配置须有非空且唯一的选项。 |
| 关联 | `ref`、`name`、`source_table_ref`、`target_table_ref`、`cardinality`；首版至少支持客户案例所需的多对一。关联在方案中定义一次，由适配层处理平台生成的反向字段。 |

Pydantic 和 JSON Schema 严格校验未知字段、类型与必填值。服务端另外校验语义和平台能力，包括引用存在性、逻辑标识唯一性、目标平台命名冲突、关联基数、显示字段及配置合法性。业务名称可以为中文，逻辑 `ref` 在同一方案内稳定，实体重命名时保留原 `ref`。平台自动生成的必要主键或显示字段在适配层记录，需要用户取舍时在预览中披露。

改版时将上一版本 JSON、用户修改指令和目标能力提供给主 Agent，生成完整候选 JSON。程序按逻辑 `ref` 对比，标记新增、删除、修改和依赖变更。直接修改范围须可从用户诉求确认，连带修改须能追溯到具体依赖并显示理由；程序拒绝范围外变化。无语义变化或候选无效时维持当前版本。有效改版事务性保存新版本、差异及来源消息，并使旧版本未消费的确认失效；并发改版基于过期版本时要求重新读取当前版本。方案状态包括待审阅和已确认，已确认的业务快照不可变，构建状态独立记录。

## 4. 技术与架构

| 层 | 技术基线 |
| --- | --- |
| Web | Next.js App Router 16.x、React 19.x、TypeScript，按需使用 shadcn/ui；Node.js 满足 Next.js 要求，当前工作区终端已读取 Node.js 20.20.2。 [Next.js 安装要求](https://nextjs.org/docs/app/getting-started/installation) |
| API 与数据契约 | Python 3.12、FastAPI、Pydantic 2.x、JSON Schema；HTTP 客户端封装在 Adapter。 |
| Agent | LangChain Deep Agents 主 Agent 与一个受控执行子 Agent，LangGraph 持久化会话检查点。实现前以官方 API 和真实模型验证所选版本，固定到锁文件。 [Deep Agents](https://docs.langchain.com/oss/python/deepagents/overview) · [子 Agent](https://docs.langchain.com/oss/python/deepagents/subagents) · [LangGraph 持久化](https://docs.langchain.com/oss/python/langgraph/persistence) |
| 业务持久化 | SQLite，保留版本化迁移。计划、确认、运行、步骤、资源映射和事件由业务数据库管理；LangGraph 检查点负责对话与 Agent 状态。 |
| 平台与推送 | 真实 NocoDB Meta OpenAPI，按端点能力适配；FastAPI 通过 SSE 发送持久化进度。 [NocoDB API 入门](https://nocodb.com/docs/apis) · [Meta API v3](https://nocodb.com/apis/v3/meta) · [Meta API v2](https://nocodb.com/apis/v2/meta) |

主 Agent 仅使用能力探测等只读工具。构建调度器在确认后串行调用一个执行子 Agent。子 Agent 只获得当前步骤的参数摘要、计划切片、已登记的依赖 ID 和该步允许的工具；可以执行该步或判读局部异常。调度器拥有参数生成、状态推进、重试和对账决策。写工具由后端重新校验运行、授权目标、操作、依赖 ID 和已批准参数，模型输出与用户对话均不能充当确认。复用 Deep Agents 和 LangGraph 的现有运行能力。

### 4.1 NocoDB 适配契约

| 领域操作 | 适配及验证 |
| --- | --- |
| 定位目标 | 后端配置服务地址、Workspace/Base 范围和凭证。探测记录实际目标版本、API 版本、读取权限、字段和关联支持及 Base 创建能力；未知项标为待验证。未授权或实例不匹配时阻断。 |
| 确认或创建 Base | 具备已核实能力且授权允许时，于已确认工作空间新建独立测试 Base。否则只在已明确授权且在预览中选定的测试 Base 新建表。从一种目标模式切换到另一种时重新展示并确认。 |
| 创建表与字段 | 创建表并保存真实表 ID；若平台要求在建表请求中提供显示字段或其他必要字段，同步登记平台已创建字段，后续只补建缺项。记录字段 API 返回的 ID；响应缺少必要 ID 时以可唯一归属的真实回读补齐。 |
| 创建关联与核验 | 源表和目标表均已有回读验证的真实 ID 后创建关联字段。回读核对字段类型、源与目标 ID 及关系方向、基数和必要配置；平台自动生成的反向字段记为派生对象。 |
| 访问入口 | 基于实际实例及真实 Base 或表信息生成并验证访问入口；指定 Base 模式给出本次新建表的入口。链接使用服务端允许的实例域名且不含 Token。 |

平台能力不足应在确认前说明。若写入才暴露限制，暂停运行并展示实际回执。改变字段类型、目标或其他已确认语义，需要新的方案和明确确认；存在部分结果的原运行仍保留证据。字段类型映射以目标版本的实际请求及回读为准；例如用户明确要求人员选择时，平台不支持人员字段须说明并请用户确认替代方案。

### 4.2 确认、状态与恢复

1. **绑定确认。** 使用规范化业务 JSON 计算 `plan_hash`，对同一应用版本或会话，将可信操作员、版本、哈希、实例和目标范围绑定到确认记录。确认时核验当前版本，持久化确认、锁定快照及待执行运行。同一确认仅启动一次；权限及实际目标在发出写请求前和恢复时重新校验。
2. **生成任务。** 调度顺序为权限和方案校验 → 确认或创建 Base → 建表 → 补建普通字段 → 创建跨表关联 → 独立回读并汇总。任务 ID 与逻辑对象引用稳定；只有依赖步骤已验证才派发后续步骤。同一运行仅有一个有效写入执行者，事务性领取步骤和写前登记用于阻止重复点击、并发恢复及进程重启后的重复派发。
3. **记录回执。** 每次尝试保存运行 ID、任务 ID、阶段、状态、时间、依赖、幂等标识、输入摘要、真实 API 状态码与脱敏响应、平台请求标识（若提供）、真实资源 ID、验证结果、错误类别和失败原因。逻辑 `ref` 到真实 ID 的映射随步保存。Web 展示业务摘要，完整脱敏回执供服务端追查。
4. **推进状态。** 运行经历 `QUEUED`、`RUNNING`、`VERIFYING`、`COMPLETED`，可停在 `PAUSED` 或 `FAILED`。步骤区分 `PENDING`、`RUNNING`、`VERIFIED`、`FAILED`、`UNKNOWN`。通过回读才能标记 `VERIFIED`；只有所有必需步骤和最终结构校验均通过才标记 `COMPLETED`。可修复的权限或环境问题及不确定写入进入 `PAUSED`，无法按当前方案继续的已知失败进入 `FAILED`，保留全部回执。
5. **对账再恢复。** 网络超时、连接断开或进程在写入后保存前退出时，先记 `UNKNOWN` 并只读核对。能依据已登记平台 ID，或平台支持且可验证本次归属的唯一标识，确认写入生效时复用对象；只有能确认请求未生效、错误短暂且具备安全重试条件时才重试，默认每步最多一次自动写重试。只凭同名或一次空查询无法证明归属或未生效。无法确认时暂停并阻断依赖步骤；权限不足、请求校验失败或能力不支持不得盲重试。恢复后复用已验证的结果，重新核查剩余步骤与目标权限；不得为了恢复删除、重建或覆盖既有成果。
6. **推送进度。** 状态、回执和待发布事件一致持久化，SSE 传递递增事件序号。断线后按已见序号补齐，或重新获取运行快照后续接。前端显示已回读验证的业务资源数量，已存在的 Base、系统字段和派生反向字段单独说明，避免重复计数。

业务最小接口包括创建和读取会话、提交多轮消息、读取方案版本及其差异和 Markdown、确认构建、读取运行快照、订阅进度、恢复运行。过期版本返回明确冲突，重复确认复用原运行。浏览器只向本项目后端提交业务请求；平台和模型凭证仅在服务端环境中使用。

### 4.3 明道云参考与适配取舍

| 已阅读参考 | 本项目采用的做法 |
| --- | --- |
| [SKILL.md](https://github.com/mingdaocom/hap-skills/blob/main/skills/mcp/hap-mcp-app-builder/SKILL.md) · [workflows/plan.md](https://github.com/mingdaocom/hap-skills/blob/main/skills/mcp/hap-mcp-app-builder/workflows/plan.md) · [plan/1b_plan_schema.md](https://github.com/mingdaocom/hap-skills/blob/main/skills/mcp/hap-mcp-app-builder/plan/1b_plan_schema.md) | 沿用场景分流、关键歧义澄清、方案审阅与确认的流程；ABS 先生成权威 JSON，再由它派生审阅内容。 |
| [workflows/build.md](https://github.com/mingdaocom/hap-skills/blob/main/skills/mcp/hap-mcp-app-builder/workflows/build.md) · [build/CONTEXT.md](https://github.com/mingdaocom/hap-skills/blob/main/skills/mcp/hap-mcp-app-builder/build/CONTEXT.md) · [build/OUTPUT_CONTRACT.md](https://github.com/mingdaocom/hap-skills/blob/main/skills/mcp/hap-mcp-app-builder/build/OUTPUT_CONTRACT.md) · [build/PROGRESS.md](https://github.com/mingdaocom/hap-skills/blob/main/skills/mcp/hap-mcp-app-builder/build/PROGRESS.md) | 保留先建表再建关系、按步骤切分上下文、白名单、回执和阶段门禁。用单执行子 Agent、稳定 `ref`、数据库映射和独立回读实现。 |
| [scripts/build_runtime.py](https://github.com/mingdaocom/hap-skills/blob/main/skills/mcp/hap-mcp-app-builder/scripts/build_runtime.py) | 借鉴准备任务、按批次校验回执、检查阶段门禁和安全续派。以 SQLite 状态和顺序调度表达，仅覆盖 NocoDB 的目标操作。 |

## 5. 项目结构、命令与代码约定

下列结构与命令是实现后应具备的入口。工作区已核对 Python 3.12.14、Node.js 20.20.2、npm 10.8.2 和 `uv` 可用。

```text
projects/abs-ai-builder/
  docs/                 Spec、架构说明、运行说明、脱敏集成报告
  backend/
    src/abs_builder/
      api/              FastAPI 路由与 SSE
      agent/            主 Agent、执行子 Agent、提示词和 app-planner Skill
      plans/            Pydantic 模型、版本差异和 Markdown 渲染
      builds/           确认、步骤编排、回执、核验和恢复
      adapters/         NocoDB OpenAPI 与平台字段映射
      persistence/      SQLite 存储和业务数据迁移
    tests/              单元、服务集成和真实只读探测测试
    pyproject.toml
    uv.lock
  web/
    src/app/            Next.js 页面与同源 API 代理
    src/components/     对话、方案、差异、进度和结果组件
    src/lib/            API 类型和客户端
    tests/              前端组件与 Playwright 场景
    package.json
    package-lock.json
  .env.example          配置项说明及空值模板
  README.md             启动和验收入口
```

从新项目根目录执行。后端和 Web 开发服务分别运行，Web 将 `/api/` 请求转发至后端；运行前按环境模板配置服务地址、模型与 NocoDB 凭证、目标模式、授权 Workspace/Base 和 SQLite 路径。

| 用途 | 命令 |
| --- | --- |
| 安装后端依赖 | `cd backend && uv sync --locked --group dev` |
| 安装 Web 依赖 | `npm --prefix web ci` |
| 启动后端 | `cd backend && uv run --locked uvicorn abs_builder.api:app --host 127.0.0.1 --port 8000` |
| 启动 Web | `npm --prefix web run dev -- --hostname 127.0.0.1 --port 3000` |
| 构建 | `cd backend && uv build`；`npm --prefix web run build`（从项目根单独执行） |
| 静态检查 | `cd backend && uv run --locked ruff check src tests`；`npm --prefix web run lint`（从项目根单独执行） |
| 离线自动化测试 | `cd backend && uv run --locked pytest -q -m 'not nocodb_live'`；`npm --prefix web test`（从项目根单独执行） |
| 真实只读探测 | `cd backend && uv run --locked pytest -q -m nocodb_live` |
| Web 自动化 | `cd web && npm exec -- playwright install chromium`；`npm --prefix web run test:e2e -- --grep-invert @live`（从项目根单独执行） |

Python 使用类型标注与 `snake_case`，模型类和 React 组件使用 `PascalCase`。受控工具采用显式输入和结果类型，提示词、Pydantic Schema、数据操作与界面各自维护。JSON 稳定字段与 UI 文案分离；面向用户的错误提供当前步骤、原因和可采取的动作，日志带运行和任务标识。下面示例展示关联契约的写法。

```python
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class RelationSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)

    ref: str = Field(min_length=1)
    name: str = Field(min_length=1)
    source_table_ref: str = Field(min_length=1)
    target_table_ref: str = Field(min_length=1)
    cardinality: Literal["many_to_one"]
```

## 6. 测试策略与验收标准

| 层级 | 工具与重点 |
| --- | --- |
| 单元 | pytest 和前端组件测试。覆盖 Schema、字段映射、引用与差异约束、确认绑定、状态转移和错误分类，验证关键分支的允许及拒绝行为。模型及 HTTP 测试替身限于离线单元测试。 |
| 服务集成 | pytest、真实临时 SQLite 和 FastAPI。同一版本双击确认、旧版本确认、事务中断、跨重启恢复、SSE 重连和受控工具越权均应有可重复检查；默认不访问外部服务。 |
| 真实集成 | 先运行只读探测，再由授权验收者在浏览器操作下列 A–E。可用 Playwright 采集页面断言，写入前由操作者确认页面上的具体版本和目标。真实模型、实际 NocoDB OpenAPI、真实回执与资源回读是验收材料。 |

### 6.1 客户管理验收案例

> 帮我创建一个客户管理应用，需要客户信息表、客户跟进记录表和销售机会表。客户信息包含客户名称、联系电话、客户等级和负责人；跟进记录需要关联客户，并记录跟进时间和内容；销售机会需要关联客户，并记录预计金额和机会阶段。

| 场景 | 操作 | 通过条件 |
| --- | --- | --- |
| A · 生成方案 | 在 Web 提交上述需求并回答必要澄清。 | 有真实模型调用记录。权威 JSON 通过 Schema 校验，包含三张业务表、全部要求字段，以及跟进记录和销售机会分别指向客户信息表的两条多对一关联。Web 和 Markdown 呈现与该版本一致。确认前 NocoDB 写请求数为零。 |
| B · 修改方案 | 输入「在客户信息表里增加一个客户来源字段」。 | 真实模型生成完整新版本，版本号递增、旧版可查。差异展示新增的客户来源字段；该样例无需修改其他业务对象。确认旧版被拒绝，变更前后 NocoDB 写请求数均为零。 |
| C · 确认后创建 | 核对最新版本和实际目标，点击「确认搭建」。 | 确认绑定版本和目标；重复提交对应同一运行。真实 OpenAPI 创建三张表和相应字段、两条业务关联，返回资源 ID，且操作范围只涉及授权目标。指定 Base 分支明确显示本次在目标 Base 内建表。 |
| D · 回读交付 | 用真实 ID 通过 API 回读，并打开页面提供的入口。 | 所有预期表、字段类型及配置、关联目标和基数与确认版本一致；附带的平台系统字段或反向关联已识别。Web 的完成状态、资源统计、步骤记录与回读证据一致，入口可在验收账号权限下访问。 |
| E · 异常与续建 | 在独立测试资源中，于至少一步回读成功后制造可控的真实写入异常，例如撤销测试写权限，让下一次真实 API 请求被拒绝。恢复同一目标的合法权限后对原运行发起续建。 | 记录真实调用错误和受影响步骤，暂停后续依赖写入。重启服务或刷新后可读取已成功 ID 和失败原因。续建先对账，仅执行未完成且安全的步骤；已创建对象的 ID 保持一致、无重复表或字段，最终回读通过。其他真实异常可替换触发方式，证据须覆盖部分成功、故障和恢复。 |

另以真实模型提交一个不同领域的多表需求，核对生成的结构有相应业务语义和关联，用于验证规划器具备同范围内的通用性；该测试执行到方案预览即可。

## 7. 工程边界、交付与待确认事项

- **始终执行** 校验输入与范围，应用端写前鉴权及登记，外部写后回读；以隔离资源验收，保留可追踪且脱敏的证据。变更后运行对应的自动化检查。复用成熟框架和 API，按领域隔离规划、工具、编排与展示。
- **先确认** 具体方案版本、实际写入目标和授权范围；切换目标、扩大操作范围、改变已确认的业务语义或接入共享环境时，取得对应的明确确认。常规兼容版本选择和项目内实现由开发自行推进。
- **禁止** 伪造模型回答、API 响应、真实资源 ID 或进度；在真实链路使用模拟结果替代实测；写入未授权目标、清理既有业务资源或盲重放未知写入；把凭证写入仓库、前端、模型输入、日志或交付材料。

实现阶段交付可运行前后端、真实模型和 NocoDB OpenAPI 链路、可持久化的构建与恢复、运行说明、架构文档、环境模板、真实集成验收记录和阻塞记录。验收记录按能力分别标明已实现、单元测试通过、真实集成通过以及尚未完成或阻塞，包含脱敏的服务/API 版本、方案版本、真实请求追踪引用、资源核验结果和复现条件。

| 待确认或验证 | 完成条件 |
| --- | --- |
| NocoDB 服务、凭证和隔离资源 | 获得服务地址、测试凭证、Workspace/Base 授权及受控异常操作权限，完成只读探测并记录可用的建表、建字段、建关联及 Base 策略。 |
| 模型与框架兼容性 | 确定可用模型和凭证，核对所选框架版本与官方接口，完成真实工具调用及结构化输出验证并提交依赖锁文件。 |
| 部署与身份 | 评审首版的隔离单操作员假设。需要共享时补齐可信身份来源、目标授权映射与部署要求。 |

评审通过后进入实施计划阶段。本文状态仅表示规格已编写，业务功能与真实集成验收待实现阶段完成。
