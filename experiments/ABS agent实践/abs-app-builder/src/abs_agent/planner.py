from __future__ import annotations

import copy
import hashlib
import json
from typing import Any

from .models import CreateTaskRequest


def canonical_hash(payload: dict[str, Any]) -> str:
    body = copy.deepcopy(payload)
    body.pop("plan_hash", None)
    encoded = json.dumps(
        body,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_plan(task_id: str, request: CreateTaskRequest) -> dict[str, Any]:
    decisions = request.decisions
    status_options = ["新建", "处理中", decisions.resolved_status, "已关闭"]
    status_options = list(dict.fromkeys(status_options))

    plan: dict[str, Any] = {
        "schema_version": "0.2.0",
        "task_mode": "create_tables",
        "task_id": task_id,
        "plan_version": 1,
        "goal": request.goal,
        "app": {
            "ref": "app.project_defect",
            "name": request.app_name,
            "workspace_ref": request.workspace_ref,
        },
        "product_brief": {
            "project_type": "独立 AI 产品实战 / 原型阶段",
            "target_user": "需要统一管理项目与缺陷的研发、测试和项目负责人",
            "workflow": "提出业务目标 → 审阅结构化方案 → 人工确认 → 平台执行 → 回读验收",
            "problem": "人工搭表容易遗漏字段、关系、筛选和验收口径，且难以复现决策过程",
            "ai_role": "AI 负责澄清关键决策、生成确定性计划和调度工具；业务确认与质量判断由人完成",
            "value_hypothesis": "在不牺牲人工确认的前提下，提高首版应用结构的一致性和可追溯性",
            "non_goals": ["生产发布", "真实通知", "成员或权限变更", "工作流", "仪表盘"],
        },
        "delivery_scope": {
            "platform": "NocoDB MCP 隔离测试 Base",
            "layer": "表格层 MVP",
            "objects": ["项目表", "缺陷表", "项目-缺陷关系", "待处理缺陷视图", "合成样例数据"],
            "data_classification": "仅合成数据",
        },
        "decisions": [
            {"id": key, "value": value, "confirmed": True}
            for key, value in decisions.model_dump().items()
        ],
        "tables": [
            {
                "ref": "table.project",
                "name": "项目",
                "fields": [
                    {"ref": "field.project.name", "name": "项目名称", "type": "text", "required": True},
                    {
                        "ref": "field.project.status",
                        "name": "项目状态",
                        "type": "single_select",
                        "required": True,
                        "options": ["未开始", "进行中", "已完成"],
                    },
                    {"ref": "field.project.start_date", "name": "开始日期", "type": "date", "required": False},
                    {"ref": "field.project.due_date", "name": "计划结束日期", "type": "date", "required": False},
                ],
            },
            {
                "ref": "table.defect",
                "name": "缺陷",
                "fields": [
                    {"ref": "field.defect.title", "name": "缺陷标题", "type": "text", "required": True},
                    {
                        "ref": "field.defect.status",
                        "name": "状态",
                        "type": "single_select",
                        "required": True,
                        "options": status_options,
                    },
                    {
                        "ref": "field.defect.severity",
                        "name": "严重程度",
                        "type": "single_select",
                        "required": True,
                        "options": decisions.severity_order,
                    },
                    {"ref": "field.defect.created_at", "name": "创建时间", "type": "datetime", "required": True},
                    {"ref": "field.defect.expected_fix_date", "name": "期望解决日期", "type": "date", "required": False},
                    {
                        "ref": "field.defect.project",
                        "name": "所属项目",
                        "type": "link",
                        "required": decisions.relation_required,
                        "relation_ref": "relation.defect_project",
                    },
                ],
            },
        ],
        "relations": [
            {
                "ref": "relation.defect_project",
                "from_table": "table.defect",
                "field_ref": "field.defect.project",
                "to_table": "table.project",
                "reverse_name": "缺陷列表",
                "cardinality": "many_to_one",
                "nullable": not decisions.relation_required,
                "on_delete": decisions.on_delete,
            }
        ],
        "views": [
            {
                "ref": "view.defect.pending",
                "table_ref": "table.defect",
                "name": "待处理缺陷",
                "type": "grid",
                "filter": {
                    "field_ref": "field.defect.status",
                    "op": "in",
                    "values": decisions.pending_statuses,
                    "nulls": "exclude",
                },
                "sorts": [
                    {
                        "field_ref": "field.defect.severity",
                        "direction": "asc",
                        "option_order": decisions.severity_order,
                    },
                    {
                        "field_ref": "field.defect.created_at",
                        "direction": "asc" if decisions.same_severity_sort.endswith("asc") else "desc",
                    },
                ],
            }
        ],
        "sample_data": _sample_data(decisions.resolved_status),
        "assertions": [
            {"ref": "assert.tables", "kind": "metadata", "description": "存在项目和缺陷两张表"},
            {"ref": "assert.relation", "kind": "metadata", "description": "缺陷多对一关联项目"},
            {"ref": "assert.records", "kind": "behavior", "description": "写入2 条项目和 5 条合成缺陷"},
            {"ref": "assert.pending_view", "kind": "behavior", "description": "待处理视图筛选和排序正确"},
        ],
        "acceptance_criteria": [
            "两张表按平台返回 ID 回读存在，业务字段名称和类型与计划一致",
            "缺陷表存在指向项目表的多对一关系字段",
            "项目和缺陷分别回读 2 条与 5 条合成记录",
            "待处理视图只返回计划中的待处理状态，并按严重度与创建时间排序",
            "任何写入结果未知时停止后续写入，不自动重放",
        ],
        "risk_controls": [
            "仅允许目标 Base 标题以 ABS_AGENT_LAB_ 开头，并要求完整标题匹配",
            "真实表名使用 ABS_AGENT_APP_ 前缀，不覆盖或复用已有同名表",
            "真实写入必须同时启用服务端开关并提交当前计划确认记录",
            "每次写入前记录意图，写后保存平台返回 ID 并立即回读",
            "公开证据只保存资源 ID 摘要；原始 ID 只进入本地私有运行日志",
        ],
        "steps": [
            {"id": "S09", "kind": "app", "target_ref": "app.project_defect", "depends_on": []},
            {"id": "S10-project", "kind": "table", "target_ref": "table.project", "depends_on": ["S09"]},
            {"id": "S10-defect", "kind": "table", "target_ref": "table.defect", "depends_on": ["S09"]},
            {"id": "S11", "kind": "fields", "target_ref": "all", "depends_on": ["S10-project", "S10-defect"]},
            {"id": "S13", "kind": "relation", "target_ref": "relation.defect_project", "depends_on": ["S11"]},
            {"id": "S14", "kind": "view", "target_ref": "view.defect.pending", "depends_on": ["S13"]},
            {"id": "S15", "kind": "records", "target_ref": "all", "depends_on": ["S13"]},
            {"id": "S16", "kind": "verify", "target_ref": "all", "depends_on": ["S14", "S15"]},
        ],
        "limitations": [
            "本地执行按钮使用模拟适配器；真实执行必须单独选择 NocoDB 测试环境",
            "本里程碑只验证表格层；工作流和仪表盘不在本次确认范围",
            "样例数据为合成数据，不是生产业务记录",
            "NocoDB 字段必填在当前表格 API 中不作为数据库级约束验证",
        ],
    }
    plan["plan_hash"] = canonical_hash(plan)
    return plan


def _sample_data(resolved_status: str) -> list[dict[str, Any]]:
    return [
        {
            "ref": "row.project.p1",
            "table_ref": "table.project",
            "values": {
                "field.project.name": "支付迭代",
                "field.project.status": "进行中",
                "field.project.start_date": "2026-10-01",
                "field.project.due_date": "2026-11-15",
            },
        },
        {
            "ref": "row.project.p2",
            "table_ref": "table.project",
            "values": {
                "field.project.name": "质量巡检",
                "field.project.status": "未开始",
                "field.project.start_date": "2026-10-20",
                "field.project.due_date": "2026-12-01",
            },
        },
        *[
            {
                "ref": ref,
                "table_ref": "table.defect",
                "values": {
                    "field.defect.title": title,
                    "field.defect.status": status,
                    "field.defect.severity": severity,
                    "field.defect.created_at": created_at,
                    "field.defect.expected_fix_date": expected,
                    "field.defect.project": project_ref,
                },
            }
            for ref, title, status, severity, created_at, expected, project_ref in [
                ("row.defect.d1", "支付回调重复", "新建", "阻断", "2026-10-01T09:00:00+08:00", "2026-10-29", "row.project.p1"),
                ("row.defect.d2", "金额展示异常", "处理中", "高", "2026-10-03T10:00:00+08:00", "2026-10-30", "row.project.p1"),
                ("row.defect.d3", "文案错别字", resolved_status, "中", "2026-10-04T11:00:00+08:00", None, "row.project.p1"),
                ("row.defect.d4", "历史记录样式", "已关闭", "低", "2026-10-05T12:00:00+08:00", None, "row.project.p2"),
                ("row.defect.d5", "巡检任务漏发", "新建", "高", "2026-10-02T08:00:00+08:00", "2026-10-31", "row.project.p2"),
            ]
        ],
    ]

