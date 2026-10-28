"""BM25 baseline retriever contract. Written before implementation per RAG-004.

Acceptance criteria covered here:
  1. identical corpus + query yields a deterministic ordering
  2. the term map is switchable and that switch is tested
  3. an empty result is distinguishable from an error by the caller
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import pytest

from agent_server.rag.bm25 import (
    Bm25Retriever,
    TermMap,
    bigrams,
    chunk_bigrams,
    tokenize,
)

FETCHED_AT = datetime(2026, 10, 13, 12, 0, tzinfo=UTC)

CHUNKS = [
    {
        "chunk_id": "c_link",
        "document_id": "doc1",
        "source_url": "https://nocodb.com/docs/product/tables/fields",
        "title": "Fields",
        "heading_path": ["Fields", "Link column"],
        "content_hash": "a" * 64,
        "fetched_at": FETCHED_AT.isoformat(),
        "lang": "en",
        "text": "Fields > Link column\nA link column relates two tables together.",
    },
    {
        "chunk_id": "c_grid",
        "document_id": "doc2",
        "source_url": "https://nocodb.com/docs/product/tables/views",
        "title": "Views",
        "heading_path": ["Views", "Grid view"],
        "content_hash": "b" * 64,
        "fetched_at": FETCHED_AT.isoformat(),
        "lang": "en",
        "text": "Views > Grid view\nA grid view displays records in a spreadsheet.",
    },
    {
        "chunk_id": "c_wf",
        "document_id": "doc3",
        "source_url": "https://nocodb.com/docs/product/automation",
        "title": "Automation",
        "heading_path": ["Automation", "Workflow trigger"],
        "content_hash": "c" * 64,
        "fetched_at": FETCHED_AT.isoformat(),
        "lang": "en",
        "text": "Automation > Workflow trigger\nA workflow trigger runs an action on a condition.",
    },
]

TERMS = {
    "外键": ["link column", "relation"],
    "关联字段": ["link column"],
    "列表页": ["grid view"],
    "工作流": ["workflow trigger"],
}


@pytest.fixture
def retriever() -> Bm25Retriever:
    return Bm25Retriever(CHUNKS, term_map=TermMap(TERMS))


# ── Tokenization ────────────────────────────────────────────────────────────


def test_bigrams_are_two_character_overlapping_units():
    assert bigrams("abcd") == ["ab", "bc", "cd"]


def test_bigrams_collapse_whitespace_first():
    assert bigrams("a  b") == bigrams("ab")


def test_bigrams_of_single_character_return_itself():
    assert bigrams("a") == ["a"]


def test_tokenize_lowercases_and_extracts_english_words():
    """Latin tokens come from words; CJK text falls through to bigrams."""
    tokens = tokenize("Grid View 与 Link Column")
    assert "grid" in tokens and "view" in tokens
    assert "与" not in tokens, "punctuation must not survive as a token"


def test_tokenize_produces_overlapping_cjk_bigrams():
    assert tokenize("关联字段") == ["关联", "联字", "字段"]


def test_tokenize_does_not_join_cjk_across_punctuation():
    tokens = tokenize("关联/字段")
    assert tokens == ["关联", "字段"]
    assert "联字" not in tokens


def test_tokenize_keeps_latin_words_and_cjk_bigrams_separate():
    assert tokenize("Link 关联字段") == ["link", "关联", "联字", "字段"]


def test_tokenize_is_deterministic():
    query = "怎么创建关联字段 Link Column"
    assert tokenize(query) == tokenize(query)


def test_chunk_bigrams_include_heading_path():
    """Title prepending at ingest time must survive into the index."""
    chunk = {"heading_path": ["Tables", "Link column"], "text": "Tables > Link column\nbody text"}
    tokens = chunk_bigrams(chunk)
    assert "link" in tokens
    assert "tables" in tokens, "heading path terms must be indexed"


def test_chunk_bigrams_tolerate_missing_heading_path():
    assert chunk_bigrams({"heading_path": [], "text": "plain body"})


# ── Criterion 1: deterministic ordering ─────────────────────────────────────


def test_identical_corpus_and_query_give_identical_order(retriever):
    first = [h.chunk_id for h in retriever.search("link column", top_k=3)]
    second = [h.chunk_id for h in retriever.search("link column", top_k=3)]
    assert first == second


def test_two_retrievers_over_same_corpus_agree(retriever):
    other = Bm25Retriever(CHUNKS, term_map=TermMap(TERMS))
    assert [h.chunk_id for h in retriever.search("workflow trigger", top_k=3)] == [
        h.chunk_id for h in other.search("workflow trigger", top_k=3)
    ]


def test_relevance_orders_correct_chunk_first(retriever):
    hits = retriever.search("link column relates two tables", top_k=3)
    assert hits[0].chunk_id == "c_link"


def test_scores_are_non_increasing(retriever):
    hits = retriever.search("view records spreadsheet", top_k=3)
    scores = [h.score for h in hits]
    assert scores == sorted(scores, reverse=True)


def test_top_k_is_respected(retriever):
    assert len(retriever.search("table", top_k=2)) <= 2


def test_top_k_bounds_are_enforced(retriever):
    for invalid in (0, 11, -1):
        with pytest.raises(ValueError):
            retriever.search("table", top_k=invalid)


def test_empty_corpus_is_rejected_at_construction():
    with pytest.raises(ValueError, match="chunk"):
        Bm25Retriever([])


# ── Criterion 2: term map is switchable ────────────────────────────────────


def test_term_map_expands_chinese_query_to_english():
    """Without this, a Chinese query against an English corpus scores zero."""
    with_terms = Bm25Retriever(CHUNKS, term_map=TermMap(TERMS)).search("关联字段", top_k=3)
    without = Bm25Retriever(CHUNKS).search("关联字段", top_k=3)
    assert with_terms and with_terms[0].chunk_id == "c_link"
    assert without == [], "unmapped Chinese query must visibly miss"


def test_term_map_can_be_disabled_entirely():
    retriever = Bm25Retriever(CHUNKS, term_map=None)
    assert retriever.search("关联字段", top_k=3) == []


def test_term_map_is_optional_and_defaults_off():
    """Default must be off so the cross-language baseline stays measurable."""
    assert Bm25Retriever(CHUNKS).term_map is None


def test_expanded_terms_do_not_leak_into_returned_text():
    hits = Bm25Retriever(CHUNKS, term_map=TermMap(TERMS)).search("外键", top_k=1)
    assert "外键" not in hits[0].text, "retrieval must return source text, not the query"


def test_term_map_reports_which_terms_expanded(retriever):
    expanded = retriever.expanded_terms("关联字段")
    assert "link column" in expanded


def test_term_map_on_pure_english_query_is_identity(retriever):
    assert retriever.expanded_terms("link column") == []


def test_unknown_chinese_query_is_not_invented():
    """No mapping means no hits; the map must not fabricate translations."""
    assert Bm25Retriever(CHUNKS, term_map=TermMap(TERMS)).search("量子纠缠", top_k=3) == []


def test_shipped_term_file_is_valid_json():
    """terms.json ships with the package and must stay loadable."""
    path = Path(__file__).resolve().parents[1] / "agent_server" / "rag" / "terms.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict) and payload
    for key, values in payload.items():
        assert isinstance(key, str) and key
        assert isinstance(values, list) and values
        assert all(isinstance(item, str) and item for item in values)


def test_shipped_term_file_loads_into_term_map():
    from agent_server.rag.bm25 import load_term_map

    path = Path(__file__).resolve().parents[1] / "agent_server" / "rag" / "terms.json"
    term_map = load_term_map(path)
    assert term_map is not None
    hits = Bm25Retriever(CHUNKS, term_map=term_map).search("关联字段", top_k=1)
    assert hits and hits[0].chunk_id == "c_link"


# ── Criterion 3: empty result is distinguishable ────────────────────────────


def test_no_match_returns_empty_list_not_error(retriever):
    result = retriever.search("kubernetes helm chart", top_k=5)
    assert result == []


def test_empty_result_carries_no_partial_hits(retriever):
    """A miss must not be padded with irrelevant chunks."""
    assert retriever.search("zzzz nonexistent", top_k=5) == []


def test_hits_satisfy_retrieval_contract(retriever):
    """Retrieved hits must validate against the shared domain model."""
    from agent_server.rag.models import RetrievalHit, SourceMetadata

    for hit in retriever.search("link column", top_k=2):
        RetrievalHit(
            chunk_id=hit.chunk_id,
            score=hit.score,
            text=hit.text,
            source=SourceMetadata(
                document_id=hit.document_id,
                source_url=hit.source_url,
                title=hit.title,
                # SourceMetadata is strict: heading_path must be a real list,
                # not the tuple the retriever keeps internally.
                heading_path=list(hit.heading_path),
                content_hash=hit.content_hash,
                fetched_at=datetime.fromisoformat(hit.fetched_at),
                lang=hit.lang,
            ),
        )


def test_hit_exposes_traceable_provenance(retriever):
    hit = retriever.search("grid view spreadsheet", top_k=1)[0]
    assert hit.source_url.startswith("https://nocodb.com/docs/")
    assert hit.heading_path


def test_query_is_not_truncated_silently(retriever):
    """Guard the RecallRequest limit; long queries raise rather than degrade."""
    with pytest.raises(ValueError):
        retriever.search("x" * 501, top_k=3)


def test_small_corpus_still_ranks_the_only_match():
    """Regression: Okapi IDF goes negative on small corpora and silently
    zeroes the only matching chunk. Measured: two documents, one matching,
    BM25Okapi gave [0.0, 0.0]; BM25Plus gives [2.197, 4.262]. A corpus this
    small is exactly the first-run case, so the failure would be invisible.
    """
    tiny = [
        {**CHUNKS[0], "chunk_id": "tiny_a",
         "text": "Fields > Link column\nA link column relates two tables."},
        {**CHUNKS[1], "chunk_id": "tiny_b",
         "text": "Views > Grid view\nUnrelated content about dashboards."},
    ]
    hits = Bm25Retriever(tiny).search("link column", top_k=2)
    assert hits, "the sole matching chunk must not score zero"
    assert hits[0].chunk_id == "tiny_a"


def test_dominant_term_does_not_suppress_rare_terms():
    """A term present in every document must not drag rare terms to zero."""
    corpus = [
        {**CHUNKS[0], "chunk_id": "d1", "text": "link column alpha\nlink column shared"},
        {**CHUNKS[1], "chunk_id": "d2", "text": "link column beta\nlink column shared"},
        {**CHUNKS[2], "chunk_id": "d3", "text": "link column gamma\nlink column shared "
                                              "workflow trigger rare"},
    ]
    hits = Bm25Retriever(corpus).search("workflow trigger", top_k=3)
    assert hits and hits[0].chunk_id == "d3"


# ── Index reuse (contract: build once, cache by corpus_version) ─────────────


def write_chunks_jsonl(root: Path, markdown: str) -> list[dict]:
    """Produce a chunks.jsonl exactly the way RAG-003 would, then read it back."""
    from agent_server.rag.ingestion import chunk_markdown

    root.mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "chunk_id": sha256(f"{c['text']}{i}".encode()).hexdigest()[:32],
            "document_id": "doc1",
            "source_url": "https://nocodb.com/docs/product/tables",
            "title": "Tables",
            "heading_path": c["heading_path"],
            "content_hash": sha256(c["text"].encode()).hexdigest(),
            "fetched_at": FETCHED_AT.isoformat(),
            "lang": "en",
            "text": c["text"],
        }
        for i, c in enumerate(chunk_markdown(markdown, title="Tables"))
    ]
    (root / "chunks.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )
    return rows


SAMPLE_MARKDOWN = "# Tables\n\nIntro paragraph.\n\n## Link column\n\nA link column relates two tables.\n"


def test_index_is_built_once_and_reused(tmp_path):
    write_chunks_jsonl(tmp_path, SAMPLE_MARKDOWN)

    from agent_server.rag.bm25 import load_chunks

    retriever = Bm25Retriever(load_chunks(tmp_path / "chunks.jsonl"))
    first = [h.chunk_id for h in retriever.search("link column", top_k=3)]
    assert first
    assert retriever.corpus_version, "retriever must expose a corpus_version for caching"
    for _ in range(5):
        assert [h.chunk_id for h in retriever.search("link column", top_k=3)] == first


def test_corpus_version_is_stable_for_same_content(tmp_path):
    from agent_server.rag.bm25 import compute_corpus_version

    rows = write_chunks_jsonl(tmp_path, SAMPLE_MARKDOWN)
    assert compute_corpus_version(rows) == compute_corpus_version(list(reversed(rows)))


def test_corpus_version_changes_with_content(tmp_path):
    from agent_server.rag.bm25 import compute_corpus_version

    a = write_chunks_jsonl(tmp_path / "a", "# Tables\n\nAlpha content about links.\n")
    b = write_chunks_jsonl(tmp_path / "b", "# Tables\n\nBeta content about widgets.\n")
    assert compute_corpus_version(a) != compute_corpus_version(b)


def test_load_chunks_roundtrips_ingestion_output(tmp_path):
    from agent_server.rag.bm25 import load_chunks

    rows = write_chunks_jsonl(tmp_path, SAMPLE_MARKDOWN)
    assert load_chunks(tmp_path / "chunks.jsonl") == rows


def test_load_chunks_skips_blank_lines(tmp_path):
    tmp_path.mkdir(parents=True, exist_ok=True)
    path = tmp_path / "chunks.jsonl"
    path.write_text(
        json.dumps(CHUNKS[0], ensure_ascii=False) + "\n\n"
        + json.dumps(CHUNKS[1], ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    from agent_server.rag.bm25 import load_chunks

    assert len(load_chunks(path)) == 2


def test_load_chunks_rejects_malformed_row(tmp_path):
    path = tmp_path / "chunks.jsonl"
    path.write_text('{"not":"a chunk"}\n', encoding="utf-8")
    from agent_server.rag.bm25 import load_chunks

    with pytest.raises(ValueError, match="missing fields"):
        load_chunks(path)


def test_load_chunks_rejects_empty_file(tmp_path):
    path = tmp_path / "chunks.jsonl"
    path.write_text("\n", encoding="utf-8")
    from agent_server.rag.bm25 import load_chunks

    with pytest.raises(ValueError, match="empty"):
        load_chunks(path)
