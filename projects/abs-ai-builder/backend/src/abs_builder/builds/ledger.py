from dataclasses import dataclass
from uuid import uuid4

from sqlalchemy import exists, insert, select, update
from sqlalchemy.engine import Connection, Engine

from abs_builder.builds.compiler import Step
from abs_builder.persistence.models import (
    build_runs,
    build_steps,
    confirmations,
    resource_mappings,
    run_events,
    step_attempts,
)
from abs_builder.persistence.sessions import timestamp


@dataclass(frozen=True)
class Attempt:
    run_id: str
    step_id: str
    number: int
    key: str


def _attempt_update(attempt: Attempt, before: str):
    return update(step_attempts).where(
        step_attempts.c.step_id == attempt.step_id,
        step_attempts.c.attempt_no == attempt.number,
        step_attempts.c.operation_key == attempt.key,
        step_attempts.c.dispatch_state == before,
    )


def append_event(connection: Connection, run_id: str, event: str, **payload) -> None:
    now = timestamp()
    seq = connection.execute(
        update(build_runs)
        .where(build_runs.c.id == run_id)
        .values(
            updated_at=now,
            last_seq=build_runs.c.last_seq + 1,
        )
        .returning(build_runs.c.last_seq)
    ).scalar_one()
    connection.execute(
        insert(run_events).values(
            run_id=run_id,
            seq=seq,
            event_type=event,
            public_payload_json=payload,
            created_at=now,
        )
    )


def get_next_run(engine: Engine) -> dict | None:
    with engine.connect() as connection:
        row = (
            connection.execute(
                select(
                    build_runs,
                    confirmations.c.target_fingerprint,
                    confirmations.c.target_json,
                    confirmations.c.plan_hash,
                    confirmations.c.version,
                )
                .join(confirmations, confirmations.c.id == build_runs.c.confirmation_id)
                .where(
                    build_runs.c.state.in_(("RUNNING", "VERIFYING", "QUEUED")),
                )
                .order_by(build_runs.c.created_at, build_runs.c.id)
                .limit(1)
            )
            .mappings()
            .one_or_none()
        )
    return dict(row) if row else None


def initialize_steps(engine: Engine, run_id: str, steps: list[Step]) -> None:
    with engine.begin() as connection:
        state = connection.execute(
            select(build_runs.c.state).where(build_runs.c.id == run_id)
        ).scalar_one()
        if state != "QUEUED":
            return
        first = connection.execute(
            select(build_steps.c.id).where(build_steps.c.run_id == run_id).limit(1)
        ).scalar()
        if first is None:
            connection.execute(
                insert(build_steps),
                [
                    {
                        "id": str(uuid4()),
                        "run_id": run_id,
                        "step_key": step.key,
                        "position": position,
                        "phase": step.phase,
                        "operation": step.operation,
                        "logical_ref": step.ref,
                        "dependency_keys": list(step.dependencies),
                        "input_digest": step.input_digest,
                        "status": "PENDING",
                    }
                    for position, step in enumerate(steps)
                ],
            )
        connection.execute(
            update(build_runs).where(build_runs.c.id == run_id).values(state="RUNNING")
        )
        append_event(connection, run_id, "run_started", state="RUNNING")


