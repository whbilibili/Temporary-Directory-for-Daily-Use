"""Validate the two-table case and compile domain steps without executing tools.

References are logical keys, never fabricated platform IDs. The future executor
must resolve them from verified results and bind approval to plan_hash.
"""
from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class FieldSpec(StrictModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    name: str = Field(min_length=1, max_length=60)
    type: Literal["text", "long_text", "date", "user", "single_select", "relation"]
    required: bool = False
    options: list[str] = Field(default_factory=list, max_length=20)
    target: str | None = None
    max_targets: int | None = None

    @model_validator(mode="after")
    def constraints(self):
        if not self.name.strip():
            raise ValueError("field name must not be blank")
        if self.type == "single_select":
            if not self.options or len(set(self.options)) != len(self.options):
                raise ValueError("select choices must be nonempty and unique")
            if any(not item.strip() for item in self.options):
                raise ValueError("blank choice")
        elif self.options:
            raise ValueError("only select fields accept options")
        if self.type == "relation":
            if self.target != "requirements" or self.max_targets != 1:
                raise ValueError("a defect must reference one requirement")
        elif self.target is not None or self.max_targets is not None:
            raise ValueError("relation settings on a non-relation field")
        return self


class RecordSpec(StrictModel):
    key: str = Field(pattern=r"^[a-z][a-z0-9_-]{0,59}$")
    values: dict[str, Any]


class TableSpec(StrictModel):
    key: Literal["requirements", "defects"]
    name: str = Field(min_length=1, max_length=60)
    fields: list[FieldSpec] = Field(min_length=1, max_length=20)
    records: list[RecordSpec] = Field(default_factory=list, max_length=20)


class AppSpec(StrictModel):
    spec_version: Literal["1.1"] = "1.1"
    target_space_id: str = Field(min_length=1, max_length=120)
    app_name: str = Field(min_length=1, max_length=60)
    existing_base_id: str | None = Field(default=None, min_length=1, max_length=120)
    tables: list[TableSpec] = Field(min_length=2, max_length=2)

    @model_validator(mode="after")
    def semantics(self):
        tables = {table.key: table for table in self.tables}
        if set(tables) != {"requirements", "defects"}:
            raise ValueError("exactly requirements and defects are required")
        if len({t.name for t in self.tables}) != 2:
            raise ValueError("duplicate table names")
        if not self.target_space_id.strip() or not self.app_name.strip():
            raise ValueError("target and app name must not be blank")
        if self.existing_base_id is not None and not self.existing_base_id.strip():
            raise ValueError("existing base id must not be blank")
        all_records = [record.key for t in self.tables for record in t.records]
        if len(all_records) != len(set(all_records)):
            raise ValueError("record keys must be globally unique")
        requirements = {r.key for r in tables["requirements"].records}
        for table in self.tables:
            fields = {field.key: field for field in table.fields}
            if len(fields) != len(table.fields):
                raise ValueError("duplicate field keys")
            if len({f.name for f in table.fields}) != len(table.fields):
                raise ValueError("duplicate field names")
            expected = (
                {"name": "text", "code": "text", "owner": "user",
                 "status": "single_select", "start_date": "date", "due_date": "date"}
                if table.key == "requirements" else
                {"title": "text", "requirement": "relation", "severity": "single_select",
                 "status": "single_select", "owner": "user", "found_date": "date",
                 "due_date": "date", "description": "long_text"}
            )
            if set(fields) != set(expected):
                raise ValueError("fields differ from the approved two-table scope")
            if any(fields[key].type != kind for key, kind in expected.items()):
                raise ValueError("field type differs from the approved plan")
            required = (
                {"name", "code", "owner", "status"} if table.key == "requirements"
                else {"title", "requirement", "severity", "status", "found_date"}
            )
            if {f.key for f in table.fields if f.required} != required:
                raise ValueError("required fields differ from the approved plan")
            choices = {"status": ["规划中", "进行中", "已完成"]} if (
                table.key == "requirements"
            ) else {"status": ["新建", "处理中", "已修复", "已关闭"],
                    "severity": ["阻断", "高", "中", "低"]}
            if any(fields[key].options != values for key, values in choices.items()):
                raise ValueError("choices differ from approved plan; normalize aliases first")
            for record in table.records:
                if set(record.values) - set(fields):
                    raise ValueError("unknown record field")
                for key, field in fields.items():
                    value = record.values.get(key)
                    if value is None or value == "":
                        if field.required:
                            raise ValueError(f"missing required value: {table.key}.{key}")
                        continue
                    if field.type in {"text", "long_text", "single_select", "date"} and (
                        not isinstance(value, str) or not value.strip()
                    ):
                        raise ValueError("expected nonblank string")
                    if field.type == "single_select" and value not in field.options:
                        raise ValueError("invalid enum value")
                    if field.type == "date" and date.fromisoformat(value).isoformat() != value:
                        raise ValueError("date must be YYYY-MM-DD")
                    if field.type == "relation":
                        if not isinstance(value, dict) or set(value) != {"record_ref"}:
                            raise ValueError("relation needs one logical record_ref")
                        if not isinstance(value["record_ref"], str) or (
                            value["record_ref"] not in requirements
                        ):
                            raise ValueError("unresolved requirement record")
                    if field.type == "user" and (
                        not isinstance(value, dict) or set(value) != {"user_ref"}
                        or not isinstance(value["user_ref"], str) or not value["user_ref"].strip()
                    ):
                        raise ValueError("user requires a logical user_ref")
        return self


LIMITATIONS = [
    "必填仅由Agent写入前校验；普通表格和直接API不具备同等约束。",
    "视图采用原生升序；不保证严重程度语义顺序及空日期位置。",
    "此为无副作用编译结果，尚未绑定执行审批或解析真实资源ID。",
]

FIELD_TYPES = {"text": "SingleLineText", "long_text": "LongText", "date": "Date",
               "user": "User", "single_select": "SingleSelect"}


def compile_app_spec(raw: dict) -> dict:
    """Produce deterministic domain steps. No client, token or network involved."""
    spec = AppSpec.model_validate(raw)
    steps: list[dict] = []

    def add(key, tool, arguments, depends_on):
        steps.append({"key": key, "tool": tool, "arguments": arguments,
                      "depends_on": depends_on})

    def ref(step, result_key="id"):
        return {"step_ref": step, "result_key": result_key}

    if spec.existing_base_id:
        add("app", "nocodb_use_app", {"space_id": spec.target_space_id,
            "base_id": spec.existing_base_id, "name": spec.app_name}, [])
    else:
        add("app", "nocodb_create_app", {"space_id": spec.target_space_id,
                                          "name": spec.app_name}, [])
    tables = {table.key: table for table in spec.tables}
    for table_key in ("requirements", "defects"):
        table = tables[table_key]
        fields = []
        for field in table.fields:
            if field.type == "relation":
                continue
            payload = {"key": field.key, "title": field.name, "type": FIELD_TYPES[field.type]}
            if field.type == "single_select":
                payload["options"] = {"choices": [{"title": x} for x in field.options]}
            elif field.type == "user":
                payload["options"] = {"allow_multiple_users": False}
            elif field.type == "date":
                payload["options"] = {"date_format": "YYYY-MM-DD"}
            fields.append(payload)
        add(table_key, "nocodb_create_table", {"app_id": ref("app"),
            "title": table.name, "fields": fields}, ["app"])
    relation = next(f for f in tables["defects"].fields if f.type == "relation")
    add("relation", "nocodb_create_relation", {"source_table_id": ref("defects"),
        "target_table_id": ref("requirements"), "field_key": relation.key,
        "title": relation.name, "options": {"relation_type": "mo",
        "related_table_id": ref("requirements")}}, ["requirements", "defects"])
    add("view", "nocodb_create_view", {"table_id": ref("defects"),
        "title": "待处理缺陷", "type": "grid",
        "filter": {"group_operator": "OR", "filters": [
            {"field_key": "status", "operator": "eq", "value": v}
            for v in ("新建", "处理中")]},
        "sort": [{"field_key": "severity", "direction": "asc"},
                 {"field_key": "due_date", "direction": "asc"}],
        "visible_field_keys": ["title", "requirement", "severity", "status", "owner", "due_date"]
    }, ["relation"])
    for table_key in ("requirements", "defects"):
        add(f"records_{table_key}", "nocodb_insert_records", {
            "table_id": ref(table_key),
            "records": [r.model_dump() for r in tables[table_key].records]},
            [table_key] if table_key == "requirements" else ["relation", "records_requirements"])
    add("snapshot", "nocodb_get_app_snapshot", {"app_id": ref("app"), "record_limit": 20},
        ["view", "records_requirements", "records_defects"])
    plan = {"spec": spec.model_dump(), "limitations": list(LIMITATIONS), "steps": steps}
    canonical = json.dumps(plan, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return {**plan, "plan_hash": hashlib.sha256(canonical.encode()).hexdigest(),
            "execution_ready": False}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Compile AppSpec without executing tools")
    parser.add_argument("spec_file", type=Path)
    args = parser.parse_args()
    print(json.dumps(compile_app_spec(json.loads(args.spec_file.read_text())),
                     ensure_ascii=False, indent=2))
