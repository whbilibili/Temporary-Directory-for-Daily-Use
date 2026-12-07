from fastapi import APIRouter

from abs_builder.adapters.capabilities import TargetCapabilities, inspect_target
from abs_builder.api.auth import AppSettings, Operator
from abs_builder.builds.targets import authorized_target

router = APIRouter(prefix="/target")


class TargetPreview(TargetCapabilities):
    target_key: str | None = None
    instance: str | None = None
    scope_hint: str | None = None
    writes_enabled: bool = False


@router.get("/capabilities")
def capabilities(_: Operator, settings: AppSettings) -> TargetPreview:
    report = inspect_target(settings)
    target = authorized_target(settings, report)
    scope = (target.base_id or target.workspace_id) if target else None
    return TargetPreview(
        **report.model_dump(),
        target_key=target.key if target else None,
        instance=target.origin if target else None,
        scope_hint=f"…{scope[-6:]}" if scope else None,
        writes_enabled=bool(
            target and settings.enable_nocodb_write and not settings.validation_only
        ),
    )
