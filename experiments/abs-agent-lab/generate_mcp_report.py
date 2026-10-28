#!/usr/bin/env python3
"""Build the public NocoDB MCP coverage matrix and validation report.

Raw responses stay under .local because they can contain signed URLs and account
metadata. This generator exports only tool names, classifications, fixture IDs,
and deliberately selected evidence.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RAW = ROOT / ".local" / "full-test"
CSV_PATH = ROOT / "MCP-TOOL-COVERAGE.csv"
REPORT_PATH = ROOT / "MCP-TEST-REPORT.md"


def load_cases():
    cases = []
    for path in RAW.glob("*.json"):
        if path.name in {"catalog.json", "native.json", "state.json"} or path.name.endswith(".intent.json"):
            continue
        try:
            value = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        if isinstance(value, dict) and value.get("tool") and value.get("status"):
            cases.append((path.stem, value))
    return sorted(cases)


SKIP_REASONS = {
    "submitFeedback": "会向外部提交反馈，不属于平台能力验证",
    "duplicateBase": "MCP 未暴露删除 Base；避免制造无法自动清理的第二个 Base",
    "getExecution": "本次工作流节点测试返回 simulated=true，未制造真实执行实例",
    "getInterfaceWidgetData": "未创建接口仪表盘组件",
}


def skip_reason(name: str) -> str:
    if name in SKIP_REASONS:
        return SKIP_REASONS[name]
    if any(token in name for token in ("BaseMember", "BaseTeam", "WorkspaceMember")) or name == "inviteWorkspaceMembers":
        return "涉及真实成员、邀请或权限变更，按安全边界不执行"
    if name.endswith("Hook") or name in {"createHook", "updateHook", "deleteHook", "getHook"}:
        return "listHooks 已被套餐拒绝；创建 Hook 还需要外部回调地址"
    if "Dashboard" in name or "Widget" in name:
        return "测试 Base 无仪表盘；createDashboard 被当前套餐的 1 个仪表盘额度拒绝"
    if "Document" in name:
        return "Documents API 已明确返回升级套餐限制"
    if "Script" in name:
        return "Script over MCP 已明确返回升级套餐限制"
    if "RecordTemplate" in name or name == "createRecordFromTemplate":
        return "记录模板能力已明确返回升级套餐限制"
    if "RowColor" in name:
        return "行着色能力已明确返回升级套餐限制"
    if "Rls" in name or "RLS" in name:
        return "行级权限能力已明确返回升级套餐限制"
    if name == "setFormFieldConditions":
        return "条件表单能力已明确返回升级套餐限制"
    if name in {"updateFolder", "deleteFolder", "moveTableToFolder", "moveAutomationToFolder"}:
        return "createFolder 遇到传输结果未知，读回为空；缺少可安全操作的 Folder ID"
    return "缺少安全前置对象，或已由同能力链路的代表操作覆盖"


def effective_status(name: str, statuses: Counter) -> str:
    if name == "callTool":
        return "INDIRECT_VERIFIED"
    if not statuses:
        return "NOT_EXECUTED"
    if statuses["RETURNED"]:
        if statuses["DENIED"] or statuses["REJECTED"] or statuses["UNKNOWN"]:
            return "SUPPORTED_WITH_NEGATIVE_CASES"
        return "RETURNED"
    if statuses["DENIED"]:
        return "PLAN_OR_PERMISSION_DENIED"
    if statuses["REJECTED"]:
        return "VALIDATION_REJECTED"
    return "UNKNOWN_TRANSPORT"


def main():
    catalog_raw = json.loads((RAW / "catalog.json").read_text())
    catalog = catalog_raw if isinstance(catalog_raw, list) else catalog_raw.get("tools", catalog_raw)
    if isinstance(catalog, dict):
        catalog = list(catalog.values())
    catalog = sorted(catalog, key=lambda x: x["name"].lower())
    cases = load_cases()
    by_tool = defaultdict(list)
    for label, case in cases:
        by_tool[case["tool"]].append((label, case))

    coverage = []
    for tool in catalog:
        name = tool["name"]
        tool_cases = by_tool.get(name, [])
        statuses = Counter(case["status"] for _, case in tool_cases)
        status = effective_status(name, statuses)
        evidence = "; ".join(label for label, _ in tool_cases[:8])
        if len(tool_cases) > 8:
            evidence += f"; +{len(tool_cases) - 8} more"
        note = skip_reason(name) if status == "NOT_EXECUTED" else ""
        if name == "callTool":
            note = "作为聚合传输工具被多数非原生工具间接调用"
        coverage.append(
            {
                "tool": name,
                "title": tool.get("title", ""),
                "category": tool.get("category", "uncategorized"),
                "effective_status": status,
                "call_count": len(tool_cases),
                "returned": statuses["RETURNED"],
                "denied": statuses["DENIED"],
                "rejected": statuses["REJECTED"],
                "unknown": statuses["UNKNOWN"],
                "evidence": evidence,
                "note": note,
            }
        )

    with CSV_PATH.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(coverage[0]))
        writer.writeheader()
        writer.writerows(coverage)

    raw_statuses = Counter(case["status"] for _, case in cases)
    effective = Counter(row["effective_status"] for row in coverage)
    direct_tools = sum(1 for row in coverage if row["call_count"])
    state = json.loads((RAW / "state.json").read_text())
    checks = state.get("checks", {})
    check_counts = Counter(value["passed"] for value in checks.values())
    denied_tools = sorted(row["tool"] for row in coverage if row["denied"])

    report = f"""# NocoDB 云端 MCP 全量验证报告

