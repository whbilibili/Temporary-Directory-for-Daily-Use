import copy

import pytest
from test_app_api import decision
from test_app_design import field, sales
from test_dynamic_app import Platform, api, approve, finish, preview

from agent_server.app_api import DecisionRequest
from agent_server.app_execution import RunRefused
from agent_server.dynamic_app import DynamicService
from agent_server.model import Settings
from agent_server.sample_data import SampleAdapter, SampleService


@pytest.fixture
def service(tmp_path):
    return DynamicService(Settings(mode="live"), tmp_path, SamplePlatform(), writes_enabled=True)


class SamplePlatform(Platform):
    timeout_after_record = False
    corrupt_read = False

    def call_tool(self, tool, arguments):
        if tool == "linkRecords":
            self.calls.append((tool, copy.deepcopy(arguments)))
            record = next(row for row in self.records[arguments["tableId"]]
                          if row["id"] == arguments["records"][0]["id"])
            name = next(field["title"] for field in self.tables[arguments["tableId"]]["fields"]
                        if field["id"] == arguments["fieldId"])
            record["fields"][name] = copy.deepcopy(arguments["records"][0]["links"])
            return {"ok": True}
        result = super().call_tool(tool, arguments)
        if tool == "createRecords" and self.timeout_after_record:
            raise TimeoutError("private upstream error")
        if tool == "queryRecords" and self.corrupt_read:
            for row in result["records"]:
                row["fields"]["name"] = "wrong"
        return result


async def setup_parent(service, raw=None):
    service.client = SamplePlatform()
    async with api(service) as client:
        ticket = await preview(client, service, raw or sales())
        await approve(client, ticket)
        await finish(service)
    parent = service.store.inspect(ticket["run_id"], owner="actor")
    assert parent["verification"]["passed"]
    return ticket, parent


@pytest.mark.asyncio
async def test_preview_approval_append_and_verified_links(service):
    raw = sales()
    raw["tables"][0]["fields"].append(field("owner", "user", multiple=True))
    raw["tables"][1]["fields"][1]["cardinality"] = "many_to_many"
    _, parent = await setup_parent(service, raw)
    samples = SampleService(service)
    sample = samples.preview(parent, 3)
    assert not service.client.records
    assert len(sample["plan"]["spec"]["records"]) == 9
    assert all("owner" not in record["display"] for record in sample["plan"]["spec"]["records"])
    result = samples.decide(parent, DecisionRequest.model_validate(decision(sample)))
    assert result["verification"]["passed"]
    assert len(result["steps"]) == 16
    assert sum(len(records) for records in service.client.records.values()) == 9
    assert any(len(arguments["records"][0]["links"]) == 2
               for tool, arguments in service.client.calls if tool == "linkRecords")
    with pytest.raises(RunRefused):
        samples.decide(parent, DecisionRequest.model_validate(decision(sample)))
    second = samples.preview(parent, 1)
    assert len(second["plan"]["spec"]["records"]) == 3
    assert len(service.client.records["table0"]) == 3
    assert "record_hashes" in second["plan"]["spec"]["before"]["customers"]


@pytest.mark.asyncio
async def test_api_auth_reject_bounds_and_recovery(service):
    ticket, _ = await setup_parent(service)
    path = f"/api/apps/dynamic/runs/{ticket['run_id']}/samples"
    headers = {"X-App-Access": ticket["access_token"]}
    async with api(service) as client:
        assert (await client.post(path + "/preview", json={"count": 3})).status_code == 403
        for count in [0, 6, True, "3"]:
            assert (await client.post(path + "/preview", json={"count": count}, headers=headers)).status_code == 422
        response = await client.post(path + "/preview", json={"count": 2}, headers=headers)
        assert response.status_code == 200, response.text
        sample = response.json()
        result = await client.post(path + "/decision", json=decision(sample, False), headers=headers)
        assert result.json()["status"] == "rejected"
        assert not service.client.records
        assert (await client.get(path + "/" + sample["run_id"], headers=headers)).json()["status"] == "rejected"


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["schema", "record", "timeout", "wrong_hash", "expired", "direct", "superseded"])
async def test_no_replay_or_writes_after_invalid_state(service, case):
    _, parent = await setup_parent(service)
    samples = SampleService(service)
    ticket = samples.preview(parent, 2)
    request = DecisionRequest.model_validate(decision(ticket))
    if case == "schema":
        service.client.tables["table0"]["title"] = "changed"
    elif case == "record":
        service.client.records["table0"] = [{"id": 100, "fields": {"name": "existing"}}]
    elif case == "timeout":
        service.client.timeout_after_record = True
    elif case == "wrong_hash":
        request.plan_hash = "0" * 64
    elif case == "expired":
        samples.store.clock = lambda: 10**12
    elif case == "superseded":
        samples.preview(parent, 1)
    elif case == "direct":
        with pytest.raises(RunRefused):
            SampleAdapter(samples, parent, ticket["run_id"]).execute("sample_create", {}, "fake")
        return
    if case in {"wrong_hash", "expired", "superseded"}:
        with pytest.raises(RunRefused):
            samples.decide(parent, request)
    else:
        result = samples.decide(parent, request)
        assert result["status"] == "unknown"
        with pytest.raises(RunRefused):
            samples.decide(parent, request)
    creations = [tool for tool, _ in service.client.calls if tool == "createRecords"]
    assert len(creations) == (1 if case == "timeout" else 0)


