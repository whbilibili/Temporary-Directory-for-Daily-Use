from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel

from abs_builder.adapters.nocodb import ApiVariant, NocoDB, NocoError, resource_id
from abs_builder.settings import Settings

Capability = Literal["supported", "unsupported", "unknown"]


class TargetSummary(BaseModel):
    mode: Literal["disabled", "create_base", "existing_base"]
    label: str | None = None


class CapabilityReport(BaseModel):
    state: Literal["not_configured", "unavailable", "readable"]
    can_read_target: Capability = "unknown"
    can_read_table_structure: Capability = "unknown"
    can_create_base: Capability = "unknown"
    can_create_tables: Capability = "unknown"
    can_create_fields: Capability = "unknown"
    can_create_relations: Capability = "unknown"
    server_version: str | None = None
    sampled_table: bool = False
    sampled_fields: int = 0
    reason: str | None = None


class TargetCapabilities(BaseModel):
    target: TargetSummary
    api_variant: Literal["v3", "v2", "unknown"] = "unknown"
    capabilities: CapabilityReport


@dataclass(frozen=True)
class TableSample:
    fields: int


def _items(payload: dict[str, Any], key: str) -> list[dict[str, Any]]:
    items = payload.get(key)
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise NocoError("unexpected_response")
    return items


def _sample(client: NocoDB, variant: ApiVariant, base: str) -> TableSample | None:
    prefix = f"/api/{variant}/meta"
    tables = _items(client.get(f"{prefix}/bases/{base}/tables"), "list")
    if not tables:
        return None
    table = resource_id(tables[0].get("id"))
    path = (
        f"{prefix}/bases/{base}/tables/{table}"
        if variant == "v3"
        else f"{prefix}/tables/{table}"
    )
    schema = client.get(path)
    if schema.get("id") != table or schema.get(
        "base_id", schema.get("fk_base_id")
    ) not in {None, base}:
        raise NocoError("target_mismatch")
    fields = _items(schema, "fields" if variant == "v3" else "columns")
    return TableSample(fields=len(fields))


def _existing_base(
    client: NocoDB, settings: Settings
) -> tuple[ApiVariant, dict[str, Any]]:
    base = resource_id(settings.nocodb_base_id)
    variant: ApiVariant = "v3"
    try:
        meta = client.get(f"/api/v3/meta/bases/{base}")
    except NocoError as exc:
        if exc.status not in {404, 405}:
            raise
        variant = "v2"
        meta = client.get(f"/api/v2/meta/bases/{base}")
    workspace = meta.get("workspace_id", meta.get("fk_workspace_id"))
    if meta.get("id") != base or (
        settings.nocodb_workspace_id and workspace != settings.nocodb_workspace_id
    ):
        raise NocoError("target_mismatch")
    return variant, meta


def _authorized_workspace(client: NocoDB, settings: Settings) -> str:
    workspace = resource_id(settings.nocodb_workspace_id)
    bases = _items(client.get(f"/api/v3/meta/workspaces/{workspace}/bases"), "list")
    if any(item.get("workspace_id", workspace) != workspace for item in bases):
        raise NocoError("target_mismatch")
    return workspace


def inspect_target(
    settings: Settings,
    *,
    client: NocoDB | None = None,
    raise_on_error: bool = False,
) -> TargetCapabilities:
    if not settings.nocodb_configured:
        return TargetCapabilities(
            target=TargetSummary(mode=settings.nocodb_target_mode),
            capabilities=CapabilityReport(
                state="not_configured", reason="not_configured"
            ),
        )
    report = TargetCapabilities(
        target=TargetSummary(mode=settings.nocodb_target_mode),
        capabilities=CapabilityReport(state="unavailable"),
    )
    try:
        if client is None:
            with NocoDB(settings) as conn:
                return inspect_target(
                    settings, client=conn, raise_on_error=raise_on_error
                )
        if settings.nocodb_target_mode == "create_base":
            _authorized_workspace(client, settings)
            report.api_variant = "v3"
            report.target.label = "已授权测试工作空间"
        if settings.nocodb_target_mode == "existing_base" or settings.nocodb_base_id:
            variant, meta = _existing_base(client, settings)
            report.api_variant = (
                variant if settings.nocodb_target_mode == "existing_base" else "v3"
            )
            if settings.nocodb_target_mode == "existing_base":
                title = meta.get("title")
                report.target.label = (
                    title[:150]
                    if isinstance(title, str) and title
                    else "已授权测试 Base"
                )
            report.capabilities.can_read_target = "supported"
            sample = _sample(client, variant, resource_id(settings.nocodb_base_id))
            if sample is not None:
                report.capabilities.can_read_table_structure = "supported"
                report.capabilities.sampled_table = True
                report.capabilities.sampled_fields = sample.fields
            else:
                report.capabilities.reason = "no_sample_table"
        else:
            report.capabilities.reason = "no_authorized_sample_base"
        report.capabilities.can_read_target = "supported"
        report.capabilities.state = "readable"
    except NocoError as exc:
        if raise_on_error:
            raise
        report.capabilities.reason = (
            f"{exc.code}_{exc.status}" if exc.status is not None else exc.code
        )
    if client:
        report.capabilities.server_version = client.server_version
    return report
