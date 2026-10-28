# 序 · AI 产品经理 Harness 工作台

本地文件、九个PM Skills与网页共用的工作环境。覆盖机会发现、用户研究、产品定义、方案设计、交付协作、验收评测、发布准备与效果复盘；Codex负责推理和执行PM工作，网页集中查看、编辑、检查与人工审阅。

## 立即使用

在本目录运行：

```bash
python3.12 scripts/pm.py doctor
python3.12 -m app.server --port 4318
```

打开 `http://127.0.0.1:4318`。Python 3.12标准库即可运行，无需安装依赖或配置模型密钥。工作台是本地单人版，浏览器页面没有独立的模型后台；“准备Codex工作包”生成可复制的任务上下文。

先在网页选择ABS项目，查看八阶段、当前待办、导入来源和已记录决定。编辑阶段产物后保存；任务完成需引用证据；阶段检查通过后由你本人审阅批准。之后可以创建其他产品项目。

## 与Codex配合

从此目录开启新的Codex本地会话，项目规则在AGENTS.md，Skills位于`.agents/skills/`。新会话验证技能发现；若客户端没有自动发现，显式读取相应SKILL.md也可按方法工作，不能声称所有客户端已验收兼容。

可直接向Codex说：“读取工作台，继续ABS下一项任务，先给出证据边界，再更新产物和交接。”

```bash
python3.12 scripts/pm.py list
python3.12 scripts/pm.py show <project_id>
python3.12 scripts/pm.py context <project_id>
python3.12 scripts/pm.py check <project_id>
python3.12 scripts/pm.py handoff <project_id>
```

CLI不会代签人工批准；人工在网页操作。外部来源、模型或企业系统工具由实际Codex环境提供，工作台不隐式获得这些权限。

## 目录

- `AGENTS.md`：启动、事实、范围、验证与交接规则。
- `.agents/skills/`：pm-orchestrate及八阶段Skills。
- `config/workflow.json`、`templates/`：阶段及产物合同。
- `app/`、`scripts/`、`web/`：状态/API、CLI、网页。
- `workspace/workbench.sqlite3`：项目、任务、证据、决定、审阅和事件。
- `workspace/projects/<id>/artifacts/`：可编辑的阶段Markdown；`sources/`为导入资料快照，`handoff.md`为交接。
- `docs/plans/2026-10-16-ai-pm-workbench-design.md`：先行方案。
- `docs/sources/best-practices.md`：OpenAI、Anthropic、GitHub实践到本地实现的映射与核验边界。
- `docs/workflow.md`、`docs/tool-registry.md`：详细机制与工具契约。
- `tests/`、`output/playwright/`：自动化验证与浏览器证据。

## 验证与维护

```bash
sh scripts/init.sh
node --check web/app.js
python3.12 scripts/validate_assets.py
```

API测试会临时监听本机端口；受限环境需允许回环监听。备份时先停止服务再整体复制workspace，恢复后运行doctor与阶段检查。项目状态不会写入全局个人记忆。网页和CLI均用revision/hash防覆盖，上游变化使下游旧批准失效；结构校验不能代替人工业务判断。

## 首个真实案例

已导入ABS分析报告、PRD和范围澄清附录，记录用户已明确的产品决定，未擅自批准任何阶段或伪造研究/验收。产品目标是包含完整表格、工作流及仪表盘的应用初稿；首轮验证表格搭建与修改。当前工作台没有接通NocoDB写入工具。

重新初始化示范案例可用 `python3.12 scripts/seed_abs.py`，同名已存在时不会重复导入。

## 当前边界

本版已提供全流程方法、产物、任务、审阅和续接；没有声称能在缺乏真实业务数据时自动完成所有阶段。暂不含多租户认证、后台无人值守、多Agent调度、企业连接器、生产发布或云部署。来源核查遇到OpenAI部分网页403，使用已取得官方Agent指南PDF；未获得正文的条目明确标注，不将其作为已核实依据。


可选真实浏览器验证：安装并配置Playwright与其浏览器后运行 `node tests/browser_smoke.cjs`。可用 `PM_PLAYWRIGHT_MODULE` 指定已有Playwright模块、`PM_CHROME` 指定已有Chrome。测试在临时目录启动独立服务，不改ABS；默认端口4329，可用PM_TEST_PORT改端口。本工作台运行本身不依赖Playwright。

构建验收及当前限制见 `docs/validation.md`。
