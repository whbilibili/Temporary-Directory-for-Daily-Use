from fastapi.testclient import TestClient

from abs_builder.api import create_app
from abs_builder.builds.compiler import compile_steps
from abs_builder.builds.confirmation import confirm
from abs_builder.builds.ledger import (
    begin_dispatch,
    change_receipt,
    claim,
    get_next_run,
    initialize_steps,
    interrupt,
    next_step,
    verified,
)
from abs_builder.builds.projection import run_resources, run_snapshot
from abs_builder.builds.worker import validate_snapshot


def test_snapshot_of_new_run_hides_platform_credentials_and_other_owners(queued_build):
    engine, _, owner, run_id = queued_build
    snapshot = run_snapshot(engine, run_id, owner)
    assert snapshot["state"] == "QUEUED" and snapshot["last_seq"] == 1
    assert snapshot["access_links"] == []
    assert snapshot["steps"] == []
    assert "target_json" not in snapshot
    assert run_snapshot(engine, run_id, "different-owner") is None


def test_original_target_resources_and_failure_survive_an_app_restart(build_setup):
    engine, settings, owner, session, hash_, target = build_setup()
    run_id = confirm(
        engine, session, owner, 1, hash_, target, target_label="客户测试 Base"
    )["run_id"]
    plan, _ = validate_snapshot(get_next_run(engine))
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
            },
        ],
    )
    row, _ = next_step(engine, run_id)
    attempt = claim(engine, row, steps[2], 1, {"request_digest": "first"})
    assert begin_dispatch(engine, attempt, steps[2], "first")
    assert change_receipt(
        engine, attempt, "SENDING", "ACK", api_receipt={"id": "m_customer"}
    )
    verified(
        engine,
        attempt,
        steps[2],
        [
            {
                "kind": "table",
                "logical_ref": "customers",
                "platform_id": "m_customer",
                "parent_platform_id": "p_test",
            },
        ],
    )
    row, _ = next_step(engine, run_id)
    attempt = claim(engine, row, steps[3], 1, {"request_digest": "second"})
    assert begin_dispatch(engine, attempt, steps[3], "second")
    assert change_receipt(
        engine,
        attempt,
        "SENDING",
        "REJECTED",
        api_status=403,
        api_request_id="nc-request-3",
        api_receipt={"unsafe": "secret-body"},
    )
    interrupt(engine, run_id, "write_rejected", row=row)
    assert run_resources(engine, run_id, "different-owner") is None
    engine.dispose()

    offline = settings.model_copy(
        update={"validation_only": True, "nocodb_origin": "https://changed.test"}
    )
    with TestClient(create_app(offline)) as client:
        path = f"/api/v1/runs/{run_id}"
        assert client.get(path + "/resources").status_code == 401
        assert (
            client.post(
                "/api/v1/operator/session",
                headers={"Origin": settings.web_origin},
                json={"access_code": "test-access"},
            ).status_code
            == 200
        )
        snapshot = client.get(path).json()
        assert snapshot["target"]["instance"] == target.origin
        assert snapshot["target"]["label"] == "客户测试 Base"
        assert snapshot["failure_receipt"] == {
            "step_key": "table:followups",
            "status": 403,
            "request_id": "nc-request-3",
        }
        resource_response = client.get(path + "/resources")
        assert resource_response.status_code == 200
        assert {entry["platform_id"] for entry in resource_response.json()} == {
            "p_test",
            "m_customer",
        }
        assert "secret-body" not in resource_response.text
