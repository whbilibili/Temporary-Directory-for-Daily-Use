from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any, Callable, Protocol

from abs_agent.mcp import MCPError
from abs_agent.planner import canonical_hash

from .nocodb import NocoDBCanarySafetyError, NocoDBWriteUnknown


class MCPApplicationClient(Protocol):
    def call_tool(self, name: str, arguments: dict[str, Any], *, read_only: bool = True) -> Any: ...

    def call_indirect_tool(
        self, name: str, arguments: dict[str, Any], *, read_only: bool = True
    ) -> Any: ...


class NocoDBApplicationBuilder:
    """Execute one confirmed table-layer plan against an isolated NocoDB Base."""

    base_prefix = "ABS_AGENT_LAB_"
    table_prefix = "ABS_AGENT_APP_"

    def __init__(
        self,
        client: MCPApplicationClient,
        base_id: str,
        expected_base_title: str,
        *,
        enabled: bool,
        checkpoint: Callable[[dict[str, Any]], None] | None = None,
    ):
        self.client = client
        self.base_id = base_id
        self.expected_base_title = expected_base_title
        self.enabled = enabled
        self.checkpoint = checkpoint or (lambda _event: None)

    def apply_plan(self, plan: dict[str, Any]) -> dict[str, Any]:
        self._validate_plan_and_target(plan)
        run_ref = f"{plan['task_id']}:{plan['plan_hash'][:12]}"
        suffix = plan["task_id"].removeprefix("task_")[-8:].upper()
        table_titles = {
            "table.project": f"{self.table_prefix}{suffix}_项目",
            "table.defect": f"{self.table_prefix}{suffix}_缺陷",
        }

        base = self._read("getBaseInfo", {"baseId": self.base_id})
        actual_title = base.get("title") if isinstance(base, dict) else None
        if actual_title != self.expected_base_title:
            raise NocoDBCanarySafetyError(
                f"Base 标题不匹配：期望 {self.expected_base_title!r}，实际 {actual_title!r}"
            )
        existing = _table_list(self._read("getTablesList", {"baseId": self.base_id}))
        collisions = sorted(
            title for title in table_titles.values() if any(item.get("title") == title for item in existing)
        )
        if collisions:
            raise NocoDBCanarySafetyError(f"真实应用表已存在，拒绝覆盖或复用: {collisions}")

        plan_tables = {table["ref"]: table for table in plan["tables"]}
        tables: dict[str, dict[str, Any]] = {}
        for table_ref in ("table.project", "table.defect"):
            table_plan = plan_tables[table_ref]
            fields = [
                _field_payload(field)
                for field in table_plan["fields"]
                if field["type"] != "link"
            ]
            created = self._write(
                phase=f"create_{table_ref}",
                tool="createTable",
                arguments={
                    "baseId": self.base_id,
                    "title": table_titles[table_ref],
                    "description": f"ABS 智能助手真实应用原型；仅合成数据；{run_ref}",
                    "fields": fields,
                },
                indirect=True,
                context={"run_ref": run_ref, "table_ref": table_ref, "table_title": table_titles[table_ref]},
            )
            table_id = _resource_id(created)
            if not table_id:
                raise RuntimeError(f"createTable 未返回 ID: {table_ref}")
            schema = self._read(
                "getTableSchema", {"baseId": self.base_id, "tableId": table_id}
            )
            tables[table_ref] = {
                "id": table_id,
                "title": table_titles[table_ref],
                "schema": schema,
                "fields": _fields_by_title(schema),
            }
            _verify_business_fields(table_plan, tables[table_ref]["fields"])

        relation_plan = plan["relations"][0]
        relation = self._write(
            phase="create_relation",
            tool="createField",
            arguments={
                "baseId": self.base_id,
                "tableId": tables["table.defect"]["id"],
                "field": {
                    "title": "所属项目",
                    "type": "LinkToAnotherRecord",
                    "options": {
                        "relation_type": "mo",
                        "related_table_id": tables["table.project"]["id"],
                    },
                },
            },
            indirect=True,
            context={"run_ref": run_ref, "relation_ref": relation_plan["ref"]},
        )
        relation_id = _resource_id(relation)
        if not relation_id:
            raise RuntimeError("createField 未返回关系字段 ID")
        defect_schema = self._read(
            "getTableSchema",
            {"baseId": self.base_id, "tableId": tables["table.defect"]["id"]},
        )
        tables["table.defect"]["schema"] = defect_schema
        tables["table.defect"]["fields"] = _fields_by_title(defect_schema)
        relation_field = tables["table.defect"]["fields"].get("所属项目")
        if not relation_field or relation_field.get("type") not in {
            "LinkToAnotherRecord",
            "Links",
        }:
            raise RuntimeError("关系字段回读不一致")

        view_plan = plan["views"][0]
        view = self._write(
            phase="create_pending_view",
            tool="createView",
            arguments={
                "baseId": self.base_id,
                "tableId": tables["table.defect"]["id"],
                "title": view_plan["name"],
                "type": "grid",
                "lock_type": "collaborative",
                "options": {"row_height": "medium"},
            },
            indirect=True,
            context={"run_ref": run_ref, "view_ref": view_plan["ref"]},
        )
        view_id = _resource_id(view)
        if not view_id:
            raise RuntimeError("createView 未返回视图 ID")
        status_field_id = _required_field_id(tables["table.defect"]["fields"], "状态")
        severity_field_id = _required_field_id(tables["table.defect"]["fields"], "严重程度")
        created_at_field_id = _required_field_id(tables["table.defect"]["fields"], "创建时间")
        self._write(
            phase="configure_pending_filter",
            tool="createFilter",
            arguments={
                "baseId": self.base_id,
                "viewId": view_id,
                "filter": {
                    "group_operator": "OR",
                    "filters": [
                        {"field_id": status_field_id, "operator": "eq", "value": value}
                        for value in view_plan["filter"]["values"]
                    ],
                },
            },
            indirect=True,
            context={"run_ref": run_ref, "view_ref": view_plan["ref"]},
        )
        for index, (field_id, direction) in enumerate(
            [
                (severity_field_id, view_plan["sorts"][0]["direction"]),
                (created_at_field_id, view_plan["sorts"][1]["direction"]),
            ],
            1,
        ):
            self._write(
                phase=f"configure_pending_sort_{index}",
                tool="addSort",
                arguments={
                    "baseId": self.base_id,
                    "viewId": view_id,
                    "field_id": field_id,
                    "direction": direction,
                },
                indirect=True,
                context={"run_ref": run_ref, "view_ref": view_plan["ref"]},
            )

        project_rows = [row for row in plan["sample_data"] if row["table_ref"] == "table.project"]
        defect_rows = [row for row in plan["sample_data"] if row["table_ref"] == "table.defect"]
        project_created = self._write(
            phase="create_project_records",
            tool="createRecords",
            arguments={
                "baseId": self.base_id,
                "tableId": tables["table.project"]["id"],
                "records": [
                    {"fields": _record_payload(row, plan_tables["table.project"], include_link=False)}
                    for row in project_rows
                ],
            },
            indirect=False,
            context={"run_ref": run_ref, "record_refs": [row["ref"] for row in project_rows]},
        )
        defect_created = self._write(
            phase="create_defect_records",
            tool="createRecords",
            arguments={
                "baseId": self.base_id,
                "tableId": tables["table.defect"]["id"],
                "records": [
                    {"fields": _record_payload(row, plan_tables["table.defect"], include_link=False)}
                    for row in defect_rows
                ],
            },
            indirect=False,
            context={"run_ref": run_ref, "record_refs": [row["ref"] for row in defect_rows]},
        )
        project_ids = _map_record_ids(project_created, "项目名称")
        defect_ids = _map_record_ids(defect_created, "缺陷标题")
        project_ref_to_id = {
            row["ref"]: project_ids[row["values"]["field.project.name"]] for row in project_rows
        }
        links = []
        for row in defect_rows:
            title = row["values"]["field.defect.title"]
            project_ref = row["values"]["field.defect.project"]
            links.append({"id": defect_ids[title], "links": [{"id": project_ref_to_id[project_ref]}]})
        self._write(
            phase="link_defects_to_projects",
            tool="linkRecords",
            arguments={
                "baseId": self.base_id,
                "tableId": tables["table.defect"]["id"],
                "fieldId": relation_id,
                "records": links,
            },
            indirect=False,
            context={"run_ref": run_ref, "relation_ref": relation_plan["ref"]},
        )

        verification = self._verify_live(plan, tables, view_id)
        app_urls = {
            "project_table": _extract_url(
                self._read_indirect(
                    "getAppUrl",
                    {
                        "baseId": self.base_id,
                        "kind": "table",
                        "tableId": tables["table.project"]["id"],
                    },
                )
            ),
            "pending_view": _extract_url(
                self._read_indirect(
                    "getAppUrl",
                    {
                        "baseId": self.base_id,
                        "kind": "view",
                        "tableId": tables["table.defect"]["id"],
                        "viewId": view_id,
                    },
                )
            ),
        }
        evidence = {
            "captured_at": datetime.now(UTC).isoformat(),
            "adapter": "nocodb-mcp-live-application",
            "mode": "confirmed_plan_execution",
            "status": "VERIFIED",
            "task_id": plan["task_id"],
            "plan_hash": plan["plan_hash"],
            "target": {
                "base_title": actual_title,
                "base_id_digest": _digest(self.base_id),
                "tables": [
                    {
                        "ref": ref,
                        "title": value["title"],
                        "id_digest": _digest(value["id"]),
                    }
                    for ref, value in tables.items()
                ],
                "view_id_digest": _digest(view_id),
            },
            "verification": verification,
            "safety": {
                "plan_hash_validated": True,
                "isolated_base_and_exact_title_enforced": True,
                "existing_table_reuse_blocked": True,
                "write_intent_recorded_before_each_write": True,
                "writes_retried_automatically": False,
                "synthetic_data_only": True,
            },
            "scope": "table_layer_real_application",
            "limitations": plan["limitations"],
        }
        evidence["digest"] = hashlib.sha256(
            json.dumps(evidence, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
                "utf-8"
            )
        ).hexdigest()
        self.checkpoint(
            {
                "phase": "final_verification",
                "state": "VERIFIED",
                "run_ref": run_ref,
                "evidence_digest": evidence["digest"],
            }
        )
        return {"evidence": evidence, "app_urls": app_urls}

    def _validate_plan_and_target(self, plan: dict[str, Any]) -> None:
        if not self.enabled:
            raise NocoDBCanarySafetyError("真实应用写入未启用")
        if not self.expected_base_title.startswith(self.base_prefix):
            raise NocoDBCanarySafetyError("目标不是 ABS_AGENT_LAB_ 隔离 Base")
        if plan.get("task_mode") != "create_tables":
            raise NocoDBCanarySafetyError("只允许 create_tables 计划")
        if plan.get("plan_hash") != canonical_hash(plan):
            raise NocoDBCanarySafetyError("计划 Hash 校验失败")
        if {table.get("ref") for table in plan.get("tables", [])} != {
            "table.project",
            "table.defect",
        }:
            raise NocoDBCanarySafetyError("真实执行仅允许项目/缺陷两表计划")

    def _verify_live(
        self,
        plan: dict[str, Any],
        tables: dict[str, dict[str, Any]],
        view_id: str,
    ) -> dict[str, Any]:
        project_records = _record_list(
            self._read(
                "queryRecords",
                {"baseId": self.base_id, "tableId": tables["table.project"]["id"], "pageSize": 20},
            )
        )
        defect_records = _record_list(
            self._read(
                "queryRecords",
                {"baseId": self.base_id, "tableId": tables["table.defect"]["id"], "pageSize": 20},
            )
        )
        pending_records = _record_list(
            self._read(
                "queryRecords",
                {
                    "baseId": self.base_id,
                    "tableId": tables["table.defect"]["id"],
                    "viewId": view_id,
                    "pageSize": 20,
                },
            )
        )
        filters = self._read("listFilters", {"baseId": self.base_id, "viewId": view_id})
        sorts = self._read("listSorts", {"baseId": self.base_id, "viewId": view_id})
        view = self._read("getView", {"baseId": self.base_id, "viewId": view_id})

        project_names = sorted(row.get("fields", {}).get("项目名称") for row in project_records)
        defect_titles = sorted(row.get("fields", {}).get("缺陷标题") for row in defect_records)
        expected_project_names = sorted(
            row["values"]["field.project.name"]
            for row in plan["sample_data"]
            if row["table_ref"] == "table.project"
        )
        expected_defect_titles = sorted(
            row["values"]["field.defect.title"]
            for row in plan["sample_data"]
            if row["table_ref"] == "table.defect"
        )
        if project_names != expected_project_names:
            raise RuntimeError(f"项目记录回读不一致: {project_names}")
        if defect_titles != expected_defect_titles:
            raise RuntimeError(f"缺陷记录回读不一致: {defect_titles}")
        if any(not row.get("fields", {}).get("所属项目") for row in defect_records):
            raise RuntimeError("存在未关联项目的缺陷记录")

        pending_titles = [row.get("fields", {}).get("缺陷标题") for row in pending_records]
        expected_pending_titles = ["支付回调重复", "巡检任务漏发", "金额展示异常"]
        if pending_titles != expected_pending_titles:
            raise RuntimeError(
                f"待处理视图顺序不一致: expected={expected_pending_titles} actual={pending_titles}"
            )
        filter_values = sorted(_filter_values(filters))
        if filter_values != sorted(plan["views"][0]["filter"]["values"]):
            raise RuntimeError(f"视图筛选回读不一致: {filter_values}")
        actual_sorts = _sort_list(sorts)
        if len(actual_sorts) != 2:
            raise RuntimeError(f"视图排序数量不一致: {len(actual_sorts)}")
        if not isinstance(view, dict) or view.get("title") != plan["views"][0]["name"]:
            raise RuntimeError("视图元数据回读不一致")
        return {
            "metadata": "PASS",
            "records": "PASS",
            "view_behavior": "PASS",
            "project_record_count": len(project_records),
            "defect_record_count": len(defect_records),
            "linked_defect_count": sum(
                bool(row.get("fields", {}).get("所属项目")) for row in defect_records
            ),
            "pending_view_record_count": len(pending_records),
            "pending_view_titles": pending_titles,
            "filter_values": filter_values,
            "sort_count": len(actual_sorts),
        }

    def _write(
        self,
        *,
        phase: str,
        tool: str,
        arguments: dict[str, Any],
        indirect: bool,
        context: dict[str, Any],
    ) -> Any:
        self.checkpoint({"phase": phase, "tool": tool, "state": "INTENT_RECORDED", **context})
        try:
            if indirect:
                result = self.client.call_indirect_tool(tool, arguments, read_only=False)
            else:
                result = self.client.call_tool(tool, arguments, read_only=False)
        except MCPError as exc:
            state = "UNKNOWN" if exc.kind == "transport" else "REJECTED"
            self.checkpoint({"phase": phase, "tool": tool, "state": state, **context})
            if exc.kind == "transport":
                raise NocoDBWriteUnknown(phase) from exc
            raise
        event = {"phase": phase, "tool": tool, "state": "ACKNOWLEDGED", **context}
        resource_id = _resource_id(result)
        if resource_id:
            event["resource_id"] = resource_id
        self.checkpoint(event)
        return result

    def _read(self, tool: str, arguments: dict[str, Any]) -> Any:
        return self.client.call_tool(tool, arguments, read_only=True)

    def _read_indirect(self, tool: str, arguments: dict[str, Any]) -> Any:
        return self.client.call_indirect_tool(tool, arguments, read_only=True)


