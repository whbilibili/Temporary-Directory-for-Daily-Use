"""Safety-gate tests. These are the evidence that no write happens without
confirmation; every one is written to fail if the guard regresses."""
import json

import pytest

from agent_server.nocodb import (
    ALLOWED_WRITES,
    FORBIDDEN_TOOLS,
    AuditLog,
    GuardedWriter,
    NocoDBClient,
    WriteRefused,
    fingerprint,
)


class FakeClient:
    """Stands in for the network. Records what was actually sent."""

    def __init__(self, result=None):
        self.calls: list[tuple[str, dict]] = []
        self.result = result if result is not None else {"id": "tbl_123", "title": "客户表"}

    def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return self.result


@pytest.fixture
def writer(tmp_path):
    client = FakeClient()
    guard = GuardedWriter(client, AuditLog(tmp_path / "audit.jsonl"), allow_writes=True)
    return guard, client, tmp_path / "audit.jsonl"


def test_preview_sends_nothing(writer):
    guard, client, _ = writer
    guard.preview("createTable", {"table_name": "客户表"})
    assert client.calls == [], "preview 阶段不得向 NocoDB 发出任何请求"


def test_confirm_is_single_use(writer):
    guard, client, _ = writer
    token = guard.preview("createTable", {"table_name": "客户表"}).token
    guard.confirm(token)
    with pytest.raises(WriteRefused, match="已被使用"):
        guard.confirm(token)
    assert len(client.calls) == 1, "重复确认必须只执行一次"


def test_forbidden_tools_are_always_refused(tmp_path):
    client = FakeClient()
    guard = GuardedWriter(client, AuditLog(tmp_path / "a.jsonl"), allow_writes=True)
    for tool in sorted(FORBIDDEN_TOOLS):
        with pytest.raises(WriteRefused):
            guard.preview(tool, {})
    assert client.calls == [], "禁用工具一次都不能发出去"


def test_non_allowlisted_write_is_refused(tmp_path):
    client = FakeClient()
    guard = GuardedWriter(client, AuditLog(tmp_path / "a.jsonl"), allow_writes=True)
    with pytest.raises(WriteRefused, match="未在写入白名单"):
        guard.preview("createWorkflow", {})
    assert client.calls == []


def test_writes_disabled_by_default(tmp_path):
    client = FakeClient()
    guard = GuardedWriter(client, AuditLog(tmp_path / "a.jsonl"), allow_writes=False)
    with pytest.raises(WriteRefused, match="写操作在当前配置下关闭"):
        guard.preview("createTable", {})
    assert client.calls == []


def test_expired_token_is_refused(tmp_path):
    client = FakeClient()
    guard = GuardedWriter(client, AuditLog(tmp_path / "a.jsonl"),
                          allow_writes=True, ttl_seconds=-1)
    token = guard.preview("createTable", {"table_name": "T"}).token
    with pytest.raises(WriteRefused, match="过期"):
        guard.confirm(token)
    assert client.calls == []


def test_fingerprint_detects_argument_swap():
    a = fingerprint("createTable", {"title": "A", "fields": []})
    b = fingerprint("createTable", {"title": "B", "fields": []})
    c = fingerprint("createTable", {"fields": [], "title": "A"})  # key order differs
    assert a != b, "不同参数必须产生不同指纹"
    assert a == c, "指纹应对键顺序稳定，否则会产生误报"


def test_reject_clears_pending_without_writing(writer):
    guard, client, _ = writer
    token = guard.preview("createTable", {"table_name": "T"}).token
    guard.reject(token)
    assert guard.pending_count() == 0
    with pytest.raises(WriteRefused):
        guard.confirm(token)
    assert client.calls == []


def test_audit_log_records_refusal_and_commit(writer):
    guard, _client, log_path = writer
    with pytest.raises(WriteRefused):
        guard.preview("deleteTable", {})
    token = guard.preview("createTable", {"table_name": "客户表"}).token
    guard.confirm(token)
    events = [json.loads(line) for line in log_path.read_text().splitlines()]
    kinds = [e["event"] for e in events]
    assert "refused" in kinds and "preview" in kinds and "commit_ok" in kinds
    assert all("ts" in e for e in events), "每条审计记录都要有时间戳"


