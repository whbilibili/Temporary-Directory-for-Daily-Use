"""
title: 本地 Agent · LangGraph
description: 连接现有受控 Agent 后端，展示只读工具与官方文档引用。
version: 0.1.0
required_open_webui_version: 0.11.4
"""

import asyncio
import html
import json
import re
from collections.abc import AsyncIterator, Awaitable, Callable
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid4, uuid5

import httpx
from pydantic import BaseModel, Field, field_validator


def trusted_url(value: str) -> str:
    parsed = urlsplit(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise ValueError("请填写不含凭据、查询参数的服务 URL")
    return value.rstrip("/")


def text_content(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list) and all(
        isinstance(part, dict) and part.get("type") == "text"
        and isinstance(part.get("text"), str) for part in content
    ):
        return "\n".join(part["text"] for part in content)
    raise ValueError("当前 Agent 仅支持文字消息，请移除图片、音频或附件后重试。")


def chat_payload(body: dict, user: dict, chat_id: str | None) -> dict:
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("没有可发送的消息。")
    if (not isinstance(messages[-1], dict) or messages[-1].get("role") != "user"
            or not text_content(messages[-1].get("content")).strip()):
        raise ValueError("最后一条消息必须是非空用户文字。")
    normalized = []
    for message in messages:
        if not isinstance(message, dict):
            raise TypeError("消息格式不正确。")
        role = message.get("role")
        if role == "system":
            continue  # Backend owns its system prompt and tool policy.
        if role not in {"user", "assistant"} or message.get("tool_calls"):
            raise ValueError("请关闭 OpenWebUI 外部工具；本 Agent 在后端执行自己的工具。")
        content = text_content(message.get("content"))
        if role == "assistant":
            # Do not feed our rendered tool/source cards back into the LLM.
            content = re.sub(
                r'<details data-agent-runtime="(?:tool|source)">.*?</details>',
                "", content, flags=re.DOTALL,
            ).strip()
        if content.strip():
            normalized.append({"role": role, "content": content})
    if not normalized or normalized[-1]["role"] != "user":
        raise ValueError("最后一条消息必须是非空用户文字。")
    prompt = normalized[-1]["content"].strip()
    history = normalized[:-1][-20:]
    if len(prompt) > 4000:
        raise ValueError("当前消息最多支持 4000 字符。")
    if any(len(m["content"]) > 16000 for m in history) or sum(
        len(m["content"]) for m in history
    ) > 64000:
        raise ValueError("最近对话过长，请新建聊天后重试。")
    # No global fallback session: API calls without a chat ID get a fresh UUID.
    user_id = user.get("id") if isinstance(user, dict) else None
    key = (uuid5(NAMESPACE_URL, json.dumps(["base-agent-runtime", user_id, chat_id]))
           if user_id and chat_id else uuid4())
    return {"conversation_id": str(key), "message": prompt, "history": history}


async def sse_events(response: httpx.Response) -> AsyncIterator[dict]:
    data = []
    async for line in response.aiter_lines():
        if line.startswith("data:"):
            data.append(line[5:].lstrip())
        elif not line and data:
            event = json.loads("\n".join(data))
            if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                raise ValueError("invalid event")
            yield event
            data = []
    # A partial event at EOF is a broken stream, never successful completion.
    if data:
        raise ValueError("incomplete event")


class Pipe:
    class Valves(BaseModel):
        BACKEND_URL: str = Field(default="http://host.docker.internal:8100")
        APPROVAL_UI_URL: str = Field(default="http://localhost:3100")
        TIMEOUT_SECONDS: int = Field(default=90, ge=10, le=120)

        @field_validator("BACKEND_URL", "APPROVAL_UI_URL")
        @classmethod
        def validate_url(cls, value):
            return trusted_url(value)

    def __init__(self):
        self.valves = self.Valves()

    async def pipe(
        self, body: dict, __user__: dict | None = None,
        __event_emitter__: Callable[[dict], Awaitable[None]] | None = None,
        __chat_id__: str | None = None, __metadata__: dict | None = None,
        __task__: str | None = None, __files__: list | None = None,
    ) -> AsyncIterator[str]:
        # Background title/tag/followup tasks must never execute business tools.
        if __task__:
            yield ({"title_generation": '{"title":"Agent 对话"}',
                    "tags_generation": '{"tags":[]}'}.get(__task__, ""))
            return

        async def emit(event):
            if __event_emitter__:
                await __event_emitter__(event)

        async def status(description, done=False):
            await emit({"type": "status", "data": {"description": description, "done": done}})

        try:
            if __files__ or body.get("files"):
                raise ValueError("当前 Agent 仅支持文字消息，请移除附件后重试。")
            payload = chat_payload(body, __user__ or {},
                                   __chat_id__ or (__metadata__ or {}).get("chat_id"))
        except (ValueError, TypeError) as exc:
            yield str(exc)
            await status("消息未发送", True)
            return

        await status("正在连接本地 Agent")
        try:
            async with asyncio.timeout(self.valves.TIMEOUT_SECONDS):
                async with httpx.AsyncClient(
                    timeout=self.valves.TIMEOUT_SECONDS, trust_env=False,
                ) as client, client.stream(
                    "POST", self.valves.BACKEND_URL + "/api/chat", json=payload,
                    headers={"Accept": "text/event-stream"},
                ) as response:
                    if response.status_code != 200:
                        description = {409: "该聊天仍在运行，请停止或等待完成。",
                                       422: "消息或历史超过后端限制，请新建聊天重试。"}.get(
                                           response.status_code,
                                           "后端暂不可用，请检查服务是否启动。")
                        yield description
                        await status("请求失败", True)
                        return
                    if not response.headers.get("content-type", "").startswith(
                        "text/event-stream"
                    ):
                        raise ValueError("unexpected content type")
                    async for event in sse_events(response):
                        kind = event["type"]
                        if kind == "text_delta":
                            yield event["text"]
                        elif kind == "meta":
                            mode = "真实模型" if event.get("mode") == "live" else "演示模式"
                            rag = event.get("rag", {})
                            label = "知识库可用" if rag.get("configured") else "教程知识库未启用"
                            if rag.get("degraded"):
                                label += " · BM25 降级"
                            await status(f"{mode} · {label}")
                        elif kind == "tool_start":
                            await status("正在执行后端工具")
                        elif kind == "tool_result":
                            name = html.escape(str(event.get("name", "工具")))
                            result = event.get("result", {k: v for k, v in event.items()
                                      if k not in {"type", "conversation_id", "request_id"}})
                            rendered = html.escape(
                                json.dumps(result, ensure_ascii=False, indent=2), quote=False,
                            )
                            yield ('\n\n<details data-agent-runtime="tool">'
                                   f'<summary>工具结果 · {name}</summary><pre>{rendered}</pre>'
                                   '</details>\n\n')
                        elif kind == "citation":
                            url = event["source_url"]
                            parsed = urlsplit(url)
                            if (parsed.scheme != "https" or parsed.hostname != "nocodb.com"
                                    or not parsed.path.startswith("/docs/")
                                    or parsed.username or parsed.password):
                                raise ValueError("invalid citation URL")
                            await emit({"type": "source", "data": {
                                "source": {"name": event["title"], "id": event["chunk_id"]},
                                "document": [event["excerpt"]],
                                "metadata": [{"source": url, "url": url,
                                              "name": event["title"],
                                              "chunk_id": event["chunk_id"]}],
                            }})
                            if not __event_emitter__:
                                yield ('\n\n<details data-agent-runtime="source">'
                                       '<summary>官方文档引用</summary>'
                                       f'<a href="{html.escape(url, quote=True)}">'
                                       f'{html.escape(event["title"])}</a><pre>'
                                       f'{html.escape(event["excerpt"])}</pre></details>\n\n')
                        elif kind == "handoff":
                            yield (f"\n\n[打开写前审批页面]({self.valves.APPROVAL_UI_URL})"
                                   "，提交需求并确认方案后才会写入 NocoDB。\n")
                        elif kind in {"tool_degraded", "tool_error"}:
                            await status("检索已降级或不可用，请查看回答说明")
                        elif kind == "error":
                            yield "\n\nAgent 请求失败，请检查后端配置后重试。"
                            await status("请求失败", True)
                            return
                        elif kind == "done":
                            await status("已拒答：证据不足或知识库不可用" if event.get("refused")
                                         else "已完成", True)
                            return
                    raise ValueError("missing done event")
        except asyncio.CancelledError:
            # Closing the generator/HTTP stream cancels the request upstream.
            raise
        except (TimeoutError, httpx.HTTPError, ValueError, KeyError, TypeError):
            yield "\n\n连接中断或超时，请检查本地后端是否运行后重试。"
            await status("连接失败", True)
