"""Policy tests for the bounded agentic RAG graph.

The graph structure—not the prompt—must enforce: forced retrieval for
docs_qa/mixed, a hard cap of two retrievals, citation validation against the
real hit set, refusal without valid citations, and no path from retrieval
results into any write-execution node.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from agent_server.rag.bm25 import RetrievedChunk
from agent_server.rag.citations import (
    REFUSAL_REASONS,
    build_refusal,
    validate_citations,
)
from agent_server.rag.config import RagSettings
from agent_server.rag.graph import (
    RagTurnResult,
    build_rag_graph,
    to_turn_result,
)
from agent_server.rag.hybrid import HybridResult
from agent_server.rag.models import RetrievalStrategy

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
SECOND_HIT = HIT.model_copy(update={"chunk_id": "chunk_2"})

DEFAULT_ANSWER = {
    "answer": "在字段类型中选择 Links，可以把两张表关联起来。",
    "citation_ids": ["chunk_1"],
}


class FakeRegistry:
    """Same read-only contract as the real RetrieverRegistry; no index is built."""

    def __init__(self, hits=(HIT,)):
        self.keyword = SimpleNamespace(corpus_version="corpus-v1")
        self.result = HybridResult(hits=tuple(hits), strategy=RetrievalStrategy.HYBRID)
        self.calls: list[dict] = []

    def search(self, query: str, top_k: int, *, strategy: str):
        self.calls.append({"query": query, "top_k": top_k, "strategy": strategy})
        return self.result


def make_classifier(outcome):
    calls = []

    async def classify(messages):
        calls.append(messages)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    classify.calls = calls
    return classify


def make_assessor(actions):
    queue = list(actions)
    calls = []

    async def assess(view):
        calls.append(view)
        return queue.pop(0) if queue else {"action": "answer"}

    assess.calls = calls
    return assess


def make_answerer(outcome=DEFAULT_ANSWER):
    calls = []

    async def answer(messages, hits):
        calls.append({"messages": messages, "hits": hits})
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    answer.calls = calls
    return answer


def build(registry, *, intent="docs_qa", actions=({"action": "answer"},), **fakes):
    settings = RagSettings(enabled=True)
    return build_rag_graph(
        settings,
        registry,
        classifier=fakes.get("classifier") or make_classifier(intent),
        assessor=fakes.get("assessor") or make_assessor(actions),
        answerer=fakes.get("answerer") or make_answerer(),
    )


async def run(graph, message="如何创建关联字段？"):
    events, final = [], None
    initial = {"messages": [{"role": "user", "content": message}]}
    async for mode, value in graph.astream(initial, stream_mode=["custom", "values"]):
        if mode == "custom":
            events.append(value)
        else:
            final = value
    assert final is not None, "图必须返回终态"
    return events, final


# --- 路由与强制检索 ---------------------------------------------------------


@pytest.mark.asyncio
async def test_docs_qa_forces_retrieval_before_answer():
    registry = FakeRegistry()
    _, final = await run(build(registry))

    assert final["intent"] == "docs_qa"
    assert final["retrieval_count"] == 1
    assert len(registry.calls) == 1
    assert registry.calls[0]["query"] == "如何创建关联字段？"
    result = to_turn_result(final)
    assert result.refused is False
    assert result.answer == DEFAULT_ANSWER["answer"]


@pytest.mark.asyncio
async def test_mixed_forces_retrieval_before_answer():
    registry = FakeRegistry()
    _, final = await run(build(registry, intent="mixed"))

    assert final["retrieval_count"] >= 1
    assert registry.calls, "mixed 意图必须先检索再形成结论"


@pytest.mark.asyncio
async def test_general_skips_retrieval():
    registry = FakeRegistry()
    answerer = make_answerer({"answer": "你好，有什么可以帮你？", "citation_ids": []})
    _, final = await run(build(registry, intent="general", answerer=answerer))

    assert final["retrieval_count"] == 0
    assert registry.calls == []
    result = to_turn_result(final)
    assert result.refused is False
    assert result.answer == "你好，有什么可以帮你？"


@pytest.mark.asyncio
async def test_nocodb_action_hands_off_without_retrieval_or_model_answer():
    registry = FakeRegistry()
    answerer = make_answerer()
    _, final = await run(build(registry, intent="nocodb_action", answerer=answerer))

    assert final["retrieval_count"] == 0
    assert registry.calls == []
    assert answerer.calls == [], "nocodb_action 不得直接生成答案，应交接给规划与审批流程"
    result = to_turn_result(final)
    assert result.refused is False
    assert "审批" in result.answer


@pytest.mark.asyncio
async def test_unknown_intent_defaults_to_docs_qa():
    registry = FakeRegistry()
    _, final = await run(build(registry, classifier=make_classifier("banana")))

    assert final["intent"] == "docs_qa"
    assert registry.calls, "低置信/未知路由必须默认检索"


@pytest.mark.asyncio
async def test_classifier_failure_defaults_to_docs_qa():
    registry = FakeRegistry()
    _, final = await run(build(registry, classifier=make_classifier(RuntimeError("boom"))))

    assert final["intent"] == "docs_qa"
    assert registry.calls, "分类器故障必须保守地默认检索"


# --- 补检索预算 -------------------------------------------------------------


@pytest.mark.asyncio
async def test_single_retry_with_rewritten_query():
    registry = FakeRegistry()
    assessor = make_assessor([
        {"action": "retry", "query": "link column between tables"},
        {"action": "answer"},
    ])
    _, final = await run(build(registry, assessor=assessor))

    assert final["retrieval_count"] == 2
    assert [call["query"] for call in registry.calls] == [
        "如何创建关联字段？",
        "link column between tables",
    ]
    assert final["queries"] == ["如何创建关联字段？", "link column between tables"]


@pytest.mark.asyncio
async def test_retrieval_cap_blocks_third_attempt():
    registry = FakeRegistry()
    always_retry = make_assessor([
        {"action": "retry", "query": "再查一次"},
        {"action": "retry", "query": "第三次查询"},
    ])
    _, final = await run(build(registry, assessor=always_retry))

    assert final["retrieval_count"] == 2, "模型不得自行提高检索轮次"
    assert [call["query"] for call in registry.calls] == ["如何创建关联字段？", "再查一次"]
    result = to_turn_result(final)
    assert result.retrieval_count == 2


@pytest.mark.asyncio
async def test_invalid_rewrite_query_skips_retry():
    registry = FakeRegistry()
    assessor = make_assessor([{"action": "retry", "query": "x" * 600}])
    _, final = await run(build(registry, assessor=assessor))

    assert final["retrieval_count"] == 1
    assert len(registry.calls) == 1


@pytest.mark.asyncio
async def test_oversized_user_query_consumes_one_attempt_and_refuses():
    registry = FakeRegistry()
    _, final = await run(build(registry), message="长" * 600)

    assert final["retrieval_count"] == 1, "非法 query 消耗一次检索尝试，不得无限重试"
    assert final["hit_ids"] == []
    result = to_turn_result(final)
    assert result.refused is True


# --- 引用校验与拒答 ---------------------------------------------------------


@pytest.mark.asyncio
async def test_valid_citations_carry_traceable_metadata():
    _, final = await run(build(FakeRegistry()))
    result = to_turn_result(final)

    assert result.refused is False
    assert len(result.citations) == 1
    citation = result.citations[0]
    assert citation.chunk_id == "chunk_1"
    assert str(citation.source_url).startswith("https://nocodb.com/docs/")
    assert citation.title == "Fields"
    assert "Link column" in citation.heading_path
    assert citation.excerpt.startswith("Fields > Link column")


@pytest.mark.asyncio
async def test_fabricated_citations_lead_to_refusal():
    answerer = make_answerer({"answer": "凭空捏造的步骤。", "citation_ids": ["chunk_fake"]})
    _, final = await run(build(FakeRegistry(), answerer=answerer))

    result = to_turn_result(final)
    assert result.refused is True
    assert result.citations == ()
    assert "凭空捏造" not in result.answer
    assert "建议" in result.answer
    assert not result.answer.startswith("作为 AI")


@pytest.mark.asyncio
async def test_mixed_valid_and_fabricated_citations_keep_only_real_ones():
    answerer = make_answerer({
        "answer": "部分有依据的回答。",
        "citation_ids": ["chunk_fake", "chunk_1"],
    })
    _, final = await run(build(FakeRegistry(), answerer=answerer))

    result = to_turn_result(final)
    assert result.refused is False
    assert [citation.chunk_id for citation in result.citations] == ["chunk_1"]


@pytest.mark.asyncio
async def test_empty_hits_refuse_even_when_model_claims_citations():
    answerer = make_answerer({"answer": "我记得是这样……", "citation_ids": ["chunk_1"]})
    _, final = await run(build(FakeRegistry(hits=()), answerer=answerer))

    result = to_turn_result(final)
    assert result.refused is True
    assert result.citations == ()
    assert answerer.calls == [], "零命中时不得调用生成模型，直接拒答"


@pytest.mark.asyncio
async def test_general_intent_drops_invented_citations_but_does_not_refuse():
    answerer = make_answerer({"answer": "随便聊聊。", "citation_ids": ["chunk_1"]})
    _, final = await run(build(FakeRegistry(), intent="general", answerer=answerer))

    result = to_turn_result(final)
    assert result.refused is False
    assert result.citations == (), "未检索时模型编造引用的 chunk_id 必须被清空"


def test_duplicate_and_unknown_citation_ids_are_deduplicated_and_dropped():
    hits = (HIT.to_retrieval_hit(), SECOND_HIT.to_retrieval_hit())
    validation = validate_citations(["chunk_1", "chunk_1", "chunk_2", "ghost"], hits)

    assert [citation.chunk_id for citation in validation.citations] == ["chunk_1", "chunk_2"]
    assert validation.dropped == ("ghost",)


@pytest.mark.parametrize("reason", sorted(REFUSAL_REASONS))
def test_refusal_texts_are_actionable_and_polite(reason):
    text = build_refusal(reason)

    assert "建议" in text
    assert "nocodb.com/docs" in text
    assert not text.startswith("作为 AI")


# --- 生成失败降级与可观察性 -------------------------------------------------


@pytest.mark.asyncio
async def test_answerer_failure_returns_sources_without_conclusion():
    answerer = make_answerer(RuntimeError("upstream 500"))
    _, final = await run(build(FakeRegistry(), answerer=answerer))

    result = to_turn_result(final)
    assert result.refused is True, "生成失败不给结论"
    assert result.citations, "生成失败仅返回真实来源片段供核对"
    assert all(c.chunk_id == "chunk_1" for c in result.citations)


@pytest.mark.asyncio
async def test_policy_events_are_observable():
    events, final = await run(build(FakeRegistry()))

    node_events = [event for event in events if event.get("type") == "node"]
    assert {event["name"] for event in node_events} >= {"route", "recall", "answer"}
    assert any(
        event.get("type") == "tool_start" and event.get("name") == "knowledge_recall"
        for event in events
    )
    assert any(
        event.get("type") == "tool_result" and event.get("name") == "knowledge_recall"
        for event in events
    )
    assert final["hit_ids"] == ["chunk_1"]


# --- 状态记录与结构红线 -----------------------------------------------------


@pytest.mark.asyncio
async def test_state_records_intent_queries_hits_and_count():
    _, final = await run(build(FakeRegistry()))

    assert final["intent"] == "docs_qa"
    assert final["queries"] == ["如何创建关联字段？"]
    assert final["hit_ids"] == ["chunk_1"]
    assert final["retrieval_count"] == 1
    assert isinstance(final["refused"], bool)


@pytest.mark.asyncio
async def test_turn_result_contract_bounds_retrieval_count():
    _, final = await run(build(FakeRegistry()))
    result = to_turn_result(final)

    assert isinstance(result, RagTurnResult)
    assert 0 <= result.retrieval_count <= 2
    with pytest.raises(ValueError):
        RagTurnResult(
            answer="x", citations=(), retrieval_count=3, refused=False, intent="docs_qa",
        )


def test_graph_structure_has_no_write_node_and_bounded_edges():
    graph = build(FakeRegistry())
    drawn = graph.get_graph()

    names = set(drawn.nodes) - {"__start__", "__end__"}
    assert names == {"route", "recall", "assess", "answer"}
    edges = {(edge.source, edge.target) for edge in drawn.edges}
    assert ("recall", "assess") in edges
    assert not any(
        source == "recall" and target not in {"assess"} for source, target in edges
    ), "检索结果只能流向策略评估，不能直达任何执行节点"
    assert not any("execute" in name or "write" in name for name in names)
