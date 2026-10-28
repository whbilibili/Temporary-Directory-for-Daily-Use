"""Bounded agentic RAG policy graph.

Structure—not prompts—enforces the policy:

- ``route`` classifies intent; unknown or failed classification falls back to
  ``docs_qa`` so a weak router can never skip mandatory retrieval.
- ``docs_qa`` / ``mixed`` have no edge to ``answer`` that bypasses ``recall``.
- The retry edge checks ``retrieval_count < MAX_RETRIEVALS`` in code, so the
  model cannot raise the retrieval budget by asking again.
- ``answer`` validates every claimed citation against this turn's real hits
  via ``citations.validate_citations`` and refuses when none survive.
- This graph contains no write/execute node: retrieval results can only flow
  recall -> assess -> answer, and ``nocodb_action`` hands off to the separate
  planning/approval graph instead of answering.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from enum import StrEnum
from typing import Annotated, Any, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ConfigDict, Field

from .citations import Citation, build_refusal, citation_from_hit, validate_citations
from .config import RagSettings
from .models import RecallRequest, RetrievalHit
from .tool import InvalidRecallRequest, KnowledgeRecallError, knowledge_recall

MAX_RETRIEVALS = 2
GENERATION_FAILURE_SOURCE_LIMIT = 3

NOCODB_ACTION_HANDOFF = (
    "该请求涉及在 NocoDB 中创建或修改数据结构，将转入规划与审批流程；"
    "知识库检索结论不会直接触发任何写入。"
)


class RagIntent(StrEnum):
    DOCS_QA = "docs_qa"
    NOCODB_ACTION = "nocodb_action"
    MIXED = "mixed"
    GENERAL = "general"


RETRIEVAL_REQUIRED = frozenset({RagIntent.DOCS_QA.value, RagIntent.MIXED.value})

ClassifierFn = Callable[[Sequence[dict]], Awaitable[str]]
AssessorFn = Callable[[Any], Awaitable[Mapping[str, Any]]]
AnswererFn = Callable[[Sequence[dict], tuple[RetrievalHit, ...]], Awaitable[Mapping[str, Any]]]


def _append(left: list | None, right: list | None) -> list:
    return list(left or []) + list(right or [])


class RagPolicyState(TypedDict, total=False):
    messages: Sequence[dict]
    intent: str | None
    retrieval_count: int
    queries: Annotated[list[str], _append]
    hits: Annotated[list[RetrievalHit], _append]
    hit_ids: Annotated[list[str], _append]
    assess_action: str | None
    next_query: str | None
    answer: str | None
    citations: list[Citation]
    refused: bool


class RagTurnResult(BaseModel):
    """Public result of one policy-graph turn; exposes only safe metadata."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    answer: str = Field(min_length=1)
    citations: tuple[Citation, ...] = ()
    retrieval_count: int = Field(ge=0, le=MAX_RETRIEVALS)
    refused: bool
    intent: RagIntent = Field(strict=False)


def to_turn_result(state: Mapping[str, Any]) -> RagTurnResult:
    """Project the terminal graph state into the public contract."""
    return RagTurnResult(
        answer=state.get("answer") or build_refusal("generation_unavailable"),
        citations=tuple(state.get("citations") or ()),
        retrieval_count=state.get("retrieval_count", 0),
        refused=bool(state.get("refused")),
        intent=RagIntent(state.get("intent") or RagIntent.GENERAL.value),
    )


