"""Incrementally sync allowlisted NocoDB Markdown into a local snapshot manifest."""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .config import RagSettings
from .models import DEFAULT_KNOWLEDGE_BASE_ID

DEFAULT_DISCOVERY_URL = "https://nocodb.com/llms.txt"
ALLOWED_DISCOVERY_URLS = {
    DEFAULT_DISCOVERY_URL,
    "https://nocodb.com/sitemap-docs.xml",
}
URL_PATTERN = re.compile(r"https?://[^\s)>\]]+")


class SyncSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    added: int = Field(default=0, ge=0)
    updated: int = Field(default=0, ge=0)
    unchanged: int = Field(default=0, ge=0)
    failed: int = Field(default=0, ge=0)


def discover_document_urls(text: str) -> list[str]:
    """Extract stable human-facing URLs, silently excluding non-allowlisted links."""
    discovered: list[str] = []
    seen: set[str] = set()
    for raw_url in URL_PATTERN.findall(text):
        try:
            normalized = _normalize_document_url(raw_url.rstrip(".,;"))
        except ValueError:
            continue
        if normalized not in seen:
            seen.add(normalized)
            discovered.append(normalized)
    return discovered


class NocoDbDocsSync:
    """Synchronous, injectable sync service. Construction has no filesystem side effects."""

    def __init__(
        self,
        runtime_dir: Path,
        *,
        client: httpx.Client,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.runtime_dir = Path(runtime_dir)
        self.client = client
        self.clock = clock or (lambda: datetime.now(UTC))
        self.manifest_path = self.runtime_dir / "manifest.json"
        self.snapshots_dir = self.runtime_dir / "snapshots"

    def sync(
        self,
        *,
        discovery_url: str = DEFAULT_DISCOVERY_URL,
        limit: int | None = None,
    ) -> SyncSummary:
        discovery_url = _validate_discovery_url(discovery_url)
        if limit is not None and not 1 <= limit <= 10_000:
            raise ValueError("limit must be between 1 and 10000")

        discovery = self.client.get(discovery_url)
        _require_status(discovery, {200})
        urls = discover_document_urls(discovery.text)
        if limit is not None:
            urls = urls[:limit]

        manifest = self._load_manifest()
        documents: dict[str, dict[str, Any]] = manifest["documents"]
        counters = {"added": 0, "updated": 0, "unchanged": 0, "failed": 0}
        checked_at = _iso_time(self.clock())

        for source_url in urls:
            previous = documents.get(source_url)
            try:
                outcome, entry = self._sync_document(source_url, previous, checked_at)
            except (httpx.HTTPError, UnicodeError, ValueError) as exc:
                counters["failed"] += 1
                if previous is not None:
                    documents[source_url] = {
                        **previous,
                        "status": "stale",
                        "last_checked_at": checked_at,
                        "last_error": _safe_error(exc),
                    }
                continue
            documents[source_url] = entry
            counters[outcome] += 1

        manifest["updated_at"] = checked_at
        self._write_json_atomic(self.manifest_path, manifest)
        return SyncSummary(**counters)

    def _sync_document(
        self,
        source_url: str,
        previous: dict[str, Any] | None,
        checked_at: str,
    ) -> tuple[str, dict[str, Any]]:
        fetch_url = f"{source_url}.md"
        headers = {"Accept": "text/markdown"}
        if previous:
            if previous.get("etag"):
                headers["If-None-Match"] = previous["etag"]
            if previous.get("last_modified"):
                headers["If-Modified-Since"] = previous["last_modified"]

        result = self.client.get(fetch_url, headers=headers)
        _require_status(result, {200, 304})
        if result.status_code == 304:
            if previous is None:
                raise ValueError("received 304 without a previous snapshot")
            return "unchanged", {
                **previous,
                "status": "ok",
                "last_checked_at": checked_at,
                "last_error": None,
            }

        content = result.content
        if not content.strip():
            raise ValueError("document body is empty")
        content.decode("utf-8")
        content_hash = sha256(content).hexdigest()
        outcome = "added" if previous is None else "updated"
        if previous and previous.get("content_hash") == content_hash:
            outcome = "unchanged"

        snapshot_path = _snapshot_path(source_url)
        if outcome != "unchanged" or previous is None:
            self._write_bytes_atomic(self.runtime_dir / snapshot_path, content)

        return outcome, {
            "source_url": source_url,
            "fetch_url": fetch_url,
            "snapshot_path": snapshot_path,
            "content_hash": content_hash,
            "etag": result.headers.get("etag") or (previous or {}).get("etag"),
            "last_modified": result.headers.get("last-modified")
            or (previous or {}).get("last_modified"),
            "fetched_at": checked_at,
            "last_checked_at": checked_at,
            "status": "ok",
            "last_error": None,
        }

    def _load_manifest(self) -> dict[str, Any]:
        if not self.manifest_path.exists():
            return {
                "version": 1,
                "knowledge_base_id": DEFAULT_KNOWLEDGE_BASE_ID,
                "updated_at": None,
                "documents": {},
            }
        payload = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        if payload.get("version") != 1:
            raise ValueError("unsupported manifest version")
        if payload.get("knowledge_base_id") != DEFAULT_KNOWLEDGE_BASE_ID:
            raise ValueError("manifest belongs to another knowledge base")
        if not isinstance(payload.get("documents"), dict):
            raise TypeError("manifest documents must be an object")
        return payload

    @staticmethod
    def _write_bytes_atomic(path: Path, content: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f"{path.suffix}.tmp")
        temporary.write_bytes(content)
        temporary.replace(path)

    def _write_json_atomic(self, path: Path, payload: dict[str, Any]) -> None:
        encoded = (json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
        self._write_bytes_atomic(path, encoded)


def _normalize_document_url(raw_url: str) -> str:
    parsed = urlsplit(raw_url)
    if parsed.scheme != "https" or parsed.netloc != "nocodb.com":
        raise ValueError("document URL must use the official NocoDB HTTPS host")
    path = parsed.path.rstrip("/").removesuffix(".md")
    if not path.startswith("/docs/") or path == "/docs":
        raise ValueError("document URL must be under /docs/")
    return urlunsplit(("https", "nocodb.com", path, "", ""))


def _validate_discovery_url(raw_url: str) -> str:
    parsed = urlsplit(raw_url)
    normalized = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))
    if raw_url != normalized or normalized not in ALLOWED_DISCOVERY_URLS:
        raise ValueError("discovery URL is not allowlisted")
    return normalized


