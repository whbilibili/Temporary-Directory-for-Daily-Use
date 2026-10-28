"""Strict domain contracts shared by ingestion, retrieval, tools, and API layers."""

from datetime import datetime
from enum import StrEnum
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

DEFAULT_KNOWLEDGE_BASE_ID = "nocodb-official-docs"
KnowledgeBaseId = Literal["nocodb-official-docs"]


class RetrievalStrategy(StrEnum):
    BM25 = "bm25"
    VECTOR = "vector"
    HYBRID = "hybrid"


class RecallRequest(BaseModel):
    """Validated input for the future knowledge_recall tool."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    knowledge_base_id: KnowledgeBaseId = DEFAULT_KNOWLEDGE_BASE_ID
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=5, ge=1, le=10)
    strategy: RetrievalStrategy = Field(default=RetrievalStrategy.HYBRID, strict=False)

    @field_validator("query")
    @classmethod
    def normalize_query(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("query must contain non-whitespace text")
        return normalized


class SourceMetadata(BaseModel):
    """Minimum provenance required for every indexed NocoDB document."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    document_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_-]+$")
    source_url: HttpUrl = Field(strict=False)
    title: str = Field(min_length=1, max_length=500)
    heading_path: list[str] = Field(min_length=1, max_length=20)
    content_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    fetched_at: datetime
    lang: Literal["en"] = "en"

    @field_validator("source_url")
    @classmethod
    def require_official_docs_url(cls, value: HttpUrl) -> HttpUrl:
        parsed = urlsplit(str(value))
        if parsed.scheme != "https" or parsed.hostname != "nocodb.com":
            raise ValueError("source_url must use the official NocoDB HTTPS host")
        if not parsed.path.startswith("/docs/"):
            raise ValueError("source_url must point to a NocoDB documentation page")
        return value

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("title must contain non-whitespace text")
        return normalized

    @field_validator("heading_path")
    @classmethod
    def validate_heading_path(cls, value: list[str]) -> list[str]:
        normalized = [" ".join(item.split()) for item in value]
        if any(not item for item in normalized):
            raise ValueError("heading_path entries must not be blank")
        return normalized

    @field_validator("fetched_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("fetched_at must be timezone-aware")
        return value


class RetrievalHit(BaseModel):
    """One safe, traceable retrieval result."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    chunk_id: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9_-]+$")
    score: float = Field(allow_inf_nan=False)
    text: str = Field(min_length=1, max_length=20_000)
    source: SourceMetadata


class RagStatus(BaseModel):
    """Transport-neutral shape for the future /api/rag/status endpoint."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    configured: bool
    corpus_version: str | None = None
    strategies: tuple[RetrievalStrategy, ...]
