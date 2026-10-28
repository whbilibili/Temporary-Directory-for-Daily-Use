"""Rank fusion for the hybrid retriever, plus the strategy registry.

Why RRF rather than a weighted score sum: BM25 scores and cosine similarities
live on different scales, so any weight has to be re-tuned per corpus. RRF uses
rank position only, which keeps the fusion parameter-free and comparable
across strategies (PRD 4.4).

Degradation is a first-class result, not an exception: callers receive hits plus
an explicit ``degraded`` flag and a reason they can surface in the UI.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict

from .bm25 import Bm25Retriever, RetrievedChunk
from .models import RetrievalStrategy
from .vector import Embedder, VectorRetriever, VectorUnavailable

DEFAULT_RRF_K = 60


class HybridResult(BaseModel):
    """One retrieval outcome plus how it was produced."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    hits: tuple[RetrievedChunk, ...] = ()
    strategy: RetrievalStrategy = RetrievalStrategy.HYBRID
    degraded: bool = False
    degraded_reason: str | None = None

    @property
    def chunk_ids(self) -> tuple[str, ...]:
        return tuple(hit.chunk_id for hit in self.hits)


def rrf_fuse(
    rankings: Mapping[str, Sequence[str]],
    *,
    k: int = DEFAULT_RRF_K,
) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion.

    score(d) = sum over rankers of 1 / (k + rank(d)), where rank starts at 1.
    Ties break on the identifier so repeated calls are identical.
    """
    if not rankings:
        raise ValueError("at least one ranking is required")
    if k < 1:
        raise ValueError("k must be at least 1")

    totals: dict[str, float] = {}
    for ordered in rankings.values():
        for index, identifier in enumerate(ordered):
            totals[identifier] = totals.get(identifier, 0.0) + 1.0 / (k + index + 1)
    return sorted(totals.items(), key=lambda pair: (-pair[1], pair[0]))


class HybridRetriever:
    """Fuse dense and keyword rankings, degrading to keyword on failure."""

    def __init__(
        self,
        *,
        vector: VectorRetriever,
        keyword: Bm25Retriever,
        k: int = DEFAULT_RRF_K,
    ):
        self.vector = vector
        self.keyword = keyword
        self.k = k

    def search(self, query: str, top_k: int = 5) -> HybridResult:
        if not 1 <= top_k <= 10:
            raise ValueError("top_k must be between 1 and 10")
        candidate_k = min(top_k * 2, 10)
        try:
            dense = self.vector.search(query, top_k=candidate_k)
        except VectorUnavailable as exc:
            # A keyword failure must still propagate; only the vector path degrades.
            return HybridResult(
                hits=tuple(self.keyword.search(query, top_k=top_k)),
                strategy=RetrievalStrategy.HYBRID,
                degraded=True,
                degraded_reason=f"vector unavailable: {exc}",
            )

        sparse = self.keyword.search(query, top_k=candidate_k)
        dense_by_id = {hit.chunk_id: hit for hit in dense}
        sparse_by_id = {hit.chunk_id: hit for hit in sparse}

        fused = rrf_fuse(
            {
                "dense": [hit.chunk_id for hit in dense],
                "keyword": [hit.chunk_id for hit in sparse],
            },
            k=self.k,
        )

        hits: list[RetrievedChunk] = []
        for chunk_id, score in fused[:top_k]:
            source = sparse_by_id.get(chunk_id) or dense_by_id.get(chunk_id)
            if source is None:
                continue
            hits.append(source.model_copy(update={"score": score}))
        return HybridResult(
            hits=tuple(hits), strategy=RetrievalStrategy.HYBRID, degraded=False,
        )


class RetrieverRegistry:
    """Builds available strategies once and answers queries against them."""

    def __init__(
        self,
        *,
        chunks: Sequence[Mapping[str, Any]],
        storage_path,
        embedder: Embedder | None = None,
        keyword: Bm25Retriever | None = None,
    ):
        self.chunks = list(chunks)
        self.keyword = keyword or Bm25Retriever(self.chunks)
        self._vector: VectorRetriever | None = None
        self._vector_error: str | None = None
        try:
            self._vector = VectorRetriever(
                self.chunks, storage_path=storage_path, embedder=embedder,
            )
        except Exception as exc:  # noqa: BLE001 - registry must never fail to build
            # The registry is the last line of defence: if the vector stack is
            # broken in any way, callers still get keyword retrieval rather than
            # an exception. The reason is kept so the UI can show it.
            self._vector = None
            self._vector_error = f"{type(exc).__name__}: {exc}"

    def available(self) -> set[str]:
        strategies = {RetrievalStrategy.BM25.value}
        if self._vector is not None:
            strategies.add(RetrievalStrategy.VECTOR.value)
            strategies.add(RetrievalStrategy.HYBRID.value)
        return strategies

    def close(self) -> None:
        """Release Qdrant Local's exclusive storage lock when present."""
        if self._vector is not None:
            self._vector.close()

    def search(
        self, query: str, top_k: int = 5, *, strategy: str = RetrievalStrategy.HYBRID,
    ) -> HybridResult:
        try:
            selected = RetrievalStrategy(strategy)
        except ValueError as exc:
            raise ValueError(f"unknown strategy: {strategy}") from exc

        if selected is RetrievalStrategy.BM25:
            return HybridResult(
                hits=tuple(self.keyword.search(query, top_k=top_k)),
                strategy=selected,
            )

        if self._vector is None:
            return HybridResult(
                hits=tuple(self.keyword.search(query, top_k=top_k)),
                strategy=selected,
                degraded=True,
                degraded_reason=f"vector index unavailable: {self._vector_error}",
            )

        if selected is RetrievalStrategy.VECTOR:
            try:
                hits = self._vector.search(query, top_k=top_k)
            except VectorUnavailable as exc:
                return HybridResult(
                    hits=tuple(self.keyword.search(query, top_k=top_k)),
                    strategy=selected,
                    degraded=True,
                    degraded_reason=f"vector unavailable: {exc}",
                )
            return HybridResult(hits=tuple(hits), strategy=selected)

        return HybridRetriever(vector=self._vector, keyword=self.keyword).search(
            query, top_k=top_k,
        )