def _field_payload(field: dict[str, Any]) -> dict[str, Any]:
    type_map = {
        "text": "SingleLineText",
        "single_select": "SingleSelect",
        "date": "Date",
        "datetime": "DateTime",
    }
    payload: dict[str, Any] = {
        "title": field["name"],
        "type": type_map[field["type"]],
        "description": f"plan_ref={field['ref']}; required={str(field['required']).lower()}",
    }
    if field["type"] == "single_select":
        payload["options"] = {"choices": [{"title": value} for value in field["options"]]}
    return payload


def _record_payload(
    row: dict[str, Any], table_plan: dict[str, Any], *, include_link: bool
) -> dict[str, Any]:
    field_names = {field["ref"]: field["name"] for field in table_plan["fields"]}
    return {
        field_names[field_ref]: value
        for field_ref, value in row["values"].items()
        if (include_link or field_ref != "field.defect.project") and value is not None
    }


def _verify_business_fields(table_plan: dict[str, Any], fields: dict[str, dict[str, Any]]) -> None:
    expected_types = {
        "text": "SingleLineText",
        "single_select": "SingleSelect",
        "date": "Date",
        "datetime": "DateTime",
    }
    for field in table_plan["fields"]:
        if field["type"] == "link":
            continue
        actual = fields.get(field["name"])
        if not actual or actual.get("type") != expected_types[field["type"]]:
            raise RuntimeError(f"字段回读不一致: {field['name']}")


