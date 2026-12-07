from hmac import compare_digest
from uuid import uuid4

from sqlalchemy import and_, insert, select, update
from sqlalchemy.engine import Connection, Engine

from abs_builder.builds.targets import BuildTarget
from abs_builder.persistence.models import (
    build_runs,
    confirmations,
    plan_versions,
    run_events,
    sessions,
)
from abs_builder.persistence.sessions import timestamp
from abs_builder.plans.schema import ApplicationPlan
from abs_builder.plans.service import plan_hash


class ConfirmationConflict(Exception):
    """The selected plan or build no longer matches what the operator can confirm."""


def find_confirmation(
    connection: Connection,
    session_id: str,
    operator_id: str,
    version: int,
    proposed_hash: str,
    target_key: str,
) -> dict | None:
    previous = connection.execute(
        select(
            sessions.c.active_plan_version,
            sessions.c.active_message_id,
            build_runs.c.id,
            build_runs.c.state,
        )
        .select_from(sessions)
        .outerjoin(
            confirmations,
            and_(
                confirmations.c.session_id == sessions.c.id,
                confirmations.c.operator_id == operator_id,
                confirmations.c.version == version,
                confirmations.c.plan_hash == proposed_hash,
                confirmations.c.target_fingerprint == target_key,
            ),
        )
        .outerjoin(build_runs, build_runs.c.confirmation_id == confirmations.c.id)
        .where(
            sessions.c.id == session_id,
            sessions.c.operator_id == operator_id,
        ),
    ).one_or_none()
    if previous is None:
        raise ConfirmationConflict("SESSION_NOT_FOUND")
    if (
        previous.active_plan_version != version
        or previous.active_message_id is not None
    ):
        raise ConfirmationConflict("VERSION_CONFLICT")
    if previous.id is None:
        return None
    return {
        "run_id": previous.id,
        "state": previous.state,
        "locked_version": version,
    }


def confirm(
    engine: Engine,
    session_id: str,
    operator_id: str,
    version: int,
    proposed_hash: str,
    target: BuildTarget,
    *,
    target_label: str | None = None,
) -> dict:
    with engine.begin() as connection:
        # SQLite serializes writes. Acquire its writer lock before reading confirmation state.
        connection.execute(
            update(sessions)
            .where(
                sessions.c.id == session_id,
                sessions.c.operator_id == operator_id,
            )
            .values(updated_at=sessions.c.updated_at)
        )
        previous = find_confirmation(
            connection, session_id, operator_id, version, proposed_hash, target.key
        )
        if previous is not None:
            return previous

        row = (
            connection.execute(
                select(plan_versions.c.payload_json, plan_versions.c.plan_hash).where(
                    plan_versions.c.session_id == session_id,
                    plan_versions.c.version == version,
                ),
            )
            .mappings()
            .one_or_none()
        )
        if row is None or not compare_digest(proposed_hash, row["plan_hash"]):
            raise ConfirmationConflict("VERSION_CONFLICT")
        plan = ApplicationPlan.model_validate(row["payload_json"])
        if (
            plan.plan_id != session_id
            or plan.version != version
            or plan_hash(plan) != proposed_hash
        ):
            raise ConfirmationConflict("VERSION_CONFLICT")
        if any(
            field.config.required for table in plan.tables for field in table.fields
        ):
            raise ConfirmationConflict("PLAN_FIELD_UNSUPPORTED")

        active = connection.execute(
            select(build_runs.c.id).where(
                build_runs.c.session_id == session_id,
                build_runs.c.state.in_(("QUEUED", "RUNNING", "VERIFYING", "PAUSED")),
            ),
        ).scalar_one_or_none()
        if active is not None:
            raise ConfirmationConflict("BUILD_ALREADY_ACTIVE")

        confirmation_id, run_id = str(uuid4()), str(uuid4())
        now = timestamp()
        scope = target.model_dump(mode="json")
        snapshot = {
            "plan": plan.model_copy(update={"status": "confirmed"}).model_dump(
                mode="json"
            ),
            "plan_hash": proposed_hash,
            "target": scope,
            "target_key": target.key,
            "target_label": target_label,
        }
        connection.execute(
            insert(confirmations).values(
                id=confirmation_id,
                session_id=session_id,
                version=version,
                plan_hash=proposed_hash,
                operator_id=operator_id,
                target_fingerprint=target.key,
                target_json=scope,
                confirmed_at=now,
            )
        )
        connection.execute(
            insert(build_runs).values(
                id=run_id,
                session_id=session_id,
                confirmation_id=confirmation_id,
                snapshot_json=snapshot,
                state="QUEUED",
                last_seq=1,
                created_at=now,
                updated_at=now,
            )
        )
        connection.execute(
            insert(run_events).values(
                run_id=run_id,
                seq=1,
                event_type="run_queued",
                created_at=now,
                public_payload_json={"state": "QUEUED", "locked_version": version},
            )
        )
    return {"run_id": run_id, "state": "QUEUED", "locked_version": version}
