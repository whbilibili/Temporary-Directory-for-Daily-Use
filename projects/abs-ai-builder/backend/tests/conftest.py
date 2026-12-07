from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from test_plan_schema import sample_plan

from abs_builder.builds.confirmation import confirm
from abs_builder.builds.targets import configured_target
from abs_builder.persistence.database import create_database_engine
from abs_builder.persistence.sessions import create_session
from abs_builder.plans.schema import PlanDesign, PlannerTurn
from abs_builder.plans.service import claim_turn, finish_turn, load_plan
from abs_builder.settings import Settings


@pytest.fixture
def build_setup(tmp_path, monkeypatch):
    def start(*, mode="existing_base", design=None):
        path = tmp_path / "business.sqlite3"
        monkeypatch.setenv("ABS_DATABASE_PATH", str(path))
        command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
        engine = create_database_engine(path)
        settings = Settings(
            _env_file=None,
            database_path=path,
            web_origin="http://127.0.0.1:3000",
            operator_access_code="test-access",
            session_secret="ephemeral-local-fixture-secret-for-test",
            nocodb_origin="https://nocodb.test",
            nocodb_token="test-token",
            nocodb_target_mode=mode,
            nocodb_base_id="p_test" if mode == "existing_base" else None,
            nocodb_workspace_id="w_test",
            validation_only=False,
            enable_nocodb_write=True,
        )
        owner = "op_local"
        session = create_session(engine, owner)
        turn = claim_turn(engine, session, owner, str(uuid4()), "客户管理", None)
        finish_turn(
            engine,
            session,
            turn,
            PlannerTurn(
                kind="plan_ready",
                reply="方案",
                plan=PlanDesign.model_validate(design or sample_plan()),
            ),
        )
        row = load_plan(engine, session, owner, 1)
        target = configured_target(settings, "v3")
        return engine, settings, owner, session, row["plan_hash"], target

    return start


@pytest.fixture
def queued_build(build_setup):
    engine, settings, owner, session, hash_, target = build_setup()
    result = confirm(engine, session, owner, 1, hash_, target)
    yield engine, settings, owner, result["run_id"]
    engine.dispose()
