"""Side-effect-free configuration for local RAG infrastructure."""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .models import DEFAULT_KNOWLEDGE_BASE_ID, RetrievalStrategy

DEFAULT_RUNTIME_DIR = Path(__file__).resolve().parents[3] / ".runtime" / "rag"


class RagSettings(BaseModel):
    """Local-only defaults. Loading settings never creates directories or calls a network."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    enabled: bool = False
    knowledge_base_id: Literal["nocodb-official-docs"] = DEFAULT_KNOWLEDGE_BASE_ID
    runtime_dir: Path = DEFAULT_RUNTIME_DIR
    default_strategy: RetrievalStrategy = RetrievalStrategy.HYBRID
    default_top_k: int = Field(default=5, ge=1, le=10)

    @property
    def snapshots_dir(self) -> Path:
        return self.runtime_dir / "snapshots"

    @property
    def indexes_dir(self) -> Path:
        return self.runtime_dir / "indexes"

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "RagSettings":
        values = os.environ if environ is None else environ
        enabled = _parse_bool(values.get("RAG_ENABLED", "false"))
        runtime_dir = Path(values.get("RAG_RUNTIME_DIR", str(DEFAULT_RUNTIME_DIR))).expanduser()
        strategy = RetrievalStrategy(values.get("RAG_DEFAULT_STRATEGY", "hybrid"))
        top_k = _parse_top_k(values.get("RAG_DEFAULT_TOP_K", "5"))
        knowledge_base_id = values.get("RAG_KNOWLEDGE_BASE_ID", DEFAULT_KNOWLEDGE_BASE_ID)
        return cls(
            enabled=enabled,
            knowledge_base_id=knowledge_base_id,
            runtime_dir=runtime_dir,
            default_strategy=strategy,
            default_top_k=top_k,
        )


def _parse_bool(value: str) -> bool:
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError("RAG_ENABLED must be a boolean value")


def _parse_top_k(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise ValueError("RAG_DEFAULT_TOP_K must be an integer") from exc
    if not 1 <= parsed <= 10:
        raise ValueError("RAG_DEFAULT_TOP_K must be between 1 and 10")
    return parsed
