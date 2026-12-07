import hashlib
import json
from dataclasses import asdict, dataclass
from uuid import NAMESPACE_URL, uuid4, uuid5

from sqlalchemy import exists, insert, select, update
from sqlalchemy.engine import Connection, Engine

from abs_builder.persistence.models import (
    build_runs,
    confirmations,
    messages,
    plan_versions,
    sessions,
)
from abs_builder.persistence.sessions import timestamp
from abs_builder.plans.diff import (
    ScopeMismatch,
    authorize_diff,
    cancels_clarification,
    revision_instruction,
)
from abs_builder.plans.schema import ApplicationPlan, PlannerTurn


class PlanConflict(Exception):
    """A turn, session, or version conflicts with the current persisted state."""


@dataclass(frozen=True)
class Claim:
    message_id: str
    baseline: ApplicationPlan | None
    request_text: str


def plan_hash(plan: ApplicationPlan) -> str:
    payload = plan.model_dump(mode="json", exclude={"plan_id", "version", "status"})
    canonical = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def _reply_id(message_id: str) -> str:
    return str(uuid5(NAMESPACE_URL, "abs-ai-builder:reply:" + message_id))


def claim_turn(
    engine: Engine,
    session_id: str,
    operator_id: str,
    request_id: str,
    content: str,
    base_version: int | None,
) -> Claim | dict:
    message_id = str(uuid4())
    now = timestamp()
    with engine.begin() as connection:
        duplicate = exists(
            select(messages.c.id).where(
                messages.c.session_id == session_id,
                messages.c.client_message_id == request_id,
            )
        )
        active_build = exists(
            select(build_runs.c.id).where(
                build_runs.c.session_id == session_id,
                build_runs.c.state.in_(("QUEUED", "RUNNING", "VERIFYING", "PAUSED")),
            )
        )
        claimed = connection.execute(
            update(sessions)
            .where(
                sessions.c.id == session_id,
                sessions.c.operator_id == operator_id,
                sessions.c.active_plan_version == base_version,
                sessions.c.active_message_id.is_(None),
                ~duplicate,
                ~active_build,
            )
            .values(active_message_id=message_id, updated_at=now)
            .returning(sessions.c.id),
        ).scalar_one_or_none()
        if claimed is None:
            owner = connection.execute(
                select(sessions.c.id).where(
                    sessions.c.id == session_id,
                    sessions.c.operator_id == operator_id,
                )
            ).scalar_one_or_none()
            if owner is None:
                raise PlanConflict("SESSION_NOT_FOUND")
            previous = (
                connection.execute(
                    select(messages.c.id, messages.c.content, messages.c.status).where(
                        messages.c.session_id == session_id,
                        messages.c.client_message_id == request_id,
                    )
                )
                .mappings()
                .one_or_none()
            )
            if previous is not None:
                if previous["content"] != content:
                    raise PlanConflict("MESSAGE_ID_CONFLICT")
                if previous["status"] == "failed":
                    raise PlanConflict("PLANNING_FAILED")
                result = _read_reply(connection, previous["id"])
                if result is not None:
                    return result
            raise PlanConflict("PLANNING_CONFLICT")

        stored = (
            None
            if base_version is None
            else connection.execute(
                select(plan_versions.c.payload_json, plan_versions.c.created_at).where(
                    plan_versions.c.session_id == session_id,
                    plan_versions.c.version == base_version,
                ),
            )
            .mappings()
            .one()
        )
        baseline = (
            ApplicationPlan.model_validate(stored["payload_json"])
            if stored is not None
            else None
        )
        scope_text = (
            _revision_scope(connection, session_id, stored["created_at"], content)
            if stored is not None
            else content
        )
        connection.execute(
            insert(messages).values(
                id=message_id,
                session_id=session_id,
                client_message_id=request_id,
                role="user",
                status="processing",
                content=content,
                created_at=now,
            )
        )
    return Claim(message_id, baseline, scope_text)


def _read_reply(connection, message_id: str) -> dict | None:
    reply = (
        connection.execute(
            select(messages).where(messages.c.id == _reply_id(message_id))
        )
        .mappings()
        .one_or_none()
    )
    if reply is None:
        return None
    version = connection.execute(
        select(plan_versions.c.version).where(
            plan_versions.c.source_message_id == message_id,
        )
    ).scalar_one_or_none()
    return {"reply": dict(reply), "kind": reply["status"], "plan_version": version}


