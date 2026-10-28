from __future__ import annotations

import json
import time
import tomllib
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class MCPError(RuntimeError):
    def __init__(self, message: str, *, kind: str = "protocol"):
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class MCPConnectionConfig:
    url: str
    headers: dict[str, str]
    server_name: str

    @classmethod
    def from_toml(cls, path: Path, server_name: str | None = None) -> "MCPConnectionConfig":
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        servers = raw.get("mcp_servers")
        if not isinstance(servers, dict) or not servers:
            raise MCPError("配置缺少 mcp_servers")
        if server_name is None:
            if len(servers) != 1:
                raise MCPError("存在多个 MCP 服务，必须显式指定 server_name")
            server_name = next(iter(servers))
        server = servers.get(server_name)
        if not isinstance(server, dict):
            raise MCPError(f"MCP 服务不存在: {server_name}")
        url = server.get("url")
        headers = server.get("http_headers", {})
        if not isinstance(url, str) or not url.startswith("https://"):
            raise MCPError("MCP URL 必须使用 HTTPS")
        if not isinstance(headers, dict) or not all(
            isinstance(key, str) and isinstance(value, str) for key, value in headers.items()
        ):
            raise MCPError("http_headers 必须是字符串键值对")
        return cls(url=url, headers=dict(headers), server_name=server_name)


class MCPClient:
    def __init__(self, config: MCPConnectionConfig, timeout_seconds: float = 25):
        self.config = config
        self.timeout_seconds = timeout_seconds
        self.headers = {
            **config.headers,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        self.counter = 0
        self.protocol_version = "2024-11-05"
        self.server_info: dict[str, Any] = {}
        self._initialize()

    def call_tool(self, name: str, arguments: dict[str, Any], *, read_only: bool = True) -> Any:
        result = self._rpc(
            "tools/call",
            {"name": name, "arguments": arguments},
            read_only=read_only,
        ).get("result", {})
        if result.get("isError"):
            message = _text_content(result) or f"MCP tool failed: {name}"
            raise MCPError(message, kind="tool")
        if "structuredContent" in result:
            return result["structuredContent"]
        content = _text_content(result)
        if content is None:
            return None
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            return content

    def call_indirect_tool(
        self,
        name: str,
        arguments: dict[str, Any],
        *,
        read_only: bool = True,
    ) -> Any:
        """Call a category tool through NocoDB MCP's aggregate callTool entry point."""
        return self.call_tool(
            "callTool",
            {"name": name, "arguments": arguments},
            read_only=read_only,
        )

    def _initialize(self) -> None:
        response = self._rpc(
            "initialize",
            {
                "protocolVersion": self.protocol_version,
                "capabilities": {},
                "clientInfo": {"name": "abs-app-builder", "version": "0.2.0"},
            },
            read_only=True,
        )
        result = response.get("result", {})
        self.protocol_version = result.get("protocolVersion", self.protocol_version)
        self.server_info = result.get("serverInfo", {})
        self.headers["MCP-Protocol-Version"] = self.protocol_version
        self._rpc("notifications/initialized", {}, read_only=True, notification=True)

    def _rpc(
        self,
        method: str,
        params: dict[str, Any],
        *,
        read_only: bool,
        notification: bool = False,
    ) -> dict[str, Any]:
        self.counter += 1
        payload: dict[str, Any] = {"jsonrpc": "2.0", "method": method, "params": params}
        if not notification:
            payload["id"] = self.counter
        attempts = 2 if read_only else 1
        for attempt in range(attempts):
            request = urllib.request.Request(
                self.config.url,
                data=json.dumps(payload).encode("utf-8"),
                headers=self.headers,
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                    session_id = response.headers.get("Mcp-Session-Id")
                    if session_id:
                        self.headers["Mcp-Session-Id"] = session_id
                    parsed = _parse_response(
                        response.read().decode("utf-8"),
                        response.headers.get("Content-Type", ""),
                        payload.get("id"),
                    )
                    if "error" in parsed:
                        raise MCPError(f"JSON-RPC error: {parsed['error']}", kind="rpc")
                    return parsed
            except urllib.error.HTTPError as exc:
                raise MCPError(f"MCP HTTP {exc.code}", kind="http") from exc
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                if attempt + 1 == attempts:
                    raise MCPError(
                        f"MCP transport error: {type(exc).__name__}",
                        kind="transport",
                    ) from exc
                time.sleep(1)
        raise MCPError("MCP request exhausted")


def _parse_response(raw: str, content_type: str, request_id: int | None) -> dict[str, Any]:
    if not raw.strip():
        return {}
    if "text/event-stream" not in content_type:
        return json.loads(raw)
    for block in raw.replace("\r\n", "\n").split("\n\n"):
        text = "\n".join(
            line[5:].lstrip() for line in block.splitlines() if line.startswith("data:")
        )
        if not text:
            continue
        value = json.loads(text)
        if value.get("id") == request_id:
            return value
    if request_id is None:
        return {}
    raise MCPError("No matching SSE response", kind="transport")


def _text_content(result: dict[str, Any]) -> str | None:
    parts = [
        item["text"]
        for item in result.get("content", [])
        if item.get("type") == "text" and isinstance(item.get("text"), str)
    ]
    return "\n".join(parts) if parts else None