def test_client_rejects_bad_url_and_missing_key():
    with pytest.raises(ValueError, match="http"):
        NocoDBClient("localhost:8080", "key")
    with pytest.raises(ValueError, match="API key"):
        NocoDBClient("http://localhost:8080", "")


def test_allowlist_is_deliberately_narrow():
    assert ALLOWED_WRITES == {"createTable", "createField", "createBase"}
    assert not (ALLOWED_WRITES & FORBIDDEN_TOOLS)


def test_is_error_response_is_not_treated_as_success():
    """MCP reports tool failures as successful JSON-RPC with isError=True.

    Observed live: createTable before listTools returned
    {"result":{"content":[{"text":"MCP error -32602: Tool createTable not found"}],
    "isError":true}}. Without this check the failure text is returned as if it
    were the created object, and the UI reports a committed write.
    """
    from agent_server.nocodb import _unwrap

    failure = {"result": {"content": [
        {"type": "text", "text": "MCP error -32602: Tool createTable not found"}],
        "isError": True}}
    with pytest.raises(WriteRefused, match="not found"):
        _unwrap(failure)


def test_non_error_text_payload_is_still_returned():
    from agent_server.nocodb import _unwrap

    ok = {"result": {"content": [{"type": "text", "text": '{"id":"t1","title":"T"}'}]}}
    assert _unwrap(ok) == {"id": "t1", "title": "T"}


def test_pending_confirmation_survives_process_restart(tmp_path):
    """Regression: the ticket must outlive the process.

    LangGraph's checkpointer restores the suspended graph, but the token lives
    in GuardedWriter. Observed live before this fix: restart restored the graph
    and then confirm() failed with "token not found", so an approval the user
    had already granted silently became unusable.
    """
    log = tmp_path / "audit.jsonl"

    first_client = FakeClient()
    first = GuardedWriter(first_client, AuditLog(log), allow_writes=True)
    token = first.preview("createTable", {"baseId": "b1", "title": "T"}).token

    # Simulate a restart: brand-new writer over the same audit log.
    second_client = FakeClient()
    second = GuardedWriter(second_client, AuditLog(log), allow_writes=True)
    assert second.pending_count() == 1, "重启后应恢复待确认令牌"

    second.confirm(token)
    assert len(second_client.calls) == 1, "重启后应能用原令牌完成写入"
    assert first_client.calls == [], "旧进程不应再发请求"


def test_expired_pending_is_not_restored(tmp_path):
    log = tmp_path / "audit.jsonl"
    client = FakeClient()
    GuardedWriter(client, AuditLog(log), allow_writes=True).preview("createTable", {"title": "T"})

    revived = GuardedWriter(FakeClient(), AuditLog(log), allow_writes=True, ttl_seconds=-1)
    assert revived.pending_count() == 0, "过期令牌不应被恢复"


def test_committed_token_is_not_replayable_after_restart(tmp_path):
    """Regression: a spent ticket must stay spent across a restart.

    Without TERMINAL_EVENTS filtering, _load_pending would resurrect every
    committed token and a replayed approval would create a duplicate table —
    silently defeating the "multi-turn must not duplicate" requirement.
    """
    log = tmp_path / "audit.jsonl"
    first_client = FakeClient()
    first = GuardedWriter(first_client, AuditLog(log), allow_writes=True)
    token = first.preview("createTable", {"baseId": "b1", "title": "T"}).token
    first.confirm(token)
    assert len(first_client.calls) == 1

    replay_client = FakeClient()
    revived = GuardedWriter(replay_client, AuditLog(log), allow_writes=True)
    assert revived.pending_count() == 0, "已提交的令牌不应被恢复"
    with pytest.raises(WriteRefused):
        revived.confirm(token)
    assert replay_client.calls == [], "重放不得再触发写入"


def test_rejected_token_is_not_resurrected(tmp_path):
    log = tmp_path / "audit.jsonl"
    first = GuardedWriter(FakeClient(), AuditLog(log), allow_writes=True)
    token = first.preview("createTable", {"title": "T"}).token
    first.reject(token)

    revived = GuardedWriter(FakeClient(), AuditLog(log), allow_writes=True)
    assert revived.pending_count() == 0, "已拒绝的令牌不应被恢复"
