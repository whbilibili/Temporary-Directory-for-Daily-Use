"""Citation validation and refusal wording for the bounded agentic RAG graph.

A citation is only real if it points at a chunk that was actually retrieved
during this turn. Anything the model invents is dropped; when nothing real
remains, the caller must refuse rather than answer. Refusal wording is fixed
here so tone rules (Chinese, actionable suggestion, never "作为 AI") cannot
be quietly rewritten per call site.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from .models import RetrievalHit

EXCERPT_LENGTH = 120

RefusalReason = Literal["no_hits", "no_valid_citations", "generation_unavailable"]
REFUSAL_REASONS: tuple[RefusalReason, ...] = (
    "no_hits",
    "no_valid_citations",
    "generation_unavailable",
)

_REFUSAL_TEXTS: dict[RefusalReason, str] = {
    "no_hits": (
        "未在 NocoDB 官方文档知识库中检索到与这个问题相关的内容，为避免误导不作猜测。"
        "建议：换用更具体的功能名称（例如「关联字段」「视图」「筛选」）重新提问，"
        "或直接查阅官方文档 https://nocodb.com/docs/ 。"
    ),
    "no_valid_citations": (
        "检索到的内容不足以支撑可靠回答，为避免误导不作结论。"
        "建议：缩小问题范围、补充你使用的具体功能或界面位置后重试，"
        "或在官方文档 https://nocodb.com/docs/ 中按目录查找对应章节。"
    ),
    "generation_unavailable": (
        "生成服务暂时不可用，这里不作结论性回答，仅列出检索到的官方文档来源供你核对。"
        "建议：根据下方引用查阅原文，或前往官方文档 https://nocodb.com/docs/ 按目录查找，"
        "也可以稍后重新提问。"
    ),
}


class Citation(BaseModel):
    """One traceable citation resolved from a real retrieval hit."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    chunk_id: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9_-]+$")
    source_url: HttpUrl = Field(strict=False)
    title: str = Field(min_length=1, max_length=500)
    heading_path: tuple[str, ...] = Field(min_length=1, max_length=20)
    excerpt: str = Field(min_length=1, max_length=EXCERPT_LENGTH)


class CitationValidation(BaseModel):
    """Outcome of intersecting model-claimed citations with real hits."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    citations: tuple[Citation, ...] = ()
    dropped: tuple[str, ...] = ()


def citation_from_hit(hit: RetrievalHit) -> Citation:
    """Project a real hit into the safe citation shape shown to users."""
    return Citation(
        chunk_id=hit.chunk_id,
        source_url=hit.source.source_url,
        title=hit.source.title,
        heading_path=tuple(hit.source.heading_path),
        excerpt=hit.text[:EXCERPT_LENGTH],
    )


def validate_citations(
    candidate_ids: Iterable[str],
    hits: Sequence[RetrievalHit],
) -> CitationValidation:
    """Keep only citations that belong to this turn's real hit set.

    Order follows the model's claim order, deduplicated; unknown or
    duplicated IDs are reported in ``dropped`` so callers can audit how
    much the model fabricated.
    """
    by_id = {hit.chunk_id: hit for hit in hits}
    citations: list[Citation] = []
    dropped: list[str] = []
    seen: set[str] = set()
    for chunk_id in candidate_ids:
        if chunk_id in seen:
            continue
        seen.add(chunk_id)
        hit = by_id.get(chunk_id)
        if hit is None:
            dropped.append(chunk_id)
        else:
            citations.append(citation_from_hit(hit))
    return CitationValidation(citations=tuple(citations), dropped=tuple(dropped))


def build_refusal(reason: RefusalReason) -> str:
    """Fixed refusal wording; see module docstring for the tone contract."""
    try:
        return _REFUSAL_TEXTS[reason]
    except KeyError:
        raise ValueError(f"unknown refusal reason: {reason!r}") from None


__all__ = [
    "EXCERPT_LENGTH",
    "REFUSAL_REASONS",
    "Citation",
    "CitationValidation",
    "RefusalReason",
    "build_refusal",
    "citation_from_hit",
    "validate_citations",
]
