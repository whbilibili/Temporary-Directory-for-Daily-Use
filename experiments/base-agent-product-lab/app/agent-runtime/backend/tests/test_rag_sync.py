import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from agent_server.rag.sync import (
    DEFAULT_DISCOVERY_URL,
    NocoDbDocsSync,
    discover_document_urls,
)

FIXTURE_ROOT = Path(__file__).resolve().parents[4] / "data" / "rag" / "fixtures"
NOW = datetime(2026, 10, 13, 8, 0, tzinfo=UTC)
SOURCE_URL = "https://nocodb.com/docs/product/sample-table"
FETCH_URL = f"{SOURCE_URL}.md"


def response(request: httpx.Request, status: int, text: str = "", **headers: str):
    return httpx.Response(status, text=text, headers=headers, request=request)


def test_discovery_keeps_only_normalized_official_doc_urls():
    text = """[One](https://nocodb.com/docs/product/one)
https://nocodb.com/docs/product/two.md#section
[Duplicate](https://nocodb.com/docs/product/one/)
[Attacker](https://example.com/docs/steal)
[Wrong scheme](http://nocodb.com/docs/product/three)
https://nocodb.com/pricing"""

    assert discover_document_urls(text) == [
        "https://nocodb.com/docs/product/one",
        "https://nocodb.com/docs/product/two",
    ]


def test_first_sync_writes_snapshot_and_traceable_manifest(tmp_path: Path):
    fixture_index = (FIXTURE_ROOT / "llms.txt").read_text()
    fixture_page = (FIXTURE_ROOT / "sample.md").read_text()

    def handler(request: httpx.Request):
        if str(request.url) == DEFAULT_DISCOVERY_URL:
            return response(request, 200, fixture_index)
        assert str(request.url) == FETCH_URL
        return response(
            request,
            200,
            fixture_page,
            etag='"v1"',
            **{"last-modified": "Tue, 13 Oct 2026 07:00:00 GMT"},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        summary = NocoDbDocsSync(tmp_path, client=client, clock=lambda: NOW).sync()

    assert summary.model_dump() == {"added": 1, "updated": 0, "unchanged": 0, "failed": 0}
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    entry = manifest["documents"][SOURCE_URL]
    assert entry["source_url"] == SOURCE_URL
    assert entry["fetch_url"] == FETCH_URL
    assert entry["etag"] == '"v1"'
    assert entry["last_modified"] == "Tue, 13 Oct 2026 07:00:00 GMT"
    assert len(entry["content_hash"]) == 64
    assert entry["fetched_at"] == NOW.isoformat()
    assert entry["status"] == "ok"
    assert (tmp_path / entry["snapshot_path"]).read_text() == fixture_page


def test_repeat_sync_uses_conditional_request_and_keeps_snapshot(tmp_path: Path):
    fixture_index = (FIXTURE_ROOT / "llms.txt").read_text()
    fixture_page = (FIXTURE_ROOT / "sample.md").read_text()
    page_requests: list[httpx.Request] = []

    def handler(request: httpx.Request):
        if str(request.url) == DEFAULT_DISCOVERY_URL:
            return response(request, 200, fixture_index)
        page_requests.append(request)
        if len(page_requests) == 1:
            return response(
                request,
                200,
                fixture_page,
                etag='"v1"',
                **{"last-modified": "Tue, 13 Oct 2026 07:00:00 GMT"},
            )
        assert request.headers["if-none-match"] == '"v1"'
        assert request.headers["if-modified-since"] == "Tue, 13 Oct 2026 07:00:00 GMT"
        return response(request, 304)

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        syncer = NocoDbDocsSync(tmp_path, client=client, clock=lambda: NOW)
        first = syncer.sync()
        snapshot_before = next((tmp_path / "snapshots").iterdir()).read_bytes()
        second = syncer.sync()
        snapshot_after = next((tmp_path / "snapshots").iterdir()).read_bytes()

    assert first.added == 1
    assert second.unchanged == 1
    assert snapshot_after == snapshot_before


def test_changed_content_updates_hash_but_same_content_does_not(tmp_path: Path):
    fixture_index = (FIXTURE_ROOT / "llms.txt").read_text()
    bodies = iter(["# Version one\n", "# Version one\n", "# Version two\n"])

    def handler(request: httpx.Request):
        if str(request.url) == DEFAULT_DISCOVERY_URL:
            return response(request, 200, fixture_index)
        return response(request, 200, next(bodies))

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        syncer = NocoDbDocsSync(tmp_path, client=client, clock=lambda: NOW)
        assert syncer.sync().added == 1
        first_hash = json.loads((tmp_path / "manifest.json").read_text())["documents"][SOURCE_URL][
            "content_hash"
        ]
        assert syncer.sync().unchanged == 1
        assert syncer.sync().updated == 1
        final_hash = json.loads((tmp_path / "manifest.json").read_text())["documents"][SOURCE_URL][
            "content_hash"
        ]

    assert final_hash != first_hash


def test_single_page_failure_preserves_last_good_manifest_and_snapshot(tmp_path: Path):
    fixture_index = (FIXTURE_ROOT / "llms.txt").read_text()
    fixture_page = (FIXTURE_ROOT / "sample.md").read_text()
    page_calls = 0

    def handler(request: httpx.Request):
        nonlocal page_calls
        if str(request.url) == DEFAULT_DISCOVERY_URL:
            return response(request, 200, fixture_index)
        page_calls += 1
        if page_calls == 1:
            return response(request, 200, fixture_page, etag='"v1"')
        return response(request, 503, "temporary outage")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        syncer = NocoDbDocsSync(tmp_path, client=client, clock=lambda: NOW)
        syncer.sync()
        before = json.loads((tmp_path / "manifest.json").read_text())["documents"][SOURCE_URL]
        snapshot_before = (tmp_path / before["snapshot_path"]).read_bytes()
        summary = syncer.sync()

    after = json.loads((tmp_path / "manifest.json").read_text())["documents"][SOURCE_URL]
    assert summary.failed == 1
    assert after["content_hash"] == before["content_hash"]
    assert after["snapshot_path"] == before["snapshot_path"]
    assert after["status"] == "stale"
    assert (tmp_path / after["snapshot_path"]).read_bytes() == snapshot_before


def test_discovery_failure_does_not_rewrite_existing_manifest(tmp_path: Path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text('{"sentinel": true}\n')
    before = manifest.read_bytes()

    def handler(request: httpx.Request):
        return response(request, 503, "outage")

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        NocoDbDocsSync(tmp_path, client=client, clock=lambda: NOW).sync()

    assert manifest.read_bytes() == before


def test_rejects_untrusted_discovery_url_before_network_call(tmp_path: Path):
    called = False

    def handler(request: httpx.Request):
        nonlocal called
        called = True
        return response(request, 200, "")

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(ValueError, match="discovery URL"),
    ):
        NocoDbDocsSync(tmp_path, client=client, clock=lambda: NOW).sync(
            discovery_url="https://attacker.example/llms.txt"
        )

    assert called is False
