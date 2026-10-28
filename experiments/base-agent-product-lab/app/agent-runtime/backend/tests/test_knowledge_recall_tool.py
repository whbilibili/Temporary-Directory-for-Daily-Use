"""Contract tests for the read-only knowledge_recall tool."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from agent_server.rag.bm25 import RetrievedChunk
from agent_server.rag.hybrid import HybridResult
from agent_server.rag.models import RetrievalStrategy
from agent_server.rag.tool import (
    KNOWLEDGE_RECALL_TOOL,
    InvalidRecallRequest,
    KnowledgeRecallError,
    knowledge_recall,
)

HIT = RetrievedChunk(
    chunk_id="chunk_1",
    document_id="document_1",
    source_url="https://nocodb.com/docs/product/tables/fields",
    title="Fields",
    heading_path=("Fields", "Link column"),
    content_hash="a" * 64,
    fetched_at="2026-10-14T00:00:00+00:00",
    lang="en",
    text="Fields > Link column\nA link column relates two tables.",
    score=2.5,
)


class FakeRegistry:
    def __init__(self, result: HybridResult | None = None, error: Exception | None = None):
        self.keyword = SimpleNamespace(corpus_version="corpus-v1")
        self.result = result or HybridResult(
            hits=(HIT,), strategy=RetrievalStrategy.HYBRID,
        )
        self.error = error
        self.calls: list[dict] = []

    def search(self, query: str, top_k: int, *, strategy: str):
        self.calls.append({"query": query, "top_k": top_k, "strategy": strategy})
        if self.error is not None:
            raise self.error
        return self.result


def valid_arguments(**overrides):
    return {
        "knowledge_base_id": "nocodb-official-docs",
        "query": "how to create a link column",
        "top_k": 5,
        "strategy": "hybrid",
        **overrides,
    }


def test_valid_call_returns_structured_traceable_hits():
    registry = FakeRegistry()
    response = knowledge_recall(valid_arguments(), registry=registry)

    assert response.query == "how to create a link column"
    assert response.corpus_version == "corpus-v1"
    assert response.degraded is False
    assert response.hits[0].chunk_id == HIT.chunk_id
    assert str(response.hits[0].source.source_url).startswith("https://nocodb.com/docs/")
    assert registry.calls == [{
        "query": "how to create a link column", "top_k": 5, "strategy": "hybrid",
    }]


def test_tool_definition_exposes_the_strict_request_schema():
    function = KNOWLEDGE_RECALL_TOOL["function"]
    schema = function["parameters"]
    assert function["name"] == "knowledge_recall"
    assert schema["additionalProperties"] is False
    assert set(schema["required"]) == {"query"}
    assert schema["properties"]["top_k"]["maximum"] == 10


def test_query_is_normalized_before_search_and_response():
    registry = FakeRegistry()
    response = knowledge_recall(valid_arguments(query="  link   column\nsetup  "), registry=registry)
    assert response.query == "link column setup"
    assert registry.calls[0]["query"] == "link column setup"


@pytest.mark.parametrize(
    "arguments",
    [
        valid_arguments(knowledge_base_id="another-kb"),
        valid_arguments(query="x" * 501),
        valid_arguments(top_k=0),
        valid_arguments(top_k=11),
        valid_arguments(strategy="magic"),
        {**valid_arguments(), "unexpected": True},
    ],
)
def test_invalid_arguments_are_rejected_before_retrieval(arguments):
    registry = FakeRegistry()
    events: list[dict] = []

    with pytest.raises(InvalidRecallRequest, match="invalid knowledge_recall request"):
        knowledge_recall(arguments, registry=registry, emit=events.append, request_id="req-invalid")

    assert registry.calls == []
    assert events == [{
        "type": "tool_error",
        "name": "knowledge_recall",
        "request_id": "req-invalid",
        "code": "invalid_request",
        "elapsed_ms": 0,
    }]


def test_invalid_request_does_not_retain_raw_validation_error_as_a_cause():
    with pytest.raises(InvalidRecallRequest) as excinfo:
        knowledge_recall(valid_arguments(query="secret " * 100), registry=FakeRegistry())
    assert excinfo.value.__cause__ is None


def test_start_and_result_events_are_observable_and_auditable():
    registry = FakeRegistry()
    events: list[dict] = []
    response = knowledge_recall(
        valid_arguments(),
        registry=registry,
        emit=events.append,
        request_id="req-123",
        clock=lambda: 10.0,
    )

    assert [event["type"] for event in events] == ["tool_start", "tool_result"]
    assert events[0] == {
        "type": "tool_start",
        "name": "knowledge_recall",
        "request_id": "req-123",
        "knowledge_base_id": "nocodb-official-docs",
        "query": response.query,
        "top_k": 5,
        "strategy": "hybrid",
    }
    assert events[1] == {
        "type": "tool_result",
        "name": "knowledge_recall",
        "request_id": "req-123",
        "query": response.query,
        "strategy": "hybrid",
        "hit_ids": ["chunk_1"],
        "source_urls": ["https://nocodb.com/docs/product/tables/fields"],
        "corpus_version": "corpus-v1",
        "degraded": False,
        "elapsed_ms": 0,
    }


def test_degradation_emits_safe_event_without_internal_reason():
    degraded = HybridResult(
        hits=(HIT,),
        strategy=RetrievalStrategy.HYBRID,
        degraded=True,
        degraded_reason="AlreadyLocked: /Users/private/project/.runtime/qdrant",
    )
    registry = FakeRegistry(result=degraded)
    events: list[dict] = []

    response = knowledge_recall(
        valid_arguments(), registry=registry, emit=events.append, request_id="req-degraded",
    )

    assert response.degraded is True
    degraded_event = next(event for event in events if event["type"] == "tool_degraded")
    assert degraded_event["code"] == "vector_unavailable"
    serialized = repr(events)
    assert "AlreadyLocked" not in serialized
    assert "/Users/private" not in serialized


def test_retrieval_error_is_observable_but_exception_details_are_not_exposed():
    registry = FakeRegistry(error=RuntimeError("secret=/tmp/private/token.txt"))
    events: list[dict] = []

    with pytest.raises(KnowledgeRecallError, match="knowledge_recall failed") as excinfo:
        knowledge_recall(
            valid_arguments(), registry=registry, emit=events.append, request_id="req-error",
        )

    assert str(excinfo.value) == "knowledge_recall failed"
    assert excinfo.value.__cause__ is None
    error_event = events[-1]
    assert error_event["type"] == "tool_error"
    assert error_event["code"] == "retrieval_failed"
    assert "secret" not in repr(error_event)
    assert "/tmp/private" not in repr(error_event)


def test_empty_hits_are_a_successful_distinguishable_result():
    registry = FakeRegistry(result=HybridResult(
        hits=(), strategy=RetrievalStrategy.BM25,
    ))
    events: list[dict] = []
    response = knowledge_recall(
        valid_arguments(strategy="bm25"), registry=registry, emit=events.append,
    )
    assert response.hits == ()
    assert events[-1]["type"] == "tool_result"
    assert events[-1]["hit_ids"] == []


def test_tool_boundary_never_returns_more_than_requested_top_k():
    second = HIT.model_copy(update={"chunk_id": "chunk_2"})
    registry = FakeRegistry(result=HybridResult(
        hits=(HIT, second), strategy=RetrievalStrategy.BM25,
    ))
    response = knowledge_recall(valid_arguments(top_k=1, strategy="bm25"), registry=registry)
    assert [hit.chunk_id for hit in response.hits] == ["chunk_1"]


def test_generated_request_id_is_present_on_every_event():
    events: list[dict] = []
    knowledge_recall(valid_arguments(), registry=FakeRegistry(), emit=events.append)
    request_ids = {event["request_id"] for event in events}
    assert len(request_ids) == 1
    assert next(iter(request_ids))


def test_response_contains_no_local_paths_or_raw_degradation_reason():
    response = knowledge_recall(valid_arguments(), registry=FakeRegistry())
    payload = response.model_dump(mode="json")
    serialized = repr(payload)
    assert "/Users/" not in serialized
    assert ".runtime" not in serialized
    assert "degraded_reason" not in serialized