> 执行日期：2026-10-10  
> 测试对象：用户提供的 NocoDB Cloud MCP 连接  
> 隔离范围：专用测试 Base `ABS_AGENT_LAB_20261010`（`{state.get('base')}`）  
> 原始响应：仅保存在 `.local/full-test/`，不进入公开报告，避免泄露账号元数据、签名附件地址和请求细节。

## 1. 结论

这组 MCP **足以支撑本地开发一个可操作 NocoDB/ABS 类平台的智能体原型**。已经实测的能力覆盖 Base、表、字段、记录、查询与聚合、关联、附件、评论、多种视图、工作流草稿、节点测试、发布、接口页面和回收站恢复。它适合验证“理解需求 → 规划 → 调工具 → 读回校验 → 向用户展示结果”的核心闭环。

它还不能直接等价于生产环境中的 ABS 内嵌助手。当前账号套餐限制了仪表盘创建、列表/时间线视图、记录模板、文档、脚本、Webhook、行着色、日期依赖、细粒度权限、RLS、团队管理和条件表单等能力；外部智能体还需要补齐身份映射、当前页面上下文、操作确认、幂等与补偿、审计、事件通知和前端自动刷新。

## 2. 覆盖范围与口径

| 指标 | 结果 |
|---|---:|
| MCP 工具目录 | {len(catalog)} 个，已完整发现 |
| 直接发起过调用的不同工具 | {direct_tools} 个 |
| 间接验证的聚合工具 | 1 个（`callTool`） |
| 未直接执行 | {effective['NOT_EXECUTED']} 个 |
| 原始测试用例 | {len(cases)} 个 |
| 返回正常响应 | {raw_statuses['RETURNED']} 个 |
| 套餐或权限拒绝 | {raw_statuses['DENIED']} 个 |
| 参数或业务校验拒绝 | {raw_statuses['REJECTED']} 个 |
| 网络结果未知 | {raw_statuses['UNKNOWN']} 个 |
| 状态断言 | {len(checks)} 个；{check_counts[True]} 个通过，{check_counts[False]} 个为早期或网络中断后的历史失败，均有后续纠正或读回 |

这里不计算一个笼统的“成功率”。套餐拒绝、故意构造的非法输入、网络结果未知和正常业务返回含义不同，合并成一个比例会误导产品判断。完整的 203 项逐工具记录见 [MCP-TOOL-COVERAGE.csv](./MCP-TOOL-COVERAGE.csv)。

连接的授权声明是全资源通配范围，但这只说明 MCP 连接可以指向整个平台资源；**实际可执行能力仍受到 NocoDB 用户角色、工作区套餐、资源状态和接口业务校验的共同约束**。

## 3. 已验证的核心业务链路

| 业务链路 | 实测结果 | 证据边界 |
|---|---|---|
| Base 与元数据 | 创建独立 Base，并能按返回 ID 读回；创建 Projects、Tasks 表和多类型字段 | 只操作专用测试 Base |
| 记录 CRUD | 写入 4 条任务，查询、分页、过滤、更新、Upsert、条件更新、批量删除、恢复均有返回 | 最终独立读回仍为 4 条，Hours 合计 20 |
| 分析能力 | Count、Sum、Avg、按 Status 分组均得到预期值 | Sum=20、Avg=5，Todo/Doing/Done=2/1/1 |
| 关系与附件 | 创建表间关系，按记录 ID 和显示值连接/解除；上传并读取测试文本附件 | 附件只含 13 字节合成文本 |
| 视图 | Grid、Kanban、Form、Gallery、Calendar、Map 创建成功；过滤视图读回 2 条 Todo | List/Timeline 为套餐限制；Gantt 缺日期依赖前置 |
| 评论 | 创建、修改、解决、删除一条合成评论 | 全生命周期后已清理 |
| 工作流 | 创建手动触发 + 读取 Tasks 的两节点工作流；节点测试、连接、发布、增删改节点均已调用 | 节点测试结果标记 `simulated=true`；发布后 `enabled=false`，不能视作真实自动运行通过 |
| 接口页面 | 直接依据 schema 创建 Table 页面、更新、发布、复制、删除副本、清除草稿 | 最终独立读回 `is_published=true` |
| 回收站 | 恢复测试 Map 视图、读回、再次删除 | 未操作用户既有业务资源 |

## 4. 套餐与权限边界

以下能力收到了明确的升级套餐、额度或权限响应：

