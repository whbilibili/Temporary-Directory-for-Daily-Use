import asyncio
import copy
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from test_app_api import decision
from test_app_design import field, reading, sales, table
from test_app_mcp import FakeMCP

from agent_server.app_design import DesignSpec
from agent_server.app_execution import RunRefused
from agent_server.dynamic_app import (
    WRITES,
    DynamicAdapter,
    DynamicService,
    create_dynamic_router,
    verify_dynamic,
)
from agent_server.model import Settings


class Platform(FakeMCP):
    timeout_after_write = False

    def call_tool(self, tool, a):
        if tool == "setDisplayField":
            for t in self.tables.values():
                if any(f["id"] == a["fieldId"] for f in t["fields"]):
                    t["display_field_id"] = a["fieldId"]
            self.calls.append((tool, copy.deepcopy(a)))
            return {"ok": True}
        if tool == "createField":
            self.calls.append((tool, copy.deepcopy(a)))
            f = {**a["field"], "id": f"field-{len(self.calls)}"}
            self.tables[a["tableId"]]["fields"].append(f)
            return {"id": f["id"]}
        result = super().call_tool(tool, a)
        if tool == "createBase" and self.timeout_after_write:
            raise TimeoutError("secret-upstream")
        return result


@pytest.fixture
def service(tmp_path):
    return DynamicService(Settings(mode="live"), tmp_path, Platform(), writes_enabled=True)


def api(service):
    app = FastAPI()
    app.include_router(create_dynamic_router(lambda: service))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


def body(service, raw=None, session=None):
    spec = DesignSpec.model_validate(raw or sales()).model_dump()
    return {"session_id": session or str(uuid4()), "spec": spec,
            **service.seal(spec), "app_name": "动态实验"}


async def preview(client, service, raw=None, session=None):
    r = await client.post("/api/apps/dynamic/preview", json=body(service, raw, session))
    assert r.status_code == 200, r.text
    return r.json()


async def approve(client, ticket, yes=True):
    return await client.post("/api/apps/dynamic/decision", json=decision(ticket, yes),
                              headers={"X-App-Access": ticket["access_token"]})


async def finish(service):
    if service.tasks:
        await asyncio.gather(*list(service.tasks))


def writes(service):
    return [n for n, _ in service.client.calls if n in WRITES]


@pytest.mark.asyncio
@pytest.mark.parametrize("raw", [reading(), sales()])
async def test_dynamic_freeze_approve_execute_arbitrary_structure(service, raw):
    async with api(service) as client:
        ticket = await preview(client, service, raw)
        assert writes(service) == []
        assert ticket["plan"]["spec"]["design"]["app_name"] == "动态实验"
        assert len(ticket["plan"]["spec"]["design"]["tables"]) == len(raw["tables"])
        assert (await approve(client, ticket)).status_code == 200
        await finish(service)
        state = service.status(ticket["run_id"], ticket["access_token"])
        assert state["verification"]["passed"] is True
        assert len([n for n in writes(service) if n == "createTable"]) == len(raw["tables"])
        assert (await approve(client, ticket)).status_code == 409
        assert writes(service).count("createBase") == 1
        assert "createRecords" not in [n for n, _ in service.client.calls]


@pytest.mark.asyncio
async def test_dynamic_preserves_relation_cardinality_and_multi_user(service):
    raw = sales()
    raw["tables"][0]["fields"].append(field("reviewers", "user", multiple=True))
    raw["tables"][1]["fields"][1]["cardinality"] = "many_to_many"
    async with api(service) as client:
        ticket = await preview(client, service, raw)
        await approve(client, ticket)
        await finish(service)
        customer = next(args for name, args in service.client.calls if name == "createTable" and args["title"] == "customers")
        user_field = next(f for f in customer["fields"] if f["title"] == "reviewers")
        assert user_field["options"]["allow_multiple_users"] is True
        relation = next(args for name, args in service.client.calls if name == "createField" and args["field"]["title"] == "customer")
        assert relation["field"]["options"]["relation_type"] == "mm"


@pytest.mark.asyncio
async def test_sealed_model_proof_tamper_expiry_and_no_target_override(service):
    async with api(service) as client:
        raw = body(service)
        changed = copy.deepcopy(raw)
        changed["spec"]["tables"][0]["fields"][0]["name"] = "tampered"
        assert (await client.post("/api/apps/dynamic/preview", json=changed)).status_code == 409
        changed = copy.deepcopy(raw)
        changed["design_expires_at"] = 0
        assert (await client.post("/api/apps/dynamic/preview", json=changed)).status_code == 409
        raw["target_space_id"] = "attacker"
        assert (await client.post("/api/apps/dynamic/preview", json=raw)).status_code == 422
        assert writes(service) == []


@pytest.mark.asyncio
async def test_proof_survives_service_restart(service):
    request = body(service)
    restored = DynamicService(service.settings, service.store.root, service.client, writes_enabled=True)
    async with api(restored) as client:
        assert (await client.post("/api/apps/dynamic/preview", json=request)).status_code == 200
    assert writes(service) == []


