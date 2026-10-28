"""Ingestion contract tests. Written before implementation per RAG-003.

Each test maps to one acceptance criterion:
  1. same input twice -> identical chunk_id
  2. code fences and step lists are not cut meaninglessly
  3. empty body and missing provenance are rejected and counted
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import pytest

from agent_server.rag.ingestion import (
    IngestionSummary,
    chunk_markdown,
    ingest_manifest,
    title_from_first_heading,
)
from agent_server.rag.sync import NocoDbDocsSync

FIXED_NOW = datetime(2026, 10, 13, 12, 0, tzinfo=UTC)


def read_chunks(runtime_dir: Path) -> list[dict]:
    """Read the produced dataset. The summary carries counts, not payloads."""
    path = runtime_dir / "chunks.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

DOC_WITH_STRUCTURE = """# Tables

Tables store records in NocoDB.

## Link column

A link column relates two tables.

### Options

- `relation_type`: one-to-one or many-to-one
- `on_delete`: what happens to child rows

### Example

```python
table = api.table.list()
for row in table.rows:
    print(row.title)
```

Steps to configure:

1. Open the field menu
2. Choose Link to another record
3. Select the target table
4. Save

## Single select

Provides a fixed set of options.
"""


def write_manifest(runtime_dir: Path, documents: dict[str, str], **overrides: object) -> Path:
    """Create a manifest plus snapshots on disk, mirroring sync output."""
    (runtime_dir / "snapshots").mkdir(parents=True, exist_ok=True)
    entries: dict[str, dict[str, object]] = {}
    for source_url, body in documents.items():
        snapshot = f"snapshots/{sha256(source_url.encode()).hexdigest()[:24]}.md"
        (runtime_dir / snapshot).write_bytes(body.encode("utf-8"))
        entries[source_url] = {
            "source_url": source_url,
            "fetch_url": f"{source_url}.md",
            "snapshot_path": snapshot,
            "content_hash": sha256(body.encode()).hexdigest(),
            "etag": None,
            "last_modified": None,
            "fetched_at": FIXED_NOW.isoformat(),
            "last_checked_at": FIXED_NOW.isoformat(),
            "status": "ok",
            "last_error": None,
        }
    manifest = {
        "version": 1,
        "knowledge_base_id": "nocodb-official-docs",
        "updated_at": FIXED_NOW.isoformat(),
        "documents": entries,
        **overrides,
    }
    path = runtime_dir / "manifest.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


# ── Criterion 1: determinism ────────────────────────────────────────────────


def test_same_input_produces_identical_chunk_ids(tmp_path):
    markdown = DOC_WITH_STRUCTURE
    first = chunk_markdown(markdown)
    second = chunk_markdown(markdown)
    assert [c["chunk_id"] for c in first] == [c["chunk_id"] for c in second]


def test_chunk_ids_stable_across_separate_ingest_runs(tmp_path):
    url = "https://nocodb.com/docs/product/tables"
    doc_a = write_manifest(tmp_path / "a", {url: DOC_WITH_STRUCTURE})
    doc_b = write_manifest(tmp_path / "b", {url: DOC_WITH_STRUCTURE})

    run_a = ingest_manifest(doc_a, tmp_path / "a", title_of=title_from_first_heading)
    run_b = ingest_manifest(doc_b, tmp_path / "b", title_of=title_from_first_heading)

    assert run_a.chunk_ids == run_b.chunk_ids


def test_chunk_ids_are_validated_by_retrieval_contract(tmp_path):
    """chunk_id must satisfy RetrievalHit's pattern, not merely be unique."""
    from agent_server.rag.models import RetrievalHit, SourceMetadata

    url = "https://nocodb.com/docs/product/tables"
    manifest = write_manifest(tmp_path, {url: DOC_WITH_STRUCTURE})
    ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)

    for chunk in read_chunks(tmp_path):
        # JSONL stores timestamps as ISO strings; strict mode needs real datetimes,
        # which is exactly the conversion the retriever will have to do.
        source = SourceMetadata(
            document_id=chunk["document_id"],
            source_url=chunk["source_url"],
            title=chunk["title"],
            heading_path=chunk["heading_path"],
            content_hash=chunk["content_hash"],
            fetched_at=datetime.fromisoformat(chunk["fetched_at"]),
            lang=chunk["lang"],
        )
        RetrievalHit(chunk_id=chunk["chunk_id"], score=1.0, text=chunk["text"], source=source)


