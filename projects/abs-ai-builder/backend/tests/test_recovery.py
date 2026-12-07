from uuid import uuid4

from sqlalchemy import update

from abs_builder.builds.compiler import compile_steps
from abs_builder.builds.ledger import (
    begin_dispatch,
    claim,
    get_next_run,
    initialize_steps,
    interrupt,
    next_step,
    verified,
)
from abs_builder.builds.projection import resume_run, run_snapshot
from abs_builder.builds.worker import validate_snapshot
from abs_builder.persistence.models import build_runs


def test_unknown_without_id_stays_paused_and_retains_verified_objects(queued_build):
    engine, _, owner, run_id = queued_build
    plan, target = validate_snapshot(get_next_run(engine))
    steps = compile_steps(plan, target.mode)
    initialize_steps(engine, run_id, steps)
    row, _ = next_step(engine, run_id)
    verified(engine, claim(engine, row, steps[0], 1, {}), steps[0], [])
    row, _ = next_step(engine, run_id)
    verified(
        engine,
        claim(engine, row, steps[1], 1, {}),
        steps[1],
        [
            {
                "kind": "base",
                "logical_ref": "@base",
                "platform_id": "p_test",
                "derived": True,
            }
        ],
    )
    row, _ = next_step(engine, run_id)
    attempt = claim(engine, row, steps[2], 1, {"request_digest": "expected"})
    assert begin_dispatch(engine, attempt, steps[2], "expected")
    interrupt(engine, run_id, "write_outcome_unknown", row=row, unknown=True)
    response = resume_run(engine, run_id, owner, str(uuid4()))
    assert response["resume_result"] == "reconciliation_required"
    assert run_snapshot(engine, run_id, owner)["steps"][1]["status"] == "VERIFIED"


def test_resume_replays_remain_idempotent_after_later_pauses(queued_build):
    engine, _, owner, run_id = queued_build
    legacy_id = str(uuid4())
    with engine.begin() as connection:
        connection.execute(
            update(build_runs)
            .where(build_runs.c.id == run_id)
            .values(resume_request_id=legacy_id)
        )
    first_id, second_id, coalesced_id = (str(uuid4()) for _ in range(3))
    for request_id in (first_id, second_id):
        interrupt(engine, run_id, "target_revalidation_failed")
        result = resume_run(engine, run_id, owner, request_id)
        assert result["resume_result"] == "accepted"
        assert result["state"] == "QUEUED"
        if request_id == first_id:
            joined = resume_run(engine, run_id, owner, coalesced_id)
            assert joined["resume_result"] == "already_requested"
            assert joined["state"] == "QUEUED"
            queued = run_snapshot(engine, run_id, owner)
            assert resume_run(engine, run_id, owner, coalesced_id) == joined
            assert run_snapshot(engine, run_id, owner) == queued
    interrupt(engine, run_id, "target_revalidation_failed")
    snapshot = run_snapshot(engine, run_id, owner)
    for request_id in (legacy_id, first_id, second_id, coalesced_id):
        result = resume_run(engine, run_id, owner, request_id)
        assert result["resume_result"] == "already_requested"
        assert result["state"] == "PAUSED"
    assert run_snapshot(engine, run_id, owner) == snapshot
