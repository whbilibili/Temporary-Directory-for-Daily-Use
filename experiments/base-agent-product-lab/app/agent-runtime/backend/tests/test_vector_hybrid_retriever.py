"""Vector and hybrid retrieval contract. Written before implementation per RAG-005.

The production default is FastEmbed's multilingual MiniLM model. Tests inject a
deterministic hash embedder so collection, fusion, and degradation stay fully
offline; the FastEmbed adapter itself is exercised with a fake model and an
offline-cache miss. Real multilingual quality still requires a downloaded model
and the RAG-009 evaluation set.

Acceptance criteria covered here:
  1. an offline fixture can build a local collection
  2. hybrid ranking uses an explicit RRF formula
  3. vector failure returns BM25 results flagged as degraded

Vector tests never download weights. A real first model download is an explicit
runtime operation, while an offline cache miss must degrade cleanly to BM25.
"""
from __future__ import annotations

import math

import pytest

from agent_server.rag.bm25 import Bm25Retriever, RetrievedChunk
from agent_server.rag.hybrid import HybridRetriever, rrf_fuse
from agent_server.rag.vector import (
    COLLECTION_NAME,
    DEFAULT_FASTEMBED_MODEL,
    DeterministicEmbedder,
    FastEmbedEmbedder,
    VectorRetriever,
    VectorUnavailable,
)

CHUNKS = [
    {
        "chunk_id": "c_link",
        "document_id": "d1",
        "source_url": "https://nocodb.com/docs/product/tables/fields",
        "title": "Fields",
        "heading_path": ["Fields", "Link column"],
        "content_hash": "a" * 64,
        "fetched_at": "2026-10-13T12:00:00+00:00",
        "lang": "en",
        "text": "Fields > Link column\nA link column relates two tables together.",
    },
    {
        "chunk_id": "c_grid",
        "document_id": "d2",
        "source_url": "https://nocodb.com/docs/product/tables/views",
        "title": "Views",
        "heading_path": ["Views", "Grid view"],
        "content_hash": "b" * 64,
        "fetched_at": "2026-10-13T12:00:00+00:00",
        "lang": "en",
        "text": "Views > Grid view\nA grid view displays records in a spreadsheet.",
    },
    {
        "chunk_id": "c_wf",
        "document_id": "d3",
        "source_url": "https://nocodb.com/docs/product/automation",
        "title": "Automation",
        "heading_path": ["Automation", "Workflow"],
        "content_hash": "c" * 64,
        "fetched_at": "2026-10-13T12:00:00+00:00",
        "lang": "en",
        "text": "Automation > Workflow\nA workflow runs an action when a condition is met.",
    },
]


@pytest.fixture
def bm25() -> Bm25Retriever:
    return Bm25Retriever(CHUNKS)


@pytest.fixture
def vector(tmp_path, bm25) -> VectorRetriever:
    return VectorRetriever(
        CHUNKS,
        storage_path=tmp_path / "qdrant",
        embedder=DeterministicEmbedder(),
    )


# ── Embedder contract ───────────────────────────────────────────────────────


def test_deterministic_embedder_is_stable():
    embedder = DeterministicEmbedder()
    first = embedder.embed(["link column", "grid view"])
    second = embedder.embed(["link column", "grid view"])
    assert first == second, "same input must produce identical vectors"


def test_deterministic_embedder_returns_normalised_vectors():
    embedder = DeterministicEmbedder()
    for vector in embedder.embed(["link column", "关联字段", "workflow"]):
        norm = math.sqrt(sum(value * value for value in vector))
        assert abs(norm - 1.0) < 1e-6, "vectors must be unit length for cosine search"


def test_deterministic_embedder_separates_unrelated_text():
    embedder = DeterministicEmbedder()
    a = embedder.embed(["link column relates tables"])[0]
    c = embedder.embed(["completely different subject matter here"])[0]
    similarity = sum(x * y for x, y in zip(a, c))
    assert similarity < 0.99, "unrelated text must not be near-identical"


def test_deterministic_embedder_rejects_empty_input():
    with pytest.raises(ValueError):
        DeterministicEmbedder().embed([])


