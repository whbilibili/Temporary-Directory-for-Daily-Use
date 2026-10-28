"""LangGraph nodes for NocoDB planning with a human approval gate.

State flow:
    agent -> plan -> (interrupt) -> execute -> agent
                reject -> agent

The interrupt is what makes "no write before confirmation" structurally true
rather than a prompt instruction the model may ignore.
"""
from __future__ import annotations

import json
import operator
import os
from typing import Annotated, TypedDict

import httpx
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from .nocodb import GuardedWriter, WriteRefused

PLAN_SYSTEM = {
    "role": "system",
    "content": (
        "你规划在 NocoDB 创建的数据结构。"
        "只输出严格 JSON，不要 Markdown 代码块，不要解释文字。"
        "格式：{\"title\":\"表名\",\"fields\":[{\"name\":\"字段名\",\"type\":\"类型\"}]}。"
        "字段名用中文或英文，type 必须取自允许的字段类型列表。"
        "你没有直接写入权限，写入必须经过系统审批门。"
    ),
}

ALLOWED_FIELD_TYPES = (
    "SingleLineText", "LongText", "Number", "Decimal", "Currency", "Percent",
    "Date", "DateTime", "SingleSelect", "MultiSelect", "Checkbox",
    "Attachment", "JSON", "Rating", "Email", "URL", "PhoneNumber", "Year",
)

# Default target base from the local NocoDB instance. Overridable per-request.
DEFAULT_BASE_ID = os.getenv("NOCODB_BASE_ID", "pp2earb4n1m2tqt")


class PlanState(TypedDict):
    messages: Annotated[list[dict], operator.add]
    request: str
    plan: dict | None
    confirmation_token: str | None
    outcome: str | None


def _parse_plan(text: str) -> dict:
    """Models wrap JSON in prose or fences often enough to justify this."""
    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = candidate.split("```")[1]
        candidate = candidate.removeprefix("json")
    candidate = candidate.strip().strip("`").strip()
    start, end = candidate.find("{"), candidate.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("模型未返回 JSON 对象")
    plan = json.loads(candidate[start:end + 1])
    if not isinstance(plan.get("title"), str) or not plan["title"].strip():
        raise ValueError("缺少表名 title")
    fields = plan.get("fields")
    if not isinstance(fields, list) or not fields:
        raise ValueError("缺少字段列表 fields")
    for field in fields:
        if not isinstance(field, dict):
            raise TypeError("字段格式错误")
        if not isinstance(field.get("name"), str) or not field["name"].strip():
            raise ValueError("字段缺少 name")
        if field.get("type") not in ALLOWED_FIELD_TYPES:
            raise ValueError(f"字段类型 {field.get('type')!r} 不在允许列表内")
    plan["title"] = plan["title"].strip()[:60]
    plan["fields"] = [
        {"name": f["name"].strip()[:40], "type": f["type"]} for f in fields[:30]
    ]
    return plan


