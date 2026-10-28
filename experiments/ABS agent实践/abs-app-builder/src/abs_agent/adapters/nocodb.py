from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any, Callable, Protocol

from abs_agent.mcp import MCPError


class MCPToolClient(Protocol):
    server_info: dict[str, Any]
    protocol_version: str

    def call_tool(self, name: str, arguments: dict[str, Any], *, read_only: bool = True) -> Any: ...

    def call_indirect_tool(
        self, name: str, arguments: dict[str, Any], *, read_only: bool = True
    ) -> Any: ...


class NocoDBCanarySafetyError(RuntimeError):
    pass


class NocoDBWriteUnknown(RuntimeError):
    def __init__(self, phase: str):
        super().__init__(f"{phase} 写入结果未知；不得自动重试")
        self.phase = phase


class NocoDBMCPProbe:
    """Read-only live capability probe. It never exposes the credential or raw identity."""

    platform_name = "nocodb-mcp-readonly"

    def __init__(self, client: MCPToolClient, base_id: str, max_tables: int = 20):
        if not base_id:
            raise ValueError("base_id is required")
        self.client = client
        self.base_id = base_id
        self.max_tables = max_tables

    def probe(self) -> dict[str, Any]:
        calls: list[str] = []
        identity = self.client.call_tool("whoami", {}, read_only=True)
        calls.append("whoami")
        base = self.client.call_tool("getBaseInfo", {"baseId": self.base_id}, read_only=True)
        calls.append("getBaseInfo")
        table_result = self.client.call_tool("getTablesList", {"baseId": self.base_id}, read_only=True)
        calls.append("getTablesList")
        raw_tables = table_result.get("list", []) if isinstance(table_result, dict) else []
        tables: list[dict[str, Any]] = []
        truncated = len(raw_tables) > self.max_tables
        for table in raw_tables[: self.max_tables]:
            table_id = table.get("id")
            if not table_id:
                continue
            schema = self.client.call_tool(
                "getTableSchema",
                {"baseId": self.base_id, "tableId": table_id},
                read_only=True,
            )
            calls.append("getTableSchema")
            fields = schema.get("fields", []) if isinstance(schema, dict) else []
            views = schema.get("views", []) if isinstance(schema, dict) else []
            tables.append(
                {
                    "id_digest": _digest_ref(table_id),
                    "title": table.get("title") or schema.get("title"),
                    "field_count": len(fields),
                    "view_count": len(views),
                    "field_types": sorted({field.get("type") for field in fields if field.get("type")}),
                }
            )

        identity_summary = _redact_identity(identity, self.base_id)
        snapshot = {
            "captured_at": datetime.now(UTC).isoformat(),
            "adapter": self.platform_name,
            "mode": "read_only",
            "server": {
                "name": self.client.server_info.get("name", "unknown"),
                "version": self.client.server_info.get("version", "unknown"),
                "protocol_version": self.client.protocol_version,
            },
            "identity": identity_summary,
            "base": {
                "id_digest": _digest_ref(
                    base.get("id", self.base_id) if isinstance(base, dict) else self.base_id
                ),
                "title": base.get("title", "unknown") if isinstance(base, dict) else "unknown",
                "workspace_id_digest": _digest_ref(base.get("workspace_id"))
                if isinstance(base, dict) and base.get("workspace_id")
                else None,
                "table_count": len(raw_tables),
            },
            "tables": tables,
            "page": {"complete": not truncated, "returned_tables": len(tables)},
            "capabilities": {
                "identity_read": True,
                "base_read": True,
                "table_list": True,
                "table_schema_read": len(tables) == min(len(raw_tables), self.max_tables),
                "write_enabled_in_this_adapter": False,
            },
            "limitations": [
                "本探针只读，不创建、修改或删除 NocoDB 资源",
                "仪表盘、工作流与高级视图能力必须根据当前套餐和角色单独验证",
                "不把 MCP 凭据权限等同于最终业务用户身份隔离",
            ],
            "evidence": {
                "source": "live_read_only_probe",
                "api_call_count": len(calls),
                "api_calls": sorted(set(calls)),
            },
        }
        snapshot["digest"] = hashlib.sha256(
            json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        return snapshot


class NocoDBWriteCanary:
    """A tightly-scoped live write canary for an isolated ABS_AGENT_LAB base."""

    base_prefix = "ABS_AGENT_LAB_"
    table_prefix = "ABS_AGENT_DEMO_"

    def __init__(
        self,
        client: MCPToolClient,
        base_id: str,
        expected_base_title: str,
        *,
        enabled: bool,
        checkpoint: Callable[[dict[str, Any]], None] | None = None,
    ):
        self.client = client
        self.base_id = base_id
        self.expected_base_title = expected_base_title
        self.enabled = enabled
        self.checkpoint = checkpoint or (lambda _event: None)

    def run(self, table_title: str, run_ref: str) -> dict[str, Any]:
        if not self.enabled:
            raise NocoDBCanarySafetyError("真实写入未启用")
        if not self.expected_base_title.startswith(self.base_prefix):
            raise NocoDBCanarySafetyError("expected_base_title 不属于隔离测试 Base")
        if not table_title.startswith(self.table_prefix):
            raise NocoDBCanarySafetyError("测试表名缺少 ABS_AGENT_DEMO_ 前缀")
        if not run_ref or len(run_ref) > 80:
            raise NocoDBCanarySafetyError("run_ref 非法")

        base = self.client.call_tool("getBaseInfo", {"baseId": self.base_id}, read_only=True)
        actual_title = base.get("title") if isinstance(base, dict) else None
        if actual_title != self.expected_base_title:
            raise NocoDBCanarySafetyError(
                f"Base 标题不匹配：期望 {self.expected_base_title!r}，实际 {actual_title!r}"
            )
        if not actual_title.startswith(self.base_prefix):
            raise NocoDBCanarySafetyError("目标不是 ABS_AGENT_LAB_ 隔离 Base")

        before = self.client.call_tool("getTablesList", {"baseId": self.base_id}, read_only=True)
        existing = _table_list(before)
        if any(table.get("title") == table_title for table in existing):
            raise NocoDBCanarySafetyError("同名金丝雀表已存在；拒绝复用或覆盖")

        fields = [
            {"title": "Name", "type": "SingleLineText"},
            {
                "title": "Status",
                "type": "SingleSelect",
                "options": {"choices": [{"title": "Todo"}, {"title": "Done"}]},
            },
            {"title": "Score", "type": "Number"},
            {"title": "Run Ref", "type": "SingleLineText"},
        ]
        self.checkpoint(
            {
                "phase": "create_table",
                "state": "INTENT_RECORDED",
                "base_id": self.base_id,
                "base_title": actual_title,
                "table_title": table_title,
                "run_ref": run_ref,
            }
        )
        try:
            created = self.client.call_indirect_tool(
                "createTable",
                {
                    "baseId": self.base_id,
                    "title": table_title,
                    "description": f"ABS agent controlled canary; synthetic data only; {run_ref}",
                    "fields": fields,
                },
                read_only=False,
            )
        except MCPError as exc:
            if exc.kind == "transport":
                self.checkpoint(
                    {"phase": "create_table", "state": "UNKNOWN", "run_ref": run_ref}
                )
                raise NocoDBWriteUnknown("create_table") from exc
            raise
        table_id = _resource_id(created)
        if not table_id:
            raise RuntimeError("createTable 未返回 table id")
        self.checkpoint(
            {
                "phase": "create_table",
                "state": "ACKNOWLEDGED",
                "table_id": table_id,
                "table_title": table_title,
                "run_ref": run_ref,
            }
        )

        schema = self.client.call_tool(
            "getTableSchema",
            {"baseId": self.base_id, "tableId": table_id},
            read_only=True,
        )
        _verify_schema(schema, fields)

        synthetic_records = [
            {"fields": {"Name": "Canary Alpha", "Status": "Todo", "Score": 3, "Run Ref": run_ref}},
            {"fields": {"Name": "Canary Beta", "Status": "Done", "Score": 5, "Run Ref": run_ref}},
            {"fields": {"Name": "Canary Gamma", "Status": "Todo", "Score": 8, "Run Ref": run_ref}},
        ]
        self.checkpoint(
            {
                "phase": "create_records",
                "state": "INTENT_RECORDED",
                "table_id": table_id,
                "record_count": len(synthetic_records),
                "run_ref": run_ref,
            }
        )
        records_reconciled = False
        try:
            self.client.call_tool(
                "createRecords",
                {"baseId": self.base_id, "tableId": table_id, "records": synthetic_records},
                read_only=False,
            )
            self.checkpoint(
                {
                    "phase": "create_records",
                    "state": "ACKNOWLEDGED",
                    "table_id": table_id,
                    "record_count": len(synthetic_records),
                    "run_ref": run_ref,
                }
            )
        except MCPError as exc:
            if exc.kind != "transport":
                raise
            rows_after_unknown = self._query_run_rows(table_id, run_ref)
            if len(rows_after_unknown) != len(synthetic_records):
                self.checkpoint(
                    {"phase": "create_records", "state": "UNKNOWN", "run_ref": run_ref}
                )
                raise NocoDBWriteUnknown("create_records") from exc
            records_reconciled = True
            self.checkpoint(
                {
                    "phase": "create_records",
                    "state": "RECONCILED_BY_RUN_REF",
                    "table_id": table_id,
                    "record_count": len(rows_after_unknown),
                    "run_ref": run_ref,
                }
            )

        rows = self._query_run_rows(table_id, run_ref)
        _verify_rows(rows, run_ref)
        result = {
            "captured_at": datetime.now(UTC).isoformat(),
            "adapter": "nocodb-mcp-live-canary",
            "mode": "controlled_live_write",
            "status": "VERIFIED",
            "target": {
                "base_title": actual_title,
                "base_id_digest": _digest_ref(self.base_id),
                "table_title": table_title,
                "table_id_digest": _digest_ref(table_id),
            },
            "safety": {
                "isolated_base_prefix_enforced": True,
                "exact_base_title_enforced": True,
                "new_table_prefix_enforced": True,
                "preexisting_table_reuse_blocked": True,
                "writes_retried_automatically": False,
                "existing_resources_modified_or_deleted": False,
                "synthetic_data_only": True,
            },
            "operations": ["createTable", "getTableSchema", "createRecords", "queryRecords"],
            "verification": {
                "schema": _schema_summary(schema),
                "record_count": len(rows),
                "record_names": sorted(row.get("fields", {}).get("Name") for row in rows),
                "score_sum": sum(row.get("fields", {}).get("Score", 0) for row in rows),
                "records_reconciled_after_transport_error": records_reconciled,
            },
            "limitations": [
                "这是隔离测试 Base 的合成金丝雀，不是生产 ABS 上线证据",
                "本次仅验证新表、新记录与回读；不验证修改、删除、工作流或仪表盘",
                "金丝雀资源会保留用于复核，未执行自动清理",
            ],
        }
        result["digest"] = hashlib.sha256(
            json.dumps(result, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
                "utf-8"
            )
        ).hexdigest()
        self.checkpoint(
            {
                "phase": "verify",
                "state": "VERIFIED",
                "table_id": table_id,
                "record_count": len(rows),
                "run_ref": run_ref,
                "evidence_digest": result["digest"],
            }
        )
        return result

    def _query_run_rows(self, table_id: str, run_ref: str) -> list[dict[str, Any]]:
        response = self.client.call_tool(
            "queryRecords",
            {
                "baseId": self.base_id,
                "tableId": table_id,
                "filter": {"field": "Run Ref", "operator": "eq", "value": run_ref},
                "pageSize": 20,
            },
            read_only=True,
        )
        return _record_list(response)


def _redact_identity(identity: Any, base_id: str) -> dict[str, Any]:
    if not isinstance(identity, dict):
        return {"available": False}
    user = identity.get("user", {}) if isinstance(identity.get("user"), dict) else {}
    grant = identity.get("grant", {}) if isinstance(identity.get("grant"), dict) else {}
    stable_value = str(user.get("id") or user.get("email") or "unknown")
    scopes = grant.get("scopes", []) if isinstance(grant.get("scopes"), list) else []
    return {
        "available": True,
        "subject_digest": hashlib.sha256(stable_value.encode("utf-8")).hexdigest()[:16],
        "grant_kind": grant.get("kind", "unknown"),
        "declared_tool_count": len(grant.get("tools", [])) if isinstance(grant.get("tools"), list) else 0,
        "scope_count": len(scopes),
        "target_base_explicitly_scoped": any(
            isinstance(scope, dict) and scope.get("resource_id") == base_id for scope in scopes
        ),
    }


def _digest_ref(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def _resource_id(value: Any) -> str | None:
    if not isinstance(value, dict):
        return None
    for key in ("id", "tableId"):
        if isinstance(value.get(key), str) and value[key]:
            return value[key]
    for key in ("table", "data", "result"):
        nested = _resource_id(value.get(key))
        if nested:
            return nested
    return None


def _table_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, dict):
        return []
    for key in ("list", "tables"):
        if isinstance(value.get(key), list):
            return [item for item in value[key] if isinstance(item, dict)]
    return []


def _record_list(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if not isinstance(value, dict):
        return []
    for key in ("records", "list"):
        if isinstance(value.get(key), list):
            return [item for item in value[key] if isinstance(item, dict)]
    return []


def _verify_schema(schema: Any, expected_fields: list[dict[str, Any]]) -> None:
    if not isinstance(schema, dict):
        raise RuntimeError("表结构回读失败")
    actual = {
        field.get("title"): field.get("type")
        for field in schema.get("fields", [])
        if isinstance(field, dict)
    }
    expected = {field["title"]: field["type"] for field in expected_fields}
    missing_or_wrong = {
        name: {"expected": field_type, "actual": actual.get(name)}
        for name, field_type in expected.items()
        if actual.get(name) != field_type
    }
    if missing_or_wrong:
        raise RuntimeError(f"表结构不一致: {missing_or_wrong}")


def _schema_summary(schema: Any) -> list[dict[str, str]]:
    if not isinstance(schema, dict):
        return []
    return [
        {"title": field.get("title", ""), "type": field.get("type", "")}
        for field in schema.get("fields", [])
        if isinstance(field, dict) and field.get("title")
    ]


def _verify_rows(rows: list[dict[str, Any]], run_ref: str) -> None:
    if len(rows) != 3:
        raise RuntimeError(f"记录回读数量不一致: expected=3 actual={len(rows)}")
    expected = {
        "Canary Alpha": ("Todo", 3),
        "Canary Beta": ("Done", 5),
        "Canary Gamma": ("Todo", 8),
    }
    actual = {
        row.get("fields", {}).get("Name"): (
            row.get("fields", {}).get("Status"),
            row.get("fields", {}).get("Score"),
        )
        for row in rows
        if row.get("fields", {}).get("Run Ref") == run_ref
    }
    if actual != expected:
        raise RuntimeError(f"记录回读内容不一致: {actual}")

