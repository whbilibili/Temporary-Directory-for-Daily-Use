import asyncio
import copy
import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from test_app_mcp import FakeMCP

from agent_server.app_api import AppBuilderService, create_app_router
from agent_server.app_mcp import APP_WRITES
from agent_server.model import Settings


class Model:
    def __init__(self):
        self.calls = 0
        self.mode = "plan"

    async def complete_json(self, messages, **kwargs):
        self.calls += 1
        if self.mode == "error":
            raise RuntimeError("secret-from-upstream")
        if self.mode == "clarify":
            return json.dumps({"clarification": "是否只需要需求与缺陷两表？"})
        source = Path(__file__).resolve().parents[4] / "data/app-spec/requirements-defects.json"
        raw = json.loads(source.read_text())
        raw["existing_base_id"] = "model-cannot-pick-base"
        if self.mode == "invalid":
            raw["tables"][1]["fields"][1]["max_targets"] = 2
        return json.dumps(raw)


@pytest.fixture
def service(tmp_path):
    return AppBuilderService(Settings(mode="live"), tmp_path, FakeMCP(),
                             writes_enabled=True, model=Model())


def body(session=None):
    return {"session_id": session or str(uuid4()), "request": "管理需求与缺陷", "app_name": "新实验"}


def api(service):
    app = FastAPI()
    app.include_router(create_app_router(lambda: service))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def decision(ticket, approved=True):
    return {"run_id": ticket["run_id"], "token": ticket["confirmation_token"],
            "plan_hash": ticket["plan_hash"], "approved": approved}


@pytest.mark.asyncio
async def test_preview_then_approve_real_adapter_contract(service):
    async with api(service) as client:
        r = await client.post("/api/apps/preview", json=body())
        assert r.status_code == 200, r.text
        ticket = r.json()
        assert service.model.calls == 1
        assert ticket["plan"]["spec"]["existing_base_id"] is None
        assert ticket["plan"]["spec"]["target_space_id"] == "space"
        assert not any(n in APP_WRITES for n, _ in service.client.calls)
        headers = {"X-App-Access": ticket["access_token"]}
        r = await client.post("/api/apps/decision", json=decision(ticket), headers=headers)
        assert r.status_code == 200, r.text
        if service.tasks:
            await asyncio.gather(*list(service.tasks))
        status = (await client.get(f"/api/apps/runs/{ticket['run_id']}", headers=headers)).json()
        assert status["status"] == "executed_unverified"
        assert status["verification"]["passed"] is True
        assert status["base_id"] == "new-base"
        assert "spec" not in status and "user_bindings" not in status
        assert (await client.post("/api/apps/decision", json=decision(ticket),
                                  headers=headers)).status_code == 409
        assert len([n for n, _ in service.client.calls if n == "createBase"]) == 1


@pytest.mark.asyncio
async def test_reject_unauthorized_status_and_stale_preview(service):
    async with api(service) as client:
        request = body()
        first = (await client.post("/api/apps/preview", json=request)).json()
        assert (await client.get(f"/api/apps/runs/{first['run_id']}")).status_code == 403
        second = (await client.post("/api/apps/preview", json=request)).json()
        assert (await client.post("/api/apps/decision", json=decision(first),
                                  headers={"X-App-Access": first["access_token"]})).status_code == 409
        result = await client.post("/api/apps/decision", json=decision(second, False),
                                   headers={"X-App-Access": second["access_token"]})
        assert result.json()["status"] == "rejected"
        assert not any(n in APP_WRITES for n, _ in service.client.calls)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["error", "clarify", "invalid"])
async def test_model_failure_or_clarification_never_writes(service, mode):
    service.model.mode = mode
    async with api(service) as client:
        result = await client.post("/api/apps/preview", json=body())
        if mode == "clarify":
            assert result.status_code == 200
            assert result.json()["status"] == "needs_clarification"
        else:
            assert result.status_code == 502
        assert "secret-from-upstream" not in result.text
        assert not any(n in APP_WRITES for n, _ in service.client.calls)


@pytest.mark.asyncio
async def test_writes_disabled_and_argument_tamper(service):
    async with api(service) as client:
        ticket = (await client.post("/api/apps/preview", json=body())).json()
        headers = {"X-App-Access": ticket["access_token"]}
        tampered = copy.deepcopy(decision(ticket))
        tampered["plan_hash"] = "0" * 64
        assert (await client.post("/api/apps/decision", json=tampered, headers=headers)).status_code == 409
        service.writes_enabled = False
        assert (await client.post("/api/apps/decision", json=decision(ticket),
                                  headers=headers)).status_code == 403
        assert not any(n in APP_WRITES for n, _ in service.client.calls)


@pytest.mark.asyncio
async def test_demo_mode_never_claims_model_generation(service):
    service.settings = Settings()
    async with api(service) as client:
        assert (await client.post("/api/apps/preview", json=body())).status_code == 503
        assert service.model.calls == 0
