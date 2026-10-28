"""Vector retrieval over a local Qdrant collection.

Design constraints:
  * FastEmbed is the production default; tests inject a deterministic embedder
    so the offline path stays reproducible without downloading model weights.
  * Collection name embeds the embedding model, because vectors from different
    models are not comparable and mixing them would corrupt recall silently.
  * Scores are cosine relevance, not probabilities. See the contract note.
  * Any embedding failure surfaces as ``VectorUnavailable`` so the hybrid layer
    can degrade to BM25 instead of raising at the user.
"""

from __future__ import annotations

import math
import re
import uuid
from collections.abc import Mapping, Sequence
from hashlib import sha256
from pathlib import Path
from typing import Any, Protocol

from .bm25 import RetrievedChunk, compute_corpus_version, load_chunks

EMBEDDING_MODEL_NAME = "deterministic-hash-v1"
DEFAULT_FASTEMBED_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
VECTOR_SIZE = 256

# A fixed namespace so point ids are stable across rebuilds.
_NAMESPACE = uuid.UUID("6f6b2d3e-0a1c-4f52-9b7a-1c2d3e4f5a6b")


class VectorUnavailable(RuntimeError):
    """Raised when the vector path cannot serve a query. Callers degrade."""


class Embedder(Protocol):
    name: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        ...


def collection_name_for(model_name: str, dimensions: int) -> str:
    """Bind a collection to both model identity and vector width."""
    normalized = re.sub(r"[^A-Za-z0-9_-]+", "-", model_name).strip("-").lower()
    if not normalized:
        raise ValueError("embedder name must contain a collection-safe character")
    identity = sha256(model_name.encode()).hexdigest()[:8]
    return f"nocodb_official_docs__{normalized[:80]}__d{dimensions}__{identity}"


COLLECTION_NAME = collection_name_for(EMBEDDING_MODEL_NAME, VECTOR_SIZE)


class DeterministicEmbedder:
    """Hash-based embedder for tests and offline fixtures.

    It is not a semantic model and must never be presented as one. It exists so
    the retrieval plumbing can be exercised without downloading weights; the
    cross-language question it answers is therefore *not* answered by it.
    """

    name = EMBEDDING_MODEL_NAME

    def __init__(self, dimensions: int = VECTOR_SIZE):
        if dimensions < 8:
            raise ValueError("dimensions must be at least 8")
        self.dimensions = dimensions

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            raise ValueError("embed requires at least one text")
        vectors: list[list[float]] = []
        for text in texts:
            if not str(text).strip():
                raise ValueError("cannot embed blank text")
            vectors.append(_hash_vector(str(text), self.dimensions))
        return vectors


class FastEmbedEmbedder:
    """Small adapter around FastEmbed's multilingual dense model.

    Constructing the real model may download weights on first use. Callers that
    require an offline-only startup can pass ``local_files_only=True``; any
    missing dependency, model, or inference failure becomes ``VectorUnavailable``
    so the registry can fall back to BM25.
    """

    def __init__(
        self,
        model_name: str = DEFAULT_FASTEMBED_MODEL,
        *,
        cache_dir: Path | None = None,
        local_files_only: bool = False,
        model: Any | None = None,
    ):
        self.name = model_name
        if model is not None:
            self._model = model
            return
        try:
            from fastembed import TextEmbedding

            self._model = TextEmbedding(
                model_name=model_name,
                cache_dir=str(cache_dir) if cache_dir is not None else None,
                local_files_only=local_files_only,
            )
        except Exception as exc:
            raise VectorUnavailable(
                f"FastEmbed model unavailable: {type(exc).__name__}"
            ) from exc

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        materialised = [str(text) for text in texts]
        if not materialised:
            raise ValueError("embed requires at least one text")
        if any(not text.strip() for text in materialised):
            raise ValueError("cannot embed blank text")
        try:
            vectors = self._model.embed(materialised)
            return [[float(value) for value in vector] for vector in vectors]
        except VectorUnavailable:
            raise
        except Exception as exc:
            raise VectorUnavailable(
                f"FastEmbed inference failed: {type(exc).__name__}"
            ) from exc


def _hash_vector(text: str, dimensions: int) -> list[float]:
    """Project a text hash into a unit vector. Deterministic, not semantic."""
    seed = sha256(text.strip().lower().encode()).digest()
    expanded = bytearray()
    counter = 0
    while len(expanded) < dimensions:
        expanded.extend(sha256(seed + counter.to_bytes(2, "big")).digest())
        counter += 1
    values = [
        (expanded[index] / 255.0) * 2.0 - 1.0 for index in range(dimensions)
    ]
    norm = math.sqrt(sum(value * value for value in values)) or 1.0
    return [value / norm for value in values]


def _point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(_NAMESPACE, chunk_id))


