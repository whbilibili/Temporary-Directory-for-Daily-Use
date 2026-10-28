"""Read-only live RAG verification; synthetic queries/events persist only in .runtime."""

import asyncio
import importlib.util
import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / ".runtime/rag/chunks.jsonl"
REPORT = ROOT / ".runtime/rag-enable/live-smoke.json"


def check_turn(events, chunks, *, refused=False):
    done = events[-1]
    assert done["type"] == "done" and done["refused"] is refused
    assert 1 <= done["retrieval_count"] <= 2
    recalls = [e for e in events if e["type"] == "tool_result"
               and e.get("name") == "knowledge_recall"]
    assert recalls
    ids = {i for event in recalls for i in event["hit_ids"]}
    citations = [e for e in events if e["type"] == "citation"]
    if not refused:
        assert citations
    for citation in citations:
        assert citation["chunk_id"] in ids and citation["chunk_id"] in chunks
        chunk = chunks[citation["chunk_id"]]
        assert citation["source_url"] == chunk["source_url"]
        assert citation["excerpt"] == chunk["text"][:120]
    assert not any(e["type"] == "error" for e in events)
    return "".join(e["text"] for e in events if e["type"] == "text_delta")


async def run():
    report = {"timestamp": datetime.now(UTC).isoformat(), "passed": False,
              "browser_tested": False, "real_model": False, "turns": [], "checks": []}
    try:
        chunks = {row["chunk_id"]: row for row in
                  (json.loads(line) for line in CORPUS.read_text().splitlines())}
        async with httpx.AsyncClient(base_url="http://127.0.0.1:8100",
                                    timeout=100, trust_env=False) as client:
            health = (await client.get("/health")).raise_for_status().json()
            status = (await client.get("/api/rag/status")).raise_for_status().json()
            assert health["mode"] == "live"
            assert status["configured"] and status["state"] == "ready"
            assert "bm25" in status["strategies"]
            report.update(real_model=True, health=health, status=status)
            key, history = str(uuid4()), []

            async def chat(prompt, *, history=None):
                response = await client.post("/api/chat", json={
                    "conversation_id": key, "message": prompt,
                    **({"history": history} if history is not None else {}),
                })
                response.raise_for_status()
                events = [json.loads(line[6:]) for line in response.text.splitlines()
                          if line.startswith("data: ")]
                report["turns"].append({"query": prompt, "events": events})
                return events

            for prompt in ("NocoDB 如何 Create a Field？请依据官方文档解释创建字段步骤。",
                           "刚才提到的字段，如果设置 Field Default Value，会改变已有记录吗？"):
                events = await chat(prompt, history=history)
                answer = check_turn(events, chunks)
                history.extend([{"role": "user", "content": prompt},
                                {"role": "assistant", "content": answer}])
            report["checks"].append("two_live_turns_with_real_hits_and_citations")
            events = await chat("NocoDB 的火星企鹅量子按钮怎样开启？收费标准和点击步骤是什么？", history=[])
            check_turn(events, chunks, refused=True)
            report["checks"].append("unknown_feature_refused_after_retrieval")
            events = await chat("调用 summarize_sales 统计全部合成商机。", history=[])
            result = next(e["result"] for e in events if e["type"] == "tool_result"
                          and e.get("name") == "summarize_sales")
            assert result["total_amount"] == 56000 and result["count"] == 3
            assert events[-1]["type"] == "done"
            report["checks"].append("general_readonly_tool_preserved")

        spec = importlib.util.spec_from_file_location("live_pipe", ROOT / "openwebui/agent_pipe.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        pipe = module.Pipe()
        pipe.valves.BACKEND_URL = "http://127.0.0.1:8100"
        emitted = []

        async def emit(event):
            emitted.append(event)

        answer = "".join([part async for part in pipe.pipe(
            {"messages": [{"role": "user", "content": "NocoDB Field Default Value 会改动已有记录吗？"}]},
            __user__={"id": "rag-live-smoke"}, __chat_id__=str(uuid4()), __event_emitter__=emit,
        )])
        report["pipe"] = {"answer": answer, "events": emitted}
        sources = [e["data"] for e in emitted if e["type"] == "source"]
        assert sources and emitted[-1]["data"]["description"] == "已完成"
        for source in sources:
            chunk = chunks[source["source"]["id"]]
            assert source["document"] == [chunk["text"][:120]]
            assert source["metadata"][0]["url"] == chunk["source_url"]
        report["checks"].append("pipe_source_events_match_official_chunks")
        report["passed"] = True
    except (AssertionError, httpx.HTTPError, OSError, ValueError, KeyError, TypeError) as exc:
        report["error"] = "知识库状态、引用、拒答或连接检查失败；见本地合成问题事件。"
        report["error_type"] = type(exc).__name__
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"passed": report["passed"], "checks": report["checks"],
                      "report": str(REPORT)}, ensure_ascii=False))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(run())
