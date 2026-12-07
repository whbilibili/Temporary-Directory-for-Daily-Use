from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict

from abs_builder.adapters.capabilities import TargetCapabilities
from abs_builder.adapters.nocodb import (
    ApiVariant,
    NocoError,
    nocodb_origin,
    resource_id,
)
from abs_builder.settings import Settings


class BuildTarget(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    origin: str
    mode: Literal["create_base", "existing_base"]
    workspace_id: str | None = None
    base_id: str | None = None
    api_variant: ApiVariant

    @property
    def key(self) -> str:
        return digest(self.model_dump(mode="json"))


def digest(value: object) -> str:
    encoded = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(encoded.encode()).hexdigest()


def configured_target(settings: Settings, variant: ApiVariant) -> BuildTarget | None:
    if not settings.nocodb_configured or settings.nocodb_origin is None:
        return None
    mode = settings.nocodb_target_mode
    if mode == "disabled":
        return None
    return BuildTarget(
        origin=nocodb_origin(settings.nocodb_origin),
        mode=mode,
        workspace_id=resource_id(settings.nocodb_workspace_id)
        if settings.nocodb_workspace_id
        else None,
        base_id=resource_id(settings.nocodb_base_id)
        if mode == "existing_base"
        else None,
        api_variant=variant,
    )


def authorized_target(
    settings: Settings, report: TargetCapabilities
) -> BuildTarget | None:
    if report.capabilities.state != "readable" or report.api_variant == "unknown":
        return None
    try:
        return configured_target(settings, report.api_variant)
    except NocoError:
        return None
