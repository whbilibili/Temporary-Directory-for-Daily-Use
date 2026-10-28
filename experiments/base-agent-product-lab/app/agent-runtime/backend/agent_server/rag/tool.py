"""Read-only knowledge recall boundary with safe observable events."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from time import monotonic
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .hybrid import RetrieverRegistry
from .models import RecallRequest, RetrievalHit

EventSink = Callable[[dict[str, Any]], None]

KNOWLEDGE_RECALL_TOOL = {
    "type": "function",
    "function": {
        "name": "knowledge_recall",
        "description": "检索 NocoDB 官方文档知识库。只读，不执行任何业务写操作。",
        "parameters": RecallRequest.model_json_schema(),
    },
}


class KnowledgeRecallError(RuntimeError):
    """Safe public failure from the knowledge recall boundary."""


class InvalidRecallRequest(KnowledgeRecallError):
    """Raised after strict input validation fails."""


class RecallResponse(BaseModel):
    """Safe result consumed by the future RAG policy graph."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    query: str = Field(min_length=1, max_length=500)
    hits: tuple[RetrievalHit, ...] = ()
    corpus_version: str = Field(min_length=1, max_length=128)
    degraded: bool = False


def _emit(sink: EventSink | None, event: dict[str, Any]) -> None:
    if sink is not None:
        sink(event)


def _elapsed_ms(clock: Callable[[], float], started_at: float) -> int:
    return max(0, round((clock() - started_at) * 1000))


def knowledge_recall(
    arguments: Mapping[str, Any],
    *,
    registry: RetrieverRegistry,
    emit: EventSink | None = None,
    request_id: str | None = None,
    clock: Callable[[], float] = monotonic,
) -> RecallResponse:
    """Validate, retrieve, and emit a safe audit trail.

    The tool never constructs an index and has no write-capable dependency. It
    reuses the injected registry and returns only validated retrieval hits.
    Internal exception strings are deliberately excluded from public events.
    """
    trace_id = request_id.strip() if isinstance(request_id, str) else ""
    trace_id = trace_id or uuid4().hex
    started_at = clock()

    try:
        request = RecallRequest.model_validate(arguments)
    except (ValidationError, TypeError, ValueError):
        _emit(emit, {
            "type": "tool_error",
            "name": "knowledge_recall",
            "request_id": trace_id,
            "code": "invalid_request",
            "elapsed_ms": 0,
        })
        raise InvalidRecallRequest("invalid knowledge_recall request") from None

    strategy = request.strategy.value
    _emit(emit, {
        "type": "tool_start",
        "name": "knowledge_recall",
        "request_id": trace_id,
        "knowledge_base_id": request.knowledge_base_id,
        "query": request.query,
        "top_k": request.top_k,
        "strategy": strategy,
    })

    try:
        result = registry.search(request.query, top_k=request.top_k, strategy=strategy)
        hits = tuple(hit.to_retrieval_hit() for hit in result.hits[:request.top_k])
        response = RecallResponse(
            query=request.query,
            hits=hits,
            corpus_version=registry.keyword.corpus_version,
            degraded=result.degraded,
        )
    except Exception:  # noqa: BLE001 - trust boundary: any retrieval failure becomes a safe public error
        _emit(emit, {
            "type": "tool_error",
            "name": "knowledge_recall",
            "request_id": trace_id,
            "code": "retrieval_failed",
            "elapsed_ms": _elapsed_ms(clock, started_at),
        })
        raise KnowledgeRecallError("knowledge_recall failed") from None

    if response.degraded:
        _emit(emit, {
            "type": "tool_degraded",
            "name": "knowledge_recall",
            "request_id": trace_id,
            "code": "vector_unavailable",
            "strategy": strategy,
        })

    _emit(emit, {
        "type": "tool_result",
        "name": "knowledge_recall",
        "request_id": trace_id,
        "query": response.query,
        "strategy": strategy,
        "hit_ids": [hit.chunk_id for hit in response.hits],
        "source_urls": [str(hit.source.source_url) for hit in response.hits],
        "corpus_version": response.corpus_version,
        "degraded": response.degraded,
        "elapsed_ms": _elapsed_ms(clock, started_at),
    })
    return response


__all__ = [
    "KNOWLEDGE_RECALL_TOOL",
    "InvalidRecallRequest",
    "KnowledgeRecallError",
    "RecallResponse",
    "knowledge_recall",
]
