"""Approval-bound synthetic records appended to a verified dynamic application."""
from __future__ import annotations

import asyncio
import copy
from datetime import date
from uuid import UUID, uuid4

from fastapi import Header, HTTPException
from pydantic import Field

from .app_api import DecisionRequest
from .app_design import Strict
from .app_execution import AppRunStore, RunRefused, _hash
from .app_mcp import resource_id, rows
from .nocodb import AuditLog, GuardedWriter


class SampleRequest(Strict):
    count: int = Field(default=3, ge=1, le=5)


def compile_samples(raw):
    if set(raw) != {"parent_id", "base_id", "before", "records", "links"}:
        raise RunRefused("invalid sample plan")
    steps = []
    for record in raw["records"]:
        steps.append({"key": record["key"], "tool": "sample_create", "depends_on": [],
                      "arguments": record})
    for link in raw["links"]:
        steps.append({"key": link["key"], "tool": "sample_link",
                      "depends_on": [link["source"], *link["targets"]], "arguments": link})
    steps.append({"key": "snapshot", "tool": "nocodb_get_app_snapshot",
                  "depends_on": [step["key"] for step in steps], "arguments": {}})
    payload = {"spec": copy.deepcopy(raw), "steps": steps}
    return {**payload, "plan_hash": _hash(payload)}


class SampleStore(AppRunStore):
    compile = staticmethod(compile_samples)


def capture_samples(builder, parent):
    from .dynamic_app import DynamicAdapter

    adapter = DynamicAdapter(builder, parent["run_id"], parent["owner"])
    adapter.preflight(parent)
    if not {"createRecords", "linkRecords"} <= set(builder.client.whoami().get("grant", {}).get("tools", [])):
        raise RunRefused("sample write permissions missing")
    base_id = parent["steps"]["app"]["result"]["id"]
    snapshot = {}
    for table in parent["spec"]["design"]["tables"]:
        table_id = parent["steps"][f"table.{table['key']}"]["result"]["id"]
        schema = adapter.schema(base_id, table_id)
        response = builder.client.call_tool("queryRecords", {
            "baseId": base_id, "tableId": table_id, "pageSize": 100, "page": 1})
        if response.get("nestedNext") or response.get("page_info", {}).get("has_next_page"):
            raise RunRefused("incomplete record snapshot")
        snapshot[table["key"]] = {"schema": schema, "records": rows(response, "records")}
    return copy.deepcopy(snapshot)


def generate_samples(parent, before, count):
    records, links = [], []
    batch = uuid4().hex[:8]
    for table in parent["spec"]["design"]["tables"]:
        schema = before[table["key"]]["schema"]
        fields = {field["title"]: field for field in schema["fields"]}
        for index in range(count):
            record_key = f"row.{table['key']}.{index}"
            values = {}
            for field in table["fields"]:
                actual = fields[field["name"]]
                kind = field["type"]
                if kind == "relation":
                    targets = [f"row.{field['target_table']}.{index}"]
                    if field.get("cardinality") == "many_to_many" and count > 1:
                        targets.append(f"row.{field['target_table']}.{(index + 1) % count}")
                    links.append({"key": f"link.{table['key']}.{field['key']}.{index}",
                                  "table_id": schema["id"], "field_id": actual["id"],
                                  "name": field["name"], "source": record_key, "targets": targets})
                elif kind == "user":
                    if field["required"]:
                        raise RunRefused("required personnel cannot be simulated without real accounts")
                elif kind in {"text", "long_text"}:
                    values[actual["id"]] = f"模拟-{batch}-{table['name']}-{field['name']}-{index + 1}"
                elif kind == "number":
                    values[actual["id"]] = index + 1
                elif kind == "date":
                    values[actual["id"]] = date.today().isoformat()
                elif kind == "single_select":
                    values[actual["id"]] = field["options"][index % len(field["options"])]
            records.append({"key": record_key, "table_id": schema["id"],
                            "table_name": table["name"], "values": values,
                            "display": {fields_by_id["title"]: values[fields_by_id["id"]]
                                        for fields_by_id in schema["fields"]
                                        if fields_by_id["id"] in values}})
    baseline = {key: {"schema": table["schema"], "record_hashes": {
        str(record["id"]): _hash(record) for record in table["records"]}}
        for key, table in before.items()}
    return {"parent_id": parent["run_id"], "base_id": parent["steps"]["app"]["result"]["id"],
            "before": baseline, "records": records, "links": links}


