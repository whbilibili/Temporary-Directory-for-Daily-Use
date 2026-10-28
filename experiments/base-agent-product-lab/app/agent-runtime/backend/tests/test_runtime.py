import asyncio
import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from agent_server.main import app, sessions
from agent_server.model import CompatibleModel, Settings
from agent_server.runtime import build_graph, stream_turn
from agent_server.tools import execute_tool


@pytest.fixture(autouse=True)
def demo_api(monkeypatch):
    from agent_server import main
    monkeypatch.setattr(main, "settings", Settings())
    monkeypatch.setattr(main, "graph", build_graph(Settings()))
    sessions.clear()


def test_tool_data_and_parameter_boundary():
    assert execute_tool("summarize_sales", {})["total_amount"] == 56000
    assert execute_tool("summarize_sales", {"min_amount": 20000})["count"] == 1
    for name, args in [("delete_database", {}), ("summarize_sales", {"min_amount": -1}),
                       ("summarize_sales", {"extra": "unexpected"})]:
        with pytest.raises(ValueError):
            execute_tool(name, args)


def read_events(response):
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_http_stream_and_session_isolation():
    sessions.clear()
    with TestClient(app) as client:
        assert client.get("/health").json()["status"] == "ok"
        key = str(uuid4())
        result = client.post("/api/chat", json={"conversation_id": key, "message": "统计商机金额"})
        events = read_events(result)
        assert events[-1] == {"type": "done"}
        assert next(e for e in events if e["type"] == "tool_result")["result"]["total_amount"] == 56000
        assert "56,000" in "".join(e["text"] for e in events if e["type"] == "text_delta")
        client.post("/api/chat", json={"conversation_id": key, "message": "介绍能力"})
        other = str(uuid4())
        client.post("/api/chat", json={"conversation_id": other, "message": "你好"})
        assert len(sessions[key].turns) == 2
        assert len(sessions[other].turns) == 1
        assert all(m["role"] != "system" for turn in sessions[key].turns for m in turn)
        assert client.post("/api/chat", json={"conversation_id": key, "message": "  "}).status_code == 422
        assert client.post("/api/chat", json={"conversation_id": "bad", "message": "你好"}).status_code == 422


def test_loop_budget_stops_repeated_tool_calls():
    class LoopModel:
        async def generate(self, messages, emit):
            return {"role": "assistant", "content": None, "tool_calls": [{"id": "call",
                "type": "function", "function": {"name": "summarize_sales", "arguments": "{}"}}]}

    async def run():
        graph = build_graph(Settings(max_rounds=2), LoopModel())
        with pytest.raises(RuntimeError, match="轮数上限"):
            async for _ in stream_turn(graph, [], "统计"):
                pass
    asyncio.run(run())


def test_live_adapter_assembles_fragmented_tool_call():
    chunks = [
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_1", "function": {"name": "summarize_sales", "arguments": "{\"min_"}}]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": "amount\": 20000}"}}]}}]},
    ]
    async def run():
        def handle(request):
            assert json.loads(request.content)["stream"] is True
            return httpx.Response(200, text="".join("data: " + json.dumps(c) + "\n\n" for c in chunks) + "data: [DONE]\n\n")
        model = CompatibleModel(Settings(mode="live", base_url="https://example.test/v1", model="test"), httpx.MockTransport(handle))
        result = await model.generate([{"role": "user", "content": "统计"}], lambda _: None)
        assert json.loads(result["tool_calls"][0]["function"]["arguments"]) == {"min_amount": 20000}
    asyncio.run(run())


def test_upstream_error_does_not_expose_body_or_key():
    async def run():
        transport = httpx.MockTransport(lambda _: httpx.Response(401, text="secret-upstream-data"))
        model = CompatibleModel(Settings(mode="live", base_url="https://example.test/v1", model="test", api_key="secret-key"), transport)
        with pytest.raises(RuntimeError) as caught:
            await model.generate([], lambda _: None)
        assert "401" in str(caught.value)
        assert "secret" not in str(caught.value)
    asyncio.run(run())


