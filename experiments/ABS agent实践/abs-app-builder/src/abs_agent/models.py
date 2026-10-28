from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


class Decisions(BaseModel):
    object_scope: Literal["project_defect"] = "project_defect"
    resolved_status: str = Field(min_length=1, max_length=20)
    pending_statuses: list[str] = Field(min_length=1, max_length=4)
    severity_order: list[str] = Field(min_length=2, max_length=6)
    same_severity_sort: Literal["created_at_asc", "created_at_desc"]
    date_semantics: Literal["date_and_datetime"] = "date_and_datetime"
    relation_required: bool = True
    on_delete: Literal["restrict"] = "restrict"

    @field_validator("pending_statuses", "severity_order")
    @classmethod
    def unique_values(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if len(cleaned) != len(set(cleaned)):
            raise ValueError("不能包含重复值")
        return cleaned

    @model_validator(mode="after")
    def validate_domain_choices(self) -> "Decisions":
        if self.resolved_status in {"新建", "处理中", "已关闭"}:
            raise ValueError("终态名称不能与新建、处理中或已关闭重复")
        allowed_statuses = {"新建", "处理中", self.resolved_status, "已关闭"}
        if not set(self.pending_statuses).issubset(allowed_statuses):
            raise ValueError("待处理状态必须来自当前状态枚举")
        if set(self.severity_order) != {"阻断", "高", "中", "低"}:
            raise ValueError("当前领域样例需要且仅允许阻断、高、中、低四个严重度")
        return self


class CreateTaskRequest(BaseModel):
    goal: str = Field(min_length=5, max_length=1000)
    workspace_ref: str = Field(min_length=1, max_length=128)
    app_name: str = Field(default="项目缺陷管理", min_length=1, max_length=80)
    decisions: Decisions


class ConfirmRequest(BaseModel):
    plan_hash: str = Field(min_length=64, max_length=64)
    actor_ref: str = Field(default="local-demo-user", min_length=1, max_length=128)


class ExecuteRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=128)


class RealExecuteRequest(ExecuteRequest):
    authorization_phrase: Literal["创建真实应用"]


class TaskSummary(BaseModel):
    task_id: str
    state: str
    plan_version: int
    plan_hash: str
    plan: dict
    confirmation: dict | None = None
    resource_map: dict | None = None
    acceptance: dict | None = None
    live_execution: dict | None = None
    events: list[dict] = Field(default_factory=list)

