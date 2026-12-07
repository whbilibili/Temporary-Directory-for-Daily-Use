from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import insert, select
from sqlalchemy.engine import Engine

from abs_builder.persistence.models import build_runs, messages, plan_versions, sessions


def timestamp() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")


def create_session(engine: Engine, operator_id: str) -> str:
    session_id = str(uuid4())
    now = timestamp()
    with engine.begin() as connection:
        connection.execute(
            insert(sessions).values(
                id=session_id,
                operator_id=operator_id,
                created_at=now,
                updated_at=now,
            )
        )
    return session_id


def read_session(engine: Engine, session_id: str, operator_id: str) -> dict | None:
    with engine.begin() as connection:
        session = (
            connection.execute(
                select(sessions.c.active_plan_version).where(
                    sessions.c.id == session_id,
                    sessions.c.operator_id == operator_id,
                ),
            )
            .mappings()
            .one_or_none()
        )
        if session is None:
            return None
        timeline = (
            connection.execute(
                select(
                    messages.c.id,
                    messages.c.role,
                    messages.c.status,
                    messages.c.content,
                    messages.c.created_at,
                )
                .where(messages.c.session_id == session_id)
                .order_by(messages.c.created_at, messages.c.id),
            )
            .mappings()
            .all()
        )
        versions = (
            connection.execute(
                select(plan_versions.c.version, plan_versions.c.created_at)
                .where(plan_versions.c.session_id == session_id)
                .order_by(plan_versions.c.version.desc()),
            )
            .mappings()
            .all()
        )
        run_id = connection.execute(
            select(build_runs.c.id)
            .where(build_runs.c.session_id == session_id)
            .order_by(build_runs.c.created_at.desc(), build_runs.c.id.desc())
            .limit(1),
        ).scalar_one_or_none()
        return {
            "session_id": session_id,
            "active_plan_version": session["active_plan_version"],
            "messages": list(timeline),
            "plan_versions": list(versions),
            "run_id": run_id,
        }
