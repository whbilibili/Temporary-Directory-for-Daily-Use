"""Plan-bound MCP adapter. All writes pass through an opt-in GuardedWriter."""
from __future__ import annotations

import copy

from .app_execution import AppRunStore, RunRefused
from .app_spec import FIELD_TYPES, compile_app_spec
from .nocodb import GuardedWriter

APP_WRITES = frozenset({"createTable", "createField", "createView", "createFilter", "addSort",
                        "createRecords", "linkRecords", "setDisplayField", "createBase"})


def rows(response, key="list"):
    result = response.get(key) if isinstance(response, dict) else response
    if not isinstance(result, list):
        raise RunRefused("unexpected list response")
    return result


def resource_id(response):
    value = response.get("id") if isinstance(response, dict) else None
    if isinstance(value, bool) or not isinstance(value, (str, int)) or not str(value).strip():
        raise RunRefused("missing platform id; outcome unknown")
    return value


class MCPAppAdapter:
    def __init__(self, store: AppRunStore, run_id: str, owner: str, writer: GuardedWriter):
        self.store, self.run_id, self.owner, self.writer = store, run_id, owner, writer
        self.client = writer.client
        run = store.inspect(run_id, owner=owner)
        self.spec = run["spec"]
        self.plan = compile_app_spec(self.spec)
        self.base_id = self.spec.get("existing_base_id")
        if not self.base_id:
            self.base_id = run["steps"].get("app", {}).get("result", {}).get("id")
        if not APP_WRITES <= writer.allowed_writes:
            raise RunRefused("adapter write tools are not explicitly enabled")

    def preflight(self):
        """Read-only identity, membership, scope and capability checks."""
        identity = self.client.whoami()
        if identity.get("user", {}).get("id") != self.owner:
            raise RunRefused("credential identity differs from approved owner")
        if not APP_WRITES <= set(identity.get("grant", {}).get("tools", [])):
            raise RunRefused("credential lacks required tool grants")
        if not self.base_id:
            spaces = rows(self.client.call_tool("listWorkspaces", {}))
            if self.spec["target_space_id"] not in {w["id"] for w in spaces}:
                raise RunRefused("workspace not accessible")
            run = self.store.inspect(self.run_id, owner=self.owner)
            if set(run["user_bindings"].values()) != {self.owner}:
                raise RunRefused("new base initially supports only the current owner")
            return {"owner_verified": True, "workspace_verified": True}
        base = self.client.call_tool("getBase", {"baseId": self.base_id})
        if base.get("id") != self.base_id or base.get("workspace_id") != (
            self.spec["target_space_id"]
        ) or base.get("title") != self.spec["app_name"]:
            raise RunRefused("target base differs from approved plan")
        members = self.client.call_tool("listBaseMembers", {"baseId": self.base_id})
        actor = next((u for u in members.get("users", []) if u.get("id") == self.owner), {})
        if actor.get("base_role") not in {"owner", "creator", "editor"}:
            raise RunRefused("actor lacks a recognized write role")
        run = self.store.inspect(self.run_id, owner=self.owner)
        member_ids = {u["id"] for u in members.get("users", [])}
        if not set(run["user_bindings"].values()) <= member_ids:
            raise RunRefused("selected user is not a base member")
        return {"base_id": self.base_id, "owner_verified": True, "write_role": actor["base_role"]}

    def _write(self, name, arguments):
        ticket = self.writer.preview(name, arguments)
        return self.writer.confirm(ticket.token)

    def _fields(self, table_id):
        schema = self.client.call_tool("getTableSchema", {
            "baseId": self.base_id, "tableId": table_id})
        if schema.get("id") != table_id or schema.get("base_id") != self.base_id:
            raise RunRefused("table scope mismatch")
        run = self.store.inspect(self.run_id, owner=self.owner)
        table_key = next((key for key in ("requirements", "defects")
                          if run["steps"].get(key, {}).get("result", {}).get("id") == table_id), None)
        if not table_key:
            raise RunRefused("table is not a result of this run")
        definitions = next(t for t in self.spec["tables"] if t["key"] == table_key)["fields"]
        actual = schema.get("fields", [])
        mapping = {}
        for field in definitions:
            matches = [f for f in actual if f.get("title") == field["name"]]
            if len(matches) == 1:
                mapping[field["key"]] = matches[0]
            elif len(matches) > 1:
                raise RunRefused("ambiguous field title")
        return mapping, schema

    def execute(self, tool, arguments, operation_id):
        run, plan = self.store._load(self.run_id, self.owner)
        prefix = f"{self.run_id}:{plan['plan_hash']}:"
        if not run["approved"] or run["status"] != "running" or not operation_id.startswith(prefix):
            raise RunRefused("no active plan approval")
        key = operation_id[len(prefix):]
        step = next((s for s in plan["steps"] if s["key"] == key), None)
        checkpoint = run["steps"].get(key, {})
        if step is None or step["tool"] != tool or checkpoint.get("status") != "started" or (
            checkpoint.get("operation_id") != operation_id
        ) or self.store._resolve(step["arguments"], run) != arguments:
            raise RunRefused("operation differs from approved step")
        self.preflight()
        a = copy.deepcopy(arguments)
        if tool == "nocodb_create_app":
            if self.base_id or a["space_id"] != self.spec["target_space_id"]:
                raise RunRefused("container already bound or wrong space")
            existing = rows(self.client.call_tool("listBases", {"workspaceId": a["space_id"]}))
            if any(b.get("title") == a["name"] for b in existing):
                raise RunRefused("matching app exists; choose a new name before approval")
            created = self._write("createBase", {"workspaceId": a["space_id"],
                "title": a["name"], "description": "独立Agent两表场景实验，仅虚构示例数据",
                "idempotency_key": operation_id})
            self.base_id = resource_id(created)
            return {"status": "succeeded", "id": self.base_id}
        if tool == "nocodb_use_app":
            if a["base_id"] != self.base_id:
                raise RunRefused("base mismatch")
            return {"status": "succeeded", "id": self.base_id, "reused": True}
        if tool == "nocodb_create_table":
            if a["app_id"] != self.base_id:
                raise RunRefused("table destination mismatch")
            existing = rows(self.client.call_tool("getTablesList", {"baseId": self.base_id}))
            if any(t.get("title") == a["title"] for t in existing):
                raise RunRefused("matching table exists; reconcile instead of recreating")
            fields = [{k: v for k, v in f.items() if k != "key"} for f in a["fields"]]
            created = self._write("createTable", {"baseId": self.base_id,
                                                  "title": a["title"], "fields": fields})
            table_id = resource_id(created)
            # Set the business primary display field only on this newly created table.
            schema = self.client.call_tool("getTableSchema", {"baseId": self.base_id,
                                                               "tableId": table_id})
            matches = [f for f in schema.get("fields", []) if f.get("title") == fields[0]["title"]]
            if len(matches) != 1:
                raise RunRefused("new table primary field missing")
            self._write("setDisplayField", {"baseId": self.base_id,
                                             "fieldId": resource_id(matches[0])})
            return {"status": "succeeded", "id": table_id}
        if tool == "nocodb_create_relation":
            self._fields(a["target_table_id"])
            self._fields(a["source_table_id"])
            created = self._write("createField", {"baseId": self.base_id,
                "tableId": a["source_table_id"], "field": {"title": a["title"],
                "type": "LinkToAnotherRecord", "options": a["options"]}})
            return {"status": "succeeded", "id": resource_id(created)}
        if tool == "nocodb_create_view":
            fields, _ = self._fields(a["table_id"])
            shown = [{"field_id": fields[k]["id"], "show": True}
                     for k in a["visible_field_keys"]]
            created = self._write("createView", {"baseId": self.base_id,
                "tableId": a["table_id"], "title": a["title"], "type": a["type"], "fields": shown})
            view_id = resource_id(created)
            filters = a["filter"]
            for leaf in filters["filters"]:
                leaf["field_id"] = fields[leaf.pop("field_key")]["id"]
            self._write("createFilter", {"baseId": self.base_id,
                                           "viewId": view_id, "filter": filters})
            for sort in a["sort"]:
                self._write("addSort", {"baseId": self.base_id, "viewId": view_id,
                    "field_id": fields[sort["field_key"]]["id"], "direction": sort["direction"]})
            return {"status": "succeeded", "id": view_id}
        if tool == "nocodb_insert_records":
            fields, _ = self._fields(a["table_id"])
            record_ids = {}
            for record in a["records"]:
                values, relations = {}, {}
                for field_key, value in record["values"].items():
                    field = fields[field_key]
                    if field["type"] == "LinkToAnotherRecord":
                        relations[field["id"]] = value
                    else:
                        values[field["id"]] = [{"id": value}] if field["type"] == "User" else value
                result = self._write("createRecords", {"baseId": self.base_id,
                    "tableId": a["table_id"], "records": [{"fields": values}]})
                created_rows = rows(result, "records")
                if len(created_rows) != 1:
                    raise RunRefused("unexpected createRecords count")
                record_id = resource_id(created_rows[0])
                for field_id, target_id in relations.items():
                    self._write("linkRecords", {"baseId": self.base_id,
                        "tableId": a["table_id"], "fieldId": field_id,
                        "records": [{"id": record_id, "links": [{"id": target_id}]}]})
                record_ids[record["key"]] = record_id
            return {"status": "succeeded", "record_ids": record_ids}
        if tool == "nocodb_get_app_snapshot":
            snapshot = {"base_id": self.base_id, "tables": {}, "views": {}}
            for table_key in ("requirements", "defects"):
                table_id = run["steps"][table_key]["result"]["id"]
                _, schema = self._fields(table_id)
                records = self.client.call_tool("queryRecords", {"baseId": self.base_id,
                    "tableId": table_id, "pageSize": a["record_limit"], "page": 1})
                snapshot["tables"][table_key] = {"schema": schema, "records": records}
            view_id = run["steps"]["view"]["result"]["id"]
            snapshot["views"]["open_defects"] = self.client.call_tool("getView", {
                "baseId": self.base_id, "viewId": view_id})
            snapshot["view_records"] = self.client.call_tool("queryRecords", {
                "baseId": self.base_id, "tableId": run["steps"]["defects"]["result"]["id"],
                "viewId": view_id, "pageSize": a["record_limit"], "page": 1})
            return {"status": "succeeded", "snapshot": snapshot}
        raise RunRefused("unsupported domain tool")