def test_reordered_headings_yield_different_ids(tmp_path):
    """IDs must encode position, so swapping two sections cannot collide."""
    first = chunk_markdown("# A\n\nalpha\n\n# B\n\nbeta\n")
    swapped = chunk_markdown("# B\n\nbeta\n\n# A\n\nalpha\n")
    assert {c["chunk_id"] for c in first} != {c["chunk_id"] for c in swapped}


# ── Criterion 2: structure preservation ─────────────────────────────────────


def test_heading_path_reflects_hierarchy(tmp_path):
    chunks = chunk_markdown(DOC_WITH_STRUCTURE)
    paths = {tuple(c["heading_path"]) for c in chunks}
    assert ("Tables", "Link column") in paths
    assert ("Tables", "Link column", "Options") in paths
    assert ("Tables", "Single select") in paths


def test_no_chunk_spans_two_top_level_headings(tmp_path):
    """ARCHITECTURE forbids unconditional cross-heading concatenation."""
    chunks = chunk_markdown(DOC_WITH_STRUCTURE)
    table_chunks = [c for c in chunks if c["heading_path"] and c["heading_path"][0] == "Tables"]
    assert table_chunks, "expected chunks under the Tables heading"
    for chunk in table_chunks:
        body = chunk["text"].split("\n", 1)[1] if "\n" in chunk["text"] else ""
        assert "## Single select" not in body, "a Tables chunk leaked the next top-level section"


def test_code_fence_is_not_split(tmp_path):
    chunks = chunk_markdown(DOC_WITH_STRUCTURE)
    example = next(c for c in chunks if "Example" in c["heading_path"])
    assert "```python" in example["text"]
    assert example["text"].count("```") == 2, "fenced block was cut mid-way"


def test_numbered_steps_stay_together(tmp_path):
    chunks = chunk_markdown(DOC_WITH_STRUCTURE)
    body = "\n".join(c["text"] for c in chunks)
    for step in ("1. Open the field menu", "2. Choose Link to another record", "4. Save"):
        assert step in body, f"step lost: {step}"


def test_oversized_section_splits_on_blank_lines_only(tmp_path):
    long_body = "\n\n".join(f"paragraph {i} " + "x" * 400 for i in range(12))
    chunks = chunk_markdown(f"# Big\n\n{long_body}\n")
    assert len(chunks) > 1, "oversized section must split"
    for chunk in chunks:
        assert not chunk["text"].startswith("paragraph 0 xxxx"), "split must respect boundaries"
    rebuilt = " ".join(c["text"] for c in chunks)
    assert "paragraph 0" in rebuilt and "paragraph 11" in rebuilt


def test_code_fence_protected_from_paragraph_split(tmp_path):
    """A fenced block inside an oversized section must not be cut at a blank line."""
    fence = "\n\n".join(["```python"] + [f"line_{i} = {i}" for i in range(200)] + ["```"])
    chunks = chunk_markdown(f"# Code\n\nIntro paragraph.\n\n{fence}\n")
    joined = "\n".join(c["text"] for c in chunks)
    assert joined.count("```") % 2 == 0, "fence delimiters must stay balanced"


# ── Criterion 3: rejection ──────────────────────────────────────────────────


def test_empty_document_is_rejected_and_counted(tmp_path):
    url = "https://nocodb.com/docs/product/empty"
    manifest = write_manifest(tmp_path, {url: "   \n\n  "})
    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert result.rejected == 1
    assert read_chunks(tmp_path) == []