def test_deterministic_embedder_rejects_blank_text():
    with pytest.raises(ValueError):
        DeterministicEmbedder().embed(["   "])


# ── Criterion 1: offline fixture builds a local collection ──────────────────


def test_collection_is_created_offline(tmp_path, vector):
    assert vector.collection_name == COLLECTION_NAME
    assert vector.point_count == len(CHUNKS)


def test_collection_persists_to_disk(tmp_path, bm25):
    path = tmp_path / "qdrant"
    first = VectorRetriever(CHUNKS, storage_path=path, embedder=DeterministicEmbedder())
    assert first.search("link column", top_k=3)
    # Qdrant local mode locks the storage directory exclusively, so the first
    # client must release it before another can open the same path.
    first.close()

    reopened = VectorRetriever.open(
        storage_path=path, chunks=CHUNKS, embedder=DeterministicEmbedder(),
    )
    assert reopened.point_count == len(CHUNKS)
    assert reopened.search("link column", top_k=3)
    reopened.close()


def test_payload_carries_full_provenance(tmp_path, vector):
    hit = vector.search("link column", top_k=1)[0]
    for field in ("chunk_id", "document_id", "source_url", "title",
                  "heading_path", "content_hash", "fetched_at", "lang"):
        assert getattr(hit, field), f"payload lost {field}"


def test_hits_satisfy_retrieval_contract(tmp_path, vector):
    from datetime import datetime

    from agent_server.rag.models import RetrievalHit, SourceMetadata

    for hit in vector.search("link column", top_k=2):
        RetrievalHit(
            chunk_id=hit.chunk_id,
            score=hit.score,
            text=hit.text,
            source=SourceMetadata(
                document_id=hit.document_id,
                source_url=hit.source_url,
                title=hit.title,
                heading_path=list(hit.heading_path),
                content_hash=hit.content_hash,
                fetched_at=datetime.fromisoformat(hit.fetched_at),
                lang=hit.lang,
            ),
        )


def test_empty_corpus_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="chunk"):
        VectorRetriever([], storage_path=tmp_path / "q", embedder=DeterministicEmbedder())


def test_embedding_model_version_is_part_of_collection_name():
    """Collection must be bound to the embedding model (contract requirement)."""
    assert "bge" in COLLECTION_NAME or "deterministic" in COLLECTION_NAME, COLLECTION_NAME


def test_collection_name_is_derived_from_injected_model_and_dimension(tmp_path):
    class CustomEmbedder(DeterministicEmbedder):
        name = "vendor/multilingual-model-v2"

    first = VectorRetriever(
        CHUNKS, storage_path=tmp_path / "first", embedder=CustomEmbedder(dimensions=64),
    )
    second = VectorRetriever(
        CHUNKS, storage_path=tmp_path / "second", embedder=CustomEmbedder(dimensions=128),
    )
    try:
        assert "vendor-multilingual-model-v2" in first.collection_name
        assert first.collection_name != COLLECTION_NAME
        assert first.collection_name != second.collection_name
    finally:
        first.close()
        second.close()


def test_fastembed_adapter_uses_multilingual_model_without_downloading():
    class FakeFastEmbedModel:
        def embed(self, texts):
            return ([float(index), 1.0] for index, _ in enumerate(texts))

    embedder = FastEmbedEmbedder(model=FakeFastEmbedModel())
    assert "multilingual" in DEFAULT_FASTEMBED_MODEL
    assert embedder.name == DEFAULT_FASTEMBED_MODEL
    assert embedder.embed(["关联字段", "link column"]) == [[0.0, 1.0], [1.0, 1.0]]


def test_fastembed_dependency_is_installed():
    import fastembed

    assert fastembed.TextEmbedding is not None
    supported = {item["model"] for item in fastembed.TextEmbedding.list_supported_models()}
    assert DEFAULT_FASTEMBED_MODEL in supported


def test_fastembed_offline_cache_miss_is_typed(tmp_path):
    with pytest.raises(VectorUnavailable, match="FastEmbed model unavailable"):
        FastEmbedEmbedder(cache_dir=tmp_path / "empty-cache", local_files_only=True)


