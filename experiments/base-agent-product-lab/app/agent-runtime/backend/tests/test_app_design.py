import copy
import json

import httpx
import pytest
from fastapi import FastAPI
from pydantic import ValidationError

from agent_server.app_design import DesignSpec, Response, compile_design, create_design_router
from agent_server.model import Settings
from agent_server.nocodb import NocoDBClient


def field(key, kind="text", **kwargs):
    return {"key": key, "name": key, "type": kind, "reason": "测试业务字段", **kwargs}


def table(key, fields=None):
    return {"key": key, "name": key, "reason": "独立业务对象", "display_field_key": "name",
            "fields": fields or [field("name")]}


def reading():
    return {"app_name": "阅读记录", "purpose": "个人阅读跟踪", "tables": [table("books", [
        field("name"), field("finished", "date"), field("pages", "number"),
        field("status", "single_select", options=["未读", "在读", "读完"])
    ])]}


def sales():
    return {"app_name": "客户订单", "purpose": "客户订单及明细管理", "tables": [
        table("customers"), table("orders", [field("name"),
            field("customer", "relation", target_table="customers", required=True)]),
        table("items", [field("name"), field("order", "relation", target_table="orders"),
                        field("price", "number")])]}


class Model:
    def __init__(self, answer):
        self.answer, self.calls, self.messages = answer, 0, []

    async def complete_json(self, messages, **kwargs):
        self.calls += 1
        self.messages = messages
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def client(model, mode="live"):
    app = FastAPI()
    app.include_router(create_design_router(lambda: Settings(mode=mode), lambda: model))
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


@pytest.mark.parametrize("factory,count,relations", [(reading, 1, 0), (sales, 3, 2)])
def test_generic_compiler_varies_structure_and_respects_dependencies(factory, count, relations):
    spec = DesignSpec.model_validate(factory())
    compiled = compile_design(spec)
    assert len(compiled["spec"]["tables"]) == count
    assert len(compiled["steps"]) == 2 + count + relations
    known = set()
    for step in compiled["steps"]:
        assert set(step["depends_on"]) <= known
        assert step["key"] not in known
        known.add(step["key"])
    assert not compiled["execution_ready"]
    assert "confirmation_token" not in compiled
    assert compiled["plan_hash"] == compile_design(spec)["plan_hash"]
    changed = factory()
    changed["tables"][0]["fields"][0]["required"] = True
    assert compiled["plan_hash"] != compile_design(DesignSpec.model_validate(changed))["plan_hash"]


@pytest.mark.parametrize("case", ["extra_id", "duplicate_table", "duplicate_field_key", "duplicate_name",
    "wrong_type", "bad_display", "dangling", "empty_enum", "duplicate_enum", "wrong_options",
    "extra_relation", "wrong_required", "too_many_tables", "too_many_fields", "blank_name", "blank_reason"])
def test_semantic_and_scope_failures(case):
    raw = reading()
    fields = raw["tables"][0]["fields"]
    if case == "extra_id": raw["base_id"] = "arbitrary"
    elif case == "duplicate_table": raw["tables"].append(copy.deepcopy(raw["tables"][0]))
    elif case == "duplicate_field_key": fields.append(copy.deepcopy(fields[0]))
    elif case == "duplicate_name": fields[1]["name"] = " NAME "
    elif case == "wrong_type": fields[1]["type"] = "formula"
    elif case == "bad_display": raw["tables"][0]["display_field_key"] = "finished"
    elif case == "dangling": fields.append(field("owner", "relation", target_table="missing"))
    elif case == "empty_enum": fields[-1]["options"] = []
    elif case == "duplicate_enum": fields[-1]["options"] = ["在读", " 在读 "]
    elif case == "wrong_options": fields[1]["options"] = ["value"]
    elif case == "extra_relation": fields[0]["target_table"] = "books"
    elif case == "wrong_required": fields[0]["required"] = "true"
    elif case == "too_many_tables": raw["tables"] = [table(f"t{i}") for i in range(5)]
    elif case == "too_many_fields": fields.extend(field(f"f{i}") for i in range(12))
    elif case == "blank_name": raw["app_name"] = "  "
    elif case == "blank_reason": fields[0]["reason"] = "\n"
    with pytest.raises(ValidationError):
        DesignSpec.model_validate(raw)