def verify_run_snapshot(run: dict) -> dict:
    """Deterministic checks against the re-read platform, not tool success flags."""
    try:
        return _verify_snapshot(run)
    except (KeyError, TypeError, ValueError, AttributeError):
        return {"passed": False, "checks": {"snapshot_format": False},
                "failed": ["snapshot_format"]}


def _verify_snapshot(run: dict) -> dict:
    checks = {}
    snapshot = run["steps"]["snapshot"]["result"]["snapshot"]
    actual_tables = snapshot["tables"]
    checks["base"] = snapshot["base_id"] == run["steps"]["app"]["result"]["id"] and (
        run["spec"].get("existing_base_id") in {None, snapshot["base_id"]})
    for table in run["spec"]["tables"]:
        key = table["key"]
        schema = actual_tables[key]["schema"]
        fields = {f["title"]: f for f in schema["fields"]}
        checks[f"{key}.identity"] = (
            schema["id"] == run["steps"][key]["result"]["id"]
            and schema["base_id"] == snapshot["base_id"] and schema["title"] == table["name"])
        for field in table["fields"]:
            actual = fields.get(field["name"], {})
            kind = "LinkToAnotherRecord" if field["type"] == "relation" else FIELD_TYPES[field["type"]]
            checks[f"{key}.{field['key']}.type"] = actual.get("type") == kind
            options = actual.get("options", {})
            if field["type"] == "single_select":
                checks[f"{key}.{field['key']}.choices"] = (
                    [x["title"] for x in options.get("choices", [])] == field["options"])
            if field["type"] == "relation":
                checks["relation.cardinality"] = options.get("relation_type") == "mo"
                checks["relation.target"] = options.get("related_table_id") == (
                    run["steps"]["requirements"]["result"]["id"])
            if field["type"] == "user":
                checks[f"{key}.{field['key']}.single_user"] = (
                    options.get("allow_multiple_users") is False)
        response = actual_tables[key]["records"]
        actual_records = rows(response, "records")
        checks[f"{key}.count"] = len(actual_records) == len(table["records"])
        checks[f"{key}.not_truncated"] = not response.get("nestedNext") and not (
            response.get("page_info", {}).get("has_next_page", False))
        by_id = {r["id"]: r["fields"] for r in actual_records}
        mapping = run["steps"][f"records_{key}"]["result"]["record_ids"]
        for record in table["records"]:
            actual = by_id.get(mapping[record["key"]], {})
            for field in table["fields"]:
                if field["key"] not in record["values"]:
                    continue
                expected = record["values"][field["key"]]
                value = actual.get(field["name"])
                if field["type"] == "relation":
                    expected = run["steps"]["records_requirements"]["result"]["record_ids"][
                        expected["record_ref"]]
                    value = value.get("id") if isinstance(value, dict) else None
                elif field["type"] == "user":
                    expected = [run["user_bindings"][expected["user_ref"]]]
                    value = [u.get("id") for u in value] if isinstance(value, list) else None
                checks[f"{record['key']}.{field['key']}.value"] = value == expected
    defects = actual_tables["defects"]["schema"]
    fields = {f["title"]: f["id"] for f in defects["fields"]}
    fields = {f["key"]: fields[f["name"]] for table in run["spec"]["tables"]
              if table["key"] == "defects" for f in table["fields"]}
    view = snapshot["views"]["open_defects"]
    checks["view.identity"] = view["id"] == run["steps"]["view"]["result"]["id"] and (
        view["table_id"] == defects["id"] and view["title"] == "待处理缺陷" and view["type"] == "grid")
    group = view.get("filters", {})
    leaves = group.get("filters", [])
    checks["view.filter"] = group.get("group_operator") == "OR" and len(leaves) == 2 and {
        (f.get("field_id"), f.get("operator"), f.get("value")) for f in leaves
    } == {(fields["status"], "eq", s) for s in ("新建", "处理中")}
    checks["view.sort"] = [(s["field_id"], s["direction"]) for s in view.get("sorts", [])] == [
        (fields["severity"], "asc"), (fields["due_date"], "asc")]
    expected_visible = [fields[k] for k in ("title", "requirement", "severity", "status",
                                           "owner", "due_date")]
    checks["view.visible_fields"] = [f["field_id"] for f in view["fields"] if f["show"]] == (
        expected_visible)
    mapping = run["steps"]["records_defects"]["result"]["record_ids"]
    expected_open = {mapping[r["key"]] for t in run["spec"]["tables"] if t["key"] == "defects"
                     for r in t["records"] if r["values"]["status"] in {"新建", "处理中"}}
    open_rows = rows(snapshot["view_records"], "records")
    checks["view.actual_rows"] = len(open_rows) == len(expected_open) and {
        r["id"] for r in open_rows} == expected_open
    return {"passed": all(checks.values()), "checks": checks,
            "failed": [key for key, passed in checks.items() if not passed]}
