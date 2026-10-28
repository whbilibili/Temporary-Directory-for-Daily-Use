"""Export/import only our Pipe using a normally authenticated admin API."""

import argparse
import json
import os
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
FUNCTION_ID = "base_agent_runtime"
NAME = "本地 Agent · LangGraph"
KEY_FILE = ROOT / ".runtime/openwebui.env"


def function_form():
    return {"id": FUNCTION_ID, "name": NAME,
            "content": (Path(__file__).parent / "agent_pipe.py").read_text(),
            "meta": {"description": "现有 FastAPI/LangGraph 后端：聊天、只读工具与官方引用"}}


def export(path: Path):
    now = int(time.time())
    record = {**function_form(), "type": "pipe", "is_active": False, "is_global": False,
              "created_at": now, "updated_at": now}
    path.write_text(json.dumps([record], ensure_ascii=False, indent=2) + "\n")
    return path


def credentials():
    values = {**dotenv_values(KEY_FILE), **os.environ}
    key = values.get("OPENWEBUI_API_KEY") or values.get("OPENWEBUI_ACCESS_TOKEN")
    if not key:
        raise ValueError("请先在 .runtime/openwebui.env 配置 OPENWEBUI_API_KEY。")
    url = values.get("OPENWEBUI_URL", "http://127.0.0.1:3000").rstrip("/")
    parsed = urlsplit(url)
    if (parsed.scheme not in {"http", "https"}
            or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
            or parsed.username or parsed.password or parsed.path not in {"", "/"}
            or parsed.query or parsed.fragment):
        raise ValueError("此安装器仅支持本机 OpenWebUI URL。")
    return url, key


def install(client: httpx.Client):
    # Do not use /sync: it deletes functions not in the submitted list.
    records = client.get("/api/v1/functions/list").raise_for_status().json()
    existing = next((row for row in records if row["id"] == FUNCTION_ID), None)
    if existing and (existing.get("name") != NAME or existing.get("type") != "pipe"):
        raise ValueError("同名函数已被其他配置占用，未覆盖。")
    route = f"/api/v1/functions/id/{FUNCTION_ID}"
    if existing:
        client.post(route + "/update", json=function_form()).raise_for_status()
    else:
        existing = client.post("/api/v1/functions/create", json=function_form())
        existing = existing.raise_for_status().json()
    # Preserve all configured valves on update. Defaults work for the existing
    # macOS Docker installation; changing them is an explicit admin action.
    if not existing["is_active"]:
        client.post(route + "/toggle").raise_for_status()
    saved = client.get(route).raise_for_status().json()
    if not saved["is_active"] or saved["content"] != function_form()["content"]:
        raise ValueError("函数安装后校验失败。")
    models = client.get("/api/models").raise_for_status().json()["data"]
    if not any(m["id"] == FUNCTION_ID for m in models):
        raise ValueError("函数已启用但模型列表尚未出现，请检查权限。")
    return {"function_id": FUNCTION_ID, "active": True, "model_visible": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", type=Path, help="只生成可在管理面板导入的 JSON，不需密钥")
    args = parser.parse_args()
    if args.export:
        print(f"Exported: {export(args.export)}")
        return
    try:
        url, key = credentials()
        with httpx.Client(base_url=url, headers={"Authorization": f"Bearer {key}"},
                          timeout=30, trust_env=False, follow_redirects=False) as client:
            result = install(client)
        print(json.dumps(result, ensure_ascii=False))
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        raise SystemExit(f"安装未完成：HTTP {code}。请核对管理员 Key 和 API Key 开关。") from None
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        raise SystemExit("安装未完成：请检查本地连接、管理员凭据和函数状态。") from None


if __name__ == "__main__":
    main()
