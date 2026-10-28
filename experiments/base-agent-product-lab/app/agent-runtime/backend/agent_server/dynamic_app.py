"""Target-bound execution of sealed dynamic schemas; all writes require approval."""
from __future__ import annotations

import asyncio
import copy
import hashlib
import hmac
import json
import os
import secrets
import time
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException
from pydantic import Field

from .app_api import DecisionRequest
from .app_design import DesignSpec, Name, Strict, compile_design
from .app_execution import AppRunStore, RunRefused, _hash
from .app_mcp import resource_id, rows
from .nocodb import AuditLog, GuardedWriter

WRITES = frozenset({"createBase", "createTable", "createField", "setDisplayField"})
TYPES = {"text": "SingleLineText", "long_text": "LongText", "number": "Number", "date": "Date",
         "single_select": "SingleSelect", "user": "User", "relation": "LinkToAnotherRecord"}
RELATION_TYPES = {"many_to_one": "mo", "one_to_many": "om", "many_to_many": "mm"}


class FrozenSpec(Strict):
    design: DesignSpec
    target_space_id: str = Field(min_length=1, max_length=120)
    source_design_hash: str = Field(pattern=r"^[a-f0-9]{64}$")


class FreezeRequest(Strict):
    session_id: UUID = Field(strict=False)
    spec: DesignSpec
    design_proof: str = Field(pattern=r"^[a-f0-9]{64}$")
    design_expires_at: int
    app_name: Name


def compile_execution(raw):
    frozen = FrozenSpec.model_validate(raw)
    source = compile_design(frozen.design)
    steps = []
    ref = lambda key: {"step_ref": key, "result_key": "id"}
    for s in source["steps"]:
        a = s["arguments"]
        if s["operation"] == "create_app":
            tool, args = "dynamic_create_app", {"workspaceId": frozen.target_space_id, "title": a["name"]}
        elif s["operation"] == "create_table":
            tool, args = "dynamic_create_table", {**a, "base_id": ref("app")}
        elif s["operation"] == "create_relation":
            tool, args = "dynamic_create_relation", {"base_id": ref("app"),
                "table_id": ref(f"table.{a['source_table_key']}"), "title": a["name"],
                "target_table_id": ref(f"table.{a['target_table_key']}"),
                "cardinality": a["cardinality"]}
        else:
            tool, args = "nocodb_get_app_snapshot", {"base_id": ref("app")}
        steps.append({"key": s["key"], "tool": tool, "arguments": args, "depends_on": s["depends_on"]})
    payload = {"spec": frozen.model_dump(), "steps": steps}
    return {**payload, "plan_hash": _hash(payload), "limitations": [
        "仅新建隔离应用，不写入记录、不创建视图", "必填、唯一性、数值范围不由平台保证",
        "支持多对一、一对多和多对多关联；平台可能附加系统字段和反向关联", "失败停止，不自动删除回滚；未知结果禁止盲目重试"]}


class DynamicStore(AppRunStore):
    compile = staticmethod(compile_execution)