def build_plan_graph(writer: GuardedWriter | None, model=None):
    """Planning graph with a hard approval gate before any mutation.

    writer=None means NocoDB is unconfigured: the graph still plans and
    interrupts, but execute becomes a no-op that says so.
    """

    async def propose(state: PlanState):
        """Ask the model for a structured table plan, then validate it.

        Idempotent by design: on resume LangGraph re-enters this node, and
        re-planning could produce a different schema than the one the user
        already approved.
        """
        emit = get_stream_writer()
        if state.get("plan"):
            emit({"type": "node", "name": "propose", "reused": True})
            return {"plan": state["plan"]}
        emit({"type": "node", "name": "propose"})
        if model is None:
            emit({"type": "plan_error", "message": "未配置模型，无法生成方案"})
            return {"plan": None, "outcome": "no_model"}
        allowed = "、".join(ALLOWED_FIELD_TYPES)
        prompt = (
            f"请为以下需求设计一张 NocoDB 数据表。\n\n需求：{state['request']}\n\n"
            f"只输出 JSON 对象，格式："
            f'{{"title":"表名","fields":[{{"name":"字段名","type":"类型"}}]}}\n'
            f"可用字段类型：{allowed}\n"
            f"字段数量控制在 3-12 个，不要输解释或 Markdown。"
        )
        try:
            raw = await model.complete_json([PLAN_SYSTEM, {"role": "user", "content": prompt}])
        except (httpx.HTTPError, ValueError) as exc:
            emit({"type": "plan_error", "message": f"模型调用失败：{type(exc).__name__}"})
            return {"plan": None, "outcome": "model_error"}
        try:
            plan = _parse_plan(raw)
        except (ValueError, json.JSONDecodeError) as exc:
            emit({"type": "plan_error", "message": str(exc)[:120]})
            return {"plan": None, "outcome": "invalid_plan"}
        emit({"type": "plan", "plan": plan})
        return {"plan": plan, "outcome": None}

    async def gate(state: PlanState):
        """Stage the write and stop for human approval."""
        emit = get_stream_writer()
        plan = state["plan"]
        if not plan:
            emit({"type": "gate", "status": "skipped", "message": "没有有效方案，跳过审批"})
            return {"plan": None, "outcome": state.get("outcome") or "no_plan",
                    "confirmation_token": None}
        if writer is None:
            emit({"type": "gate", "status": "unconfigured",
                  "message": "NocoDB 未配置，仅生成方案，不执行写入"})
            return {"outcome": "unconfigured", "confirmation_token": None}
        try:
            confirmation = writer.preview("createTable", {
                # Verified against the live createTable inputSchema: it wants
                # baseId + title, and each field uses "title" (not "name").
                "baseId": state.get("base_id") or DEFAULT_BASE_ID,
                "title": plan["title"],
                "fields": [
                    {"title": field["name"], "type": field["type"]}
                    for field in plan["fields"]
                ],
            })
        except WriteRefused as exc:
            emit({"type": "gate", "status": "refused", "message": str(exc)})
            return {"outcome": "refused", "confirmation_token": None}
        emit({"type": "gate", "status": "awaiting_confirmation",
              "tool": "createTable",
              "summary": {"表名": plan["title"], "字段数": len(plan["fields"])},
              "confirmation_token": confirmation.token})
        decision = interrupt({
            "type": "confirm_request",
            "token": confirmation.token,
            "tool": "createTable",
            "summary": {"表名": plan["title"], "字段数": len(plan["fields"])},
        })
        # On resume LangGraph re-executes this node from the top, so preview()
        # runs again and mints a second token. Re-use the token that was
        # actually presented to the user, otherwise the approval would apply
        # to a different object than the one on screen.
        resumed_token = (decision or {}).get("token") or confirmation.token
        approved = bool((decision or {}).get("approved"))
        if not approved:
            writer.reject(resumed_token)
        return {"confirmation_token": resumed_token,
                "outcome": "approved" if approved else "rejected"}

    async def execute(state: PlanState):
        emit = get_stream_writer()
        token = state.get("confirmation_token")
        if not token or writer is None:
            emit({"type": "gate", "status": "skipped", "message": "未获批准，跳过写入"})
            return {"outcome": state.get("outcome") or "rejected"}
        emit({"type": "node", "name": "execute", "tool": "createTable"})
        try:
            result = writer.confirm(token)
        except WriteRefused as exc:
            emit({"type": "gate", "status": "failed", "message": str(exc)})
            return {"outcome": "failed"}
        created = _extract_created(result)
        if not created.get("recognised_id", True):
            # The call returned something without a table id. Treat it as a
            # failure: claiming "created" here would be a fabricated result.
            emit({"type": "gate", "status": "failed",
                  "message": "NocoDB 未返回新表 ID，无法确认写入结果", "result": created})
            return {"outcome": "unverified"}
        emit({"type": "gate", "status": "committed", "result": created})
        return {"outcome": "committed", "messages": [{
            "role": "tool", "name": "createTable",
            "content": json.dumps(created, ensure_ascii=False),
        }]}

    async def _finish(state: PlanState):
        emit = get_stream_writer()
        emit({"type": "outcome", "outcome": state.get("outcome")})
        return {}

    graph = StateGraph(PlanState)
    graph.add_node("propose", propose)
    graph.add_node("gate", gate)
    graph.add_node("execute", execute)
    graph.add_node("done", _finish)
    graph.add_edge(START, "propose")
    graph.add_edge("propose", "gate")
    graph.add_conditional_edges(
        "gate",
        lambda state: "execute" if state.get("outcome") == "approved" else "done",
        {"execute": "execute", "done": "done"},
    )
    graph.add_edge("execute", "done")
    graph.add_edge("done", END)
    return graph


def _extract_created(result) -> dict:
    """Pull the new table's identity out of the response.

    Anything without a recognisable id is reported as-is rather than dressed up
    as a success; the caller decides whether that counts as committed.
    """
    if isinstance(result, dict):
        for key in ("id", "tableId", "table_id"):
            if result.get(key):
                return {"id": result[key], "title": result.get("title")}
        return {"raw": str(result)[:300], "recognised_id": False}
    return {"raw": str(result)[:300], "recognised_id": False}
