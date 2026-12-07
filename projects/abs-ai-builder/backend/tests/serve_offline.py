"""Launch an isolated FastAPI instance with explicitly seeded browser-test data."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import uvicorn
from alembic import command
from alembic.config import Config
from sqlalchemy import insert
from test_plan_schema import sample_plan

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
from abs_builder.builds.targets import BuildTarget
from abs_builder.builds.worker import validate_snapshot
from abs_builder.persistence.database import create_database_engine
from abs_builder.persistence.models import sessions
from abs_builder.persistence.sessions import timestamp
from abs_builder.plans.schema import PlanDesign, PlannerTurn
from abs_builder.plans.service import claim_turn, finish_turn, load_plan

SESSION = "8dd2dbb3-abc1-46c6-8320-033578d0cc7e"


def seed(path: Path) -> None:
    owner = "op_local"
    engine = create_database_engine(path)
    try:
        with engine.begin() as connection:
            connection.execute(
                insert(sessions).values(
                    id=SESSION,
                    operator_id=owner,
                    created_at=timestamp(),
                    updated_at=timestamp(),
                )
            )
        initial = claim_turn(engine, SESSION, owner, str(uuid4()), "建立客户管理", None)
        finish_turn(
            engine,
            SESSION,
            initial,
            PlannerTurn(
                kind="plan_ready",
                reply="客户方案",
                plan=PlanDesign.model_validate(sample_plan()),
            ),
        )
        revised = sample_plan()
        revised["tables"][0]["fields"].append(
            {"ref": "customer_source", "name": "客户来源", "type": "short_text"}
        )
        update = claim_turn(
            engine, SESSION, owner, str(uuid4()), "在客户表里增加客户来源字段", 1
        )
        finish_turn(
            engine,
            SESSION,
            update,
            PlannerTurn(
                kind="plan_ready",
                reply="增加客户来源",
                plan=PlanDesign.model_validate(revised),
            ),
        )
        plan = load_plan(engine, SESSION, owner, 2)
        target = BuildTarget(
            origin="https://nocodb.invalid",
            mode="existing_base",
            base_id="p_offline",
            api_variant="v3",
        )
        run = confirm(
            engine,
            SESSION,
            owner,
            2,
            plan["plan_hash"],
            target,
            target_label="浏览器测试 Base",
        )
        run_id = run["run_id"]
        snapshot, _ = validate_snapshot(get_next_run(engine))
        steps = compile_steps(snapshot, target.mode)
        initialize_steps(engine, run_id, steps)
        for step, resources in zip(
            steps[:3],
            [
                [],
                [
                    {
                        "kind": "base",
                        "logical_ref": "@base",
                        "platform_id": "p_offline",
                        "derived": True,
                    },
                ],
                [
                    {
                        "kind": "table",
                        "logical_ref": "customers",
                        "platform_id": "m_browser_customer",
                        "parent_platform_id": "p_offline",
                    },
                    {
                        "kind": "field",
                        "logical_ref": "customer_name",
                        "platform_id": "c_browser_name",
                        "parent_platform_id": "m_browser_customer",
                    },
                    {
                        "kind": "field",
                        "logical_ref": "customers:system_id",
                        "platform_id": "c_browser_id",
                        "parent_platform_id": "m_browser_customer",
                        "derived": True,
                    },
                ],
            ],
            strict=True,
        ):
            row, _ = next_step(engine, run_id)
            verified(engine, claim(engine, row, step, 1, {}), step, resources)
        row, _ = next_step(engine, run_id)
        attempt = claim(engine, row, steps[3], 1, {"request_digest": "offline-fixture"})
        assert begin_dispatch(engine, attempt, steps[3], "offline-fixture")
        assert change_receipt(
            engine,
            attempt,
            "SENDING",
            "REJECTED",
            api_status=403,
            api_request_id="browser-fixture-403",
        )
        interrupt(engine, run_id, "write_rejected", row=row)
    finally:
        engine.dispose()


if __name__ == "__main__":
    with TemporaryDirectory(prefix="abs-builder-browser-") as tmp:
        path = Path(tmp) / "business.sqlite3"
        os.environ.update(
            {
                "ABS_DATABASE_PATH": str(path),
                "ABS_VALIDATION_ONLY": "1",
                "ABS_ENABLE_NOCODB_WRITE": "0",
                "ABS_WEB_ORIGIN": "http://127.0.0.1:38101",
                "ABS_OPERATOR_ACCESS_CODE": "browser-fixture-access",
                "ABS_SESSION_SECRET": "local-browser-fixture-secret-with-32-characters",
            }
        )
        command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
        seed(path)
        uvicorn.run("abs_builder.api:app", host="127.0.0.1", port=38102)
