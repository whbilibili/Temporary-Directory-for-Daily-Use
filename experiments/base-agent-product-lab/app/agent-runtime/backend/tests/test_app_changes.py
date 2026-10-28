import asyncio
import copy
import json

import pytest
from test_app_api import Model, api, body, decision
from test_app_mcp import FakeMCP

from agent_server.app_api import AppBuilderService
from agent_server.app_changes import ChangeAdapter, capture, compile_change, verify_change
from agent_server.app_execution import RunRefused
from agent_server.app_mcp import APP_WRITES
from agent_server.model import Settings


class ChangeModel(Model):
    change_mode = "valid"

    async def complete_json(self, messages, **kwargs):
        if "只解析修改需求" not in messages[0]["content"]:
            return await super().complete_json(messages, **kwargs)
        self.change_prompt = messages
        if self.change_mode == "error":
            raise RuntimeError("secret-upstream")
        if self.change_mode == "clarify":
            return '{"clarification":"untrusted model question"}'
        result = {"action": "add_field", "table_key": "defects", "name": "修复说明", "type": "long_text"}
        if self.change_mode == "bad":
            result.update(action="delete_field", base_id="arbitrary")
        return json.dumps(result)


class Platform(FakeMCP):
    fail_after_write = False
    corrupt_after_write = False

    def call_tool(self, tool, a):
        if tool == "createField" and a["field"]["type"] == "LongText":
            self.calls.append((tool, copy.deepcopy(a)))
            self.tables[a["tableId"]]["fields"].append({**a["field"], "id": "new-description"})
            if self.corrupt_after_write:
                self.records[a["tableId"]][0]["fields"]["所属需求"]["id"] = "wrong"
            if self.fail_after_write:
                raise TimeoutError("secret-platform")
            return {"id": "new-description"}
        return super().call_tool(tool, a)


@pytest.fixture
def service(tmp_path):
    return AppBuilderService(Settings(mode="live"), tmp_path, Platform(),
                             writes_enabled=True, model=ChangeModel())


async def parent_ticket(client, service):
    ticket = (await client.post("/api/apps/preview", json=body())).json()
    await client.post("/api/apps/decision", json=decision(ticket),
                      headers={"X-App-Access": ticket["access_token"]})
    if service.tasks:
        await asyncio.gather(*list(service.tasks))
    service.client.calls.clear()
    return ticket


async def preview(client, parent):
    return await client.post(f"/api/apps/{parent['run_id']}/changes",
        json={"request": "增加修复说明长文本字段，不修改其他内容"},
        headers={"X-App-Access": parent["access_token"]})


async def decide(client, ticket, approved=True):
    return await client.post("/api/apps/changes/decision", json=decision(ticket, approved),
                              headers={"X-App-Access": ticket["access_token"]})


def writes(service):
    return [call for call in service.client.calls if call[0] in APP_WRITES]


@pytest.mark.asyncio
async def test_two_turn_change_preserves_data_and_rejects_duplicate(service):
    async with api(service) as client:
        parent = await parent_ticket(client, service)
        r = await preview(client, parent)
        assert r.status_code == 200, r.text
        ticket = r.json()
        assert writes(service) == []
        assert "before" not in ticket["plan"]  # no record payload returned to browser
        assert "REQ-" not in json.dumps(service.model.change_prompt)
        assert (await decide(client, ticket)).status_code == 200
        if service.tasks:
            await asyncio.gather(*list(service.tasks))
        run = (await client.get(f"/api/apps/changes/{ticket['run_id']}",
            headers={"X-App-Access": ticket["access_token"]})).json()
        assert run["status"] == "executed_unverified"
        assert run["verification"]["passed"] is True
        assert [name for name, _ in writes(service)] == ["createField"]
        assert (await decide(client, ticket)).status_code == 409
        assert (await preview(client, parent)).status_code == 409


@pytest.mark.asyncio
async def test_reject_auth_stale_hash_and_scope_zero_write(service):
    async with api(service) as client:
        parent = await parent_ticket(client, service)
        assert (await client.post(f"/api/apps/{parent['run_id']}/changes",
            json={"request": "增加字段"})).status_code == 403
        assert (await client.post(f"/api/apps/{parent['run_id']}/changes",
            json={"request": "增加字段", "base_id": "other"},
            headers={"X-App-Access": parent["access_token"]})).status_code == 422
        first = (await preview(client, parent)).json()
        latest = (await preview(client, parent)).json()
        assert (await decide(client, first)).status_code == 409
        assert (await client.get(f"/api/apps/changes/{latest['run_id']}")).status_code == 403
        bad = decision(latest)
        bad["plan_hash"] = "0" * 64
        assert (await client.post("/api/apps/changes/decision", json=bad,
            headers={"X-App-Access": latest["access_token"]})).status_code == 409
        assert (await decide(client, latest, False)).json()["status"] == "rejected"
        assert writes(service) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["error", "bad", "clarify"])
