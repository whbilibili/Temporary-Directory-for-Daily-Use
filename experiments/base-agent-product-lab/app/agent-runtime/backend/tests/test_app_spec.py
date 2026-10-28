"""Business-contract tests for the first app compiler, with no platform access."""
import copy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from agent_server.app_spec import compile_app_spec


@pytest.fixture
def raw():
    path = Path(__file__).resolve().parents[4] / "data/app-spec/requirements-defects.json"
    return json.loads(path.read_text())


def test_order_and_platform_payload(raw):
    result = compile_app_spec(raw)
    seen = set()
    for step in result["steps"]:
        assert set(step["depends_on"]) <= seen
        seen.add(step["key"])
    steps = {step["key"]: step for step in result["steps"]}
    assert steps["relation"]["arguments"]["options"]["relation_type"] == "mo"
    assert steps["relation"]["arguments"]["target_table_id"] == {
        "step_ref": "requirements", "result_key": "id"}
    defect_fields = steps["defects"]["arguments"]["fields"]
    assert len(defect_fields) == 7  # eighth field created after both tables exist
    assert all("required" not in f for f in defect_fields)
    status = next(f for f in defect_fields if f["key"] == "status")
    assert status["options"]["choices"] == [
        {"title": s} for s in ["新建", "处理中", "已修复", "已关闭"]]
    filters = steps["view"]["arguments"]["filter"]
    assert filters["group_operator"] == "OR"
    assert [f["value"] for f in filters["filters"]] == ["新建", "处理中"]
    assert "ordered_values" not in json.dumps(steps["view"])
    assert result["execution_ready"] is False
    assert len(result["limitations"]) == 3


def test_compiler_cannot_contact_network(raw, monkeypatch):
    import socket

    def forbidden(*args, **kwargs):
        raise AssertionError("compiler attempted network access")

    monkeypatch.setattr(socket, "socket", forbidden)
    result = compile_app_spec(raw)
    assert len(result["steps"]) == 8


def test_hash_stable_and_sensitive_to_target_and_content(raw):
    original = copy.deepcopy(raw)
    first = compile_app_spec(raw)
    assert first == compile_app_spec(raw)
    assert raw == original
    raw["target_space_id"] = "another-space"
    assert first["plan_hash"] != compile_app_spec(raw)["plan_hash"]
    raw = original
    raw["tables"][1]["records"][0]["values"]["title"] = "不同标题"
    assert first["plan_hash"] != compile_app_spec(raw)["plan_hash"]


@pytest.mark.parametrize("case", [
    "missing_required", "invalid_enum", "dangling_relation", "multi_relation",
    "extra_input", "duplicate_table", "duplicate_field", "invalid_date",
    "invalid_user", "wrong_type", "wrong_cardinality", "weaken_required",
    "wrong_choices", "duplicate_record", "blank_name", "unknown_record_field",
])
def test_bad_specs_fail_closed(raw, case):
    table = raw["tables"][1]
    values = table["records"][0]["values"]
    if case == "missing_required":
        del values["title"]
    elif case == "invalid_enum":
        values["status"] = "已处理"  # normalize an alias before approval, never silently here
    elif case == "dangling_relation":
        values["requirement"] = {"record_ref": "missing"}
    elif case == "multi_relation":
        values["requirement"] = [{"record_ref": "req-001"}, {"record_ref": "req-002"}]
    elif case == "extra_input":
        raw["execute"] = True
    elif case == "duplicate_table":
        table["key"] = "requirements"
    elif case == "duplicate_field":
        table["fields"][0]["key"] = "requirement"
    elif case == "invalid_date":
        values["found_date"] = "2026-02-30"
    elif case == "invalid_user":
        raw["tables"][0]["records"][0]["values"]["owner"] = "guessed-id"
    elif case == "wrong_type":
        table["fields"][0]["type"] = "long_text"
    elif case == "wrong_cardinality":
        table["fields"][1]["max_targets"] = 2
    elif case == "weaken_required":
        table["fields"][1]["required"] = False
    elif case == "wrong_choices":
        table["fields"][3]["options"].append("已处理")
    elif case == "duplicate_record":
        table["records"][0]["key"] = "req-001"
    elif case == "blank_name":
        raw["app_name"] = " "
    elif case == "unknown_record_field":
        values["new_field"] = "x"
    with pytest.raises(ValidationError):
        compile_app_spec(raw)
