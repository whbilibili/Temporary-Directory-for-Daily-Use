import pytest
from pydantic import ValidationError

from abs_builder.plans.schema import PlanDesign


def sample_plan():
    return {
        "app": {"name": "客户管理", "description": "整理客户和跟进"},
        "tables": [
            {
                "ref": "customers",
                "name": "客户",
                "description": "保存客户资料",
                "fields": [
                    {"ref": "customer_name", "name": "客户名称", "type": "short_text"},
                ],
            },
            {
                "ref": "followups",
                "name": "客户跟进",
                "description": "保存跟进记录",
                "fields": [
                    {
                        "ref": "followup_status",
                        "name": "进度",
                        "type": "single_select",
                        "config": {"options": ["已跟进", "待跟进"]},
                    },
                ],
            },
        ],
        "relations": [
            {
                "ref": "followup_customer",
                "name": "关联客户",
                "source_table_ref": "followups",
                "target_table_ref": "customers",
                "cardinality": "many_to_one",
            },
        ],
    }


def test_structured_plan_accepts_supported_fields_and_relations():
    plan = PlanDesign.model_validate(sample_plan())
    assert plan.relations[0].target_table_ref == plan.tables[0].ref
    assert plan.tables[1].fields[0].config.options == ["已跟进", "待跟进"]


def test_rejects_unknown_references_and_duplicate_options():
    payload = sample_plan()
    payload["relations"][0]["target_table_ref"] = "missing"
    with pytest.raises(ValidationError, match="missing table"):
        PlanDesign.model_validate(payload)
    payload = sample_plan()
    payload["tables"][1]["fields"][0]["config"]["options"] = [" a", "A"]
    with pytest.raises(ValidationError, match="duplicate select option"):
        PlanDesign.model_validate(payload)
