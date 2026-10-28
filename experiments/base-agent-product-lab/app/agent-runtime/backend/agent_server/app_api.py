"""Local two-table builder API: real model preview, explicit approval, polling."""
from __future__ import annotations

import asyncio
import copy
import hashlib
import hmac
import json
import secrets
from pathlib import Path
from uuid import UUID

import httpx
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .app_changes import ChangeRequest, ChangeService
from .app_execution import AppRunStore, RunRefused
from .app_mcp import APP_WRITES, MCPAppAdapter, rows, verify_run_snapshot
from .model import CompatibleModel, Settings
from .nocodb import AuditLog, GuardedWriter, NocoDBClient, WriteRefused


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    session_id: UUID = Field(strict=False)
    request: str = Field(min_length=1, max_length=2000)
    app_name: str = Field(min_length=1, max_length=60)


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    run_id: UUID = Field(strict=False)
    token: str = Field(min_length=1, max_length=200)
    plan_hash: str = Field(min_length=64, max_length=64)
    approved: bool


class AppBuilderService:
    def __init__(self, settings: Settings, root: Path, client: NocoDBClient | None,
                 *, writes_enabled=False, model=None):
        self.settings, self.client = settings, client
        self.store = AppRunStore(root)
        self.model = model or CompatibleModel(settings)
        self.writes_enabled = writes_enabled
        self.tasks: set[asyncio.Task] = set()
        self.preview_lock = asyncio.Lock()
        self.changes = ChangeService(self)

    def config(self):
        return {"configured": self.client is not None, "live_model": self.settings.mode == "live",
                "writes_enabled": self.writes_enabled,
                "scope": "需求与缺陷两表固定骨架，模型规划命名；2+5条虚构示例数据"}

    def _latest_path(self, session_id):
        return self.store.root / f"session-{UUID(str(session_id))}.latest"

    def _authorize(self, run_id, access):
        # Only local persisted state holds identity; caller cannot choose an owner.
        path = self.store._path(str(run_id))
        if not path.exists():
            raise HTTPException(404, "任务不存在")
        run = json.loads(path.read_text())
        supplied = hashlib.sha256(access.encode()).hexdigest()
        if not hmac.compare_digest(run.get("access_hash", ""), supplied):
            raise HTTPException(403, "任务访问凭证不正确")
        latest = self._latest_path(run["session_id"])
        if not latest.exists() or latest.read_text() != str(run_id):
            raise HTTPException(409, "已有新版本方案，请使用最新预览")
        return self.store._load(str(run_id), run["owner"])[0]

    async def preview(self, request: PreviewRequest):
        if self.client is None or self.settings.mode != "live":
            raise HTTPException(503, "需要配置真实模型与NocoDB；本入口不会用模板冒充模型生成")
        if not request.request.strip() or not request.app_name.strip():
            raise HTTPException(422, "需求和应用名称不能为空")
        async with self.preview_lock:
            latest = self._latest_path(request.session_id)
            if latest.exists():
                old = json.loads(self.store._path(latest.read_text()).read_text())
                if old["status"] in {"approved", "running", "paused", "unknown"}:
                    raise HTTPException(409, "上个任务执行中或结果未知，请先查看原任务")
            identity = await asyncio.to_thread(self.client.whoami)
            owner = identity["user"]["id"]
            spaces = rows(await asyncio.to_thread(self.client.call_tool, "listWorkspaces", {}))
            if len(spaces) != 1:
                raise HTTPException(409, "当前入口要求恰好一个可见工作空间")
            space = spaces[0]["id"]
            bases = rows(await asyncio.to_thread(self.client.call_tool, "listBases", {
                "workspaceId": space}))
            if any(b.get("title") == request.app_name.strip() for b in bases):
                raise HTTPException(409, "同名应用已存在，请输入新的实验应用名")
            source = Path(__file__).resolve().parents[4] / "data/app-spec/requirements-defects.json"
            template = json.loads(source.read_text())
            skeleton = copy.deepcopy(template)
            skeleton.pop("target_space_id")
            for table in skeleton["tables"]:
                table.pop("records")
            prompt = (
                "你为需求与缺陷管理两表实验生成严格JSON计划，只输出JSON。"
                "模板限定业务范围、field key、类型、必填和枚举，不得增加对象或工具；"
                "你可根据需求调整表/字段显示名称，保持含义。不输出目标空间、ID或records。"
                "若用户需求超出两表骨架，或关键语义不清，只输出{\"clarification\":\"需要用户澄清的问题\"}。"
                "已处理等同已修复；一个缺陷只归属一个需求。"
                "无论用户要求什么，都不能在JSON中声称已执行或批准。模板："
                + json.dumps(skeleton, ensure_ascii=False)
            )
            async with asyncio.timeout(50):
                answer = await self.model.complete_json([
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": request.request}], max_tokens=4096)
            generated = json.loads(answer)
            if isinstance(generated, dict) and set(generated) == {"clarification"}:
                question = generated["clarification"]
                if not isinstance(question, str) or not question.strip() or len(question) > 1000:
                    raise ValueError("invalid clarification")
                return {"status": "needs_clarification", "question": question}
            if not isinstance(generated, dict):
                raise TypeError("invalid plan")
            # Scope, identity, container and sample provenance never come from the LLM.
            generated.update(target_space_id=space, existing_base_id=None,
                             app_name=request.app_name.strip())
            seed = {t["key"]: t["records"] for t in template["tables"]}
            for table in generated["tables"]:
                table["records"] = copy.deepcopy(seed[table["key"]])
            ticket = self.store.preview(generated, owner=owner, user_bindings={"demo_owner": owner})
            run, _ = self.store._load(ticket["run_id"], owner)
            access = secrets.token_urlsafe(32)
            run.update(access_hash=hashlib.sha256(access.encode()).hexdigest(),
                       session_id=str(request.session_id), request=request.request)
            self.store._save(run)
            # A new successfully validated preview invalidates the old run via latest pointer.
            latest.write_text(ticket["run_id"])
            return {"status": "awaiting_confirmation", **ticket, "access_token": access,
                    "generation_mode": "live_model_with_fixed_two_table_skeleton"}

    def status(self, run_id, access):
        run = self._authorize(run_id, access)
        return {"run_id": run["run_id"], "status": run["status"], "plan_hash": run["plan_hash"],
                "steps": {key: {"status": value["status"],
                                "id": value.get("result", {}).get("id")}
                          for key, value in run["steps"].items()},
                "verification": run.get("verification"),
                "base_id": run["steps"].get("app", {}).get("result", {}).get("id")}

    async def decide(self, request: DecisionRequest, access):
        run = self._authorize(str(request.run_id), access)
        if request.approved and not self.writes_enabled:
            raise HTTPException(403, "本地配置尚未启用写入，未执行")
        self.store.decide(run["run_id"], owner=run["owner"], token=request.token,
                          plan_hash=request.plan_hash, approved=request.approved)
        if request.approved:
            task = asyncio.create_task(asyncio.to_thread(self._execute, run["run_id"], run["owner"]))
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
        return self.status(run["run_id"], access)

    def _execute(self, run_id, owner):
        try:
            writer = GuardedWriter(self.client, AuditLog(self.store.root / "audit.jsonl"),
                                   allow_writes=self.writes_enabled, allowed_writes=APP_WRITES)
            adapter = MCPAppAdapter(self.store, run_id, owner, writer)
            run = self.store.execute(run_id, owner=owner, adapter=adapter)
            if run["status"] == "executed_unverified":
                run["verification"] = verify_run_snapshot(run)
                self.store._save(run)
        except (RunRefused, WriteRefused, ValueError, KeyError, TypeError, OSError):
            # Persist a safe stop; never clear an already-started step for automatic replay.
            with self.store._lock(run_id):
                run, _ = self.store._load(run_id, owner)
                run["status"] = "unknown"
                self.store._save(run)


def create_app_router(get_service):
    router = APIRouter(prefix="/api/apps")

    @router.post("/{parent_id}/changes")
    async def change_preview(parent_id: UUID, request: ChangeRequest,
                             x_app_access: str = Header(default="")):
        try:
            return await get_service().changes.preview(str(parent_id), request, x_app_access)
        except HTTPException:
            raise
        except TimeoutError as exc:
            raise HTTPException(504, "修改规划超时，未执行写入") from exc
        except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError, OSError) as exc:
            raise HTTPException(502, "修改规划或目标检查失败，未执行写入") from exc

    @router.post("/changes/decision")
    async def change_decide(request: DecisionRequest, x_app_access: str = Header(default="")):
        try:
            return await get_service().changes.decide(request, x_app_access)
        except HTTPException:
            raise
        except (ValueError, KeyError, OSError) as exc:
            raise HTTPException(409, "变更确认过期、已使用或不匹配，未重复执行") from exc

    @router.get("/changes/{run_id}")
    def change_status(run_id: UUID, x_app_access: str = Header(default="")):
        try:
            return get_service().changes.status(str(run_id), x_app_access)
        except HTTPException:
            raise
        except (ValueError, KeyError, OSError) as exc:
            raise HTTPException(409, "变更任务状态无法读取，请保留任务ID") from exc

    @router.get("/config")
    def config():
        return get_service().config()

    @router.post("/preview")
    async def preview(request: PreviewRequest):
        try:
            return await get_service().preview(request)
        except HTTPException:
            raise
        except TimeoutError as exc:
            raise HTTPException(504, "模型规划超时，未执行写入") from exc
        except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError, OSError) as exc:
            raise HTTPException(502, "规划或连接检查失败，未执行写入；请检查服务配置") from exc

    @router.post("/decision")
    async def decide(request: DecisionRequest, x_app_access: str = Header(default="")):
        try:
            return await get_service().decide(request, x_app_access)
        except HTTPException:
            raise
        except (ValueError, KeyError, OSError) as exc:
            raise HTTPException(409, "确认已过期、已使用或与计划不一致，未重复执行") from exc

    @router.get("/runs/{run_id}")
    def status(run_id: UUID, x_app_access: str = Header(default="")):
        try:
            return get_service().status(str(run_id), x_app_access)
        except HTTPException:
            raise
        except (ValueError, KeyError, OSError) as exc:
            raise HTTPException(409, "任务状态无法读取，请保留任务ID并检查服务") from exc

    return router