def next_step(engine: Engine, run_id: str) -> tuple[dict | None, dict | None]:
    with engine.connect() as connection:
        row = (
            connection.execute(
                select(build_steps)
                .where(
                    build_steps.c.run_id == run_id,
                    build_steps.c.status != "VERIFIED",
                )
                .order_by(build_steps.c.position)
                .limit(1)
            )
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None, None
        latest = (
            connection.execute(
                select(step_attempts)
                .where(step_attempts.c.step_id == row["id"])
                .order_by(step_attempts.c.attempt_no.desc())
                .limit(1)
            )
            .mappings()
            .one_or_none()
        )
        return dict(row), dict(latest) if latest else None


def mappings(engine: Engine, run_id: str) -> dict[str, dict]:
    with engine.connect() as connection:
        rows = connection.execute(
            select(resource_mappings).where(resource_mappings.c.run_id == run_id)
        ).mappings()
        return {row["logical_ref"]: dict(row) for row in rows}


def claim(engine: Engine, row: dict, step: Step, number: int, summary: dict) -> Attempt:
    attempt = Attempt(row["run_id"], row["id"], number, str(uuid4()))
    with engine.begin() as connection:
        deps = set(
            connection.execute(
                select(build_steps.c.step_key).where(
                    build_steps.c.run_id == attempt.run_id,
                    build_steps.c.status == "VERIFIED",
                )
            ).scalars()
        )
        if not set(step.dependencies).issubset(deps):
            raise RuntimeError("step dependency has not been verified")
        changed = connection.execute(
            update(build_steps)
            .where(
                build_steps.c.id == attempt.step_id,
                build_steps.c.status.in_(("PENDING", "FAILED", "UNKNOWN")),
                build_steps.c.input_digest == step.input_digest,
            )
            .values(status="RUNNING")
        ).rowcount
        if changed != 1:
            raise RuntimeError("step is no longer available for claim")
        connection.execute(
            insert(step_attempts).values(
                step_id=attempt.step_id,
                attempt_no=number,
                operation_key=attempt.key,
                input_summary=summary,
                started_at=timestamp(),
                dispatch_state="CLAIMED",
            )
        )
        if step.operation == "verify":
            connection.execute(
                update(build_runs)
                .where(build_runs.c.id == attempt.run_id)
                .values(state="VERIFYING")
            )
        append_event(
            connection,
            attempt.run_id,
            "step_started",
            step_key=step.key,
            phase=step.phase,
            **({"state": "VERIFYING"} if step.operation == "verify" else {}),
        )
    return attempt


def change_receipt(
    engine: Engine, attempt: Attempt, before: str, after: str, **details
) -> bool:
    if before == "CLAIMED" and after == "SENDING":
        raise ValueError("use the build dispatch guard before sending a write")
    with engine.begin() as connection:
        changed = connection.execute(
            _attempt_update(attempt, before).values(dispatch_state=after, **details)
        ).rowcount
    return changed == 1


def begin_dispatch(
    engine: Engine, attempt: Attempt, step: Step, request_digest: str
) -> bool:
    if step.operation not in {
        "create_base",
        "create_table",
        "create_field",
        "create_relation",
    }:
        return False
    previous = build_steps.alias("previous_step")
    eligible = exists(
        select(build_steps.c.id)
        .join(build_runs, build_runs.c.id == build_steps.c.run_id)
        .where(
            build_steps.c.id == attempt.step_id,
            build_steps.c.run_id == attempt.run_id,
            build_steps.c.step_key == step.key,
            build_steps.c.input_digest == step.input_digest,
            build_steps.c.status == "RUNNING",
            build_runs.c.state == "RUNNING",
            ~exists(
                select(previous.c.id).where(
                    previous.c.run_id == attempt.run_id,
                    previous.c.position < build_steps.c.position,
                    previous.c.status != "VERIFIED",
                )
            ),
        )
    )
    later = step_attempts.alias("later_attempt")
    with engine.begin() as connection:
        changed = connection.execute(
            _attempt_update(attempt, "CLAIMED")
            .where(
                eligible,
                step_attempts.c.input_summary["request_digest"].as_string()
                == request_digest,
                ~exists(
                    select(later.c.attempt_no).where(
                        later.c.step_id == attempt.step_id,
                        later.c.attempt_no > attempt.number,
                    )
                ),
            )
            .values(dispatch_state="SENDING")
        ).rowcount
    return changed == 1


def reopen_unsent(engine: Engine, row: dict) -> None:
    with engine.begin() as connection:
        connection.execute(
            update(build_steps)
            .where(
                build_steps.c.id == row["id"],
                build_steps.c.status == "RUNNING",
            )
            .values(status="PENDING")
        )


def verified(
    engine: Engine,
    attempt: Attempt,
    step: Step,
    resources: list[dict],
    result: dict | None = None,
) -> None:
    with engine.begin() as connection:
        now = timestamp()
        for resource in resources:
            connection.execute(
                insert(resource_mappings).values(
                    run_id=attempt.run_id, verified_at=now, **resource
                )
            )
        connection.execute(
            update(build_steps)
            .where(build_steps.c.id == attempt.step_id)
            .values(
                status="VERIFIED",
                verification_json={"result": "verified"},
            )
        )
        connection.execute(
            update(step_attempts)
            .where(
                step_attempts.c.step_id == attempt.step_id,
                step_attempts.c.attempt_no == attempt.number,
            )
            .values(dispatch_state="DONE", outcome="verified", finished_at=now)
        )
        append_event(
            connection,
            attempt.run_id,
            "step_verified",
            step_key=step.key,
            phase=step.phase,
        )
        if result is not None:
            connection.execute(
                update(build_runs)
                .where(build_runs.c.id == attempt.run_id)
                .values(
                    state="COMPLETED",
                    result_json=result,
                )
            )
            append_event(connection, attempt.run_id, "run_completed", state="COMPLETED")


def interrupt(
    engine: Engine,
    run_id: str,
    code: str,
    *,
    row: dict | None = None,
    unknown: bool = False,
    failed: bool = False,
    api_status: int | None = None,
    api_request_id: str | None = None,
) -> None:
    state = "FAILED" if failed else "PAUSED"
    details = {}
    if row and (api_status is not None or api_request_id is not None):
        details["failure_receipt"] = {
            "step_key": row["step_key"],
            "status": api_status,
            "request_id": api_request_id,
        }
    with engine.begin() as connection:
        if row:
            connection.execute(
                update(build_steps)
                .where(build_steps.c.id == row["id"])
                .values(
                    status="UNKNOWN" if unknown else "FAILED",
                    verification_json={"code": code, **details},
                )
            )
        connection.execute(
            update(build_runs)
            .where(build_runs.c.id == run_id)
            .values(
                state=state,
                result_json={"reason": code},
            )
        )
        append_event(
            connection,
            run_id,
            "run_interrupted",
            state=state,
            reason=code,
            **({"step_key": row["step_key"]} if row else {}),
            **details,
        )