def _last_user_text(messages: Sequence[dict]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user" and isinstance(message.get("content"), str):
            return message["content"]
    return ""


def _is_valid_query(candidate: Any) -> bool:
    if not isinstance(candidate, str):
        return False
    try:
        RecallRequest.model_validate({"query": candidate})
    except ValueError:
        return False
    return True


def build_rag_graph(
    settings: RagSettings,
    retrievers: Any,
    *,
    classifier: ClassifierFn,
    assessor: AssessorFn,
    answerer: AnswererFn,
):
    """Compile the policy graph around an injected read-only retriever registry.

    The three model-facing callables are injected so policy tests never call
    a live LLM; production wiring (RAG-008) supplies real adapters.
    """

    async def route(state: RagPolicyState):
        emit = get_stream_writer()
        messages = list(state.get("messages") or [])
        try:
            raw = await classifier(messages)
            intent = RagIntent(raw)
        except Exception:  # noqa: BLE001 - 分类器失败/输出非法时保守默认检索
            intent = RagIntent.DOCS_QA
        emit({"type": "node", "name": "route", "intent": intent.value})
        return {"intent": intent.value, "retrieval_count": 0, "refused": False}

    async def recall(state: RagPolicyState):
        emit = get_stream_writer()
        messages = list(state.get("messages") or [])
        query = " ".join((state.get("next_query") or _last_user_text(messages)).split())
        try:
            response = knowledge_recall(
                {
                    "knowledge_base_id": settings.knowledge_base_id,
                    "query": query,
                    "top_k": settings.default_top_k,
                    "strategy": settings.default_strategy.value,
                },
                registry=retrievers,
                emit=emit,
            )
            hits = list(response.hits)
        except (InvalidRecallRequest, KnowledgeRecallError):
            # 非法 query 或检索故障消耗掉本次尝试，交给策略层决定补检索或拒答。
            hits = []
        emit({"type": "node", "name": "recall", "query": query, "hit_count": len(hits)})
        return {
            "retrieval_count": state.get("retrieval_count", 0) + 1,
            "queries": [query],
            "hits": hits,
            "hit_ids": [hit.chunk_id for hit in hits],
            "next_query": None,
        }

    async def assess(state: RagPolicyState):
        emit = get_stream_writer()
        view = {
            "intent": state.get("intent"),
            "retrieval_count": state.get("retrieval_count", 0),
            "queries": list(state.get("queries") or []),
            "hit_count": len(state.get("hit_ids") or []),
        }
        try:
            decision = await assessor(view)
        except Exception:  # noqa: BLE001 - 评估器故障视为「直接作答」，由引用校验兜底
            decision = {"action": "answer"}
        action = decision.get("action") if isinstance(decision, Mapping) else None
        candidate = decision.get("query") if isinstance(decision, Mapping) else None
        if action == "retry" and _is_valid_query(candidate):
            emit({"type": "node", "name": "assess", "action": "retry"})
            return {"assess_action": "retry", "next_query": " ".join(candidate.split())}
        emit({"type": "node", "name": "assess", "action": "answer"})
        return {"assess_action": "answer", "next_query": None}

    async def answer(state: RagPolicyState):
        emit = get_stream_writer()
        intent = state.get("intent")
        messages = list(state.get("messages") or [])
        hits = tuple(state.get("hits") or ())

        if intent == RagIntent.NOCODB_ACTION.value:
            emit({"type": "node", "name": "answer", "outcome": "handoff"})
            return {"answer": NOCODB_ACTION_HANDOFF, "citations": [], "refused": False}

        if intent not in RETRIEVAL_REQUIRED:
            try:
                payload = await answerer(messages, ())
                text = str(payload.get("answer") or "")
            except Exception:  # noqa: BLE001 - 生成失败不给结论
                text = ""
            if not text:
                emit({"type": "node", "name": "answer", "outcome": "generation_unavailable"})
                return {
                    "answer": build_refusal("generation_unavailable"),
                    "citations": [],
                    "refused": True,
                }
            emit({"type": "node", "name": "answer", "outcome": "answered"})
            # 未检索时模型编造的 citation_id 一律清空。
            return {"answer": text, "citations": [], "refused": False}

        if not hits:
            emit({"type": "node", "name": "answer", "outcome": "no_hits"})
            return {"answer": build_refusal("no_hits"), "citations": [], "refused": True}

        try:
            payload = await answerer(messages, hits)
            text = str(payload.get("answer") or "")
            claimed = payload.get("citation_ids") or []
        except Exception:  # noqa: BLE001 - 生成失败仅返回真实来源片段
            emit({"type": "node", "name": "answer", "outcome": "generation_unavailable"})
            return {
                "answer": build_refusal("generation_unavailable"),
                "citations": [
                    citation_from_hit(hit) for hit in hits[:GENERATION_FAILURE_SOURCE_LIMIT]
                ],
                "refused": True,
            }

        validation = validate_citations(claimed, hits)
        if not text or not validation.citations:
            emit({"type": "node", "name": "answer", "outcome": "no_valid_citations"})
            return {
                "answer": build_refusal("no_valid_citations"),
                "citations": [],
                "refused": True,
            }
        emit({
            "type": "node",
            "name": "answer",
            "outcome": "answered",
            "dropped_citations": list(validation.dropped),
        })
        return {
            "answer": text,
            "citations": list(validation.citations),
            "refused": False,
        }

    def _after_route(state: RagPolicyState) -> str:
        if state.get("intent") in RETRIEVAL_REQUIRED:
            return "recall"
        return "answer"

    def _after_assess(state: RagPolicyState) -> str:
        if (
            state.get("assess_action") == "retry"
            and state.get("retrieval_count", 0) < MAX_RETRIEVALS
        ):
            return "recall"
        return "answer"

    graph = StateGraph(RagPolicyState)
    graph.add_node("route", route)
    graph.add_node("recall", recall)
    graph.add_node("assess", assess)
    graph.add_node("answer", answer)
    graph.add_edge(START, "route")
    graph.add_conditional_edges("route", _after_route, {"recall": "recall", "answer": "answer"})
    graph.add_edge("recall", "assess")
    graph.add_conditional_edges("assess", _after_assess, {"recall": "recall", "answer": "answer"})
    graph.add_edge("answer", END)
    return graph.compile()


__all__ = [
    "MAX_RETRIEVALS",
    "NOCODB_ACTION_HANDOFF",
    "RETRIEVAL_REQUIRED",
    "RagIntent",
    "RagPolicyState",
    "RagTurnResult",
    "build_rag_graph",
    "to_turn_result",
]
