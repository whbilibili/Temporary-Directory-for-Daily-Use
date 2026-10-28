"""Offline pipeline/API smoke and explicit small official-document sync, without writes."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from fastapi.testclient import TestClient

from agent_server.model import Settings
from agent_server.rag.bm25 import Bm25Retriever, load_chunks, load_term_map
from agent_server.rag.config import RagSettings
from agent_server.rag.evaluate import DEFAULT_CONFIG, EvalConfig
from agent_server.rag.hybrid import RetrieverRegistry
from agent_server.rag.ingestion import ingest_manifest
from agent_server.rag.models import RetrievalStrategy
from agent_server.rag.sync import DEFAULT_DISCOVERY_URL, NocoDbDocsSync, discover_document_urls
from agent_server.rag.vector import DeterministicEmbedder
from agent_server.runtime import RagModelAdapter, RagRuntime, build_graph

PROJECT_ROOT = Path(__file__).resolve().parents[4]
USER_AGENT = "base-agent-product-lab-rag-smoke/0.1"
ROBOTS_URL = "https://nocodb.com/robots.txt"
RUNTIME_ROOT = PROJECT_ROOT / "app/agent-runtime/.runtime/rag-smoke"


def record(checks, name, condition):
    checks.append({"name": name, "passed": bool(condition)})


def chat(client, prompt, conversation_id=None):
    response = client.post("/api/chat", json={
        "conversation_id": conversation_id or str(uuid4()), "message": prompt,
    })
    response.raise_for_status()
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def trace_checks(events):
    results = [event for event in events if event["type"] == "tool_result"
               and event.get("name") == "knowledge_recall"]
    hit_ids = {identifier for event in results for identifier in event["hit_ids"]}
    citations = [event for event in events if event["type"] == "citation"]
    return bool(results) and bool(citations) and all(
        citation["chunk_id"] in hit_ids and citation["source_url"].startswith(
            "https://nocodb.com/docs/") and citation["excerpt"] for citation in citations
    ) and events[-1]["type"] == "done" and not events[-1]["refused"]


def offline_smoke():
    checks, questions = [], []
    config = EvalConfig.model_validate_json(DEFAULT_CONFIG.read_text(encoding="utf-8"))
    fixture_docs = config.fixture_documents[:2]
    index = "\n".join(doc.source_url for doc in fixture_docs)
    pages = {doc.source_url + ".md": "# " + doc.title + "\n\n" + doc.text
             for doc in fixture_docs}
    counts = {}

    def source(request):
        url = str(request.url)
        if url == DEFAULT_DISCOVERY_URL:
            return httpx.Response(200, text=index)
        if url not in pages:
            raise AssertionError("unexpected URL in offline fixture")
        counts[url] = counts.get(url, 0) + 1
        if request.headers.get("If-None-Match") == '"fixture-v1"':
            return httpx.Response(304)
        return httpx.Response(200, text=pages[url], headers={"ETag": '"fixture-v1"'})

    with tempfile.TemporaryDirectory(prefix="offline-", dir=RUNTIME_ROOT) as folder:
        root = Path(folder)
        with httpx.Client(transport=httpx.MockTransport(source)) as client:
            sync = NocoDbDocsSync(root, client=client)
            first = sync.sync(limit=2)
            second = sync.sync(limit=2)
        record(checks, "sync_then_conditional_repeat", first.added == 2 and second.unchanged == 2)
        first_ingest = ingest_manifest(root / "manifest.json", root)
        second_ingest = ingest_manifest(root / "manifest.json", root)
        record(checks, "stable_ingestion", first_ingest.chunks > 0
               and first_ingest.chunk_ids == second_ingest.chunk_ids and not first_ingest.rejected)
        chunks = load_chunks(root / "chunks.jsonl")
        rag_config = RagSettings(enabled=True, runtime_dir=root)
        started = time.perf_counter()
        registry = RetrieverRegistry(
            chunks=chunks, storage_path=root / "indexes/qdrant",
            embedder=DeterministicEmbedder(),
            keyword=Bm25Retriever(chunks, term_map=load_term_map()),
        )
        build_ms = (time.perf_counter() - started) * 1000
        rag = RagRuntime(rag_config, RagModelAdapter(Settings()), registry)
        environment = {"AGENT_MODE": "demo", "RAG_ENABLED": "false",
                       "NOCODB_MCP_URL": "", "NOCODB_MCP_API_KEY": ""}
        with patch.dict("os.environ", environment):
            from agent_server import main

            with patch.object(main, "settings", Settings()), patch.object(
                main, "graph", build_graph(Settings())
            ), patch.object(main, "writer", None), patch.object(
                main.RagRuntime, "load", return_value=rag
            ):
                main.sessions.clear()
                with TestClient(main.app) as client:
                    status = client.get("/api/rag/status").json()
                    record(checks, "configured_status", status["configured"])
                    key = str(uuid4())
                    for prompt in ("link column 怎么用？", "NocoDB grid view 是什么？"):
                        started = time.perf_counter()
                        events = chat(client, prompt, key)
                        questions.append({"query": prompt, "events": events,
                                          "latency_ms": (time.perf_counter() - started) * 1000})
                        record(checks, "cited_answer_" + str(len(questions)), trace_checks(events))
                    record(checks, "multi_turn_session", len(main.sessions[key].turns) == 2)
                    with patch.object(rag, "config", rag_config.model_copy(update={
                        "default_strategy": RetrievalStrategy.BM25,
                    })):
                        unanswered = chat(client, "NocoDB zzzuncoveredzzz")
                    record(checks, "zero_hits_refused", unanswered[-1].get("refused") is True)
                    record(checks, "bounded_retrieval", all(
                        1 <= question["events"][-1].get("retrieval_count", 0) <= 2
                        for question in questions))
                    with patch.object(rag.adapter, "answer", AsyncMock(return_value={
                        "answer": "fabricated", "citation_ids": ["invented"],
                    })):
                        forged = chat(client, "link column 怎么用？")
                    record(checks, "forged_citation_refused", forged[-1].get("refused") is True
                           and not any(event["type"] == "citation" for event in forged))
                    planner = Mock()
                    with patch.object(main, "plan_graph", planner):
                        action = chat(client, "创建一个表")
                        mixed = chat(client, "如何创建关联字段？")
                    record(checks, "chat_never_executes_planner", planner.mock_calls == []
                           and any(event["type"] == "handoff" for event in action)
                           and any(event["type"] == "handoff" for event in mixed))
                    ordinary = chat(client, "统计合成商机金额")
                    record(checks, "ordinary_chat_keeps_readonly_tool", any(
                        event.get("result", {}).get("total_amount") == 56000 for event in ordinary))

                    class MissingWeights:
                        name = "smoke-missing-model"

                        def embed(self, texts):
                            raise RuntimeError("offline model unavailable")

                    degraded = RetrieverRegistry(chunks=chunks, storage_path=root / "degraded",
                                                 embedder=MissingWeights())
                    try:
                        with patch.object(rag, "registry", degraded):
                            events = chat(client, "link column 怎么用？")
                            record(checks, "vector_failure_degrades_visibly", trace_checks(events)
                                   and any(event["type"] == "tool_degraded" for event in events))
                    finally:
                        degraded.close()
                    with patch.object(rag, "registry", None):
                        disabled = chat(client, "NocoDB 如何使用？")
                        record(checks, "unavailable_corpus_refused", disabled[-1].get("refused") is True)
                main.sessions.clear()
        reopened = RetrieverRegistry(chunks=chunks, storage_path=root / "indexes/qdrant",
                                     embedder=DeterministicEmbedder())
        try:
            record(checks, "qdrant_lock_released_on_shutdown", bool(reopened.search(
                "link column", strategy="bm25").hits))
        finally:
            reopened.close()
        original = (root / "chunks.jsonl").read_bytes()
        manifest = json.loads((root / "manifest.json").read_text())
        first_snapshot = next(iter(manifest["documents"].values()))["snapshot_path"]
        (root / first_snapshot).write_text("tampered body")
        invalid = ingest_manifest(root / "manifest.json", root)
        record(checks, "tampered_snapshot_rejected", invalid.rejected == 1)
        record(checks, "invalid_discovery_rejected", reject_discovery(root))
    return {
        "passed": all(check["passed"] for check in checks), "checks": checks,
        "mode": "offline", "corpus_kind": "synthetic_fixture",
        "embedding": "deterministic", "generation": "demo", "model_calls": 0,
        "index_build_ms": build_ms, "corpus_sha256": hashlib.sha256(original).hexdigest(),
        "questions": questions,
        "scope": "MockTransport sync -> ingestion -> real Qdrant/BM25 -> TestClient chat SSE",
    }


def reject_discovery(root):
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200))) as client:
        try:
            NocoDbDocsSync(root, client=client).sync(discovery_url="https://evil.test/docs/")
        except ValueError:
            return True
    return False


def official_sync(limit, offset=0):
    """Fetch an allowlisted small corpus, enforcing robots and sequential rate limits."""
    root = RUNTIME_ROOT / "official"
    started_at = datetime.now(UTC).isoformat()
    requests = []
    responses = []
    discovery_records = []
    policy = RobotFileParser()
    previous_at = 0.0

    def request_hook(request):
        nonlocal previous_at
        url = str(request.url)
        parsed = urlsplit(url)
        if parsed.scheme != "https" or parsed.netloc != "nocodb.com" or not (
            url in {ROBOTS_URL, DEFAULT_DISCOVERY_URL} or parsed.path.startswith("/docs/")
        ):
            raise ValueError("nonofficial URL rejected")
        if url != ROBOTS_URL and not policy.can_fetch(USER_AGENT, url):
            raise ValueError("robots disallows this request")
        interval = max(1.0, float(policy.crawl_delay(USER_AGENT) or 0))
        remaining = interval - (time.monotonic() - previous_at)
        if remaining > 0:
            time.sleep(remaining)
        previous_at = time.monotonic()
        requests.append({"url": url, "conditional": "If-None-Match" in request.headers
                         or "If-Modified-Since" in request.headers})

    with httpx.Client(timeout=25, follow_redirects=False,
                      headers={"User-Agent": USER_AGENT},
                      event_hooks={"request": [request_hook], "response": [lambda response:
                          responses.append({"url": str(response.url), "status": response.status_code})
                      ]}) as client:
        robots = client.get(ROBOTS_URL)
        robots.raise_for_status()
        if robots.status_code != 200:
            raise ValueError("robots must return 200")
        policy.parse(robots.text.splitlines())

        class DiscoveryWindow:
            def get(self, url, **kwargs):
                response = client.get(url, **kwargs)
                if url != DEFAULT_DISCOVERY_URL or response.status_code != 200:
                    return response
                discovered = discover_document_urls(response.text)
                selected = discovered[offset:offset + limit]
                discovery_records.append({
                    "sha256": hashlib.sha256(response.content).hexdigest(),
                    "discovered": len(discovered), "offset": offset, "selected_urls": selected,
                })
                return httpx.Response(200, text="\n".join(selected), request=response.request)

        sync = NocoDbDocsSync(root, client=DiscoveryWindow())
        first = sync.sync(limit=limit)
        second = sync.sync(limit=limit)
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    selected_urls = discovery_records[-1]["selected_urls"]
    documents = [manifest["documents"][url] for url in selected_urls if url in manifest["documents"]]
    checks = []
    record(checks, "limited_real_sync_succeeded", len(documents) == limit and first.failed == 0)
    record(checks, "second_sync_unchanged", second.unchanged == limit and second.failed == 0)
    record(checks, "snapshot_hashes_match", all(
        hashlib.sha256((root / entry["snapshot_path"]).read_bytes()).hexdigest() == entry["content_hash"]
        for entry in documents))
    ingestion = ingest_manifest(root / "manifest.json", root)
    chunks = load_chunks(root / "chunks.jsonl") if ingestion.chunks else []
    record(checks, "official_markdown_ingested", ingestion.documents >= limit
           and ingestion.chunks > 0 and ingestion.rejected == 0
           and set(selected_urls) <= {chunk["source_url"] for chunk in chunks})
    if chunks:
        keyword = Bm25Retriever(chunks)
        query = chunks[0]["title"]
        hits = keyword.search(query)
        record(checks, "official_bm25_returns_provenance", bool(hits)
               and all(hit.source_url in manifest["documents"] for hit in hits))
    return {
        "passed": all(check["passed"] for check in checks), "checks": checks,
        "mode": "official_sync", "started_at": started_at,
        "finished_at": datetime.now(UTC).isoformat(), "limit": limit,
        "discovery_windows": discovery_records,
        "discovery_url": DEFAULT_DISCOVERY_URL,
        "robots": {"url": ROBOTS_URL, "sha256": hashlib.sha256(robots.content).hexdigest(),
                   "status": robots.status_code},
        "requests": requests, "responses": responses,
        "first_sync": first.model_dump(), "second_sync": second.model_dump(),
        "documents": [{key: entry[key] for key in (
            "source_url", "fetch_url", "content_hash", "fetched_at", "status")}
                      for entry in documents],
        "ingestion": {key: ingestion.model_dump()[key] for key in ("documents", "chunks", "rejected")},
        "model_calls": 0, "runtime_directory": "app/agent-runtime/.runtime/rag-smoke/official",
        "limitations": "Small local official snapshot only; no republishing permission, LLM or semantic vector quality conclusion.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--sync", action="store_true")
    parser.add_argument("--limit", type=int, choices=range(1, 6), default=3)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if args.offset < 0:
        parser.error("offset must be nonnegative")
    RUNTIME_ROOT.mkdir(parents=True, exist_ok=True)
    output = args.output or RUNTIME_ROOT / ("offline.json" if args.offline else "official-sync.json")
    try:
        result = offline_smoke() if args.offline else official_sync(args.limit, args.offset)
    except (httpx.HTTPError, OSError, ValueError, TypeError, KeyError, RuntimeError) as exc:
        result = {"passed": False, "mode": "offline" if args.offline else "official_sync",
                  "error": "smoke_failed", "error_type": type(exc).__name__, "model_calls": 0}
        if isinstance(exc, httpx.HTTPStatusError):
            result["http_status"] = exc.response.status_code
    result["recorded_at"] = datetime.now(UTC).isoformat()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                      encoding="utf-8")
    print(json.dumps({"passed": result["passed"], "results_path": str(output)}, ensure_ascii=False))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
