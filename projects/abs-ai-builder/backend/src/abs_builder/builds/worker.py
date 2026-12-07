import asyncio
import logging
from functools import partial

from sqlalchemy.engine import Engine

from abs_builder.adapters.capabilities import inspect_target
from abs_builder.adapters.nocodb import NocoDB, NocoError
from abs_builder.agent.executor import execute_confirmed_step
from abs_builder.builds import ledger, platform
from abs_builder.builds.compiler import Step, compile_steps
from abs_builder.builds.ledger import Attempt
from abs_builder.builds.targets import BuildTarget, authorized_target
from abs_builder.plans.schema import ApplicationPlan
from abs_builder.plans.service import plan_hash
from abs_builder.settings import Settings

logger = logging.getLogger(__name__)
NONRECOVERABLE = {
    "write_api_unsupported",
    "required_field_unsupported",
    "table_name_conflict",
    "field_name_conflict",
    "operation_not_allowed",
    "snapshot_mismatch",
    "step_mismatch",
}


def validate_snapshot(run: dict) -> tuple[ApplicationPlan, BuildTarget]:
    snapshot = run["snapshot_json"]
    plan = ApplicationPlan.model_validate(snapshot["plan"])
    target = BuildTarget.model_validate(snapshot["target"])
    if (
        plan.status != "confirmed"
        or plan.plan_id != run["session_id"]
        or plan.version != run["version"]
        or plan_hash(plan) != run["plan_hash"]
        or snapshot["plan_hash"] != run["plan_hash"]
        or snapshot["target_key"] != target.key
        or run["target_fingerprint"] != target.key
        or run["target_json"] != target.model_dump(mode="json")
    ):
        raise NocoError("snapshot_mismatch")
    return plan, target


def _authorized(settings: Settings, client: NocoDB, target: BuildTarget) -> None:
    if not settings.enable_nocodb_write or settings.validation_only:
        raise NocoError("write_disabled")
    try:
        report = inspect_target(settings, client=client, raise_on_error=True)
    except NocoError as exc:
        raise NocoError(
            "target_revalidation_failed", status=exc.status, request_id=exc.request_id
        ) from exc
    active = authorized_target(settings, report)
    if active != target:
        raise NocoError("target_revalidation_failed")
    if target.api_variant != "v3":
        raise NocoError("write_api_unsupported")


def _attempt_ref(row: dict, receipt: dict) -> Attempt:
    return Attempt(
        row["run_id"], row["id"], receipt["attempt_no"], receipt["operation_key"]
    )


def _verify_receipt(engine, client, target, step, row, receipt, resources):
    attempt = _attempt_ref(row, receipt)
    object_id = (receipt["api_receipt"] or {}).get("id")
    if not object_id:
        ledger.interrupt(
            engine, attempt.run_id, "write_receipt_has_no_id", row=row, unknown=True
        )
        return
    try:
        verified = platform.verify_creation(
            client,
            step,
            target,
            resources,
            object_id,
            receipt["reconciliation_evidence"] or {},
        )
    except NocoError as exc:
        ledger.interrupt(
            engine,
            attempt.run_id,
            exc.code,
            row=row,
            unknown=True,
            api_status=exc.status,
            api_request_id=exc.request_id,
        )
        return
    ledger.verified(engine, attempt, step, verified)


def _send(
    engine: Engine,
    client: NocoDB,
    target: BuildTarget,
    settings: Settings,
    step: Step,
    attempt: Attempt,
    command: platform.Command,
) -> None:
    try:
        _authorized(settings, client, target)
    except NocoError as exc:
        ledger.change_receipt(
            engine,
            attempt,
            "CLAIMED",
            "UNSENT",
            api_status=exc.status,
            api_request_id=exc.request_id,
            error_code=exc.code,
            outcome="unsent",
        )
        return
    if not ledger.begin_dispatch(engine, attempt, step, command.request_digest):
        return
    try:
        response = client.create(command.path, command.payload)
    except NocoError as exc:
        if exc.definitely_unsent:
            state = "UNSENT"
        elif exc.status in {400, 401, 403, 404, 405, 409, 422}:
            state = "REJECTED"
        else:
            state = "SENDING"
        ledger.change_receipt(
            engine,
            attempt,
            "SENDING",
            state,
            api_status=exc.status,
            api_request_id=exc.request_id,
            error_code=exc.code,
            outcome=state.lower(),
        )
    else:
        ledger.change_receipt(
            engine,
            attempt,
            "SENDING",
            "ACK",
            api_status=response.status,
            api_request_id=response.request_id,
            api_receipt={"id": response.object_id},
        )


