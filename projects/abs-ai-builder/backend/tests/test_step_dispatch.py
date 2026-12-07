from abs_builder.builds.compiler import compile_steps
from abs_builder.builds.ledger import claim, get_next_run, initialize_steps, next_step
from abs_builder.builds.worker import validate_snapshot


def test_cannot_mint_a_receipt_for_a_step_with_unverified_dependencies(queued_build):
    import pytest

    engine, _, _, run_id = queued_build
    plan, target = validate_snapshot(get_next_run(engine))
    steps = compile_steps(plan, target.mode)
    initialize_steps(engine, run_id, steps)
    row, _ = next_step(engine, run_id)
    with pytest.raises(RuntimeError, match="dependency"):
        claim(engine, row, steps[2], 1, {})
