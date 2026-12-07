import json
from hashlib import sha256

import httpx
from langchain_openai import ChatOpenAI
from test_plan_schema import sample_plan

from abs_builder.agent import executor, planner
from abs_builder.builds.compiler import Step
from abs_builder.settings import Settings


def chat_response(request, message):
    return httpx.Response(
        200,
        request=request,
        json={
            "id": "offline-fixture",
            "object": "chat.completion",
            "created": 0,
            "model": "offline-fixture-model",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "tool_calls"
                    if message.get("tool_calls")
                    else "stop",
                    "message": message,
                }
            ],
        },
    )


def call(name, arguments):
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": "call_1",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)},
            }
        ],
    }


def model_with_fixture(handler):
    return ChatOpenAI(
        model="offline-fixture-model",
        api_key="offline-fixture-key",
        base_url="https://model.invalid/v1",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        use_responses_api=False,
    )


def test_real_agent_harness_validates_structured_result_and_writes_local_checkpoint(
    monkeypatch, tmp_path, caplog
):
    def response(request):
        payload = json.loads(request.content)
        titles = {tool["function"]["name"] for tool in payload["tools"]}
        assert {"PlannerTurn", "get_nocodb_capabilities"}.issubset(titles)
        assert "task" not in titles
        return chat_response(
            request,
            call(
                "PlannerTurn",
                {"kind": "plan_ready", "reply": "方案", "plan": sample_plan()},
            ),
        )

    monkeypatch.setattr(planner, "chat_model", lambda _: model_with_fixture(response))
    path = tmp_path / "checkpoint.sqlite3"
    with caplog.at_level("INFO", logger="uvicorn.error.abs_builder.model"):
        result = planner.run_planner(
            Settings(_env_file=None, checkpoint_path=path, validation_only=True),
            "test-thread",
            "客户管理",
            None,
            message_id="test-message",
        )
    assert result.plan.app.name == "客户管理"
    assert path.stat().st_size > 0
    log = next(
        record.getMessage()
        for record in caplog.records
        if "Model response" in record.msg
    )
    expected_ref = sha256(b"offline-fixture").hexdigest()[:16]
    assert "reference=test-thread/test-message" in log
    assert "model='offline-fixture-model'" in log
    assert "call_id=" in log
    assert f"provider_ref={expected_ref}" in log
    assert "客户管理" not in log
    assert "offline-fixture-key" not in log


def test_build_subagent_gets_a_no_argument_dispatch_tool(monkeypatch, caplog):
    sent = []

    def response(request):
        payload = json.loads(request.content)
        tools = {
            tool["function"]["name"]: tool["function"] for tool in payload["tools"]
        }
        assert "task" not in tools
        assert not tools["execute_step"]["parameters"]["properties"]
        if any(message["role"] == "tool" for message in payload["messages"]):
            return chat_response(request, {"role": "assistant", "content": "已处理。"})
        return chat_response(request, call("execute_step", {}))

    monkeypatch.setattr(executor, "chat_model", lambda _: model_with_fixture(response))
    settings = Settings(_env_file=None, validation_only=True)
    with caplog.at_level("INFO", logger="uvicorn.error.abs_builder.model"):
        executor.execute_confirmed_step(
            settings,
            Step("table:test", "tables", "create_table", "test", (), {}),
            lambda: sent.append(True),
            reference="test-run/table:test/1",
        )
    assert sent == [True]
    assert any(
        "agent=confirmed-build-step reference=test-run/table:test/1"
        in record.getMessage()
        for record in caplog.records
    )