def _snapshot_path(source_url: str) -> str:
    stable_id = sha256(source_url.encode()).hexdigest()[:24]
    return f"snapshots/{stable_id}.md"


def _require_status(response: httpx.Response, allowed: set[int]) -> None:
    if response.status_code not in allowed:
        response.raise_for_status()
        raise ValueError(f"unexpected HTTP status {response.status_code}")


def _iso_time(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("clock must return a timezone-aware datetime")
    return value.isoformat()


def _safe_error(error: Exception) -> str:
    if isinstance(error, httpx.HTTPStatusError):
        return f"HTTP {error.response.status_code}"
    return error.__class__.__name__


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync NocoDB official Markdown locally")
    parser.add_argument("--source", choices=[DEFAULT_KNOWLEDGE_BASE_ID], default=DEFAULT_KNOWLEDGE_BASE_ID)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--discovery-url", choices=sorted(ALLOWED_DISCOVERY_URLS), default=DEFAULT_DISCOVERY_URL)
    args = parser.parse_args()
    settings = RagSettings.from_env()
    with httpx.Client(
        timeout=httpx.Timeout(20),
        follow_redirects=False,
        headers={"User-Agent": "base-agent-product-lab-rag-sync/0.1"},
    ) as client:
        summary = NocoDbDocsSync(settings.runtime_dir, client=client).sync(
            discovery_url=args.discovery_url,
            limit=args.limit,
        )
    print(summary.model_dump_json())


if __name__ == "__main__":
    main()
