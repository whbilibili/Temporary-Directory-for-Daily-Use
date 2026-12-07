from dataclasses import replace

from abs_builder.builds.compiler import compile_steps
from abs_builder.builds.ledger import (
    begin_dispatch,
    claim,
    get_next_run,
    initialize_steps,
    interrupt,
    next_step,
    reopen_unsent,
    verified,
)
from abs_builder.builds.worker import validate_snapshot


def next_write(queued_build):
    engine, _, _, run_id = queued_build
    plan, target = validate_snapshot(get_next_run(engine))
    steps = compile_steps(plan, target.mode)
    initialize_steps(engine, run_id, steps)
    for step in steps[:2]:
        row, _ = next_step(engine, run_id)
        verified(engine, claim(engine, row, step, 1, {}), step, [])
    row, _ = next_step(engine, run_id)
    return engine, run_id, row, steps[2]


def test_send_marker_is_single_use_and_bound_to_exact_step_and_request(queued_build):
    engine, _, row, step = next_write(queued_build)
    attempt = claim(engine, row, step, 1, {"request_digest": "expected"})
    assert not begin_dispatch(
        engine, replace(attempt, run_id="other"), step, "expected"
    )
    assert not begin_dispatch(
        engine, attempt, replace(step, data={"title": "different"}), "expected"
    )
    assert not begin_dispatch(engine, attempt, step, "changed")
    assert begin_dispatch(engine, attempt, step, "expected")
    assert not begin_dispatch(engine, attempt, step, "expected")


def test_stale_and_paused_attempts_cannot_dispatch(queued_build):
    engine, run_id, row, step = next_write(queued_build)
    first = claim(engine, row, step, 1, {"request_digest": "expected"})
    reopen_unsent(engine, row)
    current = claim(engine, row, step, 2, {"request_digest": "expected"})
    assert not begin_dispatch(engine, first, step, "expected")
    interrupt(engine, run_id, "permissions_changed", row=row)
    assert not begin_dispatch(engine, current, step, "expected")
