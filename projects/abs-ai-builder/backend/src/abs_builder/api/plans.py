import logging
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from abs_builder.adapters.capabilities import TargetSummary
from abs_builder.agent.planner import run_planner
from abs_builder.api.auth import AppSettings, Operator, verify_origin
from abs_builder.api.errors import error
from abs_builder.api.sessions import PublicMessage, get_database
from abs_builder.plans import service
from abs_builder.plans.markdown import render_markdown
from abs_builder.plans.schema import ApplicationPlan

router = APIRouter(prefix="/sessions/{session_id}")
logger = logging.getLogger(__name__)


class MessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    client_message_id: UUID
    text: Annotated[str, Field(min_length=1, max_length=8000)]
    base_version: Annotated[int, Field(ge=1, strict=True)] | None = None


class MessageReply(BaseModel):
    reply: PublicMessage
    kind: Literal["clarify", "consult", "plan_ready"]
    plan_version: int | None


class PlanProjection(BaseModel):
    plan: ApplicationPlan
    plan_hash: str
    diff: dict | None = None
    target: TargetSummary


def conflict(exc: service.PlanConflict):
    code = str(exc)
    if code == "SESSION_NOT_FOUND":
        return error(404, code, "会话不存在。")
    if code == "PLANNING_FAILED":
        return error(503, code, "上一次规划请求未完成，可以重新提交。", retryable=True)
    return error(409, code, "当前会话正在处理请求或方案版本已更新。请重新加载。")


@router.post("/messages", dependencies=[Depends(verify_origin)])
def send_message(
    session_id: UUID,
    body: MessageRequest,
    request: Request,
    operator: Operator,
    settings: AppSettings,
) -> MessageReply:
    if not settings.model_configured:
        raise error(503, "MODEL_NOT_CONFIGURED", "请先配置模型服务。")
    session_ref = str(session_id)
    database = get_database(request)
    try:
        claim = service.claim_turn(
            database,
            session_ref,
            operator.operator_id,
            str(body.client_message_id),
            body.text,
            body.base_version,
        )
    except service.PlanConflict as exc:
        raise conflict(exc) from exc
    if isinstance(claim, dict):
        return MessageReply.model_validate(claim)

    try:
        turn = run_planner(
            settings,
            session_ref,
            body.text,
            claim.baseline,
            message_id=claim.message_id,
        )
        payload = service.finish_turn(database, session_ref, claim, turn)
    except service.PlanConflict as exc:
        service.fail_turn(database, session_ref, claim)
        raise conflict(exc) from exc
    except Exception as exc:
        logger.warning("Planning turn failed: %s", type(exc).__name__)
        service.fail_turn(database, session_ref, claim)
        raise error(
            503, "PLANNING_FAILED", "规划未完成，请确认模型配置后重试。", retryable=True
        ) from exc
    return MessageReply.model_validate(payload)


@router.get(
    "/plans/{version}",
    response_model=PlanProjection,
    responses={
        200: {"content": {"text/markdown": {"schema": {"type": "string"}}}},
    },
)
def plan_projection(
    session_id: UUID,
    version: Annotated[int, Path(ge=1)],
    request: Request,
    operator: Operator,
    settings: AppSettings,
    view: Literal["json", "markdown"] = "json",
) -> PlanProjection | Response:
    row = service.load_plan(
        get_database(request), str(session_id), operator.operator_id, version
    )
    if row is None:
        raise error(404, "PLAN_NOT_FOUND", "方案版本不存在。")
    plan = ApplicationPlan.model_validate(row["payload_json"])
    if row["confirmed"]:
        plan = plan.model_copy(update={"status": "confirmed"})
    if view == "markdown":
        return Response(render_markdown(plan), media_type="text/markdown")
    return PlanProjection(
        plan=plan,
        plan_hash=row["plan_hash"],
        diff=row["diff_json"],
        target=TargetSummary(mode=settings.nocodb_target_mode),
    )
