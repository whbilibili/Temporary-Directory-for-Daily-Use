"""BM25 keyword baseline over the English NocoDB corpus.

Why this shape:
  * Latin tokens come from words; CJK falls through to character bigrams, so a
    single code path serves both without a segmentation dependency.
  * The index is built once at construction. Rebuilding per query was measured
    16x slower in the external reference, and would make index sweeps unusable.
  * Term expansion is opt-in. Leaving it off by default keeps the cross-language
    baseline measurable (PRD 4.1): a Chinese query against English chunks must
    visibly score zero rather than being silently rescued.

Scores are BM25 relevance values used only to order hits within this strategy.
They are not probabilities and must not be shown to users as confidence.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from hashlib import sha256
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .models import RetrievalHit, SourceMetadata

MAX_QUERY_LENGTH = 500
DEFAULT_TERMS_FILE = Path(__file__).resolve().parent / "terms.json"
LATIN_TOKEN = re.compile(r"[a-z0-9]+(?:[-_'][a-z0-9]+)*")
CJK_RUN = re.compile(r"[㐀-鿿぀-ヿ가-힯]+")

REQUIRED_CHUNK_FIELDS = frozenset({
    "chunk_id", "document_id", "source_url", "title", "heading_path",
    "content_hash", "fetched_at", "lang", "text",
})


class RetrievedChunk(BaseModel):
    """One hit. Carries everything needed to render a traceable citation."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    chunk_id: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9_-]+$")
    document_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    source_url: str = Field(min_length=1, max_length=2048)
    title: str = Field(min_length=1, max_length=500)
    heading_path: tuple[str, ...]
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    fetched_at: str
    lang: str
    text: str = Field(min_length=1, max_length=20_000)
    score: float = Field(allow_inf_nan=False)

    def to_retrieval_hit(self) -> RetrievalHit:
        return RetrievalHit(
            chunk_id=self.chunk_id,
            score=self.score,
            text=self.text,
            source=SourceMetadata(
                document_id=self.document_id,
                source_url=self.source_url,
                title=self.title,
                heading_path=list(self.heading_path),
                content_hash=self.content_hash,
                fetched_at=_parse_timestamp(self.fetched_at),
                lang="en",
            ),
        )


class TermMap:
    """Chinese surface form to English corpus terms. Additive, never replacing."""

    def __init__(self, mapping: Mapping[str, Sequence[str]] | None = None):
        self._mapping: dict[str, tuple[str, ...]] = {
            key: tuple(value)
            for key, value in (mapping or {}).items()
            if key and value and all(isinstance(item, str) and item for item in value)
        }

    def __len__(self) -> int:
        return len(self._mapping)

    def expand(self, query: str) -> list[str]:
        """Return English terms for any known Chinese phrase found in the query."""
        found: list[str] = []
        for phrase, targets in self._mapping.items():
            if phrase in query:
                found.extend(targets)
        return found


def load_term_map(path: Path | None = None) -> TermMap | None:
    """Load the shipped term file. Returns None when absent, never raises."""
    target = Path(path) if path is not None else DEFAULT_TERMS_FILE
    if not target.is_file():
        return None
    payload = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise TypeError("term file must be a JSON object")
    return TermMap(payload)


def bigrams(text: str) -> list[str]:
    """Overlapping character pairs. Whitespace is removed first."""
    compact = "".join(text.split())
    if len(compact) < 2:
        return [compact] if compact else []
    return [compact[index:index + 2] for index in range(len(compact) - 1)]


def tokenize(text: str) -> list[str]:
    """Latin words plus bigrams from contiguous CJK runs, lowercased.

    Punctuation and Latin text delimit CJK runs, so tokens never bridge an
    unrelated boundary. Single CJK characters are ignored because they are too
    noisy for this baseline and are not bigrams.
    """
    lowered = text.lower()
    tokens = LATIN_TOKEN.findall(lowered)
    for run in CJK_RUN.findall(lowered):
        if len(run) >= 2:
            tokens.extend(bigrams(run))
    return tokens


