"""Heading-aware Markdown chunking for the NocoDB official documentation corpus.

Constraints that shape this module (see ARCHITECTURE.md):
  * A chunk never spans two headings, except when a single section exceeds the
    size budget and must be split on paragraph boundaries.
  * Fenced code blocks and step lists stay intact.
  * Identifiers are derived from content, so re-running ingestion over unchanged
    input reproduces the same ``chunk_id`` values.
  * Documents without provenance metadata or outside the official host are
    rejected and counted, never silently indexed.

This module performs no network I/O.
"""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable, Iterator, Sequence
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .models import DEFAULT_KNOWLEDGE_BASE_ID, SourceMetadata

CHUNK_CHAR_BUDGET = 2000
FRONT_MATTER = re.compile(r"\A---\r?\n.*?\r?\n---\r?\n", re.DOTALL)
HEADING = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*\s*$")
LIST_ITEM = re.compile(r"^([ \t]*(?:\d+\.|[-*+])[ \t]+)")
CODE_FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,})")


class IngestionSummary(BaseModel):
    """Counts for one ingestion run. Rejections carry a reason for debugging."""

    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    documents: int = Field(default=0, ge=0)
    chunks: int = Field(default=0, ge=0)
    rejected: int = Field(default=0, ge=0)
    rejections: tuple[str, ...] = ()
    chunk_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def _counts_match_ids(self) -> IngestionSummary:
        if len(self.chunk_ids) != self.chunks:
            raise ValueError("chunk_ids length must equal chunk count")
        if len(self.rejections) != self.rejected:
            raise ValueError("rejections length must equal rejected count")
        return self


class RejectedDocument(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    source_url: str
    reason: str


def title_from_first_heading(markdown: str) -> str | None:
    """Document title is its first H1; None means the page has no usable title."""
    for line in strip_front_matter(markdown).splitlines():
        match = HEADING.match(line)
        if match and len(match.group(1)) == 1:
            return " ".join(match.group(2).split()) or None
    return None


def strip_front_matter(markdown: str) -> str:
    return FRONT_MATTER.sub("", markdown, count=1)


def _iter_sections(markdown: str) -> Iterator[tuple[tuple[str, ...], list[str]]]:
    """Yield (heading_path, body_lines) for each heading, tracking the hierarchy.

    A skipped level (``# A`` then ``### C``) keeps the nearest known ancestor
    rather than inventing a parent for the missing level.
    """
    stack: list[tuple[int, str]] = []
    current_path: tuple[str, ...] = ()
    buffer: list[str] = []
    seen_heading = False

    for line in strip_front_matter(markdown).splitlines():
        match = HEADING.match(line)
        if match is None:
            buffer.append(line)
            continue
        if buffer and any(item.strip() for item in buffer):
            yield current_path, buffer
        level = len(match.group(1))
        title = " ".join(match.group(2).split())
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, title))
        current_path = tuple(item for _, item in stack)
        buffer = []
        seen_heading = True

    if seen_heading and any(item.strip() for item in buffer):
        yield current_path, buffer


def _split_paragraphs(lines: Sequence[str]) -> list[str]:
    """Group lines into blocks that keep fenced code and lists atomic."""
    blocks: list[str] = []
    current: list[str] = []
    fence: str | None = None

    for line in lines:
        fence_match = CODE_FENCE.match(line)
        if fence is not None:
            current.append(line)
            if fence_match and fence_match.group(1).startswith(fence[0]):
                fence = None
            continue
        if fence_match:
            if current and any(item.strip() for item in current):
                blocks.append("\n".join(current))
            current = [line]
            fence = fence_match.group(1)
            continue
        if not line.strip():
            if current and any(item.strip() for item in current):
                blocks.append("\n".join(current))
            current = []
            continue
        if LIST_ITEM.match(line) and current and not _last_line_is_list(current):
            blocks.append("\n".join(current))
            current = [line]
            continue
        current.append(line)

    if current and any(item.strip() for item in current):
        blocks.append("\n".join(current))
    return blocks


