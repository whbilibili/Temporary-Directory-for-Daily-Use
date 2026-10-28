from __future__ import annotations

from typing import Any


def render_plan_markdown(plan: dict[str, Any]) -> str:
    lines = [
        f"# {plan['app']['name']}：详细应用规划",
        "",
        f"- 计划版本：v{plan['plan_version']}",
        f"- 计划 Hash：`{plan['plan_hash']}`",
        f"- 项目性质：{plan['product_brief']['project_type']}",
        f"- 交付层级：{plan['delivery_scope']['layer']}",
        f"- 目标平台：{plan['delivery_scope']['platform']}",
        "",
        "## 1. 目标与产品判断",
        "",
        f"- 业务目标：{plan['goal']}",
        f"- 目标用户：{plan['product_brief']['target_user']}",
        f"- 当前问题：{plan['product_brief']['problem']}",
        f"- AI 角色：{plan['product_brief']['ai_role']}",
        f"- 价值假设：{plan['product_brief']['value_hypothesis']}",
        f"- 工作流：{plan['product_brief']['workflow']}",
        "",
        "## 2. 范围与非目标",
        "",
        f"- 本期对象：{'、'.join(plan['delivery_scope']['objects'])}",
        f"- 数据性质：{plan['delivery_scope']['data_classification']}",
        f"- 非目标：{'、'.join(plan['product_brief']['non_goals'])}",
        "",
        "## 3. 已确认的业务决策",
        "",
        "| 决策 | 值 |",
        "| --- | --- |",
    ]
    for decision in plan["decisions"]:
        lines.append(f"| `{decision['id']}` | {_format_value(decision['value'])} |")

    lines.extend(["", "## 4. 数据模型", ""])
    for table in plan["tables"]:
        lines.extend(
            [
                f"### {table['name']}表",
                "",
                "| 字段 | 类型 | 必填 | 枚举/关联 |",
                "| --- | --- | --- | --- |",
            ]
        )
        for field in table["fields"]:
            detail = "、".join(field.get("options", []))
            if field["type"] == "link":
                detail = "多对一关联项目表"
            lines.append(
                f"| {field['name']} | `{field['type']}` | {'是' if field['required'] else '否'} | {detail or '-'} |"
            )
        lines.append("")

    relation = plan["relations"][0]
    view = plan["views"][0]
    lines.extend(
        [
            "## 5. 关系与视图",
            "",
            f"- 关系：`{relation['from_table']}` → `{relation['to_table']}`，基数 `{relation['cardinality']}`，删除策略 `{relation['on_delete']}`。",
            f"- 视图：{view['name']}（{view['type']}）。",
            f"- 筛选：状态属于 {'、'.join(view['filter']['values'])}。",
            f"- 排序：严重度 {' → '.join(view['sorts'][0]['option_order'])}；同级创建时间 {view['sorts'][1]['direction']}。",
            "",
            "## 6. 合成样例数据",
            "",
            f"- 项目：{sum(row['table_ref'] == 'table.project' for row in plan['sample_data'])} 条。",
            f"- 缺陷：{sum(row['table_ref'] == 'table.defect' for row in plan['sample_data'])} 条。",
            "- 用途：只用于创建回读和视图行为验收，不代表真实业务数据。",
            "",
            "## 7. 执行步骤",
            "",
        ]
    )
    for step in plan["steps"]:
        dependencies = "、".join(step["depends_on"]) or "无"
        lines.append(
            f"1. `{step['id']}`：{step['kind']} / `{step['target_ref']}`；依赖：{dependencies}。"
        )

    lines.extend(["", "## 8. 验收标准", ""])
    lines.extend(f"- {item}" for item in plan["acceptance_criteria"])
    lines.extend(["", "## 9. 风险控制", ""])
    lines.extend(f"- {item}" for item in plan["risk_controls"])
    lines.extend(["", "## 10. 已知边界", ""])
    lines.extend(f"- {item}" for item in plan["limitations"])
    lines.append("")
    return "\n".join(lines)


def _format_value(value: Any) -> str:
    if isinstance(value, list):
        return "、".join(str(item) for item in value)
    if isinstance(value, bool):
        return "是" if value else "否"
    return str(value)
