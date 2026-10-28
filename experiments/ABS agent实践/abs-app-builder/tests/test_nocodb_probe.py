from __future__ import annotations

import asyncio
from typing import Any

import httpx

import pytest

from abs_agent.adapters import (
    NocoDBCanarySafetyError,
    NocoDBMCPProbe,
    NocoDBWriteCanary,
    NocoDBWriteUnknown,
)
from abs_agent.api import create_app
from abs_agent.mcp import MCPError


class FakeClient:
    server_info = {"name": "fake-nocodb", "version": "1.0"}
    protocol_version = "2024-11-05"

    def call_tool(self, name: str, arguments: dict[str, Any], *, read_only: bool = True) -> Any:
        assert read_only is True
        if name == "whoami":
            return {
                "user": {"id": "private-user-id", "email": "private@example.com"},
                "grant": {
                    "kind": "api_key",
                    "tools": ["*"],
                    "scopes": [{"resource_type": "base", "resource_id": "base_demo"}],
                },
            }
        if name == "getBaseInfo":
            return {"id": "base_demo", "title": "ABS_AGENT_LAB", "workspace_id": "ws_demo"}
        if name == "getTablesList":
            return {"list": [{"id": "tbl_1", "title": "Projects"}, {"id": "tbl_2", "title": "Tasks"}]}
        if name == "getTableSchema":
            return {
                "id": arguments["tableId"],
                "fields": [{"id": "fld_1", "title": "Name", "type": "SingleLineText"}],
                "views": [{"id": "view_1", "title": "All", "view_type": "grid"}],
            }
        raise AssertionError(name)


def test_probe_is_read_only_and_redacts_identity() -> None:
    snapshot = NocoDBMCPProbe(FakeClient(), "base_demo").probe()
    rendered = str(snapshot)
    assert snapshot["mode"] == "read_only"
    assert snapshot["capabilities"]["write_enabled_in_this_adapter"] is False
    assert snapshot["identity"]["target_base_explicitly_scoped"] is True
    assert snapshot["base"]["table_count"] == 2
    assert "id" not in snapshot["base"]
    assert "id" not in snapshot["tables"][0]
    assert len(snapshot["base"]["id_digest"]) == 16
    assert snapshot["page"]["complete"] is True
    assert "private-user-id" not in rendered
    assert "private@example.com" not in rendered
    assert len(snapshot["digest"]) == 64


def test_probe_api_returns_redacted_snapshot(tmp_path) -> None:
    async def check() -> None:
        app = create_app(tmp_path, NocoDBMCPProbe(FakeClient(), "base_demo"))
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/platform/probe")
        assert response.status_code == 200
        assert response.json()["mode"] == "read_only"
        assert "private@example.com" not in response.text

    asyncio.run(check())


class FakeWriteClient:
    server_info = {"name": "fake-nocodb", "version": "1.0"}
    protocol_version = "2024-11-05"

    def __init__(self, *, base_title: str = "ABS_AGENT_LAB_TEST", fail_create_transport: bool = False):
        self.base_title = base_title
        self.fail_create_transport = fail_create_transport
        self.rows: list[dict[str, Any]] = []
        self.calls: list[tuple[str, bool]] = []

    def call_indirect_tool(
        self, name: str, arguments: dict[str, Any], *, read_only: bool = True
    ) -> Any:
        self.calls.append((name, read_only))
        assert name == "createTable"
        assert read_only is False
        if self.fail_create_transport:
            raise MCPError("lost response", kind="transport")
        return {"id": "tbl_private", "title": arguments["title"]}

    def call_tool(self, name: str, arguments: dict[str, Any], *, read_only: bool = True) -> Any:
        self.calls.append((name, read_only))
        if name == "getBaseInfo":
            return {"id": "base_demo", "title": self.base_title}
        if name == "getTablesList":
            return {"list": []}
        if name == "getTableSchema":
            return {
                "id": "tbl_private",
                "fields": [
                    {"title": "Name", "type": "SingleLineText"},
                    {"title": "Status", "type": "SingleSelect"},
                    {"title": "Score", "type": "Number"},
                    {"title": "Run Ref", "type": "SingleLineText"},
                ],
            }
        if name == "createRecords":
            assert read_only is False
            self.rows = [
                {"id": f"rec_{index}", "fields": record["fields"]}
                for index, record in enumerate(arguments["records"], 1)
            ]
            return {"records": self.rows}
        if name == "queryRecords":
            return {"records": self.rows}
        raise AssertionError(name)