def _last_line_is_list(lines: Sequence[str]) -> bool:
    return bool(LIST_ITEM.match(lines[-1])) if lines else False


def _pack_blocks(blocks: Sequence[str], budget: int) -> list[str]:
    """Group blocks up to the budget without splitting any single block."""
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for block in blocks:
        addition = len(block) + (2 if current else 0)
        if current and size + addition > budget:
            chunks.append("\n\n".join(current))
            current, size = [block], len(block)
        else:
            current.append(block)
            size += addition
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def _document_id(source_url: str) -> str:
    return sha256(source_url.encode()).hexdigest()[:24]


def _chunk_id(document_id: str, heading_path: Sequence[str], ordinal: int, text: str) -> str:
    """Stable across runs: depends on document, position, and body only."""
    digest = sha256()
    digest.update(document_id.encode())
    for segment in heading_path:
        digest.update(b"\x1f")
        digest.update(segment.encode())
    digest.update(f"\x1e{ordinal}\x1e".encode())
    digest.update(text.encode())
    return digest.hexdigest()[:32]


def chunk_markdown(
    markdown: str,
    *,
    budget: int = CHUNK_CHAR_BUDGET,
    title: str | None = None,
    source_url: str = "",
) -> list[dict[str, Any]]:
    """Split Markdown into heading-scoped chunks.

    Each chunk body is prefixed with its heading path, which is the cheapest
    measured recall improvement available and keeps context readable in review.

    ``source_url`` participates in ``chunk_id``; without it the identifier still
    varies with content and position, but is not unique across documents.
    """
    prefix = title or ""
    document_id = _document_id(source_url) if source_url else "anonymous"
    chunks: list[dict[str, Any]] = []
    for index, (heading_path, body_lines) in enumerate(_iter_sections(markdown)):
        blocks = _split_paragraphs(body_lines)
        if not blocks:
            continue
        label = prefix or (heading_path[0] if heading_path else "")
        for ordinal, body in enumerate(_pack_blocks(blocks, budget)):
            header = " > ".join(heading_path) or label
            if prefix and prefix not in header:
                header = f"{prefix} > {header}" if heading_path else prefix
            text = f"{header}\n{body}" if header else body
            chunks.append({
                "chunk_id": _chunk_id(document_id, heading_path, index * 1000 + ordinal, text),
                "heading_path": list(heading_path) or [label],
                "text": text,
                "ordinal": index * 1000 + ordinal,
            })
    return chunks


def _validate_source(source_url: Any) -> str:
    """Delegate host/path rules to the shared model so both layers agree."""
    if not isinstance(source_url, str) or not source_url.strip():
        raise ValueError("source_url is missing")
    SourceMetadata.model_validate({
        "document_id": _document_id(source_url.strip()),
        "source_url": source_url.strip(),
        "title": "placeholder",
        "heading_path": ["placeholder"],
        "content_hash": "0" * 64,
        "fetched_at": datetime.now(UTC),
    })
    return source_url.strip()


def _load_manifest(manifest_path: Path) -> dict[str, Any]:
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    if payload.get("version") != 1:
        raise ValueError("unsupported manifest version")
    if payload.get("knowledge_base_id") != DEFAULT_KNOWLEDGE_BASE_ID:
        raise ValueError("manifest belongs to another knowledge base")
    if not isinstance(payload.get("documents"), dict):
        raise TypeError("manifest documents must be an object")
    return payload