class SampleService:
    def __init__(self, builder):
        self.builder = builder
        self.store = SampleStore(builder.store.root / "samples")

    def _latest(self, parent_id):
        return self.store.root / f"{UUID(parent_id)}.latest"

    def status(self, parent, run_id):
        run, _ = self.store._load(run_id, parent["owner"])
        if run["spec"]["parent_id"] != parent["run_id"]:
            raise RunRefused("sample parent mismatch")
        return {"run_id": run_id, "status": run["status"],
                "verification": run.get("verification"),
                "steps": {key: value["status"] for key, value in run["steps"].items()}}

    def preview(self, parent, count):
        if parent["status"] != "executed_unverified" or not parent.get("verification", {}).get("passed"):
            raise RunRefused("parent verification required")
        with self.store._lock(parent["run_id"]):
            latest = self._latest(parent["run_id"])
            if latest.exists():
                previous, _ = self.store._load(latest.read_text(), parent["owner"])
                if previous["status"] not in {"awaiting_confirmation", "rejected", "expired"} and not (
                    previous["status"] == "executed_unverified" and previous.get("verification", {}).get("passed")
                ):
                    raise RunRefused("sample batch already submitted; inspect its result")
            before = capture_samples(self.builder, parent)
            original = parent["steps"]["snapshot"]["result"]["snapshot"]["tables"]
            if any(table["schema"] != original[key]["schema"] for key, table in before.items()):
                raise RunRefused("application schema drifted since creation")
            if any(len(table["records"]) + count > 100 for table in before.values()):
                raise RunRefused("sample experiment exceeds bounded verification size")
            spec = generate_samples(parent, before, count)
            ticket = self.store.preview(spec, owner=parent["owner"], user_bindings={})
            latest.write_text(ticket["run_id"])
            return {**ticket, "status": "awaiting_confirmation"}

    def decide(self, parent, request, execute=True):
        run_id = str(request.run_id)
        with self.store._lock(parent["run_id"]):
            if self._latest(parent["run_id"]).read_text() != run_id:
                raise RunRefused("sample preview superseded")
            self.status(parent, run_id)
            if request.approved and not self.builder.writes_enabled:
                raise RunRefused("writes disabled")
            self.store.decide(run_id, owner=parent["owner"], token=request.token,
                              plan_hash=request.plan_hash, approved=request.approved)
        if request.approved and execute:
            self.execute(parent, run_id)
        return self.status(parent, run_id)

    def execute(self, parent, run_id):
        try:
            self._execute(parent, run_id)
        except Exception:  # noqa: BLE001 — unknown write outcome must stop replay
            with self.store._lock(run_id):
                run, _ = self.store._load(run_id, parent["owner"])
                if run["status"] in {"approved", "running", "paused"}:
                    run["status"] = "unknown"
                    self.store._save(run)

    def _execute(self, parent, run_id):
        with self.store._lock(parent["run_id"]):
            adapter = SampleAdapter(self, parent, run_id)
            while True:
                run = self.store.execute(run_id, owner=parent["owner"], adapter=adapter)
                if run["status"] != "paused":
                    break
            if run["status"] == "executed_unverified":
                run["verification"] = run["steps"]["snapshot"]["result"]["snapshot"]
                self.store._save(run)


