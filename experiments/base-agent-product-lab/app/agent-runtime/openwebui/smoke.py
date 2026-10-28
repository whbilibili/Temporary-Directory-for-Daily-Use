"""Real read-only model smoke, through our Pipe or authenticated OpenWebUI API."""

import argparse
import asyncio
import json
from datetime import UTC, datetime
from uuid import uuid4

import httpx
from agent_pipe import Pipe
from install import FUNCTION_ID, ROOT, credentials


async def smoke(direct=False):
    marker = "OWUI-CONTEXT-" + uuid4().hex[:8]
    prompts = [f"本轮测试代号是{marker}。请调用 summarize_sales 统计全部合成商机的总金额和数量。",
               "上一轮测试代号是什么？同时调用 summarize_sales 仅统计金额不少于20000的商机。"]
    messages, outputs, events = [], [], []
    if direct:
        pipe = Pipe()
        pipe.valves.BACKEND_URL = "http://127.0.0.1:8100"

        async def emit(event):
            events.append(event)

        async def completion(body):
            return "".join([text async for text in pipe.pipe(
                body, __user__={"id": "smoke-local"}, __chat_id__=marker,
                __event_emitter__=emit,
            )])
    else:
        url, key = credentials()

        async def completion(body):
            async with httpx.AsyncClient(base_url=url,
                                        headers={"Authorization": f"Bearer {key}"},
                                        timeout=100, trust_env=False) as client:
                response = await client.post("/api/chat/completions", json={
                    **body, "model": FUNCTION_ID, "stream": False,
                })
                response.raise_for_status()
                return response.json()["choices"][0]["message"]["content"]

    passed, real_model, error = False, False, None
    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            health = await client.get("http://127.0.0.1:8100/health")
            real_model = health.raise_for_status().json().get("mode") == "live"
            rag_status = (await client.get("http://127.0.0.1:8100/api/rag/status"))
            rag_status = rag_status.raise_for_status().json()
        assert real_model, "backend is not using a real model"
        for prompt in prompts:
            messages.append({"role": "user", "content": prompt})
            answer = await completion({"messages": messages})
            outputs.append(answer)
            messages.append({"role": "assistant", "content": answer})
        assert '"total_amount": 56000' in outputs[0]
        assert '"total_amount": 28000' in outputs[1] and '"count": 1' in outputs[1]
        assert marker in outputs[1], "multi-turn context missing"
        tutorial = await completion({"messages": [{"role": "user", "content": (
            "NocoDB Field Default Value 会改变已有记录吗？请引用官方知识库。"
            if rag_status["configured"] else "NocoDB 教程：如何创建关联字段？请引用官方知识库。"
        )}]})
        outputs.append(tutorial)
        if rag_status["configured"]:
            # Direct Pipe emits source events; API without an emitter returns
            # a source card. Detailed retrieval/refusal validation lives in
            # backend/scripts/rag_live_smoke.py.
            assert any(e["type"] == "source" for e in events) or "https://nocodb.com/docs/" in tutorial
        else:
            assert "知识库未配置" in tutorial or "暂不可用" in tutorial
        passed = True
    except (AssertionError, httpx.HTTPError, KeyError, TypeError, ValueError):
        error = "统计结果、上下文、拒答或连接验证未通过；见本地输出。"
    report = {"timestamp": datetime.now(UTC).isoformat(),
              "transport": "direct-pipe" if direct else "openwebui-api",
              "real_model": real_model, "synthetic_data_only": True,
              "browser_tested": False, "passed": passed, "error": error,
              "outputs": outputs, "events": events}
    path = ROOT / ".runtime" / ("openwebui-direct-smoke.json" if direct
                               else "openwebui-api-smoke.json")
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"passed": passed, "transport": report["transport"],
                      "report": str(path)}, ensure_ascii=False))
    if not passed:
        raise SystemExit(1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--direct", action="store_true")
    asyncio.run(smoke(parser.parse_args().direct))
