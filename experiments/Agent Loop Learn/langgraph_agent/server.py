"""
server.py —— OpenAI 兼容网关（连接 LangGraph 与 Open WebUI 的桥梁）

为什么需要这一层
─────────────────────────────────────────────────────────
LangGraph 官方**没有**可免费自托管的 `langgraph serve` CLI —— `langgraph-api`
及其 CLI 属于 LangGraph Platform 商业版，自托管需要 License Key。
所以社区通行的集成方式是：自己包一层 OpenAI 兼容的 HTTP 接口。

Open WebUI 内置了 "OpenAI-compatible" 连接类型，只要接口符合
OpenAI Chat Completions 协议（/v1/models + /v1/chat/completions）就能直接挂载。
本文件就是这层适配器。

协议映射要点
─────────────────────────────────────────────────────────
请求：Open WebUI 传 OpenAI 格式 messages[]，可能带 tools[]。
      本服务忽略客户端传来的 tools（工具由 LangGraph 侧固定绑定），
      否则模型可能调用服务端未实现的功能，产生幻觉式失败。
响应：把 LangGraph 的 BaseMessage 转回 OpenAI 的 assistant message，
      并回传 usage，Open WebUI 才能正确显示 token 消耗。

多轮记忆：用 Open WebUI 的 chat id 作为 thread_id，配合
      InMemorySaver 让同一会话自动延续上下文，无需客户端传全量历史。
      注意：这也意味着请求里的历史会被忽略（以 checkpointer 中的为准），
      这是 thread 记忆与无状态 API 的固有取舍。
"""

from __future__ import annotations

import os
import time
import uuid
from typing import Any, Iterator, Literal

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import BaseModel, Field

from agent_graph import MODEL_FLASH, MODEL_PRO, build_graph

load_dotenv()  # 读取同目录 .env

app = FastAPI(title="LangGraph Agent Gateway", version="1.0.0")

# Open WebUI 在浏览器侧直连，必须放开跨域；本机开发无鉴权，切勿暴露到公网。
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 每模型一个编译好的图。InMemorySaver 提供跨请求记忆（进程重启即丢失）。
_GRAPH_CACHE: dict[str, Any] = {}


def get_graph(model: str):
    if model not in _GRAPH_CACHE:
        _GRAPH_CACHE[model] = build_graph(model=model, checkpointer=InMemorySaver())
    return _GRAPH_CACHE[model]


# ── 请求/响应模型 ──────────────────────────────────────────────────────
class ChatMessage(BaseModel):
    role: str
    content: str | None = None


class ChatRequest(BaseModel):
    model: str = MODEL_PRO
    messages: list[ChatMessage]
    stream: bool = False
    temperature: float | None = None
    # 以下字段被接受但忽略：Open WebUI 会带上，忽略比拒绝更兼容
    tools: list[dict] | None = None
    user: str | None = Field(default=None, description="Open WebUI 的 chat id，用作 thread_id")


def _estimate_tokens(text: str) -> int:
    """粗略 token 估算。DeepSeek tokenizer 未公开，中文约 1.5 字/token。

    用途：仅为让 Open WebUI 的 token 计数器有值可显示，不参与计费。
    """
    return max(1, int(len(text) / 1.5))


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "graphs": list(_GRAPH_CACHE.keys()), "models": [MODEL_PRO, MODEL_FLASH]}


@app.get("/v1/models")
def list_models() -> dict:
    """Open WebUI 挂载后会在此拉取模型列表 —— 这是联通性的第一道校验。"""
    now = int(time.time())
    return {
        "object": "list",
        "data": [
            {
                "id": MODEL_PRO,
                "object": "model",
                "created": now,
                "owned_by": "langgraph-deepseek",
            },
            {
                "id": MODEL_FLASH,
                "object": "model",
                "created": now,
                "owned_by": "langgraph-deepseek",
            },
        ],
    }


@app.post("/v1/chat/completions")
def chat_completions(req: ChatRequest):
    graph = get_graph(req.model)
    # user 字段携带 Open WebUI 的 chat id，作为记忆的会话标识
    thread_id = req.user or "default"
    config = {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 30,  # 防御性上限：防止工具调用死循环
    }

    # 只取最后一条用户消息，历史由 checkpointer 提供（见文件头说明）
    last_user = next((m for m in reversed(req.messages) if m.role == "user"), None)
    if last_user is None or not last_user.content:
        return {"error": {"message": "请求中未找到有效的 user 消息", "type": "invalid_request_error"}}

    try:
        result = graph.invoke(
            {"messages": [{"role": "user", "content": last_user.content}]},
            config=config,
        )
    except Exception as exc:  # noqa: BLE001
        return {
            "error": {
                "message": f"智能体执行失败：{exc}",
                "type": "server_error",
            }
        }

    final = result["messages"][-1]
    content = final.content if isinstance(final.content, str) else str(final.content)
    prompt_tokens = sum(_estimate_tokens(m.content or "") for m in req.messages)

    payload = {
        "id": f"chatcmpl-{uuid.uuid4().hex[:24]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": req.model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": _estimate_tokens(content),
            "total_tokens": prompt_tokens + _estimate_tokens(content),
        },
    }

    # 流式：先发 role delta，再发内容，最后空 delta + [DONE]，符合 OpenAI SSE 约定。
    # Open WebUI 的流式渲染依赖这个 [DONE] 收尾，否则会一直转圈。
    if req.stream:
        def event_stream() -> Iterator[str]:
            import json

            yield f"data: {json.dumps({'id': payload['id'], 'object': 'chat.completion.chunk', 'created': payload['created'], 'model': req.model, 'choices': [{'index': 0, 'delta': {'role': 'assistant'}, 'finish_reason': None}]}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'id': payload['id'], 'object': 'chat.completion.chunk', 'created': payload['created'], 'model': req.model, 'choices': [{'index': 0, 'delta': {'content': content}, 'finish_reason': None}]}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'id': payload['id'], 'object': 'chat.completion.chunk', 'created': payload['created'], 'model': req.model, 'choices': [{'index': 0, 'delta': {}, 'finish_reason': 'stop'}]}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    return payload


if __name__ == "__main__":
    import uvicorn

    # host=0.0.0.0 是必须的：Open WebUI 跑在容器里，需要通过宿主机 IP 访问
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8100")))