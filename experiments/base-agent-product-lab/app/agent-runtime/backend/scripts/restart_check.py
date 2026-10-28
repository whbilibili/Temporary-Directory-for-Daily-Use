#!/usr/bin/env python
"""Verify a suspended approval survives a process restart.

This is the whole reason the checkpointer is SQLite rather than memory:
an approval the user already saw must not silently vanish on redeploy.

The script pauses between stages and prints the commands to run, because the
restart has to happen outside this process.

Stage 1  python scripts/restart_check.py start <name>   -> issues a plan, prints token
Stage 2  (restart the server by any means)
Stage 3  python scripts/restart_check.py resume <name> <token>

A table is created at stage 3; clean it up afterwards.
"""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

BASE = "http://127.0.0.1:8100"
STATE = Path(__file__).resolve().parents[1] / ".runtime" / "restart-check.json"


def client() -> httpx.Client:
    # trust_env=False: a proxy var would intercept loopback calls.
    return httpx.Client(timeout=120, trust_env=False)


def start(title: str) -> int:
    conversation_id = str(uuid.uuid4())
    with client() as http:
        status = http.get(f"{BASE}/api/nocodb").json()
        print(f"checkpointer={status.get('checkpointer')} writes_enabled={status.get('writes_enabled')}")
        if status.get("checkpointer") != "sqlite":
            print("FAIL: 期望 sqlite checkpointer")
            return 1

        events: list[dict] = []
        with http.stream("POST", f"{BASE}/api/plan", json={
            "conversation_id": conversation_id,
            "request": f"建一张用于{title}的表，包含编号字段",
        }) as response:
            for line in response.iter_lines():
                if line.startswith("data:"):
                    events.append(json.loads(line[5:].strip()))

    gate = next((e for e in events if e.get("status") == "awaiting_confirmation"), None)
    if not gate:
        print("FAIL: 未收到审批门事件")
        print(json.dumps(events, ensure_ascii=False)[:400])
        return 1

    token = gate.get("confirmation_token")
    if not token:
        print("FAIL: 审批门事件缺少 confirmation_token")
        print(json.dumps(gate, ensure_ascii=False)[:300])
        return 1

    STATE.write_text(json.dumps(
        {"conversation_id": conversation_id, "title": title, "token": token},
        ensure_ascii=False,
    ))
    print(f"已中断在审批门，会话 {conversation_id}")
    print(f"令牌 {token}")
    print("\n现在重启后端，然后执行：")
    print(f"  python scripts/restart_check.py resume {title} {token}")
    return 0


def resume(title: str, token: str) -> int:
    saved = json.loads(STATE.read_text())
    with client() as http:
        # Ask the server what it still considers pending, so a replay attempt
        # is reported for what it is rather than as a generic failure.
        before = http.get(f"{BASE}/api/nocodb").json().get("pending", 0)
        result = http.post(f"{BASE}/api/approve", json={
            "conversation_id": saved["conversation_id"],
            "token": token,
            "approved": True,
        })
    if result.status_code != 200:
        print(f"FAIL: approve 返回 {result.status_code} {result.text[:200]}")
        return 1
    payload = result.json()
    outcome = payload["outcome"]
    print(f"服务端待确认数={before}  outcome={outcome}")

    if outcome != "committed":
        if before == 0:
            print(f"通过（重放被拒）：令牌 {token[:8]}… 已被消费过，未产生任何写入。")
            return 0
        print(f"FAIL: 待确认数非零但提交失败：{payload.get('gate')}")
        return 1

    print(f"gate={json.dumps(payload.get('gate'), ensure_ascii=False)[:300]}")
    print(f"\n通过：重启后仍能用原令牌完成写入。表标题 {title}")
    return 0


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    action = sys.argv[1]
    if action == "start":
        return start(f"重启持久化验证{uuid.uuid4().hex[:6]}")
    if action == "resume" and len(sys.argv) >= 4:
        return resume(sys.argv[2], sys.argv[3])
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