def _fields_by_title(schema: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(schema, dict):
        return {}
    return {
        field["title"]: field
        for field in schema.get("fields", [])
        if isinstance(field, dict) and field.get("title")
    }


def _required_field_id(fields: dict[str, dict[str, Any]], title: str) -> str:
    value = fields.get(title, {}).get("id")
    if not isinstance(value, str) or not value:
        raise RuntimeError(f"字段缺少平台 ID: {title}")
    return value


def _resource_id(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    for key in ("id", "tableId", "viewId"):
        item = value.get(key)
        if isinstance(item, (str, int)) and str(item):
            return str(item)
    for key in ("table", "field", "view", "data", "result"):
        nested = _resource_id(value.get(key))
        if nested:
            return nested
    return None


def _table_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, dict):
        return []
    result = value.get("list") or value.get("tables") or []
    return [item for item in result if isinstance(item, dict)] if isinstance(result, list) else []


def _record_list(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if not isinstance(value, dict):
        return []
    result = value.get("records") or value.get("list") or []
    return [item for item in result if isinstance(item, dict)] if isinstance(result, list) else []


def _map_record_ids(value: Any, name_field: str) -> dict[str, str | int]:
    mapped: dict[str, str | int] = {}
    for record in _record_list(value):
        name = record.get("fields", {}).get(name_field)
        record_id = record.get("id")
        if name and isinstance(record_id, (str, int)):
            mapped[name] = record_id
    if not mapped:
        raise RuntimeError(f"createRecords 未返回可映射记录: {name_field}")
    return mapped


def _filter_values(value: Any) -> list[str]:
    if not isinstance(value, dict):
        return []
    root = value.get("list", value)
    if not isinstance(root, dict):
        return []
    return [
        item["value"]
        for item in root.get("filters", [])
        if isinstance(item, dict) and isinstance(item.get("value"), str)
    ]


def _sort_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, dict):
        return []
    result = value.get("list", [])
    return [item for item in result if isinstance(item, dict)] if isinstance(result, list) else []


def _extract_url(value: Any) -> str | None:
    if isinstance(value, str) and value.startswith("http"):
        return value
    if isinstance(value, dict):
        for key in ("url", "app_url", "href"):
            if isinstance(value.get(key), str):
                return value[key]
    return None


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
