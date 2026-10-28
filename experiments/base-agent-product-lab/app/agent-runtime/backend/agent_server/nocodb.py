"""NocoDB MCP client with a hard safety gate around every write.

Design rules enforced here:
1. The 199-tool grant is never exposed to the model. Only reviewed,
   semantically-named tools below may run.
2. Destructive tools are refused unconditionally (no confirmation path).
3. Every write needs an explicit confirmation token issued by preview().
   A model cannot mint a token by itself.
4. Writes are journalled to append-only audit before and after execution.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# ── Immutable deny list. Never configurable by prompt or model. ──────────
FORBIDDEN_TOOLS = frozenset({
    "deleteBase", "deleteTable", "deleteWorkspace", "deleteField",
    "deleteView", "deleteWorkflow", "unpublishWorkflow", "deleteDashboard",
    "deleteWidget", "deleteScript", "deleteHook", "deleteRecords",
    "deleteSharedView", "deleteRecordTemplate",
})

# Tools whose effect we cannot reverse or verify afterwards.
IRREVERSIBLE_TOOLS = frozenset({
    "updateTable", "updateField", "deleteField",
})

# Categories that may contain schema or automation tools. Probed when
# inspecting definitions; "automations" is NOT a valid value upstream.
TOOL_CATEGORIES = (
    "tables", "fields", "views", "dashboards", "scripts", "hooks",
    "interfaces", "workflows", "filters", "sorts",
)


class WriteRefused(Exception):
    """Raised when a write fails the safety gate. Never surfaced to the model raw."""


@dataclass(frozen=True)
class Confirmation:
    """Single-use ticket. Ties an approval to an exact operation fingerprint."""
    token: str
    fingerprint: str
    tool: str
    arguments: dict
    issued_at: float

    def is_expired(self, ttl_seconds: float) -> bool:
        return (time.time() - self.issued_at) > ttl_seconds


class AuditLog:
    """Append-only JSONL. Opened write-only so entries cannot be rewritten."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, event: str, **fields: Any) -> None:
        entry = {"ts": round(time.time(), 3), "event": event, **fields}
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def fingerprint(tool: str, arguments: dict) -> str:
    """Stable hash of the exact operation. Guards against argument swap
    between preview and confirm."""
    payload = json.dumps(
        {"tool": tool, "arguments": arguments},
        sort_keys=True, ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode()).hexdigest()[:32]


