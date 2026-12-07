from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError

from abs_builder.api.auth import Operator, verify_origin
from abs_builder.api.errors import error
from abs_builder.persistence import sessions

router = APIRouter(prefix="/sessions")


class SessionReference(BaseModel):
    session_id: str


class PublicMessage(BaseModel):
    id: str
    role: str
    status: str
    content: str
    created_at: datetime


class PlanVersionSummary(BaseModel):
    version: int
    created_at: datetime


class SessionDetail(SessionReference):
    messages: list[PublicMessage]
    plan_versions: list[PlanVersionSummary]
    active_plan_version: int | None
    run_id: str | None


def get_database(request: Request) -> Engine:
    return request.app.state.database


@router.post(
    "",
    response_model=SessionReference,
    status_code=201,
    dependencies=[Depends(verify_origin)],
)
def create(request: Request, operator: Operator) -> SessionReference:
    try:
        session_id = sessions.create_session(
            get_database(request), operator.operator_id
        )
    except OperationalError as exc:
        raise error(
            503, "DATABASE_UNAVAILABLE", "当前无法保存会话。", retryable=True
        ) from exc
    return SessionReference(session_id=session_id)


@router.get("/{session_id}", response_model=SessionDetail)
def read(session_id: UUID, request: Request, operator: Operator) -> SessionDetail:
    try:
        record = sessions.read_session(
            get_database(request), str(session_id), operator.operator_id
        )
    except OperationalError as exc:
        raise error(
            503, "DATABASE_UNAVAILABLE", "当前无法读取会话。", retryable=True
        ) from exc
    if record is None:
        raise error(404, "SESSION_NOT_FOUND", "会话不存在。")
    return SessionDetail.model_validate(record)