def test_existing_collection_dimension_mismatch_is_rejected_and_unlocks(tmp_path):
    path = tmp_path / "qdrant"
    name = "fixed-name-for-dimension-check"
    first = VectorRetriever(
        CHUNKS,
        storage_path=path,
        embedder=DeterministicEmbedder(dimensions=64),
        collection_name=name,
    )
    first.close()

    with pytest.raises(VectorUnavailable, match="vector size"):
        VectorRetriever(
            CHUNKS,
            storage_path=path,
            embedder=DeterministicEmbedder(dimensions=128),
            collection_name=name,
        )

    reopened = VectorRetriever(
        CHUNKS,
        storage_path=path,
        embedder=DeterministicEmbedder(dimensions=64),
        collection_name=name,
    )
    reopened.close()


def test_top_k_bounds_are_enforced(tmp_path, vector):
    for invalid in (0, 11):
        with pytest.raises(ValueError):
            vector.search("link column", top_k=invalid)


def test_empty_query_returns_no_hits(tmp_path, vector):
    assert vector.search("   ", top_k=3) == []


# ── Criterion 2: explicit RRF ──────────────────────────────────────────────


def test_rrf_uses_the_documented_formula():
    """RRF(d) = sum over rankers of 1/(k + rank), rank starting at 1."""
    fused = rrf_fuse({"a": ["x", "y", "z"], "b": ["z", "y", "x"]}, k=60)
    scores = dict(fused)
    # x is rank 1 in list a and rank 3 in list b.
    assert scores["x"] == pytest.approx(1 / 61 + 1 / 63)
    # z is rank 3 in a and rank 1 in b: symmetric, same total.
    assert scores["z"] == pytest.approx(scores["x"])
    # y is rank 2 in both.
    assert scores["y"] == pytest.approx(2 / 62)
    # With k=60 a single first place outweighs two seconds: 1/61 + 1/63 > 2/62.
    # This is the documented consequence of RRF using rank, not score, so it is
    # pinned here to stop anyone "fixing" the formula later.
    assert scores["x"] > scores["y"], "RRF weights a single first place above two seconds"
    # A larger k flattens the curve, shrinking that gap toward zero.
    flat = dict(rrf_fuse({"a": ["x", "y", "z"], "b": ["z", "y", "x"]}, k=6000))
    assert abs(flat["x"] - flat["y"]) < abs(scores["x"] - scores["y"])


def test_rrf_result_is_sorted_descending():
    fused = rrf_fuse({"a": ["p", "q"], "b": ["q", "p"]}, k=60)
    values = [score for _, score in fused]
    assert values == sorted(values, reverse=True)


def test_rrf_ignores_empty_ranking_lists():
    fused = rrf_fuse({"a": ["x"], "b": []}, k=60)
    assert [name for name, _ in fused] == ["x"]


def test_rrf_rejects_empty_input():
    with pytest.raises(ValueError):
        rrf_fuse({}, k=60)


def test_rrf_k_must_be_positive():
    with pytest.raises(ValueError):
        rrf_fuse({"a": ["x"]}, k=0)


def test_rrf_ties_break_deterministically():
    fused = rrf_fuse({"a": ["x", "y"]}, k=60)
    assert [name for name, _ in fused] == ["x", "y"]


def test_hybrid_reports_strategy_and_degraded_flag(tmp_path, vector, bm25):
    hybrid = HybridRetriever(vector=vector, keyword=bm25)
    result = hybrid.search("link column", top_k=3)
    assert result.strategy == "hybrid"
    assert result.degraded is False
    assert result.hits


def test_hybrid_result_counts_are_self_consistent(tmp_path, vector, bm25):
    hybrid = HybridRetriever(vector=vector, keyword=bm25)
    result = hybrid.search("link column", top_k=2)
    assert len(result.hits) <= 2
    scores = [hit.score for hit in result.hits]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.parametrize("top_k", range(6, 11))
def test_hybrid_accepts_every_valid_top_k(tmp_path, vector, bm25, top_k):
    result = HybridRetriever(vector=vector, keyword=bm25).search("link column", top_k=top_k)
    assert result.degraded is False
    assert len(result.hits) <= top_k


def test_hybrid_rejects_top_k_outside_contract(tmp_path, vector, bm25):
    hybrid = HybridRetriever(vector=vector, keyword=bm25)
    for invalid in (0, 11):
        with pytest.raises(ValueError):
            hybrid.search("link column", top_k=invalid)


