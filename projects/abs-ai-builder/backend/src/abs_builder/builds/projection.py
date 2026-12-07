from sqlalchemy import exists, func, select, update
from sqlalchemy.engine import Connection, Engine

from abs_builder.builds.ledger import append_event
from abs_builder.persistence.models import (
    build_runs,
    build_steps,
    confirmations,
    resource_mappings,
    run_events,
    sessions,
    step_attempts,
)


def _owner(run_id: str, operator_id: str):
    return (
        select(build_runs, confirmations.c.version, confirmations.c.target_json)
        .join(
            sessions,
            sessions.c.id == build_runs.c.session_id,
        )
        .join(confirmations, confirmations.c.id == build_runs.c.confirmation_id)
        .where(
            build_runs.c.id == run_id,
            sessions.c.operator_id == operator_id,
            confirmations.c.operator_id == operator_id,
        )
    )


def _outcome(connection: Connection, run_id: str) -> dict | None:
    row = (
        connection.execute(
            select(
                step_attempts, build_steps.c.step_key, build_steps.c.verification_json
            )
            .select_from(build_steps)
            .outerjoin(
                step_attempts,
                build_steps.c.id == step_attempts.c.step_id,
            )
            .where(
                build_steps.c.run_id == run_id,
                build_steps.c.status.in_(("UNKNOWN", "FAILED")),
            )
            .order_by(build_steps.c.position, step_attempts.c.attempt_no.desc())
            .limit(1)
        )
        .mappings()
        .one_or_none()
    )
    return dict(row) if row else None


def _failure_receipt(outcome: dict | None) -> dict | None:
    if outcome is None:
        return None
    receipt = (outcome["verification_json"] or {}).get("failure_receipt")
    if receipt is not None:
        return receipt
    if outcome["dispatch_state"] == "ACK" or (
        outcome["api_status"] is None and outcome["api_request_id"] is None
    ):
        return None
    return {
        "step_key": outcome["step_key"],
        "status": outcome["api_status"],
        "request_id": outcome["api_request_id"],
    }


def _labels(snapshot: dict) -> dict[str, str]:
    plan = snapshot["plan"]
    app_title = plan["app"]["name"]
    labels = {"@base": snapshot.get("target_label") or app_title, "@plan": app_title}
    for table in plan["tables"]:
        labels[table["ref"]] = table["name"]
        labels[f"{table['ref']}:system_id"] = f"{table['name']} · 系统主键"
        labels.update(
            {
                field["ref"]: f"{table['name']} · {field['name']}"
                for field in table["fields"]
            }
        )
    for relation in plan["relations"]:
        label = f"{labels[relation['source_table_ref']]} → {labels[relation['target_table_ref']]} · {relation['name']}"
        labels[relation["ref"]] = label
        labels[f"{relation['ref']}:reverse"] = f"{label}（反向）"
    return labels


def _target_summary(run) -> dict:
    target = run["target_json"]
    scope = target.get("base_id") or target.get("workspace_id")
    return {
        "instance": target["origin"],
        "label": run["snapshot_json"].get("target_label"),
        "scope_hint": f"…{scope[-6:]}" if scope else None,
    }


def run_snapshot(engine: Engine, run_id: str, operator_id: str) -> dict | None:
    with engine.connect() as connection:
        run = connection.execute(_owner(run_id, operator_id)).mappings().one_or_none()
        if run is None:
            return None
        labels = _labels(run["snapshot_json"])
        rows = connection.execute(
            select(
                build_steps.c.step_key,
                build_steps.c.phase,
                build_steps.c.logical_ref,
                build_steps.c.status,
                build_steps.c.verification_json,
            )
            .where(build_steps.c.run_id == run_id)
            .order_by(build_steps.c.position)
        ).mappings()
        steps = [
            {
                "step_key": row["step_key"],
                "phase": row["phase"],
                "resource_ref": row["logical_ref"],
                "resource_label": labels.get(row["logical_ref"], row["logical_ref"]),
                "status": row["status"],
                "reason": (row["verification_json"] or {}).get("code"),
            }
            for row in rows
        ]
        counts = {"base": 0, "table": 0, "field": 0, "relation": 0}
        counts.update(
            connection.execute(
                select(resource_mappings.c.kind, func.count())
                .where(
                    resource_mappings.c.run_id == run_id,
                    resource_mappings.c.derived.is_(False),
                )
                .group_by(resource_mappings.c.kind)
            ).all()
        )
        outcome = _outcome(connection, run_id)
        data = run["result_json"] or {}
        return {
            "run_id": run_id,
            "state": run["state"],
            "locked_version": run["version"],
            "mode": run["target_json"]["mode"],
            "target": _target_summary(run),
            "steps": steps,
            "verified_counts": counts,
            "access_links": data.get("access_links", []),
            "reason": data.get("reason"),
            "failure_receipt": _failure_receipt(outcome),
            "last_seq": run["last_seq"],
            "reconciliation_required": bool(
                outcome
                and (
                    outcome["dispatch_state"] == "SENDING"
                    or (
                        outcome["dispatch_state"] == "ACK"
                        and not (outcome["api_receipt"] or {}).get("id")
                    )
                )
            ),
        }