class SampleAdapter:
    def __init__(self, service, parent, run_id):
        self.service, self.parent, self.run_id = service, parent, run_id
        self.writer = GuardedWriter(service.builder.client, AuditLog(service.store.root / "audit.jsonl"),
                                    allow_writes=service.builder.writes_enabled,
                                    allowed_writes=frozenset({"createRecords", "linkRecords"}))

    def execute(self, tool, arguments, operation_id):
        service, parent = self.service, self.parent
        run, plan = service.store._load(self.run_id, parent["owner"])
        step = next((step for step in plan["steps"] if operation_id ==
                     f"{self.run_id}:{plan['plan_hash']}:{step['key']}"), None)
        if not step or step["tool"] != tool or step["arguments"] != arguments or (
            not run["approved"] or run["status"] != "running" or
            run["steps"][step["key"]].get("operation_id") != operation_id or
            run["steps"][step["key"]]["status"] != "started"
        ):
            raise RunRefused("sample operation differs from approval")
        current = capture_samples(service.builder, parent)
        for key, table in current.items():
            if table["schema"] != run["spec"]["before"][key]["schema"]:
                raise RunRefused("schema changed")
            created_ids = {str(run["steps"][record["key"]]["result"]["id"])
                           for record in run["spec"]["records"]
                           if record["table_id"] == table["schema"]["id"] and
                           run["steps"].get(record["key"], {}).get("status") == "succeeded"}
            baseline = run["spec"]["before"][key]["record_hashes"]
            actual_baseline = {str(record["id"]): _hash(record) for record in table["records"]
                               if str(record["id"]) in baseline}
            if actual_baseline != baseline or any(
                str(record["id"]) not in created_ids and str(record["id"]) not in baseline
                for record in table["records"]
            ):
                raise RunRefused("unexpected records appeared")
        base_id = run["spec"]["base_id"]
        if tool == "sample_create":
            ticket = self.writer.preview("createRecords", {"baseId": base_id,
                "tableId": arguments["table_id"], "records": [{"fields": arguments["values"]}]})
            result = rows(self.writer.confirm(ticket.token), "records")
            if len(result) != 1:
                raise RunRefused("unexpected created record count")
            return {"status": "succeeded", "id": resource_id(result[0])}
        if tool == "sample_link":
            source_id = run["steps"][arguments["source"]]["result"]["id"]
            targets = [{"id": run["steps"][key]["result"]["id"]} for key in arguments["targets"]]
            ticket = self.writer.preview("linkRecords", {"baseId": base_id,
                "tableId": arguments["table_id"], "fieldId": arguments["field_id"],
                "records": [{"id": source_id, "links": targets}]})
            self.writer.confirm(ticket.token)
            return {"status": "succeeded", "id": source_id}
        if tool != "nocodb_get_app_snapshot":
            raise RunRefused("unsupported sample operation")
        checks = {}
        for key, table in current.items():
            baseline = run["spec"]["before"][key]["record_hashes"]
            checks[f"existing.{key}"] = {str(record["id"]): _hash(record)
                for record in table["records"] if str(record["id"]) in baseline} == baseline
        for record in run["spec"]["records"]:
            table = next(table for table in current.values() if table["schema"]["id"] == record["table_id"])
            record_id = run["steps"][record["key"]]["result"]["id"]
            matches = [row for row in table["records"] if str(row["id"]) == str(record_id)]
            actual = matches[0].get("fields", {}) if len(matches) == 1 else {}
            checks[record["key"]] = len(matches) == 1 and all(
                actual.get(name) == value for name, value in record["display"].items())
            for link in run["spec"]["links"]:
                if link["source"] == record["key"]:
                    linked = actual.get(link["name"], [])
                    if isinstance(linked, dict):
                        linked = [linked]
                    checks[link["key"]] = isinstance(linked, list) and {
                        str(item.get("id")) for item in linked if isinstance(item, dict)
                    } == {str(run["steps"][key]["result"]["id"]) for key in link["targets"]}
        return {"status": "succeeded", "snapshot": {"passed": all(checks.values()),
                "checks": checks, "failed": [key for key, passed in checks.items() if not passed]}}


def add_sample_routes(router, get_service):
    def service_parent(parent_id, access):
        builder = get_service()
        return SampleService(builder), builder._authorize(str(parent_id), access)

    async def guarded(function, *arguments):
        try:
            return await asyncio.to_thread(function, *arguments)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(409, "模拟数据操作未完成：请检查权限、数据或结构变化及已有任务状态；不要重复提交") from exc

    @router.post("/runs/{parent_id}/samples/preview")
    async def preview(parent_id: UUID, request: SampleRequest, x_app_access: str = Header(default="")):
        service, parent = service_parent(parent_id, x_app_access)
        return await guarded(service.preview, parent, request.count)

    @router.post("/runs/{parent_id}/samples/decision")
    async def decide(parent_id: UUID, request: DecisionRequest, x_app_access: str = Header(default="")):
        service, parent = service_parent(parent_id, x_app_access)
        result = await guarded(service.decide, parent, request, False)
        if request.approved:
            task = asyncio.create_task(asyncio.to_thread(service.execute, parent, str(request.run_id)))
            service.builder.tasks.add(task)
            task.add_done_callback(service.builder.tasks.discard)
        return result

    @router.get("/runs/{parent_id}/samples/{run_id}")
    async def status(parent_id: UUID, run_id: UUID, x_app_access: str = Header(default="")):
        service, parent = service_parent(parent_id, x_app_access)
        return await guarded(service.status, parent, str(run_id))
