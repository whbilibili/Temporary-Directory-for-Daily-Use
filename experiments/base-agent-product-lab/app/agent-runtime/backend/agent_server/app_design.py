"""Dynamic model-owned schema planning, intentionally disconnected from writes."""
from __future__ import annotations

import asyncio
import hashlib
import json
from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator

Key = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")]
Name = Annotated[str, Field(min_length=1, max_length=60)]
Reason = Annotated[str, Field(min_length=1, max_length=300)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    @field_validator("*", mode="after")
    @classmethod
    def nonblank(cls, value):
        if isinstance(value, str) and not value.strip():
            raise ValueError("blank text is not allowed")
        return value


class DesignField(Strict):
    key: Key
    name: Name
    type: Literal["text", "long_text", "number", "date", "single_select", "user", "relation"]
    required: bool = False
    multiple: bool = False
    cardinality: Literal["many_to_one", "one_to_many", "many_to_many"] = "many_to_one"
    options: list[Name] = Field(default_factory=list, max_length=12)
    target_table: Key | None = None
    reason: Reason

    @model_validator(mode="after")
    def valid_configuration(self):
        if self.type == "single_select":
            if not self.options or len({v.strip().casefold() for v in self.options}) != len(self.options):
                raise ValueError("single select needs nonempty unique options")
            if any(not v.strip() for v in self.options):
                raise ValueError("blank option")
        elif self.options:
            raise ValueError("options apply only to single select")
        if (self.type == "relation") != (self.target_table is not None):
            raise ValueError("only relations must identify a target table")
        if self.type not in {"user", "relation"} and self.multiple:
            raise ValueError("multiple applies only to user fields")
        if self.type != "relation" and self.cardinality != "many_to_one":
            raise ValueError("cardinality applies only to relation fields")
        return self


class DesignTable(Strict):
    key: Key
    name: Name
    reason: Reason
    display_field_key: Key
    fields: list[DesignField] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def unique_fields(self):
        if len({f.key for f in self.fields}) != len(self.fields) or len({
            f.name.strip().casefold() for f in self.fields}) != len(self.fields):
            raise ValueError("duplicate field keys or names")
        primary = next((f for f in self.fields if f.key == self.display_field_key), None)
        if primary is None or primary.type != "text":
            raise ValueError("display field must reference a local text field")
        return self


class DesignSpec(Strict):
    app_name: Name
    purpose: Reason
    tables: list[DesignTable] = Field(min_length=1, max_length=4)
    assumptions: list[Reason] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def valid_tables(self):
        keys = {t.key for t in self.tables}
        if len(keys) != len(self.tables) or len({t.name.strip().casefold() for t in self.tables}) != len(self.tables):
            raise ValueError("duplicate table keys or names")
        if any(f.target_table not in keys for t in self.tables for f in t.fields if f.type == "relation"):
            raise ValueError("dangling relation target")
        return self


class Planned(Strict):
    status: Literal["planned"]
    spec: DesignSpec


class Question(Strict):
    question: Reason
    options: list[Name] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def unique_options(self):
        if len({s.strip().casefold() for s in self.options}) != len(self.options) or any(
            not s.strip() for s in self.options
        ):
            raise ValueError("duplicate or blank clarification option")
        return self


class Clarification(Strict):
    status: Literal["needs_clarification"]
    questions: list[Question] = Field(min_length=1, max_length=3)


Response = TypeAdapter(Annotated[Planned | Clarification, Field(discriminator="status")])


class DesignRequest(Strict):
    request: str = Field(min_length=1, max_length=2000)


def compile_design(spec: DesignSpec):
    """Generic dependency compiler. No fixed table/field names, tool calls or IDs."""
    steps = [{"key": "app", "operation": "create_app", "depends_on": [],
              "arguments": {"name": spec.app_name}}]
    for table in spec.tables:
        steps.append({"key": f"table.{table.key}", "operation": "create_table", "depends_on": ["app"],
            "arguments": {"table_key": table.key, "name": table.name,
                "display_field_key": table.display_field_key,
                "fields": [f.model_dump() for f in table.fields if f.type != "relation"]}})
    for table in spec.tables:
        for field in table.fields:
            if field.type == "relation":
                steps.append({"key": f"relation.{table.key}.{field.key}", "operation": "create_relation",
                    "depends_on": sorted({f"table.{table.key}", f"table.{field.target_table}"}),
                                  "arguments": {"source_table_key": table.key, "field_key": field.key,
                                  "name": field.name, "target_table_key": field.target_table,
                                  "cardinality": field.cardinality, "required": field.required}})
    steps.append({"key": "snapshot", "operation": "read_and_verify", "depends_on": [s["key"] for s in steps],
                  "arguments": {"table_keys": [t.key for t in spec.tables]}})
    payload = {"spec": spec.model_dump(), "steps": steps}
    digest = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                       separators=(",", ":")).encode()).hexdigest()
    return {**payload, "plan_hash": digest, "execution_ready": False,
            "mode": "dynamic_model_design_preview_only",
            "limitations": ["仅规划预览，未连接动态写入执行器", "关联支持多对一、一对多和多对多，具体能力以平台回读为准", "必填为规划建议，非平台原生约束",
                            "无示例数据、视图、公式或自动化；结构校验不代表业务正确"]}