def run_resources(engine: Engine, run_id: str, operator_id: str) -> list[dict] | None:
    with engine.connect() as connection:
        run = connection.execute(_owner(run_id, operator_id)).mappings().one_or_none()
        if run is None:
            return None
        labels = _labels(run["snapshot_json"])
        rows = connection.execute(
            select(
                resource_mappings.c.kind,
                resource_mappings.c.logical_ref,
                resource_mappings.c.platform_id,
                resource_mappings.c.derived,
            )
            .where(
                resource_mappings.c.run_id == run_id,
                resource_mappings.c.verified_at.is_not(None),
            )
            .order_by(resource_mappings.c.verified_at, resource_mappings.c.logical_ref)
        ).mappings()
        return [
            {**row, "label": labels.get(row["logical_ref"], row["logical_ref"])}
            for row in rows
        ]


def read_events(
    engine: Engine, run_id: str, operator_id: str, cursor: int
) -> tuple[list[dict], bool] | None:
    with engine.connect() as connection:
        run = connection.execute(_owner(run_id, operator_id)).mappings().one_or_none()
        if run is None:
            return None
        rows = connection.execute(
            select(run_events)
            .where(
                run_events.c.run_id == run_id,
                run_events.c.seq > cursor,
            )
            .order_by(run_events.c.seq)
            .limit(50)
        ).mappings()
        return [dict(row) for row in rows], run["state"] in {
            "COMPLETED",
            "FAILED",
            "PAUSED",
        }


def resume_run(
    engine: Engine, run_id: str, operator_id: str, request_id: str
) -> dict | None:
    with engine.begin() as connection:
        connection.execute(
            update(build_runs)
            .where(build_runs.c.id == run_id)
            .values(updated_at=build_runs.c.updated_at)
        )
        run = connection.execute(_owner(run_id, operator_id)).mappings().one_or_none()
        if run is None:
            return None
        state = run["state"]
        if state in {"FAILED", "COMPLETED"}:
            return {"run_id": run_id, "state": state, "resume_result": "not_resumable"}
        known_request = run["resume_request_id"] == request_id or connection.scalar(
            select(
                exists().where(
                    run_events.c.run_id == run_id,
                    run_events.c.event_type.in_(
                        ("run_resumed", "run_resume_coalesced")
                    ),
                    run_events.c.public_payload_json["resume_request_id"].as_string()
                    == request_id,
                )
            )
        )
        if state != "PAUSED" or known_request:
            if not known_request:
                append_event(
                    connection,
                    run_id,
                    "run_resume_coalesced",
                    state=state,
                    resume_request_id=request_id,
                )
            return {
                "run_id": run_id,
                "state": state,
                "resume_result": "already_requested",
            }
        outcome = _outcome(connection, run_id)
        if outcome and (
            outcome["dispatch_state"] == "SENDING"
            or (
                outcome["dispatch_state"] == "ACK"
                and not (outcome["api_receipt"] or {}).get("id")
            )
        ):
            return {
                "run_id": run_id,
                "state": state,
                "resume_result": "reconciliation_required",
            }
        connection.execute(
            update(build_runs)
            .where(build_runs.c.id == run_id)
            .values(
                state="QUEUED",
                result_json=None,
            )
        )
        # New requests are recorded in the event ledger; keep the prior column value
        # so runs from older versions still recognize their last accepted request.
        append_event(
            connection,
            run_id,
            "run_resumed",
            state="QUEUED",
            resume_request_id=request_id,
        )
    return {"run_id": run_id, "state": "QUEUED", "resume_result": "accepted"}