def test_missing_relation_target_and_safe_self_reference():
    raw = reading()
    raw["tables"][0]["fields"].append(field("parent", "relation"))
    with pytest.raises(ValidationError): DesignSpec.model_validate(raw)
    raw["tables"][0]["fields"][-1]["target_table"] = "books"
    compiled = compile_design(DesignSpec.model_validate(raw))
    assert compiled["steps"][-2]["depends_on"] == ["table.books"]


def test_relation_cardinality_and_multi_user_are_preserved():
    raw = reading()
    raw["tables"][0]["fields"].extend([
        field("reviewers", "user", multiple=True),
        field("related", "relation", target_table="books", cardinality="many_to_many"),
    ])
    spec = DesignSpec.model_validate(raw)
    compiled = compile_design(spec)
    assert spec.tables[0].fields[-2].multiple is True
    relation = next(step for step in compiled["steps"] if step["operation"] == "create_relation")
    assert relation["arguments"]["cardinality"] == "many_to_many"


@pytest.mark.asyncio
@pytest.mark.parametrize("factory", [reading, sales])
async def test_api_model_driven_and_no_nocodb_calls(factory, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("dynamic planning must never access NocoDB")
    monkeypatch.setattr(NocoDBClient, "call_tool", forbidden)
    raw = factory()
    model = Model(json.dumps({"status": "planned", "spec": raw}))
    async with client(model) as c:
        response = await c.post("/api/apps/design", json={"request": raw["purpose"]})
        assert response.status_code == 200, response.text
        assert response.json()["spec"]["app_name"] == raw["app_name"]
        assert len(response.json()["spec"]["tables"]) == len(raw["tables"])
        assert model.calls == 1
        assert "requirements-defects" not in model.messages[0]["content"]
        assert "demo_owner" not in model.messages[0]["content"]
        assert model.messages[1]["content"] == raw["purpose"]
        assert response.json()["execution_ready"] is False


@pytest.mark.asyncio
async def test_structured_clarification_and_limits():
    raw = {"status": "needs_clarification", "questions": [{"question": "管理什么对象？",
            "options": ["客户", "资产", "任务"]}]}
    model = Model(json.dumps(raw))
    async with client(model) as c:
        r = await c.post("/api/apps/design", json={"request": "帮我建个应用"})
        assert r.status_code == 200
        assert r.json()["status"] == "needs_clarification"
        assert "steps" not in r.json()
    raw["questions"][0]["options"].append("其他业务")
    with pytest.raises(ValidationError): Response.validate_python(raw)
    raw["questions"][0]["options"].pop()
    raw["questions"] *= 4
    with pytest.raises(ValidationError): Response.validate_python(raw)


@pytest.mark.asyncio
@pytest.mark.parametrize("answer,code", [(RuntimeError("secret-api-key"), 502),
    (TimeoutError("secret-api-key"), 504), ("not-json", 502),
    ('{"status":"planned","spec":{},"approved":true}', 502)])
async def test_error_never_falls_back_to_template_or_leaks(answer, code):
    model = Model(answer)
    async with client(model) as c:
        r = await c.post("/api/apps/design", json={"request": "管理资产"})
        assert r.status_code == code
        assert "secret-api-key" not in r.text
        assert "spec" not in r.json()


@pytest.mark.asyncio
async def test_demo_and_request_bounds():
    model = Model("unused")
    async with client(model, mode="demo") as c:
        assert (await c.post("/api/apps/design", json={"request": "建应用"})).status_code == 503
        assert model.calls == 0
        for request in ["", "  ", "x" * 2001]:
            assert (await c.post("/api/apps/design", json={"request": request})).status_code == 422
        assert (await c.post("/api/apps/design", json={"request": "a", "approved": True})).status_code == 422
