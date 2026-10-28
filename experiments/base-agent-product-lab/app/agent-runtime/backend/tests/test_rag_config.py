from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from agent_server.rag.config import DEFAULT_KNOWLEDGE_BASE_ID, RagSettings
from agent_server.rag.models import RecallRequest, RetrievalStrategy, SourceMetadata


def test_settings_are_disabled_and_side_effect_free_by_default(tmp_path: Path):
    runtime_dir = tmp_path / "rag-runtime"

    settings = RagSettings.from_env({"RAG_RUNTIME_DIR": str(runtime_dir)})

    assert settings.enabled is False
    assert settings.knowledge_base_id == DEFAULT_KNOWLEDGE_BASE_ID
    assert settings.default_strategy is RetrievalStrategy.HYBRID
    assert settings.default_top_k == 5
    assert settings.runtime_dir == runtime_dir
    assert settings.snapshots_dir == runtime_dir / "snapshots"
    assert settings.indexes_dir == runtime_dir / "indexes"
    assert not runtime_dir.exists()


def test_settings_parse_explicit_local_configuration(tmp_path: Path):
    settings = RagSettings.from_env(
        {
            "RAG_ENABLED": "true",
            "RAG_RUNTIME_DIR": str(tmp_path),
            "RAG_DEFAULT_STRATEGY": "bm25",
            "RAG_DEFAULT_TOP_K": "3",
            "RAG_KNOWLEDGE_BASE_ID": DEFAULT_KNOWLEDGE_BASE_ID,
        }
    )

    assert settings.enabled is True
    assert settings.default_strategy is RetrievalStrategy.BM25
    assert settings.default_top_k == 3


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("RAG_ENABLED", "sometimes"),
        ("RAG_DEFAULT_TOP_K", "0"),
        ("RAG_DEFAULT_TOP_K", "11"),
        ("RAG_DEFAULT_TOP_K", "five"),
        ("RAG_DEFAULT_STRATEGY", "semantic-magic"),
        ("RAG_KNOWLEDGE_BASE_ID", "another-tenant"),
    ],
)
def test_settings_reject_invalid_environment_values(key: str, value: str):
    with pytest.raises((ValueError, ValidationError)):
        RagSettings.from_env({key: value})


def test_recall_request_normalizes_query_and_rejects_extra_fields():
    request = RecallRequest(
        knowledge_base_id=DEFAULT_KNOWLEDGE_BASE_ID,
        query="  How do I create a linked record?  ",
        top_k=4,
        strategy=RetrievalStrategy.HYBRID,
    )

    assert request.query == "How do I create a linked record?"

    with pytest.raises(ValidationError):
        RecallRequest.model_validate(
            {
                "knowledge_base_id": DEFAULT_KNOWLEDGE_BASE_ID,
                "query": "linked record",
                "top_k": 4,
                "strategy": "hybrid",
                "url": "https://attacker.example/",
            }
        )


@pytest.mark.parametrize(
    "payload",
    [
        {"knowledge_base_id": "other-kb", "query": "linked record"},
        {"knowledge_base_id": DEFAULT_KNOWLEDGE_BASE_ID, "query": "   "},
        {"knowledge_base_id": DEFAULT_KNOWLEDGE_BASE_ID, "query": "x" * 501},
        {"knowledge_base_id": DEFAULT_KNOWLEDGE_BASE_ID, "query": "linked", "top_k": 0},
        {"knowledge_base_id": DEFAULT_KNOWLEDGE_BASE_ID, "query": "linked", "top_k": 11},
        {"knowledge_base_id": DEFAULT_KNOWLEDGE_BASE_ID, "query": "linked", "top_k": "5"},
        {
            "knowledge_base_id": DEFAULT_KNOWLEDGE_BASE_ID,
            "query": "linked",
            "strategy": "unknown",
        },
    ],
)
def test_recall_request_rejects_invalid_contract(payload: dict):
    with pytest.raises(ValidationError):
        RecallRequest.model_validate(payload)


def test_source_metadata_accepts_only_traceable_official_docs():
    metadata = SourceMetadata(
        document_id="doc_123",
        source_url="https://nocodb.com/docs/product-docs/fields/field-types/links-based/links",
        title="Links",
        heading_path=["Fields", "Links"],
        content_hash="a" * 64,
        fetched_at=datetime(2026, 10, 13, tzinfo=UTC),
        lang="en",
    )

    assert str(metadata.source_url).startswith("https://nocodb.com/docs/")


@pytest.mark.parametrize(
    ("source_url", "content_hash", "fetched_at"),
    [
        ("https://example.com/docs/page", "a" * 64, datetime(2026, 10, 13, tzinfo=UTC)),
        ("http://nocodb.com/docs/page", "a" * 64, datetime(2026, 10, 13, tzinfo=UTC)),
        ("https://nocodb.com/pricing", "a" * 64, datetime(2026, 10, 13, tzinfo=UTC)),
        ("https://nocodb.com/docs/page", "not-a-sha256", datetime(2026, 10, 13, tzinfo=UTC)),
        ("https://nocodb.com/docs/page", "a" * 64, datetime(2026, 10, 13)),
    ],
)
def test_source_metadata_rejects_untrusted_or_untraceable_source(
    source_url: str, content_hash: str, fetched_at: datetime
):
    with pytest.raises(ValidationError):
        SourceMetadata(
            document_id="doc_123",
            source_url=source_url,
            title="Page",
            heading_path=["Page"],
            content_hash=content_hash,
            fetched_at=fetched_at,
            lang="en",
        )