def tick(engine: Engine, settings: Settings) -> bool:
    if (
        not settings.enable_nocodb_write
        or not settings.nocodb_configured
        or settings.validation_only
    ):
        return False
    run = ledger.get_next_run(engine)
    if not run:
        return False

    run_id = run["id"]
    row = None
    try:
        plan, target = validate_snapshot(run)
        steps = compile_steps(plan, target.mode)
        ledger.initialize_steps(engine, run_id, steps)
        row, last = ledger.next_step(engine, run_id)
        if row is None:
            ledger.interrupt(engine, run_id, "step_ledger_incomplete", failed=True)
            return True
        position = row["position"]
        if position >= len(steps) or position < 0:
            raise NocoError("step_mismatch")
        step = steps[position]
        if (row["step_key"], row["input_digest"], row["dependency_keys"]) != (
            step.key,
            step.input_digest,
            list(step.dependencies),
        ):
            raise NocoError("step_mismatch")
        state = last["dispatch_state"] if last else None
        if state == "UNSENT" and row["status"] == "RUNNING":
            reason = last["error_code"]
            if reason != "connect_failed" or last["attempt_no"] >= 2:
                if reason in {None, "connect_failed"}:
                    reason = "write_not_sent"
                ledger.interrupt(
                    engine,
                    run_id,
                    reason,
                    row=row,
                    failed=reason in NONRECOVERABLE,
                    api_status=last["api_status"],
                    api_request_id=last["api_request_id"],
                )
                return True
        with NocoDB(settings) as client:
            try:
                _authorized(settings, client, target)
            except NocoError as exc:
                ledger.interrupt(
                    engine,
                    run_id,
                    exc.code,
                    row=row,
                    unknown=state in {"ACK", "SENDING"},
                    failed=exc.code in NONRECOVERABLE,
                    api_status=exc.status,
                    api_request_id=exc.request_id,
                )
                return True
            if state == "SENDING":
                ledger.interrupt(
                    engine, run_id, "write_outcome_unknown", row=row, unknown=True
                )
                return True
            resources = ledger.mappings(engine, run_id)

            if state == "ACK":
                _verify_receipt(engine, client, target, step, row, last, resources)
                return True

            if state == "REJECTED" and row["status"] == "RUNNING":
                rejected = last["api_status"]
                ledger.interrupt(
                    engine,
                    run_id,
                    "write_rejected",
                    row=row,
                    failed=rejected in {400, 405, 409, 422},
                )
                return True

            if state == "UNSENT" and row["status"] == "RUNNING":
                # A new metadata read succeeded above. The transport proved the previous write was never sent.
                ledger.reopen_unsent(engine, row)
            elif state == "CLAIMED" and row["status"] == "RUNNING":
                ledger.reopen_unsent(engine, row)

            number = 1 if last is None else last["attempt_no"] + 1
            if step.operation in {"preflight", "existing_base", "verify"}:
                attempt = ledger.claim(engine, row, step, number, {})
                if step.operation == "preflight":
                    platform.preflight(client, plan, target)
                    ledger.verified(engine, attempt, step, [])
                elif step.operation == "existing_base":
                    ledger.verified(
                        engine, attempt, step, [platform.existing_base(client, target)]
                    )
                else:
                    ledger.verified(
                        engine,
                        attempt,
                        step,
                        [],
                        platform.verify_finished(client, plan, target, resources),
                    )
                return True

            command = platform.prepare(client, step, target, resources)
            attempt = ledger.claim(
                engine,
                row,
                step,
                number,
                {
                    "phase": step.phase,
                    "operation": step.operation,
                    "ref": step.ref,
                    "input_digest": step.input_digest,
                    "request_digest": command.request_digest,
                },
            )
            if not ledger.change_receipt(
                engine,
                attempt,
                "CLAIMED",
                "CLAIMED",
                reconciliation_evidence=command.evidence,
            ):
                return True
            try:
                execute_confirmed_step(
                    settings,
                    step,
                    partial(
                        _send, engine, client, target, settings, step, attempt, command
                    ),
                    reference=f"{run_id}/{step.key}/{attempt.number}",
                )
            except Exception as exc:  # noqa: BLE001 - inspect the durable receipt even if the SDK fails
                logger.warning(
                    "Executor returned an error after claim: %s", type(exc).__name__
                )
            _, receipt = ledger.next_step(engine, run_id)
            if receipt and receipt["dispatch_state"] == "CLAIMED":
                ledger.interrupt(engine, run_id, "executor_not_dispatched", row=row)
    except NocoError as exc:
        ledger.interrupt(
            engine,
            run_id,
            exc.code,
            row=row,
            failed=exc.code in NONRECOVERABLE,
            api_status=exc.status,
            api_request_id=exc.request_id,
        )
    except (KeyError, ValueError):
        ledger.interrupt(engine, run_id, "snapshot_mismatch", row=row, failed=True)
    return True


async def run_worker(engine: Engine, settings: Settings, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            worked = await asyncio.to_thread(tick, engine, settings)
        except Exception as exc:  # noqa: BLE001 - a failed tick must preserve the worker for subsequent attempts
            logger.warning("Build ledger tick failed: %s", type(exc).__name__)
            worked = False
        try:
            await asyncio.wait_for(stop.wait(), timeout=0.2 if worked else 1)
        except TimeoutError:
            continue