async def test_model_failure_and_scope_expansion(service, mode):
    async with api(service) as client:
        parent = await parent_ticket(client, service)
        service.model.change_mode = mode
        r = await preview(client, parent)
        assert r.status_code == (200 if mode == "clarify" else 502)
        if mode == "clarify":
            assert r.json()["status"] == "needs_clarification"
        assert "secret-upstream" not in r.text
        assert writes(service) == []


@pytest.mark.asyncio
@pytest.mark.parametrize("drift", ["schema", "record", "permission"])
async def test_prewrite_drift_and_role_block(service, drift):
    async with api(service) as client:
        parent = await parent_ticket(client, service)
        ticket = (await preview(client, parent)).json()
        if drift == "schema":
            service.client.tables["table1"]["fields"][0]["title"] = "changed"
        elif drift == "record":
            service.client.records["table1"][0]["fields"]["缺陷标题"] = "changed"
        else:
            service.client.role = "viewer"
        await decide(client, ticket)
        if service.tasks:
            await asyncio.gather(*list(service.tasks))
        state = service.changes.status(ticket["run_id"], ticket["access_token"])
        assert state["status"] in {"blocked_drift", "blocked_preflight"}
        assert writes(service) == []


@pytest.mark.asyncio
async def test_unknown_after_write_stops_replay(service):
    async with api(service) as client:
        parent = await parent_ticket(client, service)
        ticket = (await preview(client, parent)).json()
        service.client.fail_after_write = True
        await decide(client, ticket)
        if service.tasks:
            await asyncio.gather(*list(service.tasks))
        assert service.changes.status(ticket["run_id"], ticket["access_token"])["status"] == "unknown"
        assert (await decide(client, ticket)).status_code == 409
        assert (await preview(client, parent)).status_code == 409
        assert len(writes(service)) == 1


@pytest.mark.asyncio
async def test_grader_detects_postwrite_link_corruption(service):
    async with api(service) as client:
        parent = await parent_ticket(client, service)
        ticket = (await preview(client, parent)).json()
        service.client.corrupt_after_write = True
        await decide(client, ticket)
        if service.tasks:
            await asyncio.gather(*list(service.tasks))
        state = service.changes.status(ticket["run_id"], ticket["access_token"])
        assert state["verification"]["passed"] is False
        assert "old_defect_records_and_links_unchanged" in state["verification"]["failed"]


@pytest.mark.asyncio
async def test_approval_disabled_expired_tampered_checkpoint_and_direct_adapter(service):
    async with api(service) as client:
        parent = await parent_ticket(client, service)
        ticket = (await preview(client, parent)).json()
        service.writes_enabled = False
        assert (await decide(client, ticket)).status_code == 403
        service.writes_enabled = True
        store = service.changes.store
        run, plan = store._load(ticket["run_id"], "actor")
        adapter = ChangeAdapter(service.changes, service.store.inspect(parent["run_id"], owner="actor"),
                                run["run_id"], "actor", run["run_id"])
        with pytest.raises(RunRefused):
            adapter.execute(plan["steps"][0]["tool"], plan["steps"][0]["arguments"], "forged")
        store.clock = lambda: run["expires_at"] + 1
        assert (await decide(client, ticket)).status_code == 409
        run["spec"]["table_id"] = "other-table"
        store._save(run)
        with pytest.raises(RunRefused):
            store._load(run["run_id"], "actor")
        assert writes(service) == []


@pytest.mark.asyncio
async def test_snapshot_scope_and_grader_falsification(service):
    async with api(service) as client:
        parent = await parent_ticket(client, service)
        ticket = (await preview(client, parent)).json()
        stored = service.changes.store.inspect(ticket["run_id"], owner="actor")
        spec = stored["spec"]
        after = copy.deepcopy(spec["before"])
        after["tables"]["defects"]["fields"].append({"id": "added", "title": "修复说明", "type": "LongText", "options": None})
        after["tables"]["defects"]["fields"].sort(key=lambda f: str(f["id"]))
        assert verify_change(spec, after, "added")["passed"]
        after["tables"]["requirements"]["records"].pop()
        assert not verify_change(spec, after, "added")["passed"]
        changed = copy.deepcopy(spec)
        changed["base_id"] = "other"
        with pytest.raises(RunRefused):
            compile_change(changed)
        service.client.tables["table1"]["base_id"] = "other"
        with pytest.raises(RunRefused):
            capture(service.store.inspect(parent["run_id"], owner="actor"), service.client)
