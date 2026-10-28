"""Bounded second-turn mutation. Never accepts a caller-selected Base/table ID."""
from __future__ import annotations

import asyncio
import copy
import hashlib
import hmac
import json
import secrets
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .app_execution import AppRunStore, RunRefused, _hash
from .app_mcp import APP_WRITES, MCPAppAdapter, resource_id, rows
from .nocodb import AuditLog, GuardedWriter


class ChangeIntent(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    action: Literal["add_field"]
    table_key: Literal["defects"]
    name: Literal["修复说明"]
    type: Literal["long_text"]


class ChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    request: str = Field(min_length=1, max_length=1000)


def compile_change(raw):
    if set(raw) != {"parent_run_id", "base_id", "table_id", "app_name", "table_name",
                    "before", "change"}:
        raise RunRefused("unexpected change specification")
    UUID(raw["parent_run_id"])
    ChangeIntent.model_validate(raw["change"])
    if raw["before"]["tables"]["defects"]["id"] != raw["table_id"] or (
        raw["before"]["base_id"] != raw["base_id"]
    ):
        raise RunRefused("inconsistent target snapshot")
    spec = copy.deepcopy(raw)
    return {"spec": spec, "plan_hash": _hash(spec), "steps": [
        {"key": "add_field", "tool": "nocodb_add_optional_field", "depends_on": [],
         "arguments": {"baseId": raw["base_id"], "tableId": raw["table_id"],
                       "field": {"title": "修复说明", "type": "LongText"}}},
        {"key": "snapshot", "tool": "nocodb_get_app_snapshot", "depends_on": ["add_field"],
         "arguments": {"base_id": raw["base_id"]}}]}


class ChangeRunStore(AppRunStore):
    compile = staticmethod(compile_change)


def capture(parent, client):
    """Read only the trusted parent run's two tables and its known view."""
    base_id = parent["steps"]["app"]["result"]["id"]
    snapshot = {"base_id": base_id, "tables": {}}
    for key in ("requirements", "defects"):
        table_id = parent["steps"][key]["result"]["id"]
        schema = client.call_tool("getTableSchema", {"baseId": base_id, "tableId": table_id})
        if schema.get("id") != table_id or schema.get("base_id") != base_id:
            raise RunRefused("table scope changed")
        response = client.call_tool("queryRecords", {
            "baseId": base_id, "tableId": table_id, "pageSize": 100, "page": 1})
        records = rows(response, "records")
        if response.get("nestedNext") or response.get("page_info", {}).get("has_next_page") or (
            len(records) > 20
        ):
            raise RunRefused("snapshot is incomplete or exceeds local experiment scope")
        business_names = {f["name"] for t in parent["spec"]["tables"] if t["key"] == key
                          for f in t["fields"]}
        snapshot["tables"][key] = {
            "id": table_id, "title": schema["title"],
            "fields": sorted([{k: f.get(k) for k in ("id", "title", "type", "options")}
                              for f in schema["fields"]], key=lambda f: str(f["id"])),
            "records": sorted([{"id": r["id"], "fields": {
                name: r["fields"].get(name) for name in sorted(business_names)}}
                for r in records], key=lambda r: str(r["id"]))}
    view_id = parent["steps"]["view"]["result"]["id"]
    view = client.call_tool("getView", {"baseId": base_id, "viewId": view_id})
    if view.get("id") != view_id or view.get("table_id") != snapshot["tables"]["defects"]["id"]:
        raise RunRefused("view scope changed")
    snapshot["view"] = {k: view.get(k) for k in
                        ("id", "table_id", "title", "type", "filters", "sorts", "fields")}
    result = client.call_tool("queryRecords", {"baseId": base_id,
        "tableId": snapshot["tables"]["defects"]["id"], "viewId": view_id,
        "pageSize": 100, "page": 1})
    if result.get("nestedNext") or result.get("page_info", {}).get("has_next_page"):
        raise RunRefused("view snapshot truncated")
    snapshot["view_record_ids"] = sorted([r["id"] for r in rows(result, "records")], key=str)
    return copy.deepcopy(snapshot)


def verify_change(spec, after, added_id):
    before = spec["before"]
    fields = after["tables"]["defects"]["fields"]
    added = [f for f in fields if f["id"] == added_id]
    projected = copy.deepcopy(after)
    projected["tables"]["defects"]["fields"] = [f for f in fields if f["id"] != added_id]
    # NocoDB may auto-add the new field to view column configuration.
    if isinstance(projected["view"]["fields"], list):
        projected["view"]["fields"] = [f for f in projected["view"]["fields"]
                                         if f.get("field_id") != added_id]
    checks = {
        "target_unchanged": after["base_id"] == spec["base_id"],
        "new_field_type": len(added) == 1 and added[0]["title"] == "修复说明"
                          and added[0]["type"] == "LongText",
        "requirements_unchanged": projected["tables"]["requirements"] == before["tables"]["requirements"],
        "old_defect_fields_unchanged": projected["tables"]["defects"]["fields"] == before["tables"]["defects"]["fields"],
        "old_defect_records_and_links_unchanged": projected["tables"]["defects"]["records"] == before["tables"]["defects"]["records"],
        "view_unchanged": projected["view"] == before["view"],
        "view_membership_unchanged": projected["view_record_ids"] == before["view_record_ids"],
        "defect_identity_unchanged": projected["tables"]["defects"]["id"] == before["tables"]["defects"]["id"]
                                    and projected["tables"]["defects"]["title"] == before["tables"]["defects"]["title"],
    }
    return {"passed": all(checks.values()), "checks": checks,
            "failed": [k for k, passed in checks.items() if not passed]}


class ChangeService:
    def __init__(self, builder):
        self.builder = builder
        self.store = ChangeRunStore(builder.store.root / "changes")
        self.lock = asyncio.Lock()

    def _latest(self, parent_id):
        return self.store.root / f"parent-{UUID(parent_id)}.latest"

    def _authorize(self, run_id, access):
        path = self.store._path(run_id)
        if not path.exists():
            raise HTTPException(404, "变更任务不存在")
        raw = json.loads(path.read_text())
        if not hmac.compare_digest(raw.get("access_hash", ""), hashlib.sha256(access.encode()).hexdigest()):
            raise HTTPException(403, "变更访问凭证不正确")
        run, _ = self.store._load(run_id, raw["owner"])
        if self._latest(run["spec"]["parent_run_id"]).read_text() != run_id:
            raise HTTPException(409, "已有新变更方案，请使用最新预览")
        return run

    def _parent_adapter(self, parent):
        builder = self.builder
        writer = GuardedWriter(builder.client, AuditLog(self.store.root / "audit.jsonl"),
                               allow_writes=builder.writes_enabled, allowed_writes=APP_WRITES)
        return MCPAppAdapter(builder.store, parent["run_id"], parent["owner"], writer)

    async def preview(self, parent_id, request, access):
        parent = self.builder._authorize(parent_id, access)
        if parent["status"] != "executed_unverified" or not parent.get("verification", {}).get("passed"):
            raise HTTPException(409, "仅允许修改已完成并核验通过的应用")
        if self.builder.client is None or self.builder.settings.mode != "live":
            raise HTTPException(503, "需要真实模型和MCP配置")
        if not request.request.strip():
            raise HTTPException(422, "修改需求不能为空")
        async with self.lock:
            latest = self._latest(parent_id)
            if latest.exists():
                prior = json.loads(self.store._path(latest.read_text()).read_text())
                if prior["status"] in {"approved", "running", "unknown", "paused"}:
                    raise HTTPException(409, "上一变更尚未完成或结果未知，请先核查")
            await asyncio.to_thread(self._parent_adapter(parent).preflight)
            before = await asyncio.to_thread(capture, parent, self.builder.client)
            if any(f["title"] == "修复说明" for f in before["tables"]["defects"]["fields"]):
                raise HTTPException(409, "修复说明字段已存在，不重复新增")
            async with asyncio.timeout(35):
                result = await self.builder.model.complete_json([
                    {"role": "system", "content":
                     '只解析修改需求，不执行。仅支持给缺陷表新增可空“修复说明”长文本字段。'
                     '用户明确请求该修改则只输出JSON：{"action":"add_field","table_key":"defects",'
                     '"name":"修复说明","type":"long_text"}。其他需求或同时要求别的修改，'
                     '只输出{"clarification":"当前仅支持新增修复说明长文本字段，请确认范围"}。'
                     '当前缺陷表字段：' + json.dumps([
                         {"name": f["title"], "type": f["type"]}
                         for f in before["tables"]["defects"]["fields"]], ensure_ascii=False)},
                    {"role": "user", "content": request.request}], max_tokens=512)
            parsed = json.loads(result)
            if isinstance(parsed, dict) and set(parsed) == {"clarification"}:
                return {"status": "needs_clarification", "question": "当前仅支持新增修复说明长文本字段，请确认范围"}
            change = ChangeIntent.model_validate(parsed).model_dump()
            spec = {"parent_run_id": parent_id, "base_id": before["base_id"],
                    "table_id": before["tables"]["defects"]["id"],
                    "app_name": parent["spec"]["app_name"],
                    "table_name": before["tables"]["defects"]["title"], "before": before, "change": change}
            ticket = self.store.preview(spec, owner=parent["owner"], user_bindings={})
            run, _ = self.store._load(ticket["run_id"], parent["owner"])
            token = secrets.token_urlsafe(32)
            run["access_hash"] = hashlib.sha256(token.encode()).hexdigest()
            self.store._save(run)
            latest.write_text(run["run_id"])
            ticket["plan"] = {"app_name": spec["app_name"], "table_name": spec["table_name"],
                "base_id": spec["base_id"], "table_id": spec["table_id"], "added_field": change,
                "before_field_count": len(before["tables"]["defects"]["fields"]),
                "preserve": "原字段、记录值、单需求关联、待处理视图保持不变；不填充旧记录"}
            return {**ticket, "access_token": token, "status": "awaiting_confirmation"}

    def status(self, run_id, access):
        run = self._authorize(run_id, access)
        return {"run_id": run_id, "status": run["status"], "verification": run.get("verification"),
                "steps": {k: {"status": v["status"]} for k, v in run["steps"].items()},
                "base_id": run["spec"]["base_id"]}

    async def decide(self, request, access):
        run = self._authorize(str(request.run_id), access)
        if request.approved and not self.builder.writes_enabled:
            raise HTTPException(403, "写入已关闭")
        self.store.decide(run["run_id"], owner=run["owner"], token=request.token,
                          plan_hash=request.plan_hash, approved=request.approved)
        if request.approved:
            task = asyncio.create_task(asyncio.to_thread(self._execute, run["run_id"], run["owner"]))
            self.builder.tasks.add(task)
            task.add_done_callback(self.builder.tasks.discard)
        return self.status(run["run_id"], access)

    def _execute(self, run_id, owner):
        with self.store._lock(run_id):
            run, _ = self.store._load(run_id, owner)
            if run["status"] != "approved":
                return
            parent, _ = self.builder.store._load(run["spec"]["parent_run_id"], owner)
            # One Base at a time within this local service. External edits cannot be locked.
            base_lock_id = str(UUID(hashlib.sha256(run["spec"]["base_id"].encode()).hexdigest()[:32]))
            try:
                with self.store._lock(base_lock_id):
                    self._parent_adapter(parent).preflight()
                    if capture(parent, self.builder.client) != run["spec"]["before"]:
                        run["status"] = "blocked_drift"
                        self.store._save(run)
                        return
            except Exception:  # noqa: BLE001 — before any mutation, safely block
                run["status"] = "blocked_preflight"
                self.store._save(run)
                return
        # The adapter reacquires the Base lock during the complete write+readback execution.
        adapter = ChangeAdapter(self, parent, run_id, owner, base_lock_id)
        try:
            result = self.store.execute(run_id, owner=owner, adapter=adapter)
            if result["status"] == "executed_unverified":
                result["verification"] = verify_change(result["spec"],
                    result["steps"]["snapshot"]["result"]["snapshot"],
                    result["steps"]["add_field"]["result"]["id"])
                self.store._save(result)
        finally:
            adapter.close()


class ChangeAdapter:
    def __init__(self, service, parent, run_id, owner, base_lock_id):
        self.service, self.parent, self.run_id, self.owner = service, parent, run_id, owner
        self.base_lock_id, self.lock = base_lock_id, None

    def close(self):
        if self.lock:
            self.lock.close()

    def execute(self, tool, arguments, operation_id):
        store, client = self.service.store, self.service.builder.client
        run, plan = store._load(self.run_id, self.owner)
        step = next((s for s in plan["steps"] if operation_id ==
                     f"{self.run_id}:{plan['plan_hash']}:{s['key']}"), None)
        if not step or not run["approved"] or run["status"] != "running" or (
            step["tool"] != tool or step["arguments"] != arguments
        ) or run["steps"].get(step["key"], {}).get("status") != "started" or (
            run["steps"][step["key"]].get("operation_id") != operation_id
        ):
            raise RunRefused("mutation differs from approved operation")
        if not self.lock:
            self.lock = store._lock(self.base_lock_id)
        self.service._parent_adapter(self.parent).preflight()
        if tool == "nocodb_add_optional_field":
            if capture(self.parent, client) != run["spec"]["before"]:
                raise RunRefused("target drifted since preview")
            writer = GuardedWriter(client, AuditLog(store.root / "audit.jsonl"),
                allow_writes=self.service.builder.writes_enabled, allowed_writes=frozenset({"createField"}))
            ticket = writer.preview("createField", arguments)
            created = writer.confirm(ticket.token)
            return {"status": "succeeded", "id": resource_id(created)}
        if tool == "nocodb_get_app_snapshot":
            return {"status": "succeeded", "snapshot": capture(self.parent, client)}
        raise RunRefused("unsupported mutation tool")
