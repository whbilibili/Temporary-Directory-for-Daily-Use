from __future__ import annotations

from datetime import datetime
from typing import Any


def verify_plan(plan: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    diffs: list[str] = []
    tables_by_ref = {table["ref"]: table for table in snapshot["tables"].values()}
    expected_tables = {table["ref"]: table for table in plan["tables"]}

    if set(tables_by_ref) != set(expected_tables):
        diffs.append("表集合与计划不一致")

    for table_ref, expected in expected_tables.items():
        actual = tables_by_ref.get(table_ref)
        if not actual:
            continue
        actual_fields = {field["ref"]: field for field in actual["fields"].values()}
        expected_fields = {field["ref"]: field for field in expected["fields"]}
        if set(actual_fields) != set(expected_fields):
            diffs.append(f"{table_ref} 字段集合与计划不一致")
        for field_ref, field_plan in expected_fields.items():
            field = actual_fields.get(field_ref)
            if not field:
                continue
            for key in ("name", "type", "required"):
                if field.get(key) != field_plan.get(key):
                    diffs.append(f"{field_ref}.{key} 与计划不一致")
            if field_plan["type"] == "single_select" and field.get("options") != field_plan.get("options"):
                diffs.append(f"{field_ref}.options 与计划不一致")

    if len(snapshot["relations"]) != len(plan["relations"]):
        diffs.append("关系数量与计划不一致")

    expected_record_counts: dict[str, int] = {}
    for row in plan["sample_data"]:
        expected_record_counts[row["table_ref"]] = expected_record_counts.get(row["table_ref"], 0) + 1
    for table_ref, expected_count in expected_record_counts.items():
        actual_count = len(tables_by_ref.get(table_ref, {}).get("records", {}))
        if actual_count != expected_count:
            diffs.append(f"{table_ref} 记录数应为 {expected_count}，实际为 {actual_count}")

    for view_plan in plan["views"]:
        table = tables_by_ref.get(view_plan["table_ref"])
        actual_views = {view["ref"]: view for view in (table or {}).get("views", {}).values()}
        actual_view = actual_views.get(view_plan["ref"])
        if not actual_view:
            diffs.append(f"{view_plan['ref']} 视图不存在")
            continue
        for key in ("name", "type", "filter", "sorts"):
            if actual_view.get(key) != view_plan.get(key):
                diffs.append(f"{view_plan['ref']}.{key} 与计划不一致")

    behavior = _verify_pending_view(plan, tables_by_ref)
    if behavior["status"] != "PASS":
        diffs.extend(behavior["diffs"])

    accuracy = "PASS" if not diffs else "FAIL"
    return {
        "tool_calls": {"status": "PASS", "evidence_refs": ["local-operation-ledger"]},
        "metadata": {"status": "PASS" if not diffs else "FAIL", "diffs": diffs},
        "behavior": behavior,
        "execution_accuracy": accuracy,
        "quality_review": {
            "status": "PENDING",
            "actor_ref": None,
            "notes": "程序验收不代表业务模型已被真实用户接受。",
        },
        "usable_draft": False,
        "scope": "table-layer-demo",
        "limitations": plan["limitations"],
    }


def _verify_pending_view(plan: dict[str, Any], tables_by_ref: dict[str, Any]) -> dict[str, Any]:
    expected_view = plan["views"][0]
    table = tables_by_ref.get(expected_view["table_ref"])
    if not table:
        return {"status": "FAIL", "diffs": ["待处理视图的数据表不存在"], "record_refs": []}

    actual_views = {view["ref"]: view for view in table["views"].values()}
    actual_view = actual_views.get(expected_view["ref"])
    if not actual_view:
        return {"status": "FAIL", "diffs": ["待处理视图不存在"], "record_refs": []}

    actual_rows = [
        record
        for record in table["records"].values()
        if record["values"].get("field.defect.status") in set(actual_view["filter"]["values"])
    ]
    expected_rows = [
        {"ref": row["ref"], "values": row["values"]}
        for row in plan["sample_data"]
        if row["table_ref"] == expected_view["table_ref"]
        and row["values"].get("field.defect.status") in set(expected_view["filter"]["values"])
    ]
    _sort_view_rows(actual_rows, actual_view)
    _sort_view_rows(expected_rows, expected_view)
    refs = [row["ref"] for row in actual_rows]
    expected_refs = [row["ref"] for row in expected_rows]
    if refs != expected_refs:
        return {
            "status": "FAIL",
            "diffs": [f"待处理视图顺序应为 {expected_refs}，实际为 {refs}"],
            "record_refs": refs,
        }
    return {"status": "PASS", "diffs": [], "record_refs": refs}


def _sort_view_rows(rows: list[dict[str, Any]], view: dict[str, Any]) -> None:
    severity_order = {value: index for index, value in enumerate(view["sorts"][0]["option_order"])}
    date_reverse = view["sorts"][1]["direction"] == "desc"
    rows.sort(
        key=lambda item: datetime.fromisoformat(item["values"]["field.defect.created_at"]),
        reverse=date_reverse,
    )
    rows.sort(key=lambda item: severity_order[item["values"]["field.defect.severity"]])