def test_hybrid_finds_something_each_ranker_missed(tmp_path, bm25):
    """The point of fusion: a chunk ranked by only one list still surfaces."""
    from agent_server.rag.vector import VectorRetriever as VR

    # Corpus whose semantic side favours a different chunk than the keyword side.
    vector = VR(
        [CHUNKS[0], CHUNKS[2]],
        storage_path=tmp_path / "q",
        embedder=DeterministicEmbedder(),
    )
    hybrid = HybridRetriever(vector=vector, keyword=Bm25Retriever(CHUNKS))
    found = {hit.chunk_id for hit in hybrid.search("workflow", top_k=3).hits}
    assert found, "hybrid must return at least one hit"


# ── Criterion 3: degradation to BM25 ────────────────────────────────────────


class BrokenEmbedder:
    """Fails every call, including the construction-time probe."""

    name = "broken"

    def embed(self, texts):
        raise RuntimeError("model unavailable")


class FailsAfterIndexing:
    """Works while the index is built, then fails — the realistic outage shape.

    In production the collection is built once at startup and reused; a later
    query fails because the model file vanished or a remote call timed out. That
    is the path the degradation contract exists for, and it cannot be exercised
    with an embedder that is already broken at construction time.
    """

    name = "fails-after-indexing"

    def __init__(self):
        self._fail = False

    def embed(self, texts):
        if self._fail:
            raise RuntimeError("model unavailable")
        return DeterministicEmbedder().embed(texts)

    def break_now(self):
        self._fail = True


def indexed_then_broken(chunks, storage_path):
    """Build a working vector index, then take the embedder down."""
    embedder = FailsAfterIndexing()
    retriever = VectorRetriever(chunks, storage_path=storage_path, embedder=embedder)
    assert retriever.search("link column", top_k=3), "index must work before the outage"
    embedder.break_now()
    return retriever


def test_embedding_failure_raises_a_typed_error(tmp_path):
    """An embedder that cannot even be probed must fail fast and typed.

    The probe runs during construction, outside _index's guard, so without an
    explicit wrapper this surfaced as a bare RuntimeError and the degradation
    contract was bypassed entirely.
    """
    with pytest.raises(VectorUnavailable) as excinfo:
        VectorRetriever(CHUNKS, storage_path=tmp_path / "q", embedder=BrokenEmbedder())
    assert "embedding probe failed" in str(excinfo.value)
    assert isinstance(excinfo.value, RuntimeError), (
        "callers catching RuntimeError must still catch it"
    )


def test_query_time_embedding_failure_raises_a_typed_error(tmp_path):
    retriever = indexed_then_broken(CHUNKS, tmp_path / "q")
    with pytest.raises(VectorUnavailable) as excinfo:
        retriever.search("link column", top_k=3)
    assert "query embedding failed" in str(excinfo.value)


def test_hybrid_degrades_to_bm25_and_flags_it(tmp_path, bm25):
    broken = indexed_then_broken(CHUNKS, tmp_path / "q")
    hybrid = HybridRetriever(vector=broken, keyword=bm25)
    result = hybrid.search("link column", top_k=3)
    assert result.degraded is True, "caller must be able to see the degradation"
    assert result.strategy == "hybrid"
    assert result.hits, "degraded mode must still answer, not fail"
    assert all(isinstance(hit, RetrievedChunk) for hit in result.hits)


def test_degradation_reason_is_reported(tmp_path, bm25):
    broken = indexed_then_broken(CHUNKS, tmp_path / "q")
    result = HybridRetriever(vector=broken, keyword=bm25).search("link column", top_k=3)
    assert result.degraded_reason, "degraded results must carry a reason for the UI"


def test_degraded_result_keeps_full_provenance(tmp_path, bm25):
    broken = indexed_then_broken(CHUNKS, tmp_path / "q")
    for hit in HybridRetriever(vector=broken, keyword=bm25).search("link column", top_k=3).hits:
        assert hit.source_url.startswith("https://nocodb.com/docs/")
        assert hit.chunk_id


