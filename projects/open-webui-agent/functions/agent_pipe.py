"""
title: Agent Starter Pipe
author: local
version: 0.1.0
required_open_webui_version: 0.5.0
requirements:
"""

import json
from typing import AsyncGenerator

import httpx
from pydantic import BaseModel, Field


class Pipe:
    """Pipe Function：在 Open WebUI 中注册为一个自定义模型。

    它接管整个请求-响应周期，因此可以在这里插入任意智能体逻辑：
    检索增强、多步推理、工具编排、路由分发、成本统计等。
    """

    class Valves(BaseModel):
        API_BASE_URL: str = Field(
            default="https://api.deepseek.com/v1",
            description="上游 OpenAI 兼容接口地址",
        )
        API_KEY: str = Field(default="", description="上游 API Key")
        MODEL: str = Field(default="deepseek-chat", description="上游模型名")
        SYSTEM_PROMPT: str = Field(
            default="You are a helpful assistant.",
            description="系统提示词",
        )
        TIMEOUT: int = Field(default=120, description="请求超时秒数")

    def __init__(self):
        self.valves = self.Valves()

    async def pipe(self, body: dict) -> AsyncGenerator[str, None]:
        # body 是完整的 chat completion 请求，其中 model 已被改写为本 Pipe 的 id
        messages = list(body.get("messages", []))

        # ---- 智能体逻辑插入点 ------------------------------------------------
        # 例：先做检索、再拼上下文；或按用户意图路由到不同模型。
        # 目前只做一件最小的事：保证系统提示词存在。
        if self.valves.SYSTEM_PROMPT and not any(
            m.get("role") == "system" for m in messages
        ):
            messages = [
                {"role": "system", "content": self.valves.SYSTEM_PROMPT}
            ] + messages
        # ---------------------------------------------------------------------

        payload = {
            "model": self.valves.MODEL,
            "messages": messages,
            "stream": True,
        }
        headers = {
            "Authorization": f"Bearer {self.valves.API_KEY}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self.valves.TIMEOUT) as client:
            async with client.stream(
                "POST",
                f"{self.valves.API_BASE_URL}/chat/completions",
                json=payload,
                headers=headers,
            ) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if not line or not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    delta = chunk.get("choices", [{}])[0].get("delta", {})
                    content = delta.get("content")
                    if content:
                        # yield 字符串 -> Open WebUI 逐块流式渲染
                        yield content