class DynamicService:
    def __init__(self, settings, root, client, *, writes_enabled=False):
        self.settings, self.client, self.writes_enabled = settings, client, writes_enabled
        self.store = DynamicStore(root)
        key_path = root / "design-proof.key"
        try:
            fd = os.open(key_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            pass
        else:
            with os.fdopen(fd, "wb") as handle:
                handle.write(secrets.token_bytes(32))
                handle.flush()
                os.fsync(handle.fileno())
        self.key = key_path.read_bytes()
        if len(self.key) != 32:
            raise ValueError("invalid local proof key")
        self.tasks = set()
        self.preview_lock = asyncio.Lock()

    def _signature(self, spec, expires):
        payload = json.dumps({"spec_hash": _hash(DesignSpec.model_validate(spec).model_dump()),
                              "expires": expires}, sort_keys=True).encode()
        return hmac.new(self.key, payload, hashlib.sha256).hexdigest()

    def seal(self, spec):
        expires = int(time.time()) + 1800
        return {"design_proof": self._signature(spec, expires), "design_expires_at": expires}

    def config(self):
        return {"configured": self.client is not None, "writes_enabled": self.writes_enabled}

    def _latest(self, session):
        return self.store.root / f"session-{UUID(str(session))}.latest"

    def _authorize(self, run_id, access):
        path = self.store._path(run_id)
        if not path.exists():
            raise HTTPException(404, "动态任务不存在")
        raw = json.loads(path.read_text())
        if not hmac.compare_digest(raw.get("access_hash", ""), hashlib.sha256(access.encode()).hexdigest()):
            raise HTTPException(403, "任务访问凭证不正确")
        run, _ = self.store._load(run_id, raw["owner"])
        if self._latest(run["session_id"]).read_text() != run_id:
            raise HTTPException(409, "已有新冻结方案，请使用最新版本")
        return run

    async def preview(self, request):
        if self.client is None:
            raise HTTPException(503, "尚未配置NocoDB连接")
        original = request.spec.model_dump()
        if time.time() >= request.design_expires_at or not hmac.compare_digest(
            self._signature(original, request.design_expires_at), request.design_proof
        ):
            raise HTTPException(409, "模型方案已过期或结构已变化，请重新生成")
        async with self.preview_lock:
            latest = self._latest(request.session_id)
            if latest.exists():
                old = json.loads(self.store._path(latest.read_text()).read_text())
                if old["status"] in {"approved", "running", "paused", "unknown"}:
                    raise HTTPException(409, "上一任务未完成或结果未知，请先核查")
            identity = await asyncio.to_thread(self.client.whoami)
            if not WRITES <= set(identity.get("grant", {}).get("tools", [])):
                raise HTTPException(403, "当前凭据缺少动态创建所需权限")
            owner = identity["user"]["id"]
            spaces = rows(await asyncio.to_thread(self.client.call_tool, "listWorkspaces", {}))
            if len(spaces) != 1:
                raise HTTPException(409, "当前入口要求恰好一个可见工作空间")
            name = request.app_name.strip()
            if not name:
                raise HTTPException(422, "应用名称不能为空")
            bases = rows(await asyncio.to_thread(self.client.call_tool, "listBases", {"workspaceId": spaces[0]["id"]}))
            if any(b["title"].strip().casefold() == name.casefold() for b in bases):
                raise HTTPException(409, "同名应用已存在，请使用新的实验名称")
            design = copy.deepcopy(original)
            design["app_name"] = name
            ticket = self.store.preview({"design": design, "target_space_id": spaces[0]["id"],
                "source_design_hash": _hash(original)}, owner=owner, user_bindings={})
            run, _ = self.store._load(ticket["run_id"], owner)
            access = secrets.token_urlsafe(32)
            run.update(session_id=str(request.session_id), access_hash=hashlib.sha256(access.encode()).hexdigest())
            self.store._save(run)
            latest.write_text(run["run_id"])
            return {**ticket, "access_token": access, "status": "awaiting_confirmation"}

    def status(self, run_id, access):
        run = self._authorize(run_id, access)
        return {"run_id": run_id, "status": run["status"], "verification": run.get("verification"),
                "base_id": run["steps"].get("app", {}).get("result", {}).get("id"),
                "steps": {k: {"status": v["status"]} for k, v in run["steps"].items()}}

    async def decide(self, request, access):
        run = self._authorize(str(request.run_id), access)
        if request.approved and not self.writes_enabled:
            raise HTTPException(403, "写入开关已关闭")
        self.store.decide(run["run_id"], owner=run["owner"], token=request.token,
                          plan_hash=request.plan_hash, approved=request.approved)
        if request.approved:
            task = asyncio.create_task(asyncio.to_thread(self._execute, run["run_id"], run["owner"]))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
        return self.status(run["run_id"], access)

    def _execute(self, run_id, owner):
        try:
            run, _ = self.store._load(run_id, owner)
            name_scope = run["spec"]["target_space_id"] + "/" + run["spec"]["design"]["app_name"].casefold()
            scope_lock = str(UUID(hashlib.sha256(name_scope.encode()).hexdigest()[:32]))
            with self.store._lock(scope_lock):
                adapter = DynamicAdapter(self, run_id, owner)
                for _ in range(8):  # 48-field scope fits at most 50 domain steps
                    run = self.store.execute(run_id, owner=owner, adapter=adapter)
                    if run["status"] != "paused":
                        break
                if run["status"] == "executed_unverified":
                    run["verification"] = verify_dynamic(run)
                    self.store._save(run)
        except Exception:  # noqa: BLE001 — safe stop, no raw upstream errors or replay
            try:
                with self.store._lock(run_id):
                    run, _ = self.store._load(run_id, owner)
                    if run["status"] in {"approved", "running", "paused"}:
                        run["status"] = "unknown"
                        self.store._save(run)
            except (OSError, ValueError, KeyError):
                pass


def field_payload(field):
    payload = {"title": field["name"], "type": TYPES[field["type"]]}
    if field["type"] == "single_select":
        payload["options"] = {"choices": [{"title": v} for v in field["options"]]}
    elif field["type"] == "user":
        payload["options"] = {"allow_multiple_users": field["multiple"]}
    elif field["type"] == "date":
        payload["options"] = {"date_format": "YYYY-MM-DD"}
    return payload


class DynamicAdapter:
    def __init__(self, service, run_id, owner):
        self.service, self.store, self.run_id, self.owner = service, service.store, run_id, owner
        self.client = service.client
        self.writer = GuardedWriter(self.client, AuditLog(self.store.root / "audit.jsonl"),
            allow_writes=service.writes_enabled, allowed_writes=WRITES)

    def preflight(self, run):
        identity = self.client.whoami()
        if identity.get("user", {}).get("id") != self.owner or not WRITES <= set(identity.get("grant", {}).get("tools", [])):
            raise RunRefused("identity or grants changed")
        space = run["spec"]["target_space_id"]
        base_id = run["steps"].get("app", {}).get("result", {}).get("id")
        if not base_id:
            if space not in {w["id"] for w in rows(self.client.call_tool("listWorkspaces", {}))}:
                raise RunRefused("workspace no longer accessible")
            return
        base = self.client.call_tool("getBase", {"baseId": base_id})
        members = self.client.call_tool("listBaseMembers", {"baseId": base_id})
        actor = next((m for m in members.get("users", []) if m["id"] == self.owner), {})
        if base.get("id") != base_id or base.get("workspace_id") != space or (
            base.get("title") != run["spec"]["design"]["app_name"]
        ) or actor.get("base_role") not in {"owner", "creator", "editor"}:
            raise RunRefused("base scope or write role changed")

    def write(self, tool, args):
        ticket = self.writer.preview(tool, args)
        return self.writer.confirm(ticket.token)

    def schema(self, base_id, table_id):
        schema = self.client.call_tool("getTableSchema", {"baseId": base_id, "tableId": table_id})
        if schema.get("id") != table_id or schema.get("base_id") != base_id:
            raise RunRefused("table scope mismatch")
        return schema

    def execute(self, tool, arguments, operation_id):
        run, plan = self.store._load(self.run_id, self.owner)
        step = next((s for s in plan["steps"] if operation_id ==
                     f"{self.run_id}:{plan['plan_hash']}:{s['key']}"), None)
        if not step or not run["approved"] or run["status"] != "running" or step["tool"] != tool or (
            self.store._resolve(step["arguments"], run) != arguments
        ) or run["steps"].get(step["key"], {}).get("status") != "started" or (
            run["steps"][step["key"]].get("operation_id") != operation_id
        ):
            raise RunRefused("operation differs from active approval")
        self.preflight(run)
        a = arguments
        if tool == "dynamic_create_app":
            bases = rows(self.client.call_tool("listBases", {"workspaceId": a["workspaceId"]}))
            if any(b["title"].strip().casefold() == a["title"].strip().casefold() for b in bases):
                raise RunRefused("same-name base exists; do not duplicate")
            result = self.write("createBase", {**a, "idempotency_key": operation_id,
                "description": "动态Agent建模实验；无业务记录"})
            return {"status": "succeeded", "id": resource_id(result)}
        base_id = run["steps"]["app"]["result"]["id"]
        if a["base_id"] != base_id:
            raise RunRefused("base argument changed")
        if tool == "dynamic_create_table":
            if any(t["title"] == a["name"] for t in rows(self.client.call_tool("getTablesList", {"baseId": base_id}))):
                raise RunRefused("table already exists")
            result = self.write("createTable", {"baseId": base_id, "title": a["name"],
                "fields": [field_payload(f) for f in a["fields"]]})
            table_id = resource_id(result)
            schema = self.schema(base_id, table_id)
            name = next(f["name"] for f in a["fields"] if f["key"] == a["display_field_key"])
            matches = [f for f in schema["fields"] if f["title"] == name]
            if len(matches) != 1:
                raise RunRefused("display field is missing or ambiguous")
            self.write("setDisplayField", {"baseId": base_id, "fieldId": resource_id(matches[0])})
            return {"status": "succeeded", "id": table_id}
        if tool == "dynamic_create_relation":
            self.schema(base_id, a["target_table_id"])
            schema = self.schema(base_id, a["table_id"])
            if any(f["title"] == a["title"] for f in schema["fields"]):
                raise RunRefused("relation already exists")
            result = self.write("createField", {"baseId": base_id, "tableId": a["table_id"],
                "field": {"title": a["title"], "type": "LinkToAnotherRecord",
                    "options": {"relation_type": RELATION_TYPES[a["cardinality"]],
                                "related_table_id": a["target_table_id"]}}})
            return {"status": "succeeded", "id": resource_id(result)}
        if tool == "nocodb_get_app_snapshot":
            snapshot = {"base": self.client.call_tool("getBase", {"baseId": base_id}),
                "table_list": rows(self.client.call_tool("getTablesList", {"baseId": base_id})), "tables": {}}
            for t in run["spec"]["design"]["tables"]:
                table_id = run["steps"][f"table.{t['key']}"]["result"]["id"]
                snapshot["tables"][t["key"]] = {"schema": self.schema(base_id, table_id),
                    "records": self.client.call_tool("queryRecords", {"baseId": base_id,
                        "tableId": table_id, "pageSize": 1, "page": 1})}
            return {"status": "succeeded", "snapshot": snapshot}
        raise RunRefused("unsupported operation")


def verify_dynamic(run):
    try:
        spec = run["spec"]
        design = spec["design"]
        snapshot = run["steps"]["snapshot"]["result"]["snapshot"]
        base_id = run["steps"]["app"]["result"]["id"]
        checks = {"base": snapshot["base"]["id"] == base_id and snapshot["base"]["workspace_id"] == spec["target_space_id"]
                  and snapshot["base"]["title"] == design["app_name"],
                  "table_set": {t["id"] for t in snapshot["table_list"]} == {
                      run["steps"][f"table.{t['key']}"]["result"]["id"] for t in design["tables"]}}
        extras = {}
        for t in design["tables"]:
            key = t["key"]
            actual = snapshot["tables"][key]
            schema = actual["schema"]
            fields = {f["title"]: f for f in schema["fields"]}
            checks[f"{key}.identity"] = schema["id"] == run["steps"][f"table.{key}"]["result"]["id"] and schema["base_id"] == base_id and schema["title"] == t["name"]
            for f in t["fields"]:
                a = fields.get(f["name"], {})
                checks[f"{key}.{f['key']}.type"] = a.get("type") == TYPES[f["type"]] and sum(x["title"] == f["name"] for x in schema["fields"]) == 1
                options = a.get("options", {})
                if f["type"] == "single_select":
                    checks[f"{key}.{f['key']}.options"] = [x["title"] for x in options.get("choices", [])] == f["options"]
                elif f["type"] == "relation":
                    checks[f"{key}.{f['key']}.relation"] = options.get("relation_type") == RELATION_TYPES[f["cardinality"]] and options.get("related_table_id") == run["steps"][f"table.{f['target_table']}"]["result"]["id"]
                elif f["type"] == "user":
                    checks[f"{key}.{f['key']}.multiple_users"] = options.get("allow_multiple_users") is f["multiple"]
                if f["key"] == t["display_field_key"]:
                    checks[f"{key}.display_field"] = schema.get("display_field_id") == a.get("id") and bool(a.get("id"))
            response = actual["records"]
            checks[f"{key}.empty_records"] = not rows(response, "records") and not response.get("nestedNext") and not response.get("page_info", {}).get("has_next_page", False)
            expected = {f["name"] for f in t["fields"]}
            extras[key] = [f["title"] for f in schema["fields"] if f["title"] not in expected]
        return {"passed": all(checks.values()), "checks": checks,
                "failed": [k for k, passed in checks.items() if not passed], "additional_platform_fields": extras}
    except (KeyError, TypeError, ValueError, AttributeError):
        return {"passed": False, "checks": {"snapshot_format": False}, "failed": ["snapshot_format"]}


def create_dynamic_router(get_service):
    from .sample_data import add_sample_routes

    router = APIRouter(prefix="/api/apps/dynamic")
    add_sample_routes(router, get_service)

    @router.get("/config")
    def config():
        return get_service().config()

    @router.post("/preview")
    async def preview(request: FreezeRequest):
        try:
            return await get_service().preview(request)
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(502, "冻结方案或连接检查失败，未执行写入") from exc

    @router.post("/decision")
    async def decide(request: DecisionRequest, x_app_access: str = Header(default="")):
        try:
            return await get_service().decide(request, x_app_access)
        except HTTPException:
            raise
        except (ValueError, KeyError, OSError) as exc:
            raise HTTPException(409, "确认已过期、已使用或与方案不符，未重复执行") from exc

    @router.get("/runs/{run_id}")
    def status(run_id: UUID, x_app_access: str = Header(default="")):
        try:
            return get_service().status(str(run_id), x_app_access)
        except HTTPException:
            raise
        except (ValueError, KeyError, OSError) as exc:
            raise HTTPException(409, "任务状态无法读取，请保留任务ID核查") from exc

    return router
