"""Design reference: framework-neutral wrapper, not a working NocoDB integration.

Requires project-local Pydantic v2. The injected service must implement authorization,
field/schema validation, query budgets and the query operation described in 09-top-ten.
No credentials or principal identities are supplied by model arguments.
"""
from __future__ import annotations

import json
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class FilterCondition(StrictInput):
    field_ref: str = Field(min_length=1, description="Field reference from get_object; e.g. field_status")
    operator: Literal["eq", "neq", "gt", "gte", "lt", "lte", "in", "is_null"]
    value: str | int | float | bool | list[str | int | float] | None = None


class QueryFilter(StrictInput):
    all: list[FilterCondition] = Field(max_length=50)


class SortKey(StrictInput):
    field_ref: str = Field(min_length=1, description="Discovered field reference; e.g. field_created")
    direction: Literal["asc", "desc"]


class QueryRecordsInput(StrictInput):
    context_ref: str = Field(min_length=1, description="Current context binding; e.g. ctx_example")
    table_ref: str = Field(min_length=1, description="Visible table reference; e.g. table_tasks")
    schema_version: str = Field(min_length=1, description="Version from get_object; e.g. schema_v1")
    fields: list[str] = Field(min_length=1, max_length=50, description="Projected discovered fields; e.g. ['field_status']")
    filter: QueryFilter | None = None
    sort: list[SortKey] = Field(default_factory=list, max_length=5)
    page_size: int = Field(default=20, ge=1, le=100, description="Requested rows; e.g. 20; server may apply a smaller limit")
    cursor: str | None = Field(default=None, description="Opaque next_cursor from same query; never construct it")


@dataclass(frozen=True)
class TrustedContext:
    """Created only by the trusted server/tool factory, never by parsing model JSON."""
    principal_ref: str
    space_ref: str
    context_ref: str
    request_id: str


class ToolFailure(Exception):
    def __init__(self, code: str, safe_message: str, next_action: str, retryable: bool = False):
        super().__init__(safe_message)
        self.code, self.safe_message = code, safe_message
        self.next_action, self.retryable = next_action, retryable


class AgentTool(ABC):
    name = ""
    description = ""
    args_schema: type[BaseModel]
    is_read_only = False
    is_destructive = False
    is_concurrency_safe = False
    max_result_chars = 10_000

    def __init__(self, context: TrustedContext):
        self.context = context

    def run(self, arguments: dict[str, Any]) -> str:
        try:
            # Schema must actually execute, not just be advertised during registration.
            args = self.args_schema.model_validate(arguments)
            self._validate_input_semantics(args)
            self._check_permissions(args)
            data = self._call(args)
            envelope = {"ok": True, "request_id": self.context.request_id,
                        "contract_version": "1.0", "data": data, "warnings": []}
            encoded = json.dumps(envelope, ensure_ascii=False)
            if len(encoded) > self.max_result_chars:
                # This reference is for read tools. Write wrappers must preserve receipts.
                raise ToolFailure("LIMIT_EXCEEDED", "Result exceeds budget; request fewer rows or fields.", "fix_input")
            return encoded
        except ValidationError:
            return self._error("INVALID_ARGUMENT", "Input does not match the advertised schema.", "fix_input")
        except ToolFailure as failure:
            return self._error(failure.code, failure.safe_message, failure.next_action, failure.retryable)
        except Exception:
            # A deployed host should record sanitized diagnostics linked to request_id.
            return self._error("INTERNAL_ERROR", "Request failed; inspect the correlated server log.", "contact_operator")

    def _error(self, code: str, message: str, action: str, retryable: bool = False) -> str:
        return json.dumps({"ok": False, "request_id": self.context.request_id,
                           "contract_version": "1.0", "error": {
                               "code": code, "message": message, "retryable": retryable,
                               "safe_next_action": action}}, ensure_ascii=False)

    def _validate_input_semantics(self, args: BaseModel) -> None:
        pass

    def _check_permissions(self, args: BaseModel) -> None:
        # Unlike the skill's original reference, an omitted implementation denies.
        raise ToolFailure("PERMISSION_DENIED", "Authorization policy is not implemented.", "contact_operator")

    @abstractmethod
    def _call(self, args: BaseModel) -> dict[str, Any]:
        raise NotImplementedError


class QueryService(Protocol):
    def authorize_query(self, context: TrustedContext, args: QueryRecordsInput) -> bool: ...
    def query(self, context: TrustedContext, args: QueryRecordsInput) -> dict[str, Any]: ...


class NocodbQueryRecordsTool(AgentTool):
    name = "nocodb_query_records"
    description = "Read a bounded page from one authorized table using discovered fields, typed filters and sorting; no arbitrary SQL or writes."
    args_schema = QueryRecordsInput
    is_read_only = True
    is_destructive = False
    is_concurrency_safe = False  # Upgrade only after implementation-level concurrency tests.
    max_result_chars = 10_000

    def __init__(self, context: TrustedContext, service: QueryService):
        super().__init__(context)
        self.service = service

    def _validate_input_semantics(self, args: QueryRecordsInput) -> None:
        if any(not field.strip() for field in args.fields) or len(set(args.fields)) != len(args.fields):
            raise ToolFailure("INVALID_ARGUMENT", "Use non-empty, distinct discovered field references.", "fix_input")
        if args.filter:
            for condition in args.filter.all:
                if condition.operator == "in" and not isinstance(condition.value, list):
                    raise ToolFailure("INVALID_ARGUMENT", "The in operator requires an array.", "fix_input")
                if condition.operator == "is_null" and condition.value is not None:
                    raise ToolFailure("INVALID_ARGUMENT", "Omit value for is_null.", "fix_input")
                if condition.operator != "is_null" and condition.value is None:
                    raise ToolFailure("INVALID_ARGUMENT", "Provide a comparison value or use is_null.", "fix_input")

    def _check_permissions(self, args: QueryRecordsInput) -> None:
        if args.context_ref != self.context.context_ref:
            raise ToolFailure("SCOPE_EXPIRED", "Refresh context after a space or session change.", "refresh_context")
        if self.service.authorize_query(self.context, args) is not True:
            raise ToolFailure("NOT_FOUND_OR_FORBIDDEN", "Object is unavailable in the current authorized scope.", "choose_visible_object")

    def _call(self, args: QueryRecordsInput) -> dict[str, Any]:
        # query must recheck current authorization, parent scope, schema version,
        # projection/filter types, signed cursor and cumulative task budgets.
        return self.service.query(self.context, args)
