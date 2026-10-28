"""Live two-turn smoke via the frontend proxy; never records configuration secrets."""
import json
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[3]


def main():
    records = []
    with httpx.Client(timeout=70) as client:
        health = client.get("http://127.0.0.1:3100/health")
        health.raise_for_status()
        config = health.json()
        assert config["mode"] == "live", "Real-model smoke requires live mode"
        conversation = str(uuid4())
        for prompt, expected_count, expected_total in [
            ("请调用工具统计示例商机的数量、总金额和阶段分组，说明数据来源。", 3, 56000),
            ("继续，使用工具只统计金额不低于 20000 元的商机，给出数量和总金额。", 1, 28000),
        ]:
            events = []
            with client.stream("POST", "http://127.0.0.1:3100/api/chat", json={
                    "conversation_id": conversation, "message": prompt}) as response:
                response.raise_for_status()
                assert "text/event-stream" in response.headers["content-type"]
                for line in response.iter_lines():
                    if line.startswith("data: "):
                        events.append(json.loads(line[6:]))
            assert events[-1]["type"] == "done", "Request failed or did not finish"
            results = [e["result"] for e in events if e["type"] == "tool_result"]
            assert any(r.get("count") == expected_count and r.get("total_amount") == expected_total
                       for r in results), "Expected tool result missing"
            assert any(e["type"] == "text_delta" for e in events), "No streaming text"
            records.append({"prompt": prompt, "events": events, "status": "PASS"})
    report = {"date": datetime.now().astimezone().isoformat(), "health": config,
              "scope": "live model + frontend proxy + SSE + read-only tool + two turns",
              "data": "synthetic sales fixture", "cases": records,
              "not_tested": ["business writes", "AppSpec", "NocoDB", "factory generation"]}
    output = ROOT / "evals/results/agent-runtime-smoke-2026-10-13.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(f"PASS: {len(records)} live streaming/tool turns; model={config['model']}")
    print(f"Evidence: {output}")


if __name__ == "__main__":
    main()