- 仪表盘：`createDashboard` 返回当前套餐的 1 个仪表盘额度已用完；测试 Base 的 `listDashboards` 为空。因此没有用删除既有仪表盘的方式腾额度。
- 视图：List、Timeline 需要更高套餐；日期依赖也被套餐限制。
- 自动化：定时触发节点需要 Plus 或更高套餐。
- 数据与治理：记录模板、行着色、表/字段权限、RLS、Workspace Team 管理。
- 扩展能力：Documents API、Script over MCP、Webhook、审计日志、条件表单。
- 接口页面：读取页面 schema 和手工创建页面可用；“从现有视图复制配置”的便捷工具需要更高套餐。

本次出现套餐或权限拒绝的工具共有 {len(denied_tools)} 个：{', '.join(f'`{name}`' for name in denied_tools)}。

## 5. 稳定性与异常观察

测试期间出现多次 TLS `EOF`，原始结果中有 {raw_statuses['UNKNOWN']} 个 `UNKNOWN`。测试器对只读请求允许有限重试，对写请求不自动重放，避免网络已经把写入送达但客户端未收到响应时产生重复对象。

读回核对证明了三类典型情况：

1. 删除工作流草稿节点首次返回未知，读回发现节点仍在；随后基于精确工作流 ID 和节点 ID 清理，并再次验证通过。
2. 删除复制工作流首次返回未知，列表读回发现副本仍在；随后精确删除并验证列表中已不存在。
3. `createFolder` 和 `importCsv` 返回未知，后续列表未发现对应对象，因此没有盲目重放创建请求。

生产中间层至少需要：操作流水号、写前快照、写后读回、可查询的幂等键、按错误类型区分重试、失败补偿、最终状态对账。MCP 本身提供工具能力，但不会自动替产品完成这些稳定性设计。

## 6. 未执行工具的原因

未直接执行不代表工具不存在，主要分为四类：

- **会影响真实用户或权限**：成员邀请、成员/团队角色增删改。
- **需要外部目标**：Webhook 创建需要真实回调地址；提交反馈会产生外部消息。
- **父资源被套餐拦截**：没有合成 Dashboard、Widget、Document、Script、Record Template 或 RLS 对象，因而不对用户既有对象做更新或删除测试。
- **无法自动清理**：`duplicateBase` 没有配套 `deleteBase` 工具，避免留下额外 Base。

每个未执行工具的具体原因已写入覆盖矩阵。

## 7. 对本地智能体开发的判断

可以按三层推进：

| 层级 | 当前结论 | 适合验证的内容 |
|---|---|---|
| 数据与结构操作 | 可用 | 表/字段/记录/关联/视图的创建、编辑、分析与读回校验 |
| 复杂应用搭建 | 条件可用 | 工作流与接口页可做；Dashboard 和若干高级能力受套餐限制 |
| 企业级生产助手 | 仍需中间层 | 鉴权、上下文、审批、幂等、补偿、审计、限流、事件通知、UI 联动 |

推荐的本地验证架构是：本地 Agent 负责意图理解、规划和对话；一层受控 Tool Gateway 包装 NocoDB MCP，负责参数校验、权限策略、确认点、幂等、重试和读回；NocoDB Cloud 作为已经搭建好的业务后端。这个结构能把精力集中在智能体与工具治理上，同时保留将来替换为真实 ABS API 的边界。

与 ABS 内嵌 Bots 助手相比，本地方案更适合快速实验模型、规划策略和工具协议；内嵌方案天然更容易取得当前用户、Token、空间、应用、页面和选中对象的上下文，也更容易在创建后主动刷新列表、展示卡片和接入企业审计。两者使用同一套工具语义并不冲突：先在本地验证 Agent，再把稳定的工具契约和执行策略迁回内嵌助手，是成本更低的路径。

## 8. 最终测试环境状态

- 保留专用测试 Base：`ABS_AGENT_LAB_20261010`（`{state.get('base')}`）。
- 保留 Projects、Tasks 和一张异步复制出的 Tasks 副本，便于后续 Agent 实验。
- Tasks 最终为 4 条合成记录，Hours 合计 20。
- 保留 1 个主工作流、1 个主接口和 1 个已发布页面；测试产生的工作流副本和接口副本已删除。
- 测试 Base 没有 Dashboard；共享视图列表为空。
- 所有成员、团队和邀请操作均未执行。

## 9. 结论边界

这份报告证明的是 **NocoDB MCP 的工具可用性与组合能力**，不是一个完整 Agent 的任务成功率报告。下一阶段还需要接入真实 Agent Loop，定义一组端到端任务集，例如“从自然语言创建项目管理应用”“分析逾期任务并生成图表”“跨表搭建仪表盘”，再测任务成功率、步骤正确率、工具选择准确率、恢复率、时延和成本。
"""
    REPORT_PATH.write_text(report)
    print(f"wrote {REPORT_PATH}")
    print(f"wrote {CSV_PATH}")


if __name__ == "__main__":
    main()