def chunk_bigrams(chunk: Mapping[str, Any]) -> list[str]:
    """Index the body together with its heading path.

    RAG-003 prepends the heading path to the text, but indexing it separately as
    well keeps heading terms available when that text is later re-cut.
    """
    tokens = tokenize(str(chunk.get("text", "")))
    for heading in chunk.get("heading_path") or ():
        tokens.extend(tokenize(str(heading)))
    return tokens


def compute_corpus_version(chunks: Sequence[Mapping[str, Any]]) -> str:
    """Cache key derived from chunk identity and length, in sorted order."""
    digest = sha256()
    for chunk in sorted(str(c.get("chunk_id", "")) for c in chunks):
        digest.update(chunk.encode())
        digest.update(b"\x1f")
    digest.update(str(len(chunks)).encode())
    return digest.hexdigest()[:16]


def load_chunks(path: Path) -> list[dict[str, Any]]:
    """Read a chunks.jsonl produced by RAG-003, validating required fields."""
    rows: list[dict[str, Any]] = []
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"line {number} is not valid JSON") from exc
        if not isinstance(row, dict):
            raise TypeError(f"line {number} is not a JSON object")
        missing = REQUIRED_CHUNK_FIELDS - set(row)
        if missing:
            raise ValueError(f"line {number} is missing fields: {sorted(missing)}")
        rows.append(row)
    if not rows:
        raise ValueError("chunk dataset is empty")
    return rows


class Bm25Retriever:
    """Keyword baseline. Construction builds the index once; queries only score."""

    def __init__(
        self,
        chunks: Iterable[Mapping[str, Any]],
        *,
        term_map: TermMap | None = None,
    ):
        materialised = [dict(chunk) for chunk in chunks]
        if not materialised:
            raise ValueError("cannot build an index from zero chunks")

        from rank_bm25 import BM25Plus

        self.term_map = term_map
        self.corpus_version = compute_corpus_version(materialised)
        self._chunks = materialised
        self._corpus_tokens = [chunk_bigrams(chunk) for chunk in materialised]
        # BM25Plus, not BM25Okapi: Okapi's IDF goes negative when a term
        # appears in most documents, which on a small corpus silently zeroes
        # the only matching chunk. Measured locally with two documents where
        # one matches, Okapi returned [0.0, 0.0] and Plus returned [2.197, 4.262].
        self._bm25 = BM25Plus(self._corpus_tokens)

    def expanded_terms(self, query: str) -> list[str]:
        """Which English terms a query would gain. Empty when the map is off."""
        if self.term_map is None:
            return []
        return self.term_map.expand(query)

    def search(self, query: str, top_k: int = 5) -> list[RetrievedChunk]:
        """Rank chunks. An empty list means no match, which callers must handle."""
        normalized = " ".join(query.split())
        if not normalized:
            return []
        if len(normalized) > MAX_QUERY_LENGTH:
            raise ValueError(f"query must be at most {MAX_QUERY_LENGTH} characters")
        if not 1 <= top_k <= 10:
            raise ValueError("top_k must be between 1 and 10")

        tokens = tokenize(normalized)
        # extend() over a generator of lists would nest them; flatten instead.
        for term in self.expanded_terms(normalized):
            tokens.extend(tokenize(term))
        tokens = [token for token in tokens if token]
        if not tokens:
            return []

        scores = self._bm25.get_scores(tokens)
        ranked = sorted(
            ((index, float(score)) for index, score in enumerate(scores) if score > 0.0),
            key=lambda pair: (-pair[1], pair[0]),
        )
        if not ranked:
            return []

        hits: list[RetrievedChunk] = []
        for index, score in ranked[:top_k]:
            chunk = self._chunks[index]
            hits.append(RetrievedChunk(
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
            ))
        return hits


def _parse_timestamp(value: str):
    from datetime import datetime

    return datetime.fromisoformat(value)