def _revision_scope(
    connection: Connection, session_id: str, since: str, answer: str
) -> str:
    if revision_instruction(answer) or cancels_clarification(answer):
        return answer
    previous_turns = connection.execute(
        select(
            messages.c.id,
            messages.c.content,
            messages.c.status,
        )
        .where(
            messages.c.session_id == session_id,
            messages.c.role == "user",
            messages.c.created_at > since,
        )
        .order_by(messages.c.created_at.desc(), messages.c.id.desc())
        .limit(6)
    ).mappings()
    collected = [answer]
    for turn in previous_turns:
        if turn["status"] != "delivered" or cancels_clarification(turn["content"]):
            break
        reply = _read_reply(connection, turn["id"])
        if reply is None or reply["kind"] != "clarify":
            break
        collected.append(turn["content"])
        if revision_instruction(turn["content"]):
            return "\n".join(reversed(collected))
    return answer


def finish_turn(
    engine: Engine, session_id: str, claim: Claim, turn: PlannerTurn
) -> dict:
    now = timestamp()
    version = None
    baseline = claim.baseline
    diff = None
    if turn.plan is not None and baseline is not None:
        try:
            changes = authorize_diff(baseline, turn.plan, claim.request_text)
        except ScopeMismatch:
            turn = PlannerTurn(
                kind="clarify",
                reply="这次候选方案超出了可确认的修改范围。请明确表、字段或关联名称和要修改的内容。",
            )
        else:
            if changes:
                diff = {
                    "base_version": baseline.version,
                    "changes": [asdict(change) for change in changes],
                }
            else:
                turn = PlannerTurn(
                    kind="consult", reply="当前版本已包含这些内容，方案保持原版本。"
                )
    with engine.begin() as connection:
        if turn.plan is not None:
            plan = ApplicationPlan(
                plan_id=session_id,
                version=1 if baseline is None else baseline.version + 1,
                **turn.plan.model_dump(),
            )
            version = plan.version
            connection.execute(
                insert(plan_versions).values(
                    session_id=session_id,
                    version=version,
                    schema_version=plan.schema_version,
                    plan_hash=plan_hash(plan),
                    payload_json=plan.model_dump(mode="json"),
                    base_version=baseline.version if baseline else None,
                    diff_json=diff,
                    source_message_id=claim.message_id,
                    created_at=now,
                )
            )
        settings = {"active_message_id": None, "updated_at": now}
        if version is not None:
            settings["active_plan_version"] = version
        released = connection.execute(
            update(sessions)
            .where(
                sessions.c.id == session_id,
                sessions.c.active_message_id == claim.message_id,
                sessions.c.active_plan_version
                == (baseline.version if baseline else None),
            )
            .values(settings)
            .returning(sessions.c.id)
        ).scalar_one_or_none()
        if released is None:
            raise PlanConflict("PLANNING_CONFLICT")
        reply = {
            "id": _reply_id(claim.message_id),
            "role": "assistant",
            "status": turn.kind,
            "content": turn.reply,
            "created_at": now,
        }
        connection.execute(insert(messages).values(session_id=session_id, **reply))
        connection.execute(
            update(messages)
            .where(messages.c.id == claim.message_id)
            .values(status="delivered")
        )
    return {"reply": reply, "kind": turn.kind, "plan_version": version}


def fail_turn(engine: Engine, session_id: str, claim: Claim) -> None:
    with engine.begin() as connection:
        connection.execute(
            update(sessions)
            .where(
                sessions.c.id == session_id,
                sessions.c.active_message_id == claim.message_id,
            )
            .values(active_message_id=None, updated_at=timestamp())
        )
        connection.execute(
            update(messages)
            .where(
                messages.c.id == claim.message_id,
                messages.c.status == "processing",
            )
            .values(status="failed")
        )


def recover_interrupted_turns(engine: Engine) -> None:
    with engine.begin() as connection:
        interrupted = select(sessions.c.active_message_id).where(
            sessions.c.active_message_id.is_not(None)
        )
        connection.execute(
            update(messages)
            .where(
                messages.c.id.in_(interrupted),
                messages.c.status == "processing",
            )
            .values(status="failed")
        )
        connection.execute(
            update(sessions)
            .where(
                sessions.c.active_message_id.is_not(None),
            )
            .values(active_message_id=None, updated_at=timestamp())
        )


def load_plan(
    engine: Engine, session_id: str, operator_id: str, version: int
) -> dict | None:
    confirmed = exists(
        select(confirmations.c.id).where(
            confirmations.c.session_id == session_id,
            confirmations.c.operator_id == operator_id,
            confirmations.c.version == version,
        )
    ).label("confirmed")
    with engine.connect() as connection:
        record = (
            connection.execute(
                select(plan_versions, confirmed)
                .join(
                    sessions,
                    sessions.c.id == plan_versions.c.session_id,
                )
                .where(
                    plan_versions.c.session_id == session_id,
                    plan_versions.c.version == version,
                    sessions.c.operator_id == operator_id,
                )
            )
            .mappings()
            .one_or_none()
        )
        return dict(record) if record is not None else None
