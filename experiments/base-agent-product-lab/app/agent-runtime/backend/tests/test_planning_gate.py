"""Graph-level tests: the interrupt must actually halt before any write."""
import pytest
from langgraph.types import Command

from agent_server.nocodb import AuditLog, GuardedWriter, WriteRefused
from agent_server.planning import DEFAULT_BASE_ID, build_plan_graph


class FakeClient:
    def __init__(self):
        self.calls = []

    def call_tool(self, name, arguments):
        self.calls.append((name, arguments))
        return {"id": "tbl_new", "title": arguments.get("title")}


class StubModel:
    """Returns a canned plan; no LLM call."""

    def __init__(self, payload):
        self.payload = payload

    async def complete_json(self, messages):
        return self.payload


PLAN_JSON = '{"title":"客户表","fields":[{"name":"姓名","type":"SingleLineText"},{"name":"金额","type":"Currency"}]}'


def token_of(events) -> str:
    """The ticket lives in the emitted event, not in committed state:
    LangGraph does not persist a node's return value while it is suspended."""
    for event in events:
        if event.get("status") == "awaiting_confirmation":
            return event["confirmation_token"]
    raise AssertionError("未收到 awaiting_confirmation 事件")


def build(writer, model_payload=PLAN_JSON):
    from langgraph.checkpoint.memory import InMemorySaver
    graph = build_plan_graph(writer, StubModel(model_payload)).compile(checkpointer=InMemorySaver())
    return graph


@pytest.mark.asyncio
async def test_interrupt_stops_before_write(tmp_path):
    client = FakeClient()
    guard = GuardedWriter(client, AuditLog(tmp_path / "a.jsonl"), allow_writes=True)
    graph = build(guard)
    config = {"configurable": {"thread_id": "t1"}}

    events = []
    async for chunk in graph.astream(
        {"messages": [], "request": "建一个客户表", "plan": None,
         "confirmation_token": None, "outcome": None},
        config, stream_mode="custom",
    ):
        events.append(chunk)

    assert client.calls == [], "中断时不得写入 NocoDB"
    assert any(e.get("status") == "awaiting_confirmation" for e in events)


@pytest.mark.asyncio
async def test_rejection_prevents_write(tmp_path):
    client = FakeClient()
    guard = GuardedWriter(client, AuditLog(tmp_path / "a.jsonl"), allow_writes=True)
    graph = build(guard)
    config = {"configurable": {"thread_id": "t2"}}

    events = []
    async for chunk in graph.astream(
        {"messages": [], "request": "建客户表", "plan": None,
         "confirmation_token": None, "outcome": None},
        config, stream_mode="custom",
    ):
        events.append(chunk)

    token = token_of(events)
    assert token

    async for _ in graph.astream(
        Command(resume={"approved": False, "token": token}), config, stream_mode="custom",
    ):
        pass

    assert client.calls == [], "拒绝后不得发生写入"


@pytest.mark.asyncio
async def test_approval_permits_exactly_one_write(tmp_path):
    client = FakeClient()
    guard = GuardedWriter(client, AuditLog(tmp_path / "a.jsonl"), allow_writes=True)
    graph = build(guard)
    config = {"configurable": {"thread_id": "t3"}}

    events = []
    async for chunk in graph.astream(
        {"messages": [], "request": "建客户表", "plan": None,
         "confirmation_token": None, "outcome": None},
        config, stream_mode="custom",
    ):
        events.append(chunk)
    token = token_of(events)

    async for _ in graph.astream(
        Command(resume={"approved": True, "token": token}), config, stream_mode="custom",
    ):
        pass

    assert len(client.calls) == 1, f"批准后应恰好一次写入，实际 {client.calls}"
    assert client.calls[0][0] == "createTable"
    submitted = client.calls[0][1]
    # Guarded against the live createTable inputSchema: baseId + title,
    # and each field keyed by "title".
    assert submitted["baseId"] == DEFAULT_BASE_ID
    assert all("title" in f and "name" not in f for f in submitted["fields"])


@pytest.mark.asyncio
async def test_invalid_plan_type_is_rejected(tmp_path):
    client = FakeClient()
    guard = GuardedWriter(client, AuditLog(tmp_path / "a.jsonl"), allow_writes=True)
    graph = build(guard, '{"title":"T","fields":[{"name":"A","type":"DropDatabase"}]}')
    config = {"configurable": {"thread_id": "t4"}}

    async for chunk in graph.astream(
        {"messages": [], "request": "建表", "plan": None,
         "confirmation_token": None, "outcome": None},
        config, stream_mode="custom",
    ):
        events = locals().get("events", [])
        events.append(chunk)

    assert any(e.get("type") == "plan_error" for e in events)
    assert client.calls == [], "非法字段类型必须在写入前被拦下"


@pytest.mark.asyncio
async def test_writes_disabled_means_no_commit(tmp_path):
    client = FakeClient()
    guard = GuardedWriter(client, AuditLog(tmp_path / "a.jsonl"), allow_writes=False)
    graph = build(guard)
    config = {"configurable": {"thread_id": "t5"}}

    async for _ in graph.astream(
        {"messages": [], "request": "建表", "plan": None,
         "confirmation_token": None, "outcome": None},
        config, stream_mode="custom",
    ):
        pass
    # Writes are disabled, so the guard refuses at the gate and the graph
    # never reaches the interrupt. There is nothing to resume.
    state = await graph.aget_state(config)
    assert state.values.get("outcome") == "refused"
    assert client.calls == []


def test_write_refused_importable():
    assert issubclass(WriteRefused, Exception)


@pytest.mark.asyncio
async def test_identical_request_does_not_create_twice(tmp_path):
    """T103 acceptance: multi-turn requests must not duplicate objects.

    Two identical asks on one thread should converge on the same pending
    ticket, so approving once yields exactly one table.
    """
    client = FakeClient()
    guard = GuardedWriter(client, AuditLog(tmp_path / "a.jsonl"), allow_writes=True)
    graph = build(guard)
    config = {"configurable": {"thread_id": "t6"}}

    events = []
    async for chunk in graph.astream(
        {"messages": [], "request": "建客户表", "plan": None,
         "confirmation_token": None, "outcome": None},
        config, stream_mode="custom",
    ):
        events.append(chunk)
    first = token_of(events)

    # Same operation previewed again must reuse the ticket. Arguments must match
    # PLAN_JSON exactly, otherwise the fingerprint differs and reuse is correct.
    again = guard.preview("createTable", {
        "baseId": DEFAULT_BASE_ID,
        "title": "客户表",
        "fields": [
            {"title": "姓名", "type": "SingleLineText"},
            {"title": "金额", "type": "Currency"},
        ],
    })
    assert again.token == first, "相同操作的重复预览必须复用同一令牌"
    assert guard.pending_count() == 1, "待确认操作不应重复登记"

    async for _ in graph.astream(
        Command(resume={"approved": True, "token": first}), config, stream_mode="custom",
    ):
        pass
    assert len(client.calls) == 1, f"应只创建一次，实际 {client.calls}"
