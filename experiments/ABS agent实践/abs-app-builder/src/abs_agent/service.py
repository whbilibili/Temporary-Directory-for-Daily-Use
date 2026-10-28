from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from .adapters import LocalABSAdapter, NocoDBApplicationBuilder, NocoDBWriteUnknown
from .models import CreateTaskRequest
from .planner import build_plan
from .store import JsonTaskStore
from .verifier import verify_plan


class AgentError(RuntimeError):
    def __init__(self, code: str, message: str, status_code: int = 400):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class ABSAgentService:
    def __init__(self, store: JsonTaskStore, adapter: LocalABSAdapter):
        self.store = store
        self.adapter = adapter

    def create_task(self, request: CreateTaskRequest) -> dict[str, Any]:
        task_id = f"task_{uuid.uuid4().hex[:12]}"
        plan = build_plan(task_id, request)
        task = {
            "task_id": task_id,
            "state": "WAITING_REVIEW",
            "plan_version": 1,
            "plan_hash": plan["plan_hash"],
            "plan": plan,
            "confirmation": None,
            "resource_map": None,
            "acceptance": None,
            "live_execution": None,
            "events": [],
        }
        self._event(task, "PLAN_READY", "结构化方案已生成，等待人工确认")
        self.store.save(task)
        return task

    def get_task(self, task_id: str) -> dict[str, Any]:
        try:
            return self.store.get(task_id)
        except KeyError as exc:
            raise AgentError("TASK_NOT_FOUND", "任务不存在", 404) from exc

    def confirm(self, task_id: str, plan_hash: str, actor_ref: str) -> dict[str, Any]:
        task = self.get_task(task_id)
        if task["state"] != "WAITING_REVIEW":
            raise AgentError("STATE_CONFLICT", "当前状态不允许确认")
        if task["plan_hash"] != plan_hash:
            raise AgentError("CONFIRMATION_STALE", "展示的方案版本已过期")
        now = datetime.now(UTC)
        confirmation = {
            "confirmation_id": f"confirm_{uuid.uuid4().hex[:12]}",
            "task_id": task_id,
            "plan_version": task["plan_version"],
            "plan_hash": plan_hash,
            "actor_ref": actor_ref,
            "confirmed_at": now.isoformat(),
            "expires_at": (now + timedelta(hours=24)).isoformat(),
            "status": "ACTIVE",
        }
        task["confirmation"] = confirmation
        task["state"] = "CONFIRMED"
        self._event(task, "PLAN_CONFIRMED", f"用户 {actor_ref} 确认了方案")
        self.store.save(task)
        return task

    def execute(self, task_id: str, confirmation_id: str) -> dict[str, Any]:
        task = self.get_task(task_id)
        self._validate_confirmation(task, confirmation_id)

        task["state"] = "BUILDING"
        self._event(task, "EXECUTION_STARTED", "开始执行已确认方案")
        self.store.save(task)
        try:
            snapshot = self.adapter.apply_plan(task["plan"])
            task["resource_map"] = _resource_map(snapshot)
            task["state"] = "VERIFYING"
            self._event(task, "VERIFYING", "已回读本地模拟平台状态，开始核验")
            acceptance = verify_plan(task["plan"], snapshot)
            task["acceptance"] = acceptance
            task["state"] = "COMPLETED" if acceptance["execution_accuracy"] == "PASS" else "FAILED"
            self._event(
                task,
                "VERIFICATION_FINISHED",
                f"程序准确性: {acceptance['execution_accuracy']}",
            )
        except Exception as exc:
            task["state"] = "FAILED"
            self._event(task, "EXECUTION_FAILED", f"{type(exc).__name__}: {exc}")
            self.store.save(task)
            raise AgentError("EXECUTION_FAILED", str(exc), 500) from exc
        self.store.save(task)
        return task

    def execute_live(
        self,
        task_id: str,
        confirmation_id: str,
        builder: NocoDBApplicationBuilder,
    ) -> dict[str, Any]:
        task = self.get_task(task_id)
        self._validate_confirmation(task, confirmation_id)
        task["state"] = "BUILDING_LIVE"
        self._event(task, "LIVE_EXECUTION_STARTED", "开始在隔离 NocoDB Base 执行已确认方案")
        self.store.save(task)
        try:
            result = builder.apply_plan(task["plan"])
            evidence = result["evidence"]
            task["live_execution"] = result
            task["resource_map"] = {
                "adapter": "nocodb-mcp-live-application",
                "resources": [
                    {"ref": item["ref"], "type": "table", "id_digest": item["id_digest"]}
                    for item in evidence["target"]["tables"]
                ]
                + [
                    {
                        "ref": "view.defect.pending",
                        "type": "view",
                        "id_digest": evidence["target"]["view_id_digest"],
                    }
                ],
            }
            task["acceptance"] = {
                "tool_calls": {"status": "PASS", "evidence_refs": [evidence["digest"]]},
                "metadata": {"status": evidence["verification"]["metadata"], "diffs": []},
                "behavior": {
                    "status": evidence["verification"]["view_behavior"],
                    "diffs": [],
                    "record_refs": evidence["verification"]["pending_view_titles"],
                },
                "execution_accuracy": "PASS",
                "quality_review": {
                    "status": "PENDING",
                    "actor_ref": None,
                    "notes": "真实平台程序验收通过；业务方案仍需人工质量审阅。",
                },
                "usable_draft": True,
                "scope": "table-layer-real-application",
                "limitations": evidence["limitations"],
            }
            task["state"] = "COMPLETED_LIVE"
            self._event(task, "LIVE_VERIFICATION_FINISHED", "真实 NocoDB 应用创建并回读验收通过")
        except NocoDBWriteUnknown as exc:
            task["state"] = "NEEDS_RECONCILIATION"
            self._event(task, "LIVE_EXECUTION_UNKNOWN", str(exc))
            self.store.save(task)
            raise AgentError("LIVE_EXECUTION_UNKNOWN", str(exc), 502) from exc
        except Exception as exc:
            task["state"] = "FAILED"
            self._event(task, "LIVE_EXECUTION_FAILED", f"{type(exc).__name__}: {exc}")
            self.store.save(task)
            raise AgentError("LIVE_EXECUTION_FAILED", str(exc), 500) from exc
        self.store.save(task)
        return task

    @staticmethod
    def _validate_confirmation(task: dict[str, Any], confirmation_id: str) -> None:
        confirmation = task.get("confirmation")
        if task["state"] != "CONFIRMED" or not confirmation:
            raise AgentError("CONFIRMATION_REQUIRED", "执行前必须确认当前方案")
        if confirmation["confirmation_id"] != confirmation_id:
            raise AgentError("CONFIRMATION_STALE", "确认记录与当前任务不匹配")
        if datetime.fromisoformat(confirmation["expires_at"]) <= datetime.now(UTC):
            raise AgentError("CONFIRMATION_EXPIRED", "确认已过期")
        if confirmation["plan_hash"] != task["plan_hash"]:
            raise AgentError("CONFIRMATION_STALE", "计划变更后需要重新确认")

    @staticmethod
    def _event(task: dict[str, Any], event_type: str, message: str) -> None:
        task["events"].append(
            {
                "seq": len(task["events"]) + 1,
                "type": event_type,
                "message": message,
                "occurred_at": datetime.now(UTC).isoformat(),
            }
        )


def _resource_map(snapshot: dict[str, Any]) -> dict[str, Any]:
    resources = [{"ref": snapshot["ref"], "type": "app", "external_id": snapshot["id"]}]
    for table in snapshot["tables"].values():
        resources.append({"ref": table["ref"], "type": "table", "external_id": table["id"]})
        resources.extend(
            {"ref": field["ref"], "type": "field", "external_id": field["id"]}
            for field in table["fields"].values()
        )
        resources.extend(
            {"ref": view["ref"], "type": "view", "external_id": view["id"]}
            for view in table["views"].values()
        )
        resources.extend(
            {"ref": record["ref"], "type": "record", "external_id": record["id"]}
            for record in table["records"].values()
        )
    resources.extend(
        {"ref": relation["ref"], "type": "relation", "external_id": relation["id"]}
        for relation in snapshot["relations"].values()
    )
    return {"adapter": "local-simulator", "resources": resources}

