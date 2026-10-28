from __future__ import annotations

from typing import Any

import pytest

from abs_agent.adapters import NocoDBApplicationBuilder, NocoDBCanarySafetyError
from abs_agent.models import CreateTaskRequest
from abs_agent.plan_markdown import render_plan_markdown
from abs_agent.planner import build_plan


def _plan() -> dict[str, Any]:
    request = CreateTaskRequest.model_validate(
        {
            "goal": "创建项目和缺陷管理应用并查看待处理缺陷",
            "workspace_ref": "test-base",
            "app_name": "项目缺陷管理",
            "decisions": {
                "resolved_status": "已处理",
                "pending_statuses": ["新建", "处理中"],
                "severity_order": ["阻断", "高", "中", "低"],
                "same_severity_sort": "created_at_asc",
                "relation_required": True,
            },
        }
    )
    return build_plan("task_12345678", request)


class FakeApplicationClient:
    def __init__(self) -> None:
        self.schemas: dict[str, dict[str, Any]] = {}
        self.records: dict[str, list[dict[str, Any]]] = {}
        self.filters: dict[str, Any] = {}
        self.sorts: dict[str, list[dict[str, Any]]] = {}
        self.views: dict[str, dict[str, Any]] = {}
        self.write_calls: list[str] = []

    def call_indirect_tool(
        self, name: str, arguments: dict[str, Any], *, read_only: bool = True
    ) -> Any:
        if name == "getAppUrl":
            return {"url": f"https://example.test/{arguments['kind']}"}
        assert read_only is False
        self.write_calls.append(name)
        if name == "createTable":
            table_id = "tbl_project" if arguments["title"].endswith("_项目") else "tbl_defect"
            fields = [{"id": f"{table_id}_id", "title": "Id", "type": "ID"}]
            for index, field in enumerate(arguments["fields"], 1):
                fields.append({"id": f"{table_id}_field_{index}", **field})
            self.schemas[table_id] = {
                "id": table_id,
                "title": arguments["title"],
                "fields": fields,
                "views": [],
            }
            self.records[table_id] = []
            return {"id": table_id, "title": arguments["title"]}
        if name == "createField":
            field = {"id": "fld_relation", **arguments["field"]}
            self.schemas[arguments["tableId"]]["fields"].append(field)
            return field
        if name == "createView":
            view = {
                "id": "view_pending",
                "table_id": arguments["tableId"],
                "title": arguments["title"],
                "type": arguments["type"],
            }
            self.views[view["id"]] = view
            self.schemas[arguments["tableId"]]["views"].append(view)
            return view
        if name == "createFilter":
            self.filters[arguments["viewId"]] = arguments["filter"]
            return {"id": "root", **arguments["filter"]}
        if name == "addSort":
            values = self.sorts.setdefault(arguments["viewId"], [])
            item = {
                "id": f"sort_{len(values) + 1}",
                "field_id": arguments["field_id"],
                "direction": arguments["direction"],
            }
            values.append(item)
            return item
        raise AssertionError(name)

    def call_tool(self, name: str, arguments: dict[str, Any], *, read_only: bool = True) -> Any:
        if name == "getBaseInfo":
            return {"id": "base_test", "title": "ABS_AGENT_LAB_TEST"}
        if name == "getTablesList":
            return {"list": []}
        if name == "getTableSchema":
            return self.schemas[arguments["tableId"]]
        if name == "createRecords":
            assert read_only is False
            self.write_calls.append(name)
            target = self.records[arguments["tableId"]]
            created = []
            for record in arguments["records"]:
                item = {"id": len(target) + 1, "fields": dict(record["fields"])}
                target.append(item)
                created.append(item)
            return {"records": created}
        if name == "linkRecords":
            assert read_only is False
            self.write_calls.append(name)
            target = self.records[arguments["tableId"]]
            by_id = {row["id"]: row for row in target}
            for item in arguments["records"]:
                by_id[item["id"]]["fields"]["所属项目"] = item["links"]
            return {"linked": len(arguments["records"])}
        if name == "queryRecords":
            rows = list(self.records[arguments["tableId"]])
            if arguments.get("viewId"):
                rows = [
                    row for row in rows if row["fields"].get("状态") in {"新建", "处理中"}
                ]
                severity = {"阻断": 0, "高": 1, "中": 2, "低": 3}
                rows.sort(key=lambda row: row["fields"]["创建时间"])
                rows.sort(key=lambda row: severity[row["fields"]["严重程度"]])
            return {"records": rows}
        if name == "listFilters":
            return {"list": self.filters[arguments["viewId"]]}
        if name == "listSorts":
            return {"list": self.sorts[arguments["viewId"]]}
        if name == "getView":
            return self.views[arguments["viewId"]]
        raise AssertionError(name)


def test_detailed_plan_markdown_is_derived_from_confirmable_plan() -> None:
    plan = _plan()
    markdown = render_plan_markdown(plan)
    assert plan["plan_hash"] in markdown
    assert "## 4. 数据模型" in markdown
    assert "## 8. 验收标准" in markdown
    assert "## 9. 风险控制" in markdown
    assert "项目表" in markdown and "缺陷表" in markdown


def test_live_application_builder_executes_and_verifies_full_table_scope() -> None:
    client = FakeApplicationClient()
    checkpoints: list[dict[str, Any]] = []
    builder = NocoDBApplicationBuilder(
        client,
        "base_test",
        "ABS_AGENT_LAB_TEST",
        enabled=True,
        checkpoint=checkpoints.append,
    )
    result = builder.apply_plan(_plan())
    evidence = result["evidence"]
    assert evidence["status"] == "VERIFIED"
    assert evidence["verification"]["project_record_count"] == 2
    assert evidence["verification"]["defect_record_count"] == 5
    assert evidence["verification"]["linked_defect_count"] == 5
    assert evidence["verification"]["pending_view_titles"] == [
        "支付回调重复",
        "巡检任务漏发",
        "金额展示异常",
    ]
    assert client.write_calls.count("createTable") == 2
    assert client.write_calls.count("createRecords") == 2
    assert client.write_calls.count("linkRecords") == 1
    assert checkpoints[0]["state"] == "INTENT_RECORDED"
    assert checkpoints[-1]["state"] == "VERIFIED"
    assert "tbl_project" not in str(evidence)


def test_live_application_builder_refuses_tampered_plan_before_network() -> None:
    client = FakeApplicationClient()
    plan = _plan()
    plan["goal"] = "tampered"
    builder = NocoDBApplicationBuilder(
        client,
        "base_test",
        "ABS_AGENT_LAB_TEST",
        enabled=True,
    )
    with pytest.raises(NocoDBCanarySafetyError, match="Hash"):
        builder.apply_plan(plan)
    assert client.write_calls == []
