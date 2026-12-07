from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.exc import OperationalError

from abs_builder.adapters.capabilities import inspect_target
from abs_builder.api.auth import AppSettings, Operator, verify_origin
from abs_builder.api.errors import error
from abs_builder.api.sessions import get_database
from abs_builder.builds.confirmation import (
    ConfirmationConflict,
    confirm,
    find_confirmation,
)
from abs_builder.builds.targets import authorized_target

router = APIRouter()
Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    version: Annotated[int, Field(ge=1)]
    plan_hash: Hash
    target_key: Hash


class ConfirmResponse(BaseModel):
    run_id: str
    state: str
    locked_version: int


@router.post(
    "/sessions/{session_id}/confirmations", dependencies=[Depends(verify_origin)]
)
def confirm_build(
    session_id: UUID,
    body: ConfirmRequest,
    request: Request,
    operator: Operator,
    settings: AppSettings,
) -> ConfirmResponse:
    database = get_database(request)
    session_ref = str(session_id)
    try:
        with database.connect() as connection:
            previous = find_confirmation(
                connection,
                session_ref,
                operator.operator_id,
                body.version,
                body.plan_hash,
                body.target_key,
            )
        if previous is not None:
            return ConfirmResponse.model_validate(previous)

        report = inspect_target(settings)
        target = authorized_target(settings, report)
        if target is None:
            raise error(403, "TARGET_UNAVAILABLE", "目标未配置或无法验证读取权限。")
        if target.api_variant != "v3":
            raise error(
                422, "WRITE_API_UNSUPPORTED", "目前仅验证 Meta API v3 的搭建契约。"
            )
        if target.key != body.target_key:
            raise error(409, "TARGET_CHANGED", "构建目标已变化，请重新读取。")
        result = confirm(
            database,
            session_ref,
            operator.operator_id,
            body.version,
            body.plan_hash,
            target,
            target_label=report.target.label,
        )
    except ConfirmationConflict as exc:
        code = str(exc)
        if code == "SESSION_NOT_FOUND":
            raise error(404, code, "会话不存在。") from exc
        if code == "PLAN_FIELD_UNSUPPORTED":
            raise error(422, code, "方案包含当前接口无法验证的必填字段约束。") from exc
        raise error(409, code, "方案已更新或已有活动构建，请重新加载。") from exc
    except OperationalError as exc:
        raise error(
            503, "DATABASE_UNAVAILABLE", "当前无法保存确认。", retryable=True
        ) from exc
    return ConfirmResponse.model_validate(result)