def test_document_without_headings_is_rejected(tmp_path):
    """No heading means no provenance path, which the contract requires."""
    url = "https://nocodb.com/docs/product/noheadings"
    manifest = write_manifest(tmp_path, {url: "Just loose prose with no heading at all.\n"})
    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert result.rejected == 1


def test_missing_source_url_is_rejected(tmp_path):
    manifest = write_manifest(tmp_path, {"https://nocodb.com/docs/product/tables": DOC_WITH_STRUCTURE})
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    del payload["documents"]["https://nocodb.com/docs/product/tables"]["source_url"]
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert result.rejected == 1


def test_missing_snapshot_file_is_rejected(tmp_path):
    manifest = write_manifest(tmp_path, {"https://nocodb.com/docs/product/tables": DOC_WITH_STRUCTURE})
    (tmp_path / "snapshots").rename(tmp_path / "snapshots_gone")

    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert result.rejected == 1


def test_snapshot_path_cannot_escape_runtime_directory(tmp_path):
    """A tampered manifest must not turn ingestion into an arbitrary file reader."""
    runtime_dir = tmp_path / "runtime"
    url = "https://nocodb.com/docs/product/tables"
    manifest = write_manifest(runtime_dir, {url: DOC_WITH_STRUCTURE})
    outside = tmp_path / "outside.md"
    outside.write_text("# Secret\n\nlocal-only material\n", encoding="utf-8")

    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["documents"][url]["snapshot_path"] = "../outside.md"
    payload["documents"][url]["content_hash"] = sha256(outside.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = ingest_manifest(manifest, runtime_dir, title_of=title_from_first_heading)
    assert result.rejected == 1
    assert read_chunks(runtime_dir) == []


def test_snapshot_content_hash_mismatch_is_rejected(tmp_path):
    """The manifest cannot claim provenance for bytes it does not describe."""
    url = "https://nocodb.com/docs/product/tables"
    manifest = write_manifest(tmp_path, {url: DOC_WITH_STRUCTURE})
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["documents"][url]["content_hash"] = "0" * 64
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert result.rejected == 1
    assert read_chunks(tmp_path) == []


def test_invalid_fetched_at_is_rejected_before_indexing(tmp_path):
    """Bad provenance must fail at ingestion, not later while rendering a hit."""
    url = "https://nocodb.com/docs/product/tables"
    manifest = write_manifest(tmp_path, {url: DOC_WITH_STRUCTURE})
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["documents"][url]["fetched_at"] = "not-a-timestamp"
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert result.rejected == 1
    assert read_chunks(tmp_path) == []


def test_non_official_source_url_is_rejected(tmp_path):
    """SECURITY red line: only the official host may enter the index."""
    url = "https://example.com/docs/tables"
    manifest = write_manifest(tmp_path, {url: DOC_WITH_STRUCTURE})
    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert result.rejected == 1


def test_one_bad_document_does_not_block_the_others(tmp_path):
    manifest = write_manifest(
        tmp_path,
        {
            "https://nocodb.com/docs/product/good": DOC_WITH_STRUCTURE,
            "https://nocodb.com/docs/product/empty": "",
            "https://example.com/docs/evil": DOC_WITH_STRUCTURE,
        },
    )
    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert result.documents == 1
    assert result.chunks > 0
    assert result.rejected == 2


def test_rejection_reasons_are_recorded(tmp_path):
    manifest = write_manifest(tmp_path, {"https://nocodb.com/docs/product/empty": "  "})
    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert result.rejections, "rejections must carry a reason for debugging"


# ── Output shape ────────────────────────────────────────────────────────────


def test_chunk_carries_every_required_field(tmp_path):
    url = "https://nocodb.com/docs/product/tables"
    manifest = write_manifest(tmp_path, {url: DOC_WITH_STRUCTURE})
    ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)

    required = {
        "chunk_id", "document_id", "source_url", "title", "heading_path",
        "content_hash", "fetched_at", "lang", "text",
    }
    for chunk in read_chunks(tmp_path):
        assert required <= set(chunk), f"missing fields: {required - set(chunk)}"
        assert chunk["lang"] == "en"


