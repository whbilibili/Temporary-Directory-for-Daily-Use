from uuid import uuid4

import pytest

from abs_builder.agent.executor import execute_confirmed_step
from abs_builder.agent.planner import run_planner
from abs_builder.builds.compiler import Step
from abs_builder.settings import Settings


@pytest.mark.model_live
def test_configured_model_returns_a_plan_and_can_invoke_the_dispatch_tool(tmp_path):
    settings = Settings(
        checkpoint_path=tmp_path / "model-probe.sqlite3",
        nocodb_target_mode="disabled",
        enable_nocodb_write=False,
    )
    if not settings.model_configured:
        pytest.skip("Authorized model service is not configured")

    result = run_planner(
        settings,
        str(uuid4()),
        "生成仓库盘点应用。只创建两张表，名称分别为「盘点单」和「盘点明细」。"
        "盘点单记录单号，盘点明细记录商品名称和实盘数量。"
        "每条盘点明细通过一条多对一关联指向所属盘点单。所有字段使用默认配置。",
        None,
    )
    assert result.kind == "plan_ready"
    assert result.plan is not None
    refs = {table.name: table.ref for table in result.plan.tables}
    assert refs.keys() == {"盘点单", "盘点明细"}
    assert len(result.plan.relations) == 1
    relation = result.plan.relations[0]
    assert relation.source_table_ref == refs["盘点明细"]
    assert relation.target_table_ref == refs["盘点单"]

    dispatched = []
    execute_confirmed_step(
        settings,
        Step("table:model_probe", "tables", "create_table", "model_probe", (), {}),
        lambda: dispatched.append(True),
    )
    assert dispatched == [True]