async def generate_design(settings, model, request: DesignRequest):
    if settings.mode != "live":
        raise HTTPException(503, "动态建模只使用真实模型，当前模式不生成替代样例")
    prompt = (
        "你是业务数据建模助手。根据用户需求自主决定对象/表的数量、字段/类型、枚举和关系，"
        "不要套用任何固定业务表模板。用中文给出简短业务设计理由，不输出内部推理过程。"
        "只输出符合下列JSON Schema的JSON对象。支持1至4张表，每表1至12字段；"
        "类型限text/long_text/number/date/single_select/user/relation。"
        "关系支持many_to_one、one_to_many、many_to_many；cardinality必须明确，required表示是否必须关联，"
        "关系字段target_table填目标表key，其他字段target_table省略或null。"
        "user字段可设置multiple=true表示允许多选人员，否则为单选人员。"
        "每表display_field_key指向本表text字段。单选options非空唯一；非单选options省略或空。"
        "key用小写英文字母数字下划线；名称/理由用中文。不要输出真实资源ID、工具、权限或已执行声明。"
        "需求足够时返回planned及spec，非关键假设列在assumptions，不擅改明确业务要求。"
        "关键对象/关联基数不明或能力超范围（公式、视图、自动化等）时返回needs_clarification，"
        "最多3题，每题最多3个互斥推荐选项，另由界面提供自定义输入。"
        "不能将多对多偷换为多对一，不新增用户未请求的流程。Schema："
        + json.dumps(Response.json_schema(), ensure_ascii=False)
    )
    async with asyncio.timeout(45):
        answer = await model.complete_json([
            {"role": "system", "content": prompt}, {"role": "user", "content": request.request}],
            max_tokens=4096)
    # Strict Python validation preserves bool/int distinctions after JSON parsing.
    parsed = Response.validate_python(json.loads(answer))
    if isinstance(parsed, Clarification):
        return {**parsed.model_dump(), "mode": "dynamic_model_design_preview_only", "execution_ready": False}
    return {"status": "planned", **compile_design(parsed.spec)}


def create_design_router(get_settings, get_model, seal_plan=None):
    router = APIRouter(prefix="/api/apps")

    @router.post("/design")
    async def design(request: DesignRequest):
        try:
            result = await generate_design(get_settings(), get_model(), request)
            if result["status"] == "planned" and seal_plan is not None:
                result.update(seal_plan(result["spec"]))
            return result
        except HTTPException:
            raise
        except TimeoutError as exc:
            raise HTTPException(504, "动态建模超时，未执行任何写入") from exc
        except (httpx.HTTPError, RuntimeError, ValueError, TypeError, KeyError) as exc:
            raise HTTPException(502, "模型未返回合法动态方案，未执行写入；请调整需求后重试") from exc

    return router
