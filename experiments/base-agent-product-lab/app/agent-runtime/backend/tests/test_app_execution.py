"""Offline execution-control evidence; adapter results are simulated."""
import json
from pathlib import Path

import pytest

from agent_server.app_execution import AppRunStore, RunRefused


@pytest.fixture
def raw():
    return json.loads((Path(__file__).resolve().parents[4]
                       / "data/app-spec/requirements-defects.json").read_text())


class FakeAdapter:
    def __init__(self, fail_at=None, crash=False):
        self.calls = []
        self.fail_at = fail_at
        self.crash = crash

    def execute(self, tool, arguments, operation_id):
        self.calls.append((tool, arguments, operation_id))
        if len(self.calls) == self.fail_at:
            if self.crash:
                raise SystemExit("simulated crash")
            raise TimeoutError("simulated unknown platform result")
        if tool == "nocodb_insert_records":
            return {"status": "succeeded", "record_ids": {
                record["key"]: f"fake-{record['key']}" for record in arguments["records"]}}
        if tool == "nocodb_get_app_snapshot":
            return {"status": "succeeded", "snapshot": {"simulated": True}}
        return {"status": "succeeded", "id": f"fake-resource-{len(self.calls)}"}


def preview(store, raw):
    return store.preview(raw, owner="alice", user_bindings={"demo_owner": "fake-user-id"})


def approve(store, ticket):
    return store.decide(ticket["run_id"], owner="alice", token=ticket["confirmation_token"],
                        plan_hash=ticket["plan_hash"], approved=True)


def test_approval_and_reference_resolution(tmp_path, raw):
    store = AppRunStore(tmp_path)
    ticket = preview(store, raw)
    adapter = FakeAdapter()
    with pytest.raises(RunRefused):
        store.execute(ticket["run_id"], owner="alice", adapter=adapter)
    assert adapter.calls == []
    approve(store, ticket)
    result = store.execute(ticket["run_id"], owner="alice", adapter=adapter)
    assert result["status"] == "executed_unverified"
    assert len(adapter.calls) == 8
    assert adapter.calls[1][1]["app_id"] == "fake-resource-1"
    relation = adapter.calls[3][1]
    assert relation["source_table_id"] == "fake-resource-3"
    assert relation["target_table_id"] == "fake-resource-2"
    assert relation["options"]["related_table_id"] == "fake-resource-2"
    assert adapter.calls[5][1]["records"][0]["values"]["owner"] == "fake-user-id"
    assert adapter.calls[6][1]["records"][0]["values"]["requirement"] == "fake-req-001"
    assert "token_hash" not in result
    with pytest.raises(RunRefused):
        approve(store, ticket)
    with pytest.raises(RunRefused):
        store.execute(ticket["run_id"], owner="alice", adapter=adapter)
    assert len(adapter.calls) == 8


@pytest.mark.parametrize("case", ["owner", "token", "hash", "expired", "rejected"])
def test_bad_approvals_zero_calls(tmp_path, raw, case):
    clock = [100.0]
    store = AppRunStore(tmp_path, clock=lambda: clock[0])
    ticket = preview(store, raw)
    adapter = FakeAdapter()
    kwargs = {"owner": "alice", "token": ticket["confirmation_token"],
              "plan_hash": ticket["plan_hash"], "approved": True}
    if case == "owner":
        kwargs["owner"] = "bob"
    elif case == "token":
        kwargs["token"] = "not-a-token"
    elif case == "hash":
        kwargs["plan_hash"] = "wrong-version"
    elif case == "expired":
        clock[0] += 901
    else:
        kwargs["approved"] = False
    if case == "rejected":
        assert store.decide(ticket["run_id"], **kwargs)["status"] == "rejected"
    else:
        with pytest.raises(RunRefused):
            store.decide(ticket["run_id"], **kwargs)
    with pytest.raises(RunRefused):
        store.execute(ticket["run_id"], owner="bob", adapter=adapter)
    with pytest.raises(RunRefused):
        store.execute(ticket["run_id"], owner="alice", adapter=adapter)
    assert adapter.calls == []


def test_restart_preserves_approval_and_completed_steps(tmp_path, raw):
    store = AppRunStore(tmp_path)
    ticket = preview(store, raw)
    store = AppRunStore(tmp_path)
    approve(store, ticket)
    adapter = FakeAdapter()
    partial = store.execute(ticket["run_id"], owner="alice", adapter=adapter, max_steps=3)
    assert partial["status"] == "paused"
    assert len(adapter.calls) == 3
    store = AppRunStore(tmp_path)
    result = store.execute(ticket["run_id"], owner="alice", adapter=adapter)
    assert result["status"] == "executed_unverified"
    assert len(adapter.calls) == 8
    assert len({call[2] for call in adapter.calls}) == 8


@pytest.mark.parametrize("crash", [False, True])
def test_unknown_or_crash_never_replays(tmp_path, raw, crash):
    store = AppRunStore(tmp_path)
    ticket = preview(store, raw)
    approve(store, ticket)
    adapter = FakeAdapter(fail_at=3, crash=crash)
    if crash:
        with pytest.raises(SystemExit):
            store.execute(ticket["run_id"], owner="alice", adapter=adapter)
    else:
        assert store.execute(ticket["run_id"], owner="alice", adapter=adapter)[
            "status"] == "unknown"
    store = AppRunStore(tmp_path)
    try:
        result = store.execute(ticket["run_id"], owner="alice", adapter=adapter)
        assert result["status"] == "unknown"
    except RunRefused:
        pass  # already in explicit unknown, no safe automatic replay
    assert len(adapter.calls) == 3


@pytest.mark.parametrize("field", ["spec", "bindings"])
def test_changed_plan_or_user_binding_refused(tmp_path, raw, field):
    store = AppRunStore(tmp_path)
    ticket = preview(store, raw)
    approve(store, ticket)
    path = tmp_path / f"{ticket['run_id']}.json"
    persisted = json.loads(path.read_text())
    if field == "spec":
        persisted["spec"]["target_space_id"] = "another-space"
    else:
        persisted["user_bindings"]["demo_owner"] = "another-user"
    path.write_text(json.dumps(persisted))
    adapter = FakeAdapter()
    with pytest.raises(RunRefused):
        store.execute(ticket["run_id"], owner="alice", adapter=adapter)
    assert adapter.calls == []


def test_concurrent_worker_refused(tmp_path, raw):
    store = AppRunStore(tmp_path)
    ticket = preview(store, raw)
    approve(store, ticket)
    adapter = FakeAdapter()
    with store._lock(ticket["run_id"]), pytest.raises(RunRefused, match="already executing"):
        AppRunStore(tmp_path).execute(ticket["run_id"], owner="alice", adapter=adapter)
    assert adapter.calls == []


def test_missing_user_binding_refused(tmp_path, raw):
    with pytest.raises(RunRefused, match="user reference"):
        AppRunStore(tmp_path).preview(raw, owner="alice", user_bindings={})


@pytest.mark.parametrize("bad_result", [None, {"status": "succeeded"},
                                       {"status": "partial", "id": "partial-id"}])
def test_bad_result_stops_next_step(tmp_path, raw, bad_result):
    store = AppRunStore(tmp_path)
    ticket = preview(store, raw)
    approve(store, ticket)

    class BadAdapter(FakeAdapter):
        def execute(self, *args):
            super().execute(*args)
            return bad_result

    adapter = BadAdapter()
    result = store.execute(ticket["run_id"], owner="alice", adapter=adapter)
    assert result["status"] == "unknown"
    assert len(adapter.calls) == 1
