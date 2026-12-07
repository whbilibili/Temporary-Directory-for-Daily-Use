from abs_builder.builds.compiler import compile_steps
from abs_builder.builds.ledger import get_next_run
from abs_builder.builds.worker import validate_snapshot


def test_compiler_inlines_display_fields_and_orders_relation_dependencies(queued_build):
    engine, _, _, _ = queued_build
    plan, target = validate_snapshot(get_next_run(engine))
    steps = compile_steps(plan, target.mode)
    assert [step.key for step in steps] == [
        "preflight",
        "base",
        "table:customers",
        "table:followups",
        "relation:followup_customer",
        "verify",
    ]
    assert steps[2].data["display"]["ref"] == "customer_name"
    assert steps[4].dependencies == ("table:followups", "table:customers")
