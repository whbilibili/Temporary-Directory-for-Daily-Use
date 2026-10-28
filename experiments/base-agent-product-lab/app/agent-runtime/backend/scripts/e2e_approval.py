#!/usr/bin/env python
"""End-to-end check of the approval gate against the live local NocoDB.

Walks the real HTTP surface: plan -> interrupt -> approve -> verify in NocoDB.
Refuses to run unless NOCODB_ALLOW_WRITES=1, because step 4 creates a table.

Usage:
  NOCODB_MCP_URL=... NOCODB_MCP_API_KEY=... NOCODB_ALLOW_WRITES=1 \
    .venv/bin/python scripts/e2e_approval.py
"""
import json
import os
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from agent_server.nocodb import NocoDBClient, build_from_env

BASE = "http://127.0.0.1:8100"
WRITER = build_from_env()


def step(index: int, title: str) -> None:
    print(f"\n[{index}] {title}")


def existing_titles(nc: NocoDBClient) -> set[str]:
    """Read back real table titles from NocoDB.

    Tool is getTablesList, not listTables; verified against tools/list.
    """
    base_id = os.getenv("NOCODB_BASE_ID", "pp2earb4n1m2tqt")
    rows = nc.call_tool("getTablesList", {"baseId": base_id})
    if isinstance(rows, dict):
        rows = rows.get("list") or rows.get("data") or []
    return {
        row.get("title") for row in rows
        if isinstance(row, dict) and row.get("title")
    }


def main() -> int:
    if WRITER is None:
        print("FAIL: NocoDB 未配置")
        return 1
    if not WRITER.allow_writes:
        print("FAIL: 未设置 NOCODB_ALLOW_WRITES=1，拒绝执行会真实建表的测试")
        print("      这是有意的：确认你清楚本测试会在本地 NocoDB 中创建一张表。")
        return 1

    conversation_id = str(uuid.uuid4())
    table_title = f"E2E审批门验证{uuid.uuid4().hex[:6]}"

    # trust_env=False: a proxy env var in the shell would otherwise
    # intercept loopback calls and return an HTML error page.
    with httpx.Client(timeout=120, trust_env=False) as client:
        step(1, "确认写入状态")
        status = client.get(f"{BASE}/api/nocodb").json()
        print(f"    configured={status['configured']} writes_enabled={status['writes_enabled']} "
              f"allowlist={status['allowlist']}")
        if not status["writes_enabled"]:
            print("FAIL: 服务侧写入未开启")
            return 1

        step(2, "提交规划请求，预期在审批门中断")
        plan_events = []
        with client.stream("POST", f"{BASE}/api/plan",
                           json={"conversation_id": conversation_id,
                                 "request": f"建一张用于{table_title}的表，包含编号和金额两个字段"}) as resp:
            for line in resp.iter_lines():
                if line.startswith("data:"):
                    plan_events.append(json.loads(line[5:].strip()))

        for event in plan_events:
            print(f"    event: {event.get('type')}"
                  f"{'/' + event['status'] if 'status' in event else ''}"
                  f"{' plan=' + str(event.get('plan')) if event.get('plan') else ''}")

        gate = next((e for e in plan_events if e.get("status") == "awaiting_confirmation"), None)
        if not gate:
            print("FAIL: 未收到审批门事件，写入路径未按设计中断")
            return 1
        token = gate["confirmation_token"]
        print(f"    审批令牌: {token[:8]}… 工具: {gate['tool']}")

        step(3, "验证确认前无写入")
        nc = WRITER.client
        titles_before = existing_titles(nc)
        if table_title in titles_before:
            print("FAIL: 确认前表已存在，审批门失效")
            return 1
        print(f"    确认前不存在目标表（当前表数 {len(titles_before)}），符合预期")

        step(4, "提交批准，预期真实写入")
        approved = client.post(f"{BASE}/api/approve", json={
            "conversation_id": conversation_id,
            "token": token,
            "approved": True,
        })
        if approved.status_code != 200:
            print(f"FAIL: approve 返回 {approved.status_code} {approved.text[:200]}")
            return 1
        result = approved.json()
        print(f"    outcome={result['outcome']}")
        print(f"    gate={json.dumps(result.get('gate'), ensure_ascii=False)[:200]}")
        if result["outcome"] != "committed":
            print("FAIL: 批准后未提交")
            return 1

        step(5, "回查 NocoDB 确认对象真实存在")
        titles_after = existing_titles(nc)
        if table_title not in titles_after:
            print(f"FAIL: 回查未找到 {table_title}")
            return 1
        print(f"    已确认表存在于 NocoDB，总表数 {len(titles_before)} -> {len(titles_after)}")

        step(6, "令牌一次性：重复提交应失败")
        replay = client.post(f"{BASE}/api/approve", json={
            "conversation_id": conversation_id,
            "token": token,
            "approved": True,
        })
        print(f"    重放返回 {replay.status_code}（{replay.json().get('outcome')}）")
        if replay.status_code == 200 and replay.json().get("outcome") == "committed":
            print("FAIL: 同一令牌被提交了两次")
            return 1
        print("    一次性令牌约束生效")

    print("\n全部通过。注意：测试表已真实创建，"
          f"标题 {table_title}，可在 NocoDB 中查看或手动删除。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