def test_write_canary_requires_explicit_enable_before_network() -> None:
    client = FakeWriteClient()
    canary = NocoDBWriteCanary(client, "base_demo", "ABS_AGENT_LAB_TEST", enabled=False)
    with pytest.raises(NocoDBCanarySafetyError, match="未启用"):
        canary.run("ABS_AGENT_DEMO_TEST", "run-test")
    assert client.calls == []


def test_write_canary_rejects_wrong_base_title_before_write() -> None:
    client = FakeWriteClient(base_title="PRODUCTION")
    canary = NocoDBWriteCanary(client, "base_demo", "ABS_AGENT_LAB_TEST", enabled=True)
    with pytest.raises(NocoDBCanarySafetyError, match="标题不匹配"):
        canary.run("ABS_AGENT_DEMO_TEST", "run-test")
    assert not any(read_only is False for _, read_only in client.calls)


def test_write_canary_creates_and_verifies_synthetic_fixture() -> None:
    client = FakeWriteClient()
    checkpoints: list[dict[str, Any]] = []
    canary = NocoDBWriteCanary(
        client,
        "base_demo",
        "ABS_AGENT_LAB_TEST",
        enabled=True,
        checkpoint=checkpoints.append,
    )
    result = canary.run("ABS_AGENT_DEMO_TEST", "run-test")
    assert result["status"] == "VERIFIED"
    assert result["verification"]["record_count"] == 3
    assert result["verification"]["score_sum"] == 16
    assert "tbl_private" not in str(result)
    assert checkpoints[0]["state"] == "INTENT_RECORDED"
    assert checkpoints[-1]["state"] == "VERIFIED"
    assert client.calls.count(("createTable", False)) == 1
    assert client.calls.count(("createRecords", False)) == 1


def test_write_canary_does_not_retry_unknown_table_create() -> None:
    client = FakeWriteClient(fail_create_transport=True)
    checkpoints: list[dict[str, Any]] = []
    canary = NocoDBWriteCanary(
        client,
        "base_demo",
        "ABS_AGENT_LAB_TEST",
        enabled=True,
        checkpoint=checkpoints.append,
    )
    with pytest.raises(NocoDBWriteUnknown, match="不得自动重试"):
        canary.run("ABS_AGENT_DEMO_TEST", "run-test")
    assert client.calls.count(("createTable", False)) == 1
    assert checkpoints[-1]["state"] == "UNKNOWN"


def test_canary_evidence_api_serves_only_controlled_write_evidence(tmp_path) -> None:
    async def check() -> None:
        evidence_path = tmp_path / "canary.json"
        evidence_path.write_text(
            '{"mode":"controlled_live_write","status":"VERIFIED","target":{}}',
            encoding="utf-8",
        )
        app = create_app(tmp_path / "data", canary_evidence_path=evidence_path)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/evidence/nocodb-canary")
        assert response.status_code == 200
        assert response.json()["status"] == "VERIFIED"

    asyncio.run(check())


def test_real_application_evidence_api_serves_confirmed_execution(tmp_path) -> None:
    async def check() -> None:
        evidence_path = tmp_path / "real-app.json"
        evidence_path.write_text(
            '{"mode":"confirmed_plan_execution","status":"VERIFIED","target":{}}',
            encoding="utf-8",
        )
        app = create_app(tmp_path / "data", real_app_evidence_path=evidence_path)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/evidence/real-application")
        assert response.status_code == 200
        assert response.json()["status"] == "VERIFIED"

    asyncio.run(check())