class VectorRetriever:
    """Dense retrieval backed by Qdrant's local (on-disk) mode."""

    def __init__(
        self,
        chunks: Sequence[Mapping[str, Any]],
        *,
        storage_path: Path,
        embedder: Embedder | None = None,
        collection_name: str | None = None,
    ):
        materialised = [dict(chunk) for chunk in chunks]
        if not materialised:
            raise ValueError("cannot build a vector index from zero chunks")
        self.embedder = embedder or FastEmbedEmbedder(
            cache_dir=Path(storage_path).parent / "models",
        )
        self._dimensions = self.embedder_dim()
        self.collection_name = collection_name or collection_name_for(
            self.embedder.name, self._dimensions,
        )
        self.corpus_version = compute_corpus_version(materialised)
        self._chunks = {str(chunk["chunk_id"]): chunk for chunk in materialised}

        try:
            from qdrant_client import QdrantClient
            from qdrant_client.http import models
        except ImportError as exc:  # pragma: no cover - dependency is declared
            raise VectorUnavailable("qdrant-client is not installed") from exc

        self._client = QdrantClient(path=str(storage_path))
        self._models = models
        try:
            self._ensure_collection()
            self._index(materialised)
        except VectorUnavailable:
            self.close()
            raise
        except Exception as exc:
            self.close()
            raise VectorUnavailable(
                f"vector index setup failed: {type(exc).__name__}"
            ) from exc
        self.degraded = False

    @classmethod
    def open(
        cls,
        *,
        storage_path: Path,
        chunks: Sequence[Mapping[str, Any]],
        embedder: Embedder | None = None,
    ) -> VectorRetriever:
        """Reopen an existing on-disk collection.

        Qdrant's local mode takes an exclusive lock on the storage directory, so
        a second client on the same path raises. Callers holding an older
        instance must close it first; ``close`` exists for that reason.
        """
        return cls(chunks, storage_path=storage_path, embedder=embedder)

    def close(self) -> None:
        """Release the storage lock so the collection can be reopened."""
        close = getattr(self._client, "close", None)
        if callable(close):
            close()

    # ── construction ────────────────────────────────────────────────────

    def _ensure_collection(self) -> None:
        models = self._models
        if not self._client.collection_exists(self.collection_name):
            self._client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=self._dimensions, distance=models.Distance.COSINE,
                ),
            )
            return

        vectors = self._client.get_collection(self.collection_name).config.params.vectors
        existing_size = getattr(vectors, "size", None)
        if existing_size != self._dimensions:
            raise VectorUnavailable(
                "existing collection vector size does not match the embedding model"
            )

    def embedder_dim(self) -> int:
        """Probe the embedding width, converting any failure to the typed error.

        This runs during construction, before _index's guard, so without the
        wrapper a broken embedder would raise a raw RuntimeError and bypass the
        degradation contract entirely.
        """
        try:
            probe = self.embedder.embed(["dimension probe"])
        except VectorUnavailable:
            raise
        except Exception as exc:
            raise VectorUnavailable(
                f"embedding probe failed: {type(exc).__name__}: {exc}"
            ) from exc
        if len(probe) != 1 or not probe[0]:
            raise VectorUnavailable("embedding probe returned no vector")
        return len(probe[0])

    def _index(self, chunks: Sequence[Mapping[str, Any]]) -> None:
        try:
            texts = [str(chunk["text"]) for chunk in chunks]
            vectors = self.embedder.embed(texts)
        except VectorUnavailable:
            raise
        except Exception as exc:
            raise VectorUnavailable(f"embedding failed: {type(exc).__name__}") from exc

        points = [
            self._models.PointStruct(
                id=_point_id(str(chunk["chunk_id"])),
                vector=vector,
                payload=dict(chunk),
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        self._delete_stale_points({str(point.id) for point in points})
        self._client.upsert(collection_name=self.collection_name, points=points)

    def _delete_stale_points(self, expected_ids: set[str]) -> None:
        """Make the persistent collection exactly match the current corpus."""
        existing_ids: set[str] = set()
        offset = None
        while True:
            records, offset = self._client.scroll(
                collection_name=self.collection_name,
                limit=256,
                offset=offset,
                with_payload=False,
                with_vectors=False,
            )
            existing_ids.update(str(record.id) for record in records)
            if offset is None:
                break
        stale_ids = sorted(existing_ids - expected_ids)
        if stale_ids:
            self._client.delete(
                collection_name=self.collection_name,
                points_selector=self._models.PointIdsList(points=stale_ids),
                wait=True,
            )

    # ── querying ────────────────────────────────────────────────────────

    @property
    def point_count(self) -> int:
        return int(self._client.count(
            collection_name=self.collection_name, exact=True,
        ).count)

    def search(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        """Rank by cosine similarity. Empty list means no match."""
        normalized = " ".join(query.split())
        if not normalized:
            return []
        if not 1 <= top_k <= 10:
            raise ValueError("top_k must be between 1 and 10")
        try:
            vectors = self.embedder.embed([normalized])
        except Exception as exc:
            raise VectorUnavailable(f"query embedding failed: {type(exc).__name__}") from exc

        try:
            results = self._client.query_points(
                collection_name=self.collection_name,
                query=vectors[0],
                limit=top_k,
                with_payload=True,
            ).points
        except Exception as exc:
            raise VectorUnavailable(f"vector search failed: {type(exc).__name__}") from exc

        hits: list[RetrievedChunk] = []
        for point in results:
            payload = point.payload or {}
            chunk_id = str(payload.get("chunk_id", ""))
            if chunk_id not in self._chunks:
                continue
            hits.append(_to_hit(self._chunks[chunk_id], float(point.score)))
        return hits


def _to_hit(chunk: Mapping[str, Any], score: float) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=str(chunk["chunk_id"]),
        document_id=str(chunk["document_id"]),
        source_url=str(chunk["source_url"]),
        title=str(chunk["title"]),
        heading_path=tuple(str(item) for item in chunk["heading_path"]),
        content_hash=str(chunk["content_hash"]),
        fetched_at=str(chunk["fetched_at"]),
        lang=str(chunk["lang"]),
        text=str(chunk["text"]),
        score=score,
    )


def build_vector_retriever(
    chunks_path: Path,
    storage_path: Path,
    *,
    embedder: Embedder | None = None,
) -> VectorRetriever:
    """Convenience constructor used by later tasks."""
    return VectorRetriever(
        load_chunks(chunks_path), storage_path=storage_path, embedder=embedder,
    )