def _ingest_document(
    runtime_dir: Path,
    entry: dict[str, Any],
    *,
    budget: int,
    title_of: Callable[[str], str | None],
) -> list[dict[str, Any]]:
    source_url = _validate_source(entry.get("source_url"))
    snapshot = entry.get("snapshot_path")
    if not isinstance(snapshot, str) or not snapshot:
        raise ValueError("snapshot_path is missing")
    runtime_root = runtime_dir.resolve()
    body_path = (runtime_root / snapshot).resolve()
    try:
        body_path.relative_to(runtime_root)
    except ValueError as exc:
        raise ValueError("snapshot_path escapes the runtime directory") from exc
    if not body_path.is_file():
        raise FileNotFoundError("snapshot file is missing")

    body = body_path.read_bytes()
    content_hash = entry.get("content_hash")
    if not isinstance(content_hash, str) or len(content_hash) != 64:
        raise ValueError("content_hash is missing or malformed")
    if sha256(body).hexdigest() != content_hash:
        raise ValueError("snapshot content does not match content_hash")

    markdown = body.decode("utf-8")
    if not markdown.strip():
        raise ValueError("document body is empty")

    title = title_of(markdown)
    if title is None:
        raise ValueError("document has no level-one heading")

    fetched_at = entry.get("fetched_at")
    if not isinstance(fetched_at, str) or not fetched_at:
        raise ValueError("fetched_at is missing")

    document_id = _document_id(source_url)
    try:
        parsed_fetched_at = datetime.fromisoformat(fetched_at)
    except ValueError as exc:
        raise ValueError("fetched_at is not a valid ISO timestamp") from exc
    SourceMetadata(
        document_id=document_id,
        source_url=source_url,
        title=title,
        heading_path=[title],
        content_hash=content_hash,
        fetched_at=parsed_fetched_at,
        lang="en",
    )

    chunks: list[dict[str, Any]] = []
    for chunk in chunk_markdown(markdown, budget=budget, title=title, source_url=source_url):
        chunks.append({
            "chunk_id": chunk["chunk_id"],
            "document_id": document_id,
            "source_url": source_url,
            "title": title,
            "heading_path": chunk["heading_path"],
            "content_hash": content_hash,
            "fetched_at": fetched_at,
            "lang": "en",
            "text": chunk["text"],
        })
    return chunks


def ingest_manifest(
    manifest_path: Path,
    runtime_dir: Path | None = None,
    *,
    budget: int = CHUNK_CHAR_BUDGET,
    title_of: Callable[[str], str | None] = title_from_first_heading,
    output_name: str = "chunks.jsonl",
) -> IngestionSummary:
    """Turn a sync manifest into a chunk dataset. Offline; failures are counted."""
    manifest_path = Path(manifest_path)
    root = Path(runtime_dir) if runtime_dir is not None else manifest_path.parent
    manifest = _load_manifest(manifest_path)

    documents = 0
    collected: list[dict[str, Any]] = []
    reasons: list[str] = []

    for source_url, entry in sorted(manifest["documents"].items()):
        try:
            chunks = _ingest_document(root, entry, budget=budget, title_of=title_of)
        except (ValueError, TypeError, OSError, UnicodeError) as exc:
            reasons.append(f"{source_url}: {exc}")
            continue
        if not chunks:
            reasons.append(f"{source_url}: produced no chunks")
            continue
        documents += 1
        collected.extend(chunks)

    output_path = root / output_name
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = "".join(
        json.dumps(chunk, ensure_ascii=False, sort_keys=True) + "\n" for chunk in collected
    )
    temporary = output_path.with_suffix(f"{output_path.suffix}.tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(output_path)

    summary = IngestionSummary(
        documents=documents,
        chunks=len(collected),
        rejected=len(reasons),
        rejections=tuple(reasons),
        chunk_ids=tuple(chunk["chunk_id"] for chunk in collected),
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Chunk a synced NocoDB manifest")
    parser.add_argument("--manifest", type=Path, default=Path("manifest.json"))
    parser.add_argument("--budget", type=int, default=CHUNK_CHAR_BUDGET)
    args = parser.parse_args()
    if args.budget < 200:
        parser.error("budget must be at least 200 characters")

    settings_dir = args.manifest.resolve().parent
    summary = ingest_manifest(args.manifest, settings_dir, budget=args.budget)
    print(json.dumps(
        {
            "documents": summary.documents,
            "chunks": summary.chunks,
            "rejected": summary.rejected,
        },
        ensure_ascii=False,
    ))


if __name__ == "__main__":
    main()