@pytest.mark.asyncio
async def test_auth_stale_reject_disabled_and_approval_hash(service):
    async with api(service) as client:
        session = str(uuid4())
        first = await preview(client, service, session=session)
        latest = await preview(client, service, session=session)
        assert (await approve(client, first)).status_code == 409
        assert (await client.get(f"/api/apps/dynamic/runs/{latest['run_id']}")).status_code == 403
        bad = decision(latest)
        bad["plan_hash"] = "0" * 64
        assert (await client.post("/api/apps/dynamic/decision", json=bad,
            headers={"X-App-Access": latest["access_token"]})).status_code == 409
        service.writes_enabled = False
        assert (await approve(client, latest)).status_code == 403
        assert (await approve(client, latest, False)).json()["status"] == "rejected"
        assert writes(service) == []


@pytest.mark.asyncio
async def test_unknown_timeout_never_replays(service):
    async with api(service) as client:
        ticket = await preview(client, service)
        service.client.timeout_after_write = True
        await approve(client, ticket)
        await finish(service)
        assert service.status(ticket["run_id"], ticket["access_token"])["status"] == "unknown"
        assert (await approve(client, ticket)).status_code == 409
        session = service.store.inspect(ticket["run_id"], owner="actor")["session_id"]
        assert (await client.post("/api/apps/dynamic/preview", json=body(service, session=session))).status_code == 409
        assert writes(service) == ["createBase"]


@pytest.mark.asyncio
async def test_many_steps_continue_and_checkpoint_resume(service):
    raw = {"app_name": "多表实验", "purpose": "验证大于8步骤", "tables": [table(f"t{i}", [
        field("name"), field("parent", "relation", target_table=f"t{(i+1)%4}"),
        field("other", "relation", target_table=f"t{(i+2)%4}")]) for i in range(4)]}
    async with api(service) as client:
        ticket = await preview(client, service, raw)
        service.store.decide(ticket["run_id"], owner="actor", token=ticket["confirmation_token"],
                             plan_hash=ticket["plan_hash"], approved=True)
        partial = service.store.execute(ticket["run_id"], owner="actor",
            adapter=DynamicAdapter(service, ticket["run_id"], "actor"), max_steps=2)
        assert partial["status"] == "paused"
        restored = DynamicService(service.settings, service.store.root, service.client, writes_enabled=True)
        restored._execute(ticket["run_id"], "actor")
        final = restored.status(ticket["run_id"], ticket["access_token"])
        assert final["verification"]["passed"] is True
        assert len(final["steps"]) == 14
        assert writes(service).count("createBase") == 1
        assert writes(service).count("createTable") == 4


@pytest.mark.asyncio
async def test_direct_adapter_and_changed_arguments_cannot_write(service):
    async with api(service) as client:
        ticket = await preview(client, service)
        adapter = DynamicAdapter(service, ticket["run_id"], "actor")
        with pytest.raises(RunRefused): adapter.execute("dynamic_create_app", {}, "forged")
        service.store.decide(ticket["run_id"], owner="actor", token=ticket["confirmation_token"],
                             plan_hash=ticket["plan_hash"], approved=True)
        run, plan = service.store._load(ticket["run_id"], "actor")
        operation = f"{run['run_id']}:{plan['plan_hash']}:app"
        run.update(status="running", steps={"app": {"status": "started", "operation_id": operation}})
        service.store._save(run)
        with pytest.raises(RunRefused):
            adapter.execute("dynamic_create_app", {"workspaceId": "other", "title": "changed"}, operation)
        assert writes(service) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["type", "enum", "relation", "display", "extra_record", "base"])
async def test_grader_rejects_wrong_platform_structure(service, case):
    raw = sales()
    raw["tables"][0]["fields"].append(field("state", "single_select", options=["有效", "无效"]))
    async with api(service) as client:
        ticket = await preview(client, service, raw)
        await approve(client, ticket)
        await finish(service)
        run = service.store.inspect(ticket["run_id"], owner="actor")
        snapshot = run["steps"]["snapshot"]["result"]["snapshot"]
        assert verify_dynamic(run)["passed"]
        if case == "type": snapshot["tables"]["customers"]["schema"]["fields"][0]["type"] = "Number"
        elif case == "enum": snapshot["tables"]["customers"]["schema"]["fields"][-1]["options"]["choices"].pop()
        elif case == "relation": snapshot["tables"]["orders"]["schema"]["fields"][-1]["options"]["related_table_id"] = "other"
        elif case == "display": snapshot["tables"]["customers"]["schema"]["display_field_id"] = "other"
        elif case == "extra_record": snapshot["tables"]["customers"]["records"]["records"] = [{"id": 1}]
        else: snapshot["base"]["workspace_id"] = "other"
        assert verify_dynamic(run)["passed"] is False


@pytest.mark.asyncio
async def test_expired_approval_wrong_role_and_duplicate_name(service):
    async with api(service) as client:
        ticket = await preview(client, service)
        run = service.store.inspect(ticket["run_id"], owner="actor")
        service.store.clock = lambda: run["expires_at"] + 1
        assert (await approve(client, ticket)).status_code == 409
        service.store.clock = lambda: 0
        second = await preview(client, service)
        service.client.role = "viewer"
        await approve(client, second)
        await finish(service)
        state = service.status(second["run_id"], second["access_token"])
        assert state["status"] == "unknown"
        assert writes(service) == ["createBase"]  # role is checked on the newly created Base
        assert (await client.post("/api/apps/dynamic/preview", json=body(service))).status_code == 409
