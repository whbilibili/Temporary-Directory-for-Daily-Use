import pytest

from abs_builder.adapters.fields import field_payload, verify_field
from abs_builder.adapters.nocodb import NocoError


def test_single_select_and_decimal_round_trip():
    select = {
        "type": "single_select",
        "name": "分级",
        "config": {"options": ["金", "银"]},
    }
    payload = field_payload(select)
    assert payload["options"]["choices"] == [{"title": "金"}, {"title": "银"}]
    assert verify_field({"id": "f_select", **payload}, select) == "f_select"
    with pytest.raises(NocoError):
        verify_field({"id": "f_select", **payload, "options": {}}, select)
    decimal = {"type": "decimal", "name": "金额", "config": {"precision": 2}}
    assert field_payload(decimal)["options"] == {"precision": 2}


def test_required_constraint_is_explicitly_blocked_before_write():
    field = {"type": "short_text", "name": "名称", "config": {"required": True}}
    with pytest.raises(NocoError) as err:
        field_payload(field)
    assert err.value.code == "required_field_unsupported"
