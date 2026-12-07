from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from test_plan_schema import sample_plan

from abs_builder.persistence.database import create_database_engine
from abs_builder.persistence.sessions import create_session, read_session
from abs_builder.plans.schema import PlanDesign, PlannerTurn
from abs_builder.plans.service import (
    Claim,
    PlanConflict,
    claim_turn,
    finish_turn,
    load_plan,
)


def test_clarifies_then_creates_and_replays_first_plan(tmp_path, monkeypatch):
    path = tmp_path / "business.sqlite3"
    monkeypatch.setenv("ABS_DATABASE_PATH", str(path))
    command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
    engine = create_database_engine(path)
    owner = "op-local"
    session_id = create_session(engine, owner)
    try:
        first = claim_turn(engine, session_id, owner, str(uuid4()), "建客户应用", None)
        assert isinstance(first, Claim)
        message_id = str(uuid4())
        with pytest.raises(PlanConflict, match="PLANNING_CONFLICT"):
            claim_turn(engine, session_id, owner, message_id, "管理跟进", None)
        clarification = PlannerTurn(kind="clarify", reply="需要记录哪些跟进信息？")
        assert (
            finish_turn(engine, session_id, first, clarification)["plan_version"]
            is None
        )

        second = claim_turn(engine, session_id, owner, message_id, "管理跟进", None)
        assert isinstance(second, Claim)
        turn = PlannerTurn(
            kind="plan_ready",
            reply="已生成方案。",
            plan=PlanDesign.model_validate(sample_plan()),
        )
        result = finish_turn(engine, session_id, second, turn)
        assert result["plan_version"] == 1
        assert (
            claim_turn(engine, session_id, owner, message_id, "管理跟进", None)[
                "plan_version"
            ]
            == 1
        )
        assert read_session(engine, session_id, owner)["active_plan_version"] == 1
        persisted = load_plan(engine, session_id, owner, 1)
        assert persisted["payload_json"]["app"]["name"] == "客户管理"
        assert len(persisted["plan_hash"]) == 64
        assert load_plan(engine, session_id, "other-operator", 1) is None
    finally:
        engine.dispose()
