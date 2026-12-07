from uuid import uuid4

from fastapi.testclient import TestClient
from test_plan_schema import sample_plan

from abs_builder.api import create_app
from abs_builder.builds.confirmation import confirm
from abs_builder.builds.ledger import interrupt
from abs_builder.plans.schema import PlanDesign, PlannerTurn
from abs_builder.plans.service import claim_turn, finish_turn


def test_offline_app_reads_persisted_plan_and_enforces_target_gate(build_setup):
    engine, settings, _, session, hash_, _ = build_setup()
    config = settings.model_copy(update={"validation_only": True})
    origin = {"Origin": settings.web_origin}
    with TestClient(create_app(config)) as client:
        assert (
            client.post(
                "/api/v1/operator/session",
                json={"access_code": "test-access"},
                headers=origin,
            ).status_code
            == 200
        )
        plan = client.get(f"/api/v1/sessions/{session}/plans/1")
        assert plan.json()["plan_hash"] == hash_
        markdown = client.get(f"/api/v1/sessions/{session}/plans/1?view=markdown")
        assert "text/markdown" in markdown.headers["content-type"]
        assert "表关联" in markdown.text
        target = client.get("/api/v1/target/capabilities")
        assert target.json()["target_key"] is None
        confirmation = client.post(
            f"/api/v1/sessions/{session}/confirmations",
            headers=origin,
            json={
                "version": 1,
                "plan_hash": hash_,
                "target_key": "a" * 64,
            },
        )
        assert confirmation.status_code == 403
        assert confirmation.json()["code"] == "TARGET_UNAVAILABLE"
    engine.dispose()


def test_confirm_replay_returns_the_original_run_when_target_is_offline(build_setup):
    engine, settings, owner, session, hash_, target = build_setup()
    approved = confirm(engine, session, owner, 1, hash_, target)
    config = settings.model_copy(update={"validation_only": True})
    origin = {"Origin": settings.web_origin}
    endpoint = f"/api/v1/sessions/{session}/confirmations"
    body = {"version": 1, "plan_hash": hash_, "target_key": target.key}
    with TestClient(create_app(config)) as client:
        assert client.post(endpoint, headers=origin, json=body).status_code == 401
        assert (
            client.post(
                "/api/v1/operator/session",
                json={"access_code": "test-access"},
                headers=origin,
            ).status_code
            == 200
        )
        replay = client.post(endpoint, headers=origin, json=body)
        assert replay.status_code == 200
        assert replay.json() == approved
        for field in ("plan_hash", "target_key"):
            response = client.post(
                endpoint, headers=origin, json={**body, field: "0" * 64}
            )
            assert response.status_code == 403
            assert response.json()["code"] == "TARGET_UNAVAILABLE"

        interrupt(engine, approved["run_id"], "revision_test", failed=True)
        turn = claim_turn(
            engine, session, owner, str(uuid4()), "在客户表里增加一个客户来源字段。", 1
        )
        candidate = sample_plan()
        candidate["tables"][0]["fields"].append(
            {"ref": "customer_source", "name": "客户来源", "type": "short_text"}
        )
        revised = finish_turn(
            engine,
            session,
            turn,
            PlannerTurn(
                kind="plan_ready",
                reply="更新方案",
                plan=PlanDesign.model_validate(candidate),
            ),
        )
        assert revised["plan_version"] == 2
        replay = client.post(endpoint, headers=origin, json=body)
        assert replay.status_code == 409
        assert replay.json()["code"] == "VERSION_CONFLICT"
    engine.dispose()
