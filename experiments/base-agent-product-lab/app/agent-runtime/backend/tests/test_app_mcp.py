"""MCP payload and approval-boundary checks with an in-memory platform."""
import copy
import json
from pathlib import Path

import pytest

from agent_server.app_execution import AppRunStore, RunRefused
from agent_server.app_mcp import APP_WRITES, MCPAppAdapter, verify_run_snapshot
from agent_server.nocodb import AuditLog, GuardedWriter, WriteRefused


class FakeMCP:
    def __init__(self):
        self.calls = []
        self.tables = {}
        self.views = {}
        self.record_counter = 0
        self.records = {}
        self.role = "owner"
        self.bases = {"base": {"id": "base", "workspace_id": "space", "title": "实验应用"}}

    def whoami(self):
        return {"user": {"id": "actor"}, "grant": {"tools": list(APP_WRITES)}}

    def call_tool(self, tool, a):
        self.calls.append((tool, copy.deepcopy(a)))
        if tool == "getBase":
            return self.bases[a["baseId"]]
        if tool == "listWorkspaces":
            return {"list": [{"id": "space"}]}
        if tool == "listBases":
            return list(self.bases.values())
        if tool == "createBase":
            self.bases["new-base"] = {"id": "new-base", "workspace_id": a["workspaceId"],
                                      "title": a["title"]}
            return self.bases["new-base"]
        if tool == "listBaseMembers":
            return {"users": [{"id": "actor", "base_role": self.role}]}
        if tool == "getTablesList":
            return {"list": list(self.tables.values())}
        if tool == "createTable":
            table_id = f"table{len(self.tables)}"
            fields = [{**f, "id": f"{table_id}-f{i}"} for i, f in enumerate(a["fields"])]
            self.tables[table_id] = {"id": table_id, "base_id": a["baseId"],
                                     "title": a["title"], "fields": fields}
            return {"id": table_id}
        if tool == "getTableSchema":
            return copy.deepcopy(self.tables[a["tableId"]])
        if tool == "setDisplayField":
            return {"ok": True}
        if tool == "createField":
            field = {**a["field"], "id": "relation-field"}
            self.tables[a["tableId"]]["fields"].append(field)
            return {"id": field["id"]}
        if tool == "createView":
            self.views["view"] = {"id": "view", "table_id": a["tableId"], **a}
            return {"id": "view"}
        if tool == "createFilter":
            self.views[a["viewId"]]["filters"] = a["filter"]
            return {"id": "filter"}
        if tool == "addSort":
            self.views[a["viewId"]].setdefault("sorts", []).append(a)
            return {"id": "sort"}
        if tool == "createRecords":
            self.record_counter += 1
            fields = {f["id"]: f["title"] for f in self.tables[a["tableId"]]["fields"]}
            record = {"id": self.record_counter, "fields": {
                fields[k]: copy.deepcopy(v) for k, v in a["records"][0]["fields"].items()}}
            self.records.setdefault(a["tableId"], []).append(record)
            return {"records": [copy.deepcopy(record)]}
        if tool == "linkRecords":
            record = next(r for r in self.records[a["tableId"]] if r["id"] == a["records"][0]["id"])
            title = next(f["title"] for f in self.tables[a["tableId"]]["fields"]
                         if f["id"] == a["fieldId"])
            record["fields"][title] = copy.deepcopy(a["records"][0]["links"][0])
            return {"ok": True}
        if tool == "getView":
            return self.views[a["viewId"]]
        if tool == "queryRecords":
            result = copy.deepcopy(self.records.get(a["tableId"], []))
            if "viewId" in a:
                result = [r for r in result if r["fields"]["缺陷状态"] in {"新建", "处理中"}]
            return {"records": result, "page_info": {"has_next_page": False}}
        raise AssertionError(tool)


@pytest.fixture
def setup(tmp_path):
    raw = json.loads((Path(__file__).resolve().parents[4]
                      / "data/app-spec/requirements-defects.json").read_text())
    raw.update(existing_base_id="base", target_space_id="space", app_name="实验应用")
    store = AppRunStore(tmp_path / "runs")
    ticket = store.preview(raw, owner="actor", user_bindings={"demo_owner": "actor"})
    client = FakeMCP()
    writer = GuardedWriter(client, AuditLog(tmp_path / "audit.jsonl"),
                           allow_writes=True, allowed_writes=APP_WRITES)
    adapter = MCPAppAdapter(store, ticket["run_id"], "actor", writer)
    return store, ticket, client, adapter


def approve(store, ticket):
    store.decide(ticket["run_id"], owner="actor", token=ticket["confirmation_token"],
                 plan_hash=ticket["plan_hash"], approved=True)


