import asyncio
import json
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict

from abs_builder.api.auth import Operator, verify_origin
from abs_builder.api.errors import error
from abs_builder.api.sessions import get_database
from abs_builder.builds.projection import (
    read_events,
    resume_run,
    run_resources,
    run_snapshot,
)

router = APIRouter(prefix="/runs")


class StepSummary(BaseModel):
    step_key: str
    phase: str
    resource_ref: str
    resource_label: str
    status: Literal["PENDING", "RUNNING", "VERIFIED", "FAILED", "UNKNOWN"]
    reason: str | None


class ResourceCounts(BaseModel):
    base: int
    table: int
    field: int
    relation: int


class AccessLink(BaseModel):
    label: str
    url: str


class ConfirmedTargetSummary(BaseModel):
    instance: str
    label: str | None
    scope_hint: str | None


class FailureReceipt(BaseModel):
    step_key: str
    status: int | None
    request_id: str | None


class VerifiedResource(BaseModel):
    kind: Literal["base", "table", "field", "relation"]
    logical_ref: str
    platform_id: str
    label: str
    derived: bool


class RunSnapshot(BaseModel):
    run_id: str
    state: Literal["QUEUED", "RUNNING", "VERIFYING", "PAUSED", "COMPLETED", "FAILED"]
    locked_version: int
    mode: Literal["create_base", "existing_base"]
    target: ConfirmedTargetSummary
    last_seq: int
    reason: str | None
    failure_receipt: FailureReceipt | None
    reconciliation_required: bool
    steps: list[StepSummary]
    verified_counts: ResourceCounts
    access_links: list[AccessLink]


@router.get("/{run_id}", response_model=RunSnapshot)
def snapshot(run_id: UUID, request: Request, operator: Operator) -> dict:
    result = run_snapshot(get_database(request), str(run_id), operator.operator_id)
    if result is None:
        raise error(404, "RUN_NOT_FOUND", "构建运行不存在。")
    return result


@router.get("/{run_id}/resources", response_model=list[VerifiedResource])
def resources(run_id: UUID, request: Request, operator: Operator) -> list[dict]:
    result = run_resources(get_database(request), str(run_id), operator.operator_id)
    if result is None:
        raise error(404, "RUN_NOT_FOUND", "构建运行不存在。")
    return result


@router.get("/{run_id}/events")
async def events(
    run_id: UUID,
    request: Request,
    operator: Operator,
    after_seq: Annotated[int, Query(ge=0)] = 0,
    last_event_id: Annotated[int | None, Header(ge=0)] = None,
) -> StreamingResponse:
    database, run_ref = get_database(request), str(run_id)
    baseline = await asyncio.to_thread(
        run_snapshot, database, run_ref, operator.operator_id
    )
    if baseline is None:
        raise error(404, "RUN_NOT_FOUND", "构建运行不存在。")
    start = last_event_id if last_event_id is not None else after_seq
    if start > baseline["last_seq"]:
        raise error(409, "EVENT_CURSOR_INVALID", "进度游标已过期，请重新读取。")

    async def stream():
        cursor = start
        idle = 0
        while not await request.is_disconnected():
            data = await asyncio.to_thread(
                read_events, database, run_ref, operator.operator_id, cursor
            )
            if data is None:
                return
            rows, terminal = data
            for row in rows:
                cursor = row["seq"]
                payload = json.dumps(row["public_payload_json"], ensure_ascii=False)
                yield f"id: {cursor}\nevent: progress\ndata: {payload}\n\n"
            if rows:
                idle = 0
                continue
            if terminal:
                yield "event: close\ndata: {}\n\n"
                return
            idle += 1
            if idle == 1 or idle % 12 == 0:
                yield ": keepalive\n\n"
            await asyncio.sleep(1)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Accel-Buffering": "no",
        },
    )


class ResumeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID


class ResumeResponse(BaseModel):
    run_id: str
    state: Literal["QUEUED", "RUNNING", "VERIFYING", "PAUSED"]
    resume_result: Literal["accepted", "already_requested", "reconciliation_required"]


@router.post(
    "/{run_id}/resume",
    dependencies=[Depends(verify_origin)],
    response_model=ResumeResponse,
)
def resume(
    run_id: UUID, body: ResumeRequest, request: Request, operator: Operator
) -> dict:
    result = resume_run(
        get_database(request), str(run_id), operator.operator_id, str(body.request_id)
    )
    if result is None:
        raise error(404, "RUN_NOT_FOUND", "构建运行不存在。")
    if result["resume_result"] == "not_resumable":
        raise error(409, "RUN_NOT_RESUMABLE", "该运行已结束。")
    return result
