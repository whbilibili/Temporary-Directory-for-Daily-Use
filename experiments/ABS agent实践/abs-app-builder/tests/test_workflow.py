from __future__ import annotations

import asyncio
from pathlib import Path

import httpx
import pytest

from abs_agent.adapters import LocalABSAdapter
from abs_agent.api import create_app
from abs_agent.models import CreateTaskRequest, Decisions
from abs_agent.service import ABSAgentService, AgentError
from abs_agent.store import JsonTaskStore


def request(
    sort: str = "created_at_asc",
    pending_statuses: list[str] | None = None,
) -> CreateTaskRequest:
    return CreateTaskRequest(
        goal="帮我创建项目和缺陷管理应用，并查看待处理缺陷。",
        workspace_ref="test-workspace",
        app_name="项目缺陷管理",
        decisions=Decisions(
            resolved_status="已处理",
            pending_statuses=pending_statuses or ["新建", "处理中"],
            severity_order=["阻断", "高", "中", "低"],
            same_severity_sort=sort,
            relation_required=True,
        ),
    )


@pytest.fixture
def service(tmp_path: Path) -> ABSAgentService:
    return ABSAgentService(JsonTaskStore(tmp_path), LocalABSAdapter(tmp_path))


def test_create_confirm_execute_verify(service: ABSAgentService) -> None:
    task = service.create_task(request())
    assert task["state"] == "WAITING_REVIEW"
    assert len(task["plan_hash"]) == 64

    task = service.confirm(task["task_id"], task["plan_hash"], "tester")
    task = service.execute(task["task_id"], task["confirmation"]["confirmation_id"])

    assert task["state"] == "COMPLETED"
    assert task["acceptance"]["execution_accuracy"] == "PASS"
    assert task["acceptance"]["quality_review"]["status"] == "PENDING"
    assert task["acceptance"]["usable_draft"] is False
    assert task["acceptance"]["behavior"]["record_refs"] == [
        "row.defect.d1",
        "row.defect.d5",
        "row.defect.d2",
    ]


def test_execution_requires_confirmation(service: ABSAgentService) -> None:
    task = service.create_task(request())
    with pytest.raises(AgentError, match="确认") as error:
        service.execute(task["task_id"], "missing")
    assert error.value.code == "CONFIRMATION_REQUIRED"


def test_stale_hash_is_rejected(service: ABSAgentService) -> None:
    task = service.create_task(request())
    with pytest.raises(AgentError) as error:
        service.confirm(task["task_id"], "0" * 64, "tester")
    assert error.value.code == "CONFIRMATION_STALE"


def test_descending_tie_break_is_verified(service: ABSAgentService) -> None:
    task = service.create_task(request("created_at_desc"))
    task = service.confirm(task["task_id"], task["plan_hash"], "tester")
    task = service.execute(task["task_id"], task["confirmation"]["confirmation_id"])
    assert task["acceptance"]["behavior"]["record_refs"] == [
        "row.defect.d1",
        "row.defect.d2",
        "row.defect.d5",
    ]


def test_pending_status_scope_changes_behavior_result(service: ABSAgentService) -> None:
    task = service.create_task(request(pending_statuses=["新建"]))
    task = service.confirm(task["task_id"], task["plan_hash"], "tester")
    task = service.execute(task["task_id"], task["confirmation"]["confirmation_id"])
    assert task["acceptance"]["execution_accuracy"] == "PASS"
    assert task["acceptance"]["behavior"]["record_refs"] == [
        "row.defect.d1",
        "row.defect.d5",
    ]


def test_web_entry_and_health_endpoint(tmp_path: Path) -> None:
    async def check() -> None:
        transport = httpx.ASGITransport(app=create_app(tmp_path))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            health = await client.get("/api/health")
            page = await client.get("/")
        assert health.status_code == 200
        assert health.json()["adapter"] == "local-simulator"
        assert page.status_code == 200
        assert "ABS 智能助手" in page.text

    asyncio.run(check())

