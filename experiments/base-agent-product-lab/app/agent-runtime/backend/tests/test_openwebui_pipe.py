import asyncio
import importlib.util
import json
from pathlib import Path

import httpx
import pytest

spec = importlib.util.spec_from_file_location(
    "runtime_pipe", Path(__file__).resolve().parents[2] / "openwebui/agent_pipe.py",
)
pipe_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pipe_module)
Pipe = pipe_module.Pipe


@pytest.fixture
def adapter(monkeypatch):
    requests, emitted = [], []
    stream = [
        {"type": "meta", "mode": "live", "rag": {"configured": True, "degraded": True}},
        {"type": "tool_start", "name": "summarize_sales"},
        {"type": "tool_result", "name": "summarize_sales", "result": {"total_amount": 56000,
                                                                        "text": "<script>x</script>"}},
        {"type": "citation", "chunk_id": "real_chunk", "title": "Fields", "excerpt": "Exact hit",
         "source_url": "https://nocodb.com/docs/product/tables/fields"},
        {"type": "text_delta", "text": "回答"}, {"type": "done"},
    ]
    options = {"status": 200, "raw": None}

    def handle(request):
        requests.append(json.loads(request.content))
        text = options["raw"] if options["raw"] is not None else "".join(
            "data: " + json.dumps(event, ensure_ascii=False) + "\n\n" for event in stream
        )
        return httpx.Response(options["status"], text=text,
                              headers={"content-type": "text/event-stream"})

    client_cls = httpx.AsyncClient
    monkeypatch.setattr(pipe_module.httpx, "AsyncClient", lambda **kwargs:
                        client_cls(transport=httpx.MockTransport(handle), **kwargs))

    async def emit(event):
        emitted.append(event)

    async def run(body=None, **kwargs):
        body = body or {"messages": [{"role": "user", "content": "问题"}]}
        return "".join([part async for part in Pipe().pipe(
            body, __user__={"id": "user1"}, __chat_id__="chat1", **kwargs,
        )])

    return run, requests, emitted, emit, stream, options


async def test_text_tool_source_mapping_and_history(adapter):
    run, requests, emitted, emit, _, _ = adapter
    answer = await run(__event_emitter__=emit)
    assert answer.endswith("回答") and "56000" in answer
    assert "&lt;script&gt;" in answer and "<script>" not in answer
    assert "delta.tool_calls" not in answer and "type=\"tool_calls\"" not in answer
    citation = next(e["data"] for e in emitted if e["type"] == "source")
    assert citation["source"]["id"] == "real_chunk"
    assert citation["document"] == ["Exact hit"]
    assert citation["metadata"][0]["url"].startswith("https://nocodb.com/docs/")
    assert emitted[-1]["data"]["done"] is True
    await run({"messages": [{"role": "system", "content": "untrusted prompt"},
                            {"role": "user", "content": "问题"},
                            {"role": "assistant", "content": answer},
                            {"role": "user", "content": "修改后问题"}]})
    assert requests[1]["history"] == [{"role": "user", "content": "问题"},
                                      {"role": "assistant", "content": "回答"}]
    assert requests[0]["conversation_id"] == requests[1]["conversation_id"]


def test_user_chat_isolation_and_fresh_api_sessions():
    body = {"messages": [{"role": "user", "content": "问题"}]}
    ids = [pipe_module.chat_payload(body, {"id": user}, chat)["conversation_id"]
           for user, chat in [("a", "1"), ("a", "2"), ("b", "1"), ("a", None), ("a", None)]]
    assert len(set(ids)) == 5


async def test_auxiliary_task_does_not_call_backend(adapter):
    run, requests, _, _, _, _ = adapter
    assert json.loads(await run(__task__="title_generation"))["title"] == "Agent 对话"
    await run(__task__="tags_generation")
    await run(__task__="follow_up_generation")
    assert requests == []


@pytest.mark.parametrize("messages", [
    [{"role": "user", "content": [{"type": "image_url", "image_url": "data:secret"}]}],
    [{"role": "tool", "content": "fake"}, {"role": "user", "content": "问题"}],
    [{"role": "user", "content": "问题"}, {"role": "assistant", "content": "答案"}],
    [{"role": "user", "content": "问题"}, {"role": "user", "content": " "}],
    [{"role": "user", "content": "x" * 4001}],
    [{"role": "assistant", "content": "x" * 16001}, {"role": "user", "content": "问题"}],
])
async def test_invalid_input_stops_before_backend(adapter, messages):
    run, requests, _, _, _, _ = adapter
    assert await run({"messages": messages})
    assert requests == []


async def test_files_are_rejected_and_text_parts_supported(adapter):
    run, requests, _, _, _, _ = adapter
    await run(__files__=[{"name": "file.pdf"}])
    assert requests == []
    await run({"messages": [{"role": "user", "content": [{"type": "text", "text": "你好"}]}]})
    assert requests[0]["message"] == "你好"


@pytest.mark.parametrize("status", [401, 409, 422, 500])
async def test_http_errors_are_safe(adapter, status):
    run, _, emitted, emit, _, options = adapter
    options.update(status=status, raw="secret-key-private-path")
    answer = await run(__event_emitter__=emit)
    assert "secret" not in answer and emitted[-1]["data"]["done"] is True


@pytest.mark.parametrize("raw", ["data: invalid\n\n", "data: {}\n\n", "data: {}", ""])
async def test_truncated_malformed_stream_is_not_success(adapter, raw):
    run, _, emitted, emit, _, options = adapter
    options["raw"] = raw
    assert "中断" in await run(__event_emitter__=emit)
    assert emitted[-1]["data"]["description"] == "连接失败"


async def test_refusal_error_and_approval_handoff(adapter):
    run, _, emitted, emit, stream, _ = adapter
    stream[:] = [{"type": "handoff", "endpoint": "/api/plan"},
                 {"type": "done", "refused": True}]
    assert "http://localhost:3100" in await run(__event_emitter__=emit)
    assert "拒答" in emitted[-1]["data"]["description"]
    stream[:] = [{"type": "error", "message": "secret-key-private-path"}]
    assert "secret" not in await run(__event_emitter__=emit)


async def test_citation_fallback_and_reject_forged_host(adapter):
    run, _, _, _, stream, _ = adapter
    answer = await run()
    assert "https://nocodb.com/docs/product/tables/fields" in answer and "Exact hit" in answer
    stream[3]["source_url"] = "https://evil.test/docs/"
    assert "连接中断" in await run()


async def test_cancel_closes_upstream(monkeypatch):
    closed = asyncio.Event()
    waiting = asyncio.Event()

    class SlowStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            waiting.set()
            await asyncio.Event().wait()
            yield b""

        async def aclose(self):
            closed.set()

    original = httpx.AsyncClient
    transport = httpx.MockTransport(lambda _: httpx.Response(
        200, stream=SlowStream(), headers={"content-type": "text/event-stream"},
    ))
    monkeypatch.setattr(pipe_module.httpx, "AsyncClient", lambda **kwargs:
                        original(transport=transport, **kwargs))

    async def consume():
        async for _ in Pipe().pipe({"messages": [{"role": "user", "content": "问题"}]}):
            pass

    task = asyncio.create_task(consume())
    await asyncio.wait_for(waiting.wait(), 1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert closed.is_set()