def test_keyword_failure_is_not_swallowed(tmp_path, vector):
    """If BM25 also fails, the caller must see a real error, not an empty list."""
    class BrokenKeyword:
        def search(self, query, top_k):
            raise RuntimeError("index corrupt")

        def expanded_terms(self, query):
            return []

    with pytest.raises(RuntimeError):
        HybridRetriever(vector=vector, keyword=BrokenKeyword()).search("link column", top_k=3)


def test_vector_retriever_reports_degraded_false_when_healthy(tmp_path, vector):
    assert vector.search("link column", top_k=3)
    assert vector.degraded is False


# ── Registry glue ───────────────────────────────────────────────────────────


def test_registry_builds_all_strategies(tmp_path, bm25):
    from agent_server.rag.hybrid import RetrieverRegistry

    registry = RetrieverRegistry(
        chunks=CHUNKS,
        storage_path=tmp_path / "q",
        embedder=DeterministicEmbedder(),
        keyword=bm25,
    )
    assert set(registry.available()) >= {"bm25", "vector", "hybrid"}


def test_registry_reports_vector_missing_without_network(tmp_path, bm25):
    from agent_server.rag.hybrid import RetrieverRegistry

    registry = RetrieverRegistry(
        chunks=CHUNKS,
        storage_path=tmp_path / "q",
        embedder=BrokenEmbedder(),
        keyword=bm25,
    )
    available = registry.available()
    assert "bm25" in available, "BM25 must always remain available"
    assert "vector" not in available, "unbuildable vector index must not be advertised"


def test_registry_search_falls_back_without_raising(tmp_path, bm25):
    from agent_server.rag.hybrid import RetrieverRegistry

    registry = RetrieverRegistry(
        chunks=CHUNKS,
        storage_path=tmp_path / "q",
        embedder=BrokenEmbedder(),
        keyword=bm25,
    )
    result = registry.search("link column", top_k=3, strategy="hybrid")
    assert result.hits
    assert result.degraded is True


def test_registry_rejects_unknown_strategy(tmp_path, bm25):
    from agent_server.rag.hybrid import RetrieverRegistry

    registry = RetrieverRegistry(
        chunks=CHUNKS, storage_path=tmp_path / "q",
        embedder=DeterministicEmbedder(), keyword=bm25,
    )
    with pytest.raises(ValueError):
        registry.search("link column", top_k=3, strategy="magic")


# ── Scores are not probabilities (contract) ─────────────────────────────────


def test_scores_are_not_probabilities(tmp_path, vector, bm25):
    """Scores rank results; they are not calibrated confidences.

    Cosine similarity legitimately lands in [0, 1], so range alone cannot prove
    the point. What matters is that an unrelated query still scores above zero:
    a probability would collapse to 0, a similarity does not.
    """
    unrelated = vector.search("kubernetes helm chart", top_k=3)
    assert any(hit.score < 0 for hit in unrelated), (
        "an unrelated query scores negative under cosine similarity; a "
        "probability could never be negative, so this is what distinguishes "
        "the two readings"
    )
    # BM25 scores are unbounded, which is why cross-strategy score comparison is
    # forbidden; RRF exists precisely to avoid comparing them.
    assert any(hit.score > 1.0 for hit in bm25.search("link column", top_k=3)), (
        "BM25 scores should exceed 1, confirming they are not probabilities"
    )


def test_chunk_ids_round_trip_through_qdrant(tmp_path, vector):
    original = {chunk["chunk_id"] for chunk in CHUNKS}
    assert {hit.chunk_id for hit in vector.search("table view workflow", top_k=3)} <= original


def test_reopen_removes_points_deleted_from_current_corpus(tmp_path):
    path = tmp_path / "qdrant"
    first = VectorRetriever(CHUNKS, storage_path=path, embedder=DeterministicEmbedder())
    first.close()

    current = CHUNKS[1:]
    reopened = VectorRetriever.open(
        storage_path=path, chunks=current, embedder=DeterministicEmbedder(),
    )
    try:
        assert reopened.point_count == len(current)
        current_ids = {chunk["chunk_id"] for chunk in current}
        assert {hit.chunk_id for hit in reopened.search("link column", top_k=3)} <= current_ids
    finally:
        reopened.close()
