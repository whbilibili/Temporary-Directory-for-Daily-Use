import pytest

from abs_builder.adapters.fields import relation_payload, verify_relation
from abs_builder.adapters.nocodb import NocoError


def test_relation_checks_direction_and_resolved_target():
    payload = relation_payload({"name": "客户"}, "m_customers")
    assert payload["options"] == {
        "relation_type": "bt",
        "related_table_id": "m_customers",
    }
    assert (
        verify_relation({"id": "f_relation", **payload}, "m_customers", "客户")
        == "f_relation"
    )
    with pytest.raises(NocoError):
        verify_relation({"id": "f_relation", **payload}, "m_another", "客户")
    with pytest.raises(NocoError):
        verify_relation(
            {"id": "f_relation", **payload}, "m_customers", None, reverse=True
        )
