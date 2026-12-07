from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from test_plan_schema import sample_plan

from abs_builder.persistence.database import create_database_engine
from abs_builder.persistence.sessions import create_session
from abs_builder.plans.markdown import render_markdown
from abs_builder.plans.schema import ApplicationPlan, PlanDesign, PlannerTurn
from abs_builder.plans.service import PlanConflict, claim_turn, finish_turn, load_plan


def plan_turn(design):
    return PlannerTurn(
        kind="plan_ready",
        reply="已生成候选方案。",
        plan=PlanDesign.model_validate(design),
    )


def test_revision_preserves_history_and_blocks_unrequested_change(
    tmp_path, monkeypatch
):
    database = tmp_path / "business.sqlite3"
    monkeypatch.setenv("ABS_DATABASE_PATH", str(database))
    command.upgrade(Config(str(Path(__file__).parents[1] / "alembic.ini")), "head")
    engine = create_database_engine(database)
    operator = "operator"
    session = create_session(engine, operator)
    try:
        first = claim_turn(
            engine, session, operator, str(uuid4()), "创建客户管理", None
        )
        original = sample_plan()
        finish_turn(engine, session, first, plan_turn(original))

        requested_text = "在客户表里增加一个客户来源字段。"
        second = claim_turn(engine, session, operator, str(uuid4()), requested_text, 1)
        candidate = sample_plan()
        candidate["tables"][0]["fields"].append(
            {"ref": "customer_source", "name": "客户来源", "type": "short_text"}
        )
        assert (
            finish_turn(engine, session, second, plan_turn(candidate))["plan_version"]
            == 2
        )

        v1 = load_plan(engine, session, operator, 1)
        v2 = load_plan(engine, session, operator, 2)
        assert len(v1["payload_json"]["tables"][0]["fields"]) == 1
        assert [change["ref"] for change in v2["diff_json"]["changes"]] == [
            "customer_source"
        ]
        assert "客户来源" in render_markdown(
            ApplicationPlan.model_validate(v2["payload_json"])
        )
        assert v1["plan_hash"] != v2["plan_hash"]

        with pytest.raises(PlanConflict, match="PLANNING_CONFLICT"):
            claim_turn(engine, session, operator, str(uuid4()), "继续调整", 1)

        third = claim_turn(
            engine,
            session,
            operator,
            str(uuid4()),
            "在客户表里增加一个客户来源字段。",
            2,
        )
        candidate["tables"][1]["name"] = "应被拒绝的改名"
        assert (
            finish_turn(engine, session, third, plan_turn(candidate))["kind"]
            == "clarify"
        )
        assert load_plan(engine, session, operator, 3) is None
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("answer", "version"), [("短文本", 2), ("电话", None), ("算了", None)]
)
def test_revision_scope_survives_clarification_but_honors_cancellation(
    build_setup, answer, version
):
    engine, _, owner, session, _, _ = build_setup()
    try:
        first = claim_turn(
            engine, session, owner, str(uuid4()), "在客户表里增加客户来源字段", 1
        )
        finish_turn(
            engine,
            session,
            first,
            PlannerTurn(kind="clarify", reply="客户来源使用哪种字段类型？"),
        )
        second = claim_turn(engine, session, owner, str(uuid4()), answer, 1)
        candidate = sample_plan()
        candidate["tables"][0]["fields"].append(
            {"ref": "customer_source", "name": "客户来源", "type": "short_text"}
        )
        assert (
            finish_turn(engine, session, second, plan_turn(candidate))["plan_version"]
            == version
        )
        stored = load_plan(engine, session, owner, 2)
        if version is None:
            assert stored is None
        else:
            assert len(stored["diff_json"]["changes"]) == 1
            assert stored["diff_json"]["changes"][0]["ref"] == "customer_source"
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("instruction", "extra_field", "expected_version"),
    [
        ("不要增加电话字段。请在客户表里增加客户来源字段。", False, 2),
        ("请解释客户等级的含义。在客户表里增加客户来源字段。", True, None),
        ("在客户表里增加客户来源字段，不要增加客户等级。", True, None),
        ("怎么在客户表里增加客户来源字段？", False, None),
        ("在客户表里增加客户来源字段，类型为电话。", False, None),
    ],
)
def test_revision_checks_the_operation_in_the_statement_naming_the_field(
    build_setup, instruction, extra_field, expected_version
):
    engine, _, owner, session, original_hash, _ = build_setup()
    try:
        claim = claim_turn(engine, session, owner, str(uuid4()), instruction, 1)
        candidate = sample_plan()
        fields = candidate["tables"][0]["fields"]
        fields.append(
            {"ref": "customer_source", "name": "客户来源", "type": "short_text"}
        )
        if extra_field:
            fields.append(
                {"ref": "customer_tier", "name": "客户等级", "type": "short_text"}
            )
        result = finish_turn(engine, session, claim, plan_turn(candidate))
        assert result["plan_version"] == expected_version
        original = load_plan(engine, session, owner, 1)
        assert original["plan_hash"] == original_hash
        assert [
            field["ref"] for field in original["payload_json"]["tables"][0]["fields"]
        ] == ["customer_name"]
        latest = load_plan(engine, session, owner, 2)
        if expected_version is None:
            assert latest is None
            assert result["kind"] == "clarify"
        else:
            assert [change["ref"] for change in latest["diff_json"]["changes"]] == [
                "customer_source"
            ]
    finally:
        engine.dispose()


def test_english_question_about_address_does_not_authorize_adding_a_field(build_setup):
    original = sample_plan()
    original["tables"][0]["name"] = "Customers"
    engine, _, owner, session, _, _ = build_setup(design=original)
    try:
        claim = claim_turn(
            engine,
            session,
            owner,
            str(uuid4()),
            "Explain the Customers address format.",
            1,
        )
        original["tables"][0]["fields"].append(
            {"ref": "address", "name": "Address", "type": "short_text"}
        )
        assert (
            finish_turn(engine, session, claim, plan_turn(original))["kind"]
            == "clarify"
        )
        assert load_plan(engine, session, owner, 2) is None
    finally:
        engine.dispose()
