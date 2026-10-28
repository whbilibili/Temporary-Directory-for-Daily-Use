"""Model adapters with explicit configuration; never echo upstream errors or keys."""
import json
import os
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx

from .tools import TOOLS


@dataclass(frozen=True)
class Settings:
    mode: str = "demo"
    base_url: str = ""
    model: str = ""
    api_key: str = ""
    max_rounds: int = 4

    @classmethod
    def from_env(cls):
        mode = os.getenv("AGENT_MODE", "demo")
        if mode not in {"demo", "live"}:
            raise ValueError("AGENT_MODE 仅支持 demo/live")
        settings = cls(mode=mode, base_url=os.getenv("LLM_BASE_URL", "").rstrip("/"),
                       model=os.getenv("LLM_MODEL", ""), api_key=os.getenv("LLM_API_KEY", ""))
        if mode == "live":
            parsed = urlsplit(settings.base_url)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise ValueError("真实模型模式需要有效 LLM_BASE_URL")
            if parsed.username or parsed.password or parsed.query or not settings.model:
                raise ValueError("请检查 LLM_BASE_URL 与 LLM_MODEL；地址不可携带凭据或查询参数")
        return settings


class DemoModel:
    """Deterministic adapter for wiring checks; this does not call an LLM."""
    async def complete_json(self, messages, *, max_tokens: int = 1024) -> str:
        return json.dumps({
            "title": "演示表",
            "fields": [
                {"name": "名称", "type": "SingleLineText"},
                {"name": "数量", "type": "Number"},
            ],
        }, ensure_ascii=False)

    async def generate(self, messages, emit):
        if messages[-1]["role"] == "tool":
            data = json.loads(messages[-1]["content"])
            if "error" in data:
                content = "示例工具执行失败，请检查工具参数。"
            else:
                content = (f"本地合成数据共有 {data['count']} 条商机，总金额 "
                           f"{data['total_amount']:,} 元。\n"
                           f"阶段汇总：{json.dumps(data['by_stage'], ensure_ascii=False)}。\n"
                           "这是演示适配器，未调用真实模型。")
        else:
            prompt = messages[-1]["content"]
            if any(word in prompt for word in ["统计", "销售", "商机", "金额", "数据", "工具"]):
                return {"role": "assistant", "content": None, "tool_calls": [{
                    "id": "demo_sales_call", "type": "function", "function": {
                        "name": "summarize_sales", "arguments": "{}"}}]}
            content = ("本地 Agent 架构已就绪。当前使用演示适配器，未调用真实模型。\n"
                       "试试“统计示例商机金额”，可以查看图节点、工具调用和结果。\n"
                       "业务应用创建尚未接入。")
        for index in range(0, len(content), 8):
            emit({"type": "text_delta", "text": content[index:index + 8]})
        return {"role": "assistant", "content": content}


class CompatibleModel:
    def __init__(self, settings: Settings, transport=None):
        self.settings = settings
        self.transport = transport

    async def complete_json(self, messages, *, max_tokens: int = 1024) -> str:
        """Non-streaming completion used by the planning path.

        Streaming is unnecessary here because the output is a JSON blob that
        must be parsed as a whole; the caller validates the shape.
        """
        headers = {}
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        if type(max_tokens) is not int or not 1 <= max_tokens <= 4096:
            raise ValueError("invalid completion budget")
        payload = {"model": self.settings.model, "messages": messages,
                   "stream": False, "max_tokens": max_tokens,
                   "response_format": {"type": "json_object"}}
        if urlsplit(self.settings.base_url).hostname == "api.deepseek.com":
            payload["thinking"] = {"type": "disabled"}
        async with httpx.AsyncClient(timeout=40, transport=self.transport) as client:
            response = await client.post(self.settings.base_url + "/chat/completions",
                                         headers=headers, json=payload)
        if response.status_code >= 400:
            raise RuntimeError(f"模型接口 HTTP {response.status_code}，请检查配置或配额")
        choices = response.json().get("choices", [])
        if not choices:
            raise ValueError("模型未返回 choices")
        content = choices[0].get("message", {}).get("content") or ""
        if not content.strip():
            raise ValueError("模型返回空内容")
        return content

    async def generate(self, messages, emit):
        headers = {}
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        payload = {"model": self.settings.model, "messages": messages,
                   "tools": TOOLS, "stream": True, "max_tokens": 2048}
        if urlsplit(self.settings.base_url).hostname == "api.deepseek.com":
            payload["thinking"] = {"type": "disabled"}
        content = ""
        calls = {}
        async with httpx.AsyncClient(timeout=40, transport=self.transport) as client:  # noqa: SIM117
            async with client.stream("POST", self.settings.base_url + "/chat/completions",
                                     headers=headers, json=payload) as response:
                if response.status_code >= 400:
                    raise RuntimeError(f"模型接口 HTTP {response.status_code}，请检查配置或配额")
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    choices = chunk.get("choices", [])
                    if not choices:
                        continue
                    delta = choices[0].get("delta", {})
                    text = delta.get("content") or ""
                    if text:
                        content += text
                        emit({"type": "text_delta", "text": text})
                    for fragment in delta.get("tool_calls", []):
                        call = calls.setdefault(fragment["index"], {
                            "id": "", "type": "function",
                            "function": {"name": "", "arguments": ""}})
                        call["id"] += fragment.get("id", "")
                        for key in ["name", "arguments"]:
                            call["function"][key] += fragment.get("function", {}).get(key, "")
        result = {"role": "assistant", "content": content or None}
        if calls:
            result["tool_calls"] = [calls[i] for i in sorted(calls)]
            if any(not c["id"] or not c["function"]["name"] for c in result["tool_calls"]):
                raise RuntimeError("模型返回不完整工具调用")
        elif not content:
            raise RuntimeError("模型接口未返回文本或工具调用")
        return result