@pytest.mark.asyncio
async def test_wrong_readback_fails_verification(service):
    _, parent = await setup_parent(service)
    samples = SampleService(service)
    ticket = samples.preview(parent, 1)
    service.client.corrupt_read = True
    result = samples.decide(parent, DecisionRequest.model_validate(decision(ticket)))
    assert result["verification"]["passed"] is False


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["schema", "required_person", "permissions", "unverified", "concurrent"])
async def test_preview_refuses_unsafe_targets(service, case):
    _, parent = await setup_parent(service)
    samples = SampleService(service)
    if case == "schema":
        service.client.tables["table0"]["title"] = "changed"
    elif case == "required_person":
        parent["spec"]["design"]["tables"][0]["fields"].append(field("name", "user", required=True))
    elif case == "permissions":
        identity = service.client.whoami()
        identity["grant"]["tools"].remove("createRecords")
        service.client.whoami = lambda: identity
    elif case == "unverified":
        parent["verification"]["passed"] = False
    elif case == "concurrent":
        with samples.store._lock(parent["run_id"]), pytest.raises(RunRefused):
            samples.preview(parent, 1)
        return
    with pytest.raises(RunRefused):
        samples.preview(parent, 1)
    assert not any(tool == "createRecords" for tool, _ in service.client.calls)


@pytest.mark.asyncio
async def test_background_api_and_persisted_status(service):
    ticket, _ = await setup_parent(service)
    path = f"/api/apps/dynamic/runs/{ticket['run_id']}/samples"
    headers = {"X-App-Access": ticket["access_token"]}
    async with api(service) as client:
        sample = (await client.post(path + "/preview", json={"count": 1}, headers=headers)).json()
        response = await client.post(path + "/decision", json=decision(sample), headers=headers)
        assert response.status_code == 200, response.text
        assert response.json()["status"] == "approved"
        await finish(service)
        result = await client.get(path + "/" + sample["run_id"], headers=headers)
        assert result.json()["verification"]["passed"]
        assert (await client.post(path + "/decision", json=decision(sample), headers=headers)).status_code == 409


@pytest.mark.asyncio
async def test_existing_records_preserved_and_drift_refused(service):
    _, parent = await setup_parent(service)
    original = {"id": 100, "fields": {"name": "private-existing-value"}}
    service.client.records["table0"] = [copy.deepcopy(original)]
    samples = SampleService(service)
    ticket = samples.preview(parent, 1)
    assert "private-existing-value" not in str(ticket)
    result = samples.decide(parent, DecisionRequest.model_validate(decision(ticket)))
    assert result["verification"]["passed"]
    assert service.client.records["table0"][0] == original
    next_ticket = samples.preview(parent, 1)
    service.client.records["table0"][0]["fields"]["name"] = "external-edit"
    result = samples.decide(parent, DecisionRequest.model_validate(decision(next_ticket)))
    assert result["status"] == "unknown"
    assert len(service.client.records["table0"]) == 2


@pytest.mark.asyncio
async def test_worker_failure_stops_without_replay(service, monkeypatch):
    _, parent = await setup_parent(service)
    samples = SampleService(service)
    ticket = samples.preview(parent, 1)

    def fail(*arguments, **keywords):
        raise OSError("worker unavailable")

    monkeypatch.setattr(samples.store, "execute", fail)
    result = samples.decide(parent, DecisionRequest.model_validate(decision(ticket)))
    assert result["status"] == "unknown"
    assert not any(tool == "createRecords" for tool, _ in service.client.calls)
    with pytest.raises(RunRefused):
        samples.preview(parent, 1)