def test_mcp_mapping_and_reuse_base(setup):
    store, ticket, client, adapter = setup
    assert ticket["plan"]["steps"][0]["tool"] == "nocodb_use_app"
    approve(store, ticket)
    result = store.execute(ticket["run_id"], owner="actor", adapter=adapter)
    assert result["status"] == "executed_unverified"
    writes = [(name, args) for name, args in client.calls if name in APP_WRITES]
    assert len([name for name, _ in writes if name == "createTable"]) == 2
    assert len([name for name, _ in writes if name == "createRecords"]) == 7
    assert len([name for name, _ in writes if name == "linkRecords"]) == 5
    assert "createBase" not in [name for name, _ in client.calls]
    assert all(args["baseId"] == "base" for _, args in writes)
    assert all("key" not in f for name, a in writes if name == "createTable" for f in a["fields"])
    filter_args = next(a for name, a in writes if name == "createFilter")
    assert {f["value"] for f in filter_args["filter"]["filters"]} == {"新建", "处理中"}
    assert all("field_id" in f and "field_key" not in f
               for f in filter_args["filter"]["filters"])
    assert all(len(a["records"][0]["links"]) == 1 for n, a in writes if n == "linkRecords")
    assert verify_run_snapshot(result)["passed"]


@pytest.mark.parametrize("case", ["cardinality", "filter", "missing_row", "wrong_enum",
                                 "wrong_type", "wrong_link", "missing_view_row"])
def test_snapshot_grader_detects_bad_outcomes(setup, case):
    store, ticket, _, adapter = setup
    approve(store, ticket)
    result = store.execute(ticket["run_id"], owner="actor", adapter=adapter)
    snapshot = result["steps"]["snapshot"]["result"]["snapshot"]
    defects = snapshot["tables"]["defects"]
    fields = {f["title"]: f for f in defects["schema"]["fields"]}
    if case == "cardinality":
        fields["所属需求"]["options"]["relation_type"] = "mm"
    elif case == "filter":
        snapshot["views"]["open_defects"]["filters"]["group_operator"] = "AND"
    elif case == "missing_row":
        defects["records"]["records"].pop()
    elif case == "wrong_enum":
        fields["缺陷状态"]["options"]["choices"].pop()
    elif case == "wrong_type":
        fields["发现日期"]["type"] = "DateTime"
    elif case == "wrong_link":
        defects["records"]["records"][0]["fields"]["所属需求"]["id"] = 999
    else:
        snapshot["view_records"]["records"].pop()
    assert not verify_run_snapshot(result)["passed"]


def test_direct_adapter_without_active_approval_zero_calls(setup):
    _store, ticket, client, adapter = setup
    with pytest.raises(RunRefused, match="approval"):
        adapter.execute("nocodb_use_app", ticket["plan"]["steps"][0]["arguments"], "made-up")
    assert client.calls == []


def test_read_only_preflight_and_role_refusal(setup):
    store, ticket, client, adapter = setup
    assert adapter.preflight()["owner_verified"]
    assert not any(name in APP_WRITES for name, _ in client.calls)
    client.role = "viewer"
    approve(store, ticket)
    result = store.execute(ticket["run_id"], owner="actor", adapter=adapter)
    assert result["status"] == "unknown"
    assert not any(name in APP_WRITES for name, _ in client.calls)


def test_guard_defaults_unchanged_and_unreviewed_override_refused(tmp_path):
    client = FakeMCP()
    writer = GuardedWriter(client, AuditLog(tmp_path / "audit"), allow_writes=True)
    with pytest.raises(WriteRefused):
        writer.preview("createView", {})
    with pytest.raises(ValueError, match="unreviewed"):
        GuardedWriter(client, AuditLog(tmp_path / "audit2"), allow_writes=True,
                      allowed_writes=frozenset({"deleteTable"}))
    assert client.calls == []


def test_existing_base_changes_approval_hash(setup):
    store, ticket, _, _ = setup
    changed = copy.deepcopy(ticket["plan"]["spec"])
    changed["existing_base_id"] = "different-base"
    other = store.preview(changed, owner="actor", user_bindings={"demo_owner": "actor"})
    assert ticket["plan_hash"] != other["plan_hash"]


def test_malformed_snapshot_fails_closed():
    assert verify_run_snapshot({}) == {
        "passed": False, "checks": {"snapshot_format": False}, "failed": ["snapshot_format"]}


def test_altered_step_arguments_never_reach_mcp(setup):
    store, ticket, client, adapter = setup
    approve(store, ticket)
    run, plan = store._load(ticket["run_id"], "actor")
    operation_id = f"{ticket['run_id']}:{plan['plan_hash']}:app"
    run["status"] = "running"
    run["steps"]["app"] = {"status": "started", "operation_id": operation_id}
    store._save(run)
    args = copy.deepcopy(plan["steps"][0]["arguments"])
    args["base_id"] = "unapproved-base"
    with pytest.raises(RunRefused, match="differs"):
        adapter.execute("nocodb_use_app", args, operation_id)
    assert client.calls == []