class NocoDBClient:
    """Thin MCP transport. Knows SSE framing and nothing about policy."""

    def __init__(self, url: str, api_key: str, timeout: float = 30.0):
        if not url.startswith("http://") and not url.startswith("https://"):
            raise ValueError("NocoDB MCP 地址必须以 http:// 或 https:// 开头")
        if not api_key:
            raise ValueError("缺少 NocoDB MCP API key")
        self.url = url
        self._api_key = api_key
        self.timeout = timeout

    def _rpc(self, method: str, params: dict | None = None) -> dict:
        body = {"jsonrpc": "2.0", "id": 1, "method": method}
        if params is not None:
            body["params"] = params
        request = urllib.request.Request(
            self.url,
            data=json.dumps(body).encode(),
            headers={
                "Content-Type": "application/json",
                # Missing this header breaks SSE framing entirely.
                "Accept": "application/json, text/event-stream",
                "x-api-key": self._api_key,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read().decode()
        except urllib.error.HTTPError as exc:
            raise WriteRefused(f"NocoDB 返回 HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise WriteRefused("无法连接 NocoDB，请确认本地服务是否运行") from exc
        line = next(
            (lstrip[5:].strip() for lstrip in raw.split("\n") if lstrip.startswith("data:")),
            None,
        )
        try:
            return json.loads(line or raw)
        except json.JSONDecodeError as exc:
            raise WriteRefused("NocoDB 响应不是合法 JSON") from exc

    def call_tool(self, name: str, arguments: dict) -> dict:
        """Invoke a tool.

        Schema/automation tools are deliberately absent from tools/list and are
        NOT directly callable: tools/call on them returns
        "MCP error -32602: Tool <name> not found". They must be routed through
        the server's own `callTool` dispatcher, which is what resolves the
        name against its definition.
        """
        if name in FORBIDDEN_TOOLS:
            raise WriteRefused(f"工具 {name} 已被安全策略永久禁用")
        if name in _DISPATCHABLE:
            response = self._rpc("tools/call", {
                "name": "callTool",
                "arguments": {"name": name, "arguments": arguments or {}},
            })
        else:
            response = self._rpc(
                "tools/call", {"name": name, "arguments": arguments or {}},
            )
        if "error" in response:
            raise WriteRefused(str(response["error"])[:200])
        return _unwrap(response)

    def reveal(self, category: str) -> list:
        """Surface a category's tool definitions.

        Used to inspect schemas before wrapping a tool; discovery only, since
        actual invocation goes through callTool.
        """
        response = self._rpc("tools/call", {"name": "listTools", "arguments": {"category": category}})
        payload = _unwrap(response)
        if isinstance(payload, dict):
            return list(payload.get("tools", []))
        return list(payload) if isinstance(payload, list) else []

    def whoami(self) -> dict:
        return _unwrap(self._rpc("tools/call", {"name": "whoami", "arguments": {}}))


def _unwrap(response: dict) -> Any:
    """MCP returns {"content":[{"type":"text","text":"<json>"}]}. Flatten it.

    Must reject isError: the server reports tool failures as a successful
    JSON-RPC response whose text is "MCP error -32602: ...", so trusting the
    transport alone would let a failed write look committed.
    """
    result = response.get("result")
    if isinstance(result, dict) and result.get("isError"):
        parts = [
            part.get("text", "")
            for part in result.get("content", [])
            if isinstance(part, dict) and part.get("type") == "text"
        ]
        raise WriteRefused(("；".join(parts) or "NocoDB 工具执行失败")[:200])
    if not isinstance(result, dict) or "content" not in result:
        return result
    parts = [
        part.get("text", "")
        for part in result["content"]
        if isinstance(part, dict) and part.get("type") == "text"
    ]
    if not parts:
        return None
    text = "\n".join(parts)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return text


# Journal events that end a token's life. A preview followed by any of these
# must never be restored on startup.
TERMINAL_EVENTS = frozenset({
    "commit_ok", "commit_failed", "commit_start", "rejected", "refused",
})


class GuardedWriter:
    """The only path to a NocoDB mutation. Two-phase: preview then confirm.

    Pending confirmations are journalled to disk. LangGraph's checkpointer
    preserves the suspended graph, but the approval ticket lives here; if it
    were memory-only, a restart would restore a graph whose token no longer
    exists and every pending approval would fail closed with a confusing
    "token not found" instead of completing.
    """

    def __init__(
        self,
        client: NocoDBClient,
        audit: AuditLog,
        *,
        allow_writes: bool = False,
        ttl_seconds: float = 900.0,
        allowed_writes: frozenset[str] | None = None,
    ):
        self.client = client
        self.audit = audit
        self.allow_writes = allow_writes
        self.ttl_seconds = ttl_seconds
        self.allowed_writes = ALLOWED_WRITES if allowed_writes is None else allowed_writes
        if not self.allowed_writes <= REVIEWED_APP_WRITES:
            raise ValueError("unreviewed write tools")
        self._pending: dict[str, Confirmation] = {}
        self._load_pending()

    def _load_pending(self) -> None:
        """Rebuild pending confirmations left by a previous process.

        A token is only restorable if the journal shows a preview that was
        never concluded. Without checking the terminal events, every already
        committed token would come back to life on each restart and could be
        replayed into a duplicate object.
        """
        if not self.audit.path.exists():
            return
        previews: dict[str, dict] = {}
        concluded: set[str] = set()
        for line in self.audit.path.read_text(encoding="utf-8").splitlines():
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            token = entry.get("token")
            if not token:
                continue
            event = entry.get("event")
            if event == "preview":
                previews.setdefault(token, entry)
            elif event in TERMINAL_EVENTS:
                concluded.add(token)
        for token, entry in previews.items():
            if token in concluded:
                continue
            confirmation = Confirmation(
                token=token,
                fingerprint=entry.get("fingerprint", ""),
                tool=entry.get("tool", ""),
                arguments=entry.get("args") or {},
                issued_at=entry.get("ts", 0.0),
            )
            if not confirmation.is_expired(self.ttl_seconds):
                self._pending[token] = confirmation
        if self._pending:
            self.audit.record("pending_restored", count=len(self._pending))

    def preview(self, tool: str, arguments: dict) -> Confirmation:
        """Stage a write. Nothing is sent to NocoDB here."""
        if not self.allow_writes:
            raise WriteRefused("写操作在当前配置下关闭")
        if tool in FORBIDDEN_TOOLS:
            self.audit.record("refused", tool=tool, reason="forbidden_tool", args=arguments)
            raise WriteRefused(f"工具 {tool} 已被安全策略永久禁用")
        if tool not in self.allowed_writes:
            self.audit.record("refused", tool=tool, reason="not_allowlisted", args=arguments)
            raise WriteRefused(f"工具 {tool} 未在写入白名单中")
        confirmation = Confirmation(
            token=uuid.uuid4().hex,
            fingerprint=fingerprint(tool, arguments),
            tool=tool,
            arguments=arguments,
            issued_at=time.time(),
        )
        # Idempotency: an identical operation already awaiting approval must
        # reuse its ticket. Re-minting would orphan the token the user
        # actually saw, and re-approval could then authorise a stale object.
        existing = next(
            (c for c in self._pending.values()
             if c.fingerprint == confirmation.fingerprint and not c.is_expired(self.ttl_seconds)),
            None,
        )
        if existing is not None:
            self.audit.record("preview_dedup", tool=tool, args=arguments,
                              fingerprint=existing.fingerprint)
            return existing
        self._pending[confirmation.token] = confirmation
        self.audit.record("preview", tool=tool, args=arguments, token=confirmation.token,
                          fingerprint=confirmation.fingerprint)
        return confirmation

    def confirm(self, token: str) -> dict:
        """Execute a previously previewed write. Token is single-use."""
        confirmation = self._pending.pop(token, None)
        if confirmation is None:
            raise WriteRefused("确认令牌不存在或已被使用")
        if confirmation.is_expired(self.ttl_seconds):
            self.audit.record("refused", tool=confirmation.tool, token=confirmation.token,
                              reason="expired")
            raise WriteRefused("确认令牌已过期，请重新预览")
        if fingerprint(confirmation.tool, confirmation.arguments) != confirmation.fingerprint:
            raise WriteRefused("操作指纹不一致，已拒绝执行")
        self.audit.record("commit_start", tool=confirmation.tool, token=confirmation.token,
                          args=confirmation.arguments)
        try:
            result = self.client.call_tool(confirmation.tool, confirmation.arguments)
        except WriteRefused as exc:
            self.audit.record("commit_failed", tool=confirmation.tool,
                              token=confirmation.token, error=str(exc))
            raise
        self.audit.record("commit_ok", tool=confirmation.tool, token=confirmation.token,
                          result_digest=fingerprint("result", {"r": str(result)[:500]}))
        return result

    def reject(self, token: str) -> None:
        if self._pending.pop(token, None) is not None:
            self.audit.record("rejected", token=token)

    def pending_count(self) -> int:
        return len(self._pending)


# The narrow set the agent may ever write through. Everything else is refused
# even if the upstream grant allows it.
ALLOWED_WRITES = frozenset({"createTable", "createField", "createBase"})

# Explicit opt-in for the plan-bound adapter only. Existing callers keep the
# three-tool policy; no model-controlled argument can alter a writer instance.
REVIEWED_APP_WRITES = ALLOWED_WRITES | frozenset({
    "createView", "createFilter", "addSort", "createRecords", "linkRecords", "setDisplayField",
})

# Tools that are hidden from tools/list and therefore must be invoked through
# the server's callTool dispatcher rather than directly. Record and link writes
# are directly listed by the server and must not be sent to that dispatcher.
_DISPATCHABLE = REVIEWED_APP_WRITES - {"createRecords", "linkRecords"}


def build_from_env() -> GuardedWriter | None:
    """Returns None when NocoDB is not configured, so the runtime still runs."""
    url = os.getenv("NOCODB_MCP_URL", "")
    key = os.getenv("NOCODB_MCP_API_KEY", "")
    if not url or not key:
        return None
    # Resolve relative to the project root, not the process CWD. Otherwise the
    # audit log lands in backend/.runtime while the checkpointer lives in
    # agent-runtime/.runtime, and the two halves of a pending approval end up
    # in separate places depending on where the server was started from.
    configured = os.getenv("NOCODB_AUDIT_LOG", ".runtime/nocodb-audit.jsonl")
    log_path = Path(configured)
    if not log_path.is_absolute():
        log_path = Path(__file__).resolve().parents[2] / log_path
    audit = AuditLog(log_path)
    return GuardedWriter(
        NocoDBClient(url, key),
        audit,
        allow_writes=os.getenv("NOCODB_ALLOW_WRITES", "0") == "1",
    )