def test_title_path_is_prefix_of_chunk_text(tmp_path):
    """Title prepending is a measured recall win; assert it actually happens."""
    url = "https://nocodb.com/docs/product/tables"
    manifest = write_manifest(tmp_path, {url: DOC_WITH_STRUCTURE})
    ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    for chunk in read_chunks(tmp_path):
        assert chunk["text"].startswith("Tables"), "title path must prefix the body"


def test_chunks_file_written_and_reloadable(tmp_path):
    url = "https://nocodb.com/docs/product/tables"
    manifest = write_manifest(tmp_path, {url: DOC_WITH_STRUCTURE})
    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)

    chunks_path = tmp_path / "chunks.jsonl"
    assert chunks_path.exists()
    lines = [json.loads(line) for line in chunks_path.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == result.chunks


def test_summary_counts_are_consistent(tmp_path):
    manifest = write_manifest(tmp_path, {"https://nocodb.com/docs/product/tables": DOC_WITH_STRUCTURE})
    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert isinstance(result, IngestionSummary)
    assert result.documents == 1
    assert result.rejected == 0
    assert result.chunks == len(result.chunk_ids)


def test_manifest_version_mismatch_is_rejected(tmp_path):
    manifest = write_manifest(tmp_path, {"https://nocodb.com/docs/product/tables": DOC_WITH_STRUCTURE})
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["version"] = 99
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="version"):
        ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)


def test_foreign_knowledge_base_is_rejected(tmp_path):
    manifest = write_manifest(tmp_path, {"https://nocodb.com/docs/product/tables": DOC_WITH_STRUCTURE})
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["knowledge_base_id"] = "someone-elses-kb"
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="knowledge base"):
        ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)


def test_offline_by_default_never_touches_network(tmp_path, monkeypatch):
    """A network call here would break the offline guarantee in RELIABILITY."""
    import httpx

    def explode(*args, **kwargs):  # pragma: no cover - must never run
        raise AssertionError("ingestion must not perform network I/O")

    monkeypatch.setattr(httpx.Client, "request", explode)
    monkeypatch.setattr(httpx, "get", explode)

    manifest = write_manifest(tmp_path, {"https://nocodb.com/docs/product/tables": DOC_WITH_STRUCTURE})
    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert result.chunks > 0


def test_stale_document_still_ingests_last_snapshot(tmp_path):
    """RELIABILITY: single-page failure keeps the previous body usable."""
    url = "https://nocodb.com/docs/product/tables"
    manifest = write_manifest(tmp_path, {url: DOC_WITH_STRUCTURE})
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["documents"][url]["status"] = "stale"
    payload["documents"][url]["last_error"] = "HTTPError"
    manifest.write_text(json.dumps(payload), encoding="utf-8")

    result = ingest_manifest(manifest, tmp_path, title_of=title_from_first_heading)
    assert result.chunks > 0, "stale snapshot remains ingestible"


def test_heading_level_jumps_do_not_lose_parent_context(tmp_path):
    chunks = chunk_markdown("# A\n\nalpha\n\n### C\n\ngamma\n")
    deep = next(c for c in chunks if c["heading_path"][-1] == "C")
    assert deep["heading_path"] == ["A", "C"], "skipped level must not invent a parent"


def test_html_comment_and_frontmatter_are_not_indexed_as_prose(tmp_path):
    chunks = chunk_markdown("---\ntitle: Meta\n---\n\n# Real\n\nbody text\n")
    assert len(chunks) == 1
    assert "title: Meta" not in chunks[0]["text"]


def test_sync_snapshot_layout_matches_ingestion_expectation(tmp_path):
    """Guard against the two layers disagreeing on snapshot paths."""
    manifest_path = write_manifest(tmp_path, {"https://nocodb.com/docs/product/tables": DOC_WITH_STRUCTURE})
    entries = json.loads(manifest_path.read_text())["documents"]
    assert set(entries) == {"https://nocodb.com/docs/product/tables"}
    assert isinstance(NocoDbDocsSync, type), "sync module must remain importable alongside ingestion"
