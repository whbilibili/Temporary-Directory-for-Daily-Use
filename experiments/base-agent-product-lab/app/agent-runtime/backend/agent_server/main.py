import asyncio
import json
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from langgraph.types import Command
from pydantic import BaseModel, ConfigDict, Field, field_validator

from .app_api import AppBuilderService, create_app_router
from .app_design import create_design_router
from .dynamic_app import DynamicService, create_dynamic_router
from .model import CompatibleModel, DemoModel, Settings
from .nocodb import ALLOWED_WRITES, build_from_env
from .planning import build_plan_graph
from .rag.config import RagSettings
from .runtime import RagModelAdapter, RagRuntime, build_graph, stream_chat_turn

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
settings = Settings.from_env()
graph = build_graph(settings)
rag_runtime = None

# NocoDB write path. Absent unless both URL and key are configured, in which
# case the chat flow is unchanged and only /api/plan is available.
writer = build_from_env()

# Approvals are suspended in a checkpointer, so it has to outlive the process:
# an in-memory saver silently loses every pending confirmation on restart, and
# the user's approval would appear to vanish. Stored under .runtime/, which is
# git-ignored.
CHECKPOINT_DB = Path(__file__).resolve().parents[2] / ".runtime" / "checkpoints.db"
plan_graph = None
_checkpointer_cm = None


def _compile_plan_graph(saver):
    if writer is None:
        return None
    model = CompatibleModel(settings) if settings.mode == "live" else DemoModel()
    return build_plan_graph(writer, model).compile(checkpointer=saver)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Open the SQLite checkpointer for the life of the process."""
    global plan_graph, _checkpointer_cm, rag_runtime
    rag_runtime = await asyncio.to_thread(RagRuntime.load, settings, RagSettings.from_env())
    if writer is not None:
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        CHECKPOINT_DB.parent.mkdir(parents=True, exist_ok=True)
        _checkpointer_cm = AsyncSqliteSaver.from_conn_string(str(CHECKPOINT_DB))
        plan_graph = _compile_plan_graph(await _checkpointer_cm.__aenter__())
    try:
        yield
    finally:
        if rag_runtime is not None:
            rag_runtime.close()
            rag_runtime = None
        if _checkpointer_cm is not None:
            await _checkpointer_cm.__aexit__(None, None, None)
            _checkpointer_cm = None


app = FastAPI(title="Base Agent Runtime", version="0.3.0", lifespan=lifespan)

_app_builder = None


def get_app_builder():
    global _app_builder
    if _app_builder is None:
        _app_builder = AppBuilderService(
            settings, CHECKPOINT_DB.parent / "app-web-runs", writer.client if writer else None,
            writes_enabled=bool(writer and writer.allow_writes),
        )
    return _app_builder


app.include_router(create_app_router(get_app_builder))
_dynamic_builder = None


def get_dynamic_builder():
    global _dynamic_builder
    if _dynamic_builder is None:
        _dynamic_builder = DynamicService(settings, CHECKPOINT_DB.parent / "dynamic-app-runs",
            writer.client if writer else None, writes_enabled=bool(writer and writer.allow_writes))
    return _dynamic_builder


app.include_router(create_design_router(lambda: settings, lambda: CompatibleModel(settings),
                                       lambda spec: get_dynamic_builder().seal(spec)))
app.include_router(create_dynamic_router(get_dynamic_builder))


@dataclass
class Session:
    turns: list[list[dict]] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    touched: float = field(default_factory=time.monotonic)


sessions: OrderedDict[str, Session] = OrderedDict()


class HistoryMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=16000)

    @field_validator("content")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("history content must not be blank")
        return value


class ChatRequest(BaseModel):
    conversation_id: UUID
    message: str = Field(min_length=1, max_length=4000)
    history: list[HistoryMessage] | None = Field(default=None, max_length=20)

    @field_validator("history")
    @classmethod
    def bounded_history(cls, value):
        if value and sum(len(m.content) for m in value) > 64000:
            raise ValueError("history exceeds 64000 characters")
        return value


@app.get("/health")
def health():
    return {"status": "ok", "mode": settings.mode,
            "model": settings.model if settings.mode == "live" else "演示适配器",
            "framework": "LangGraph", "max_rounds": settings.max_rounds}


@app.get("/api/rag/status")
def rag_status():
    return rag_runtime.status() if rag_runtime else {
        "configured": False, "corpus_version": None, "strategies": [],
        "state": "disabled", "degraded": False,
    }


def get_session(key):
    for old_key, session in list(sessions.items()):
        if not session.lock.locked() and time.monotonic() - session.touched > 3600:
            del sessions[old_key]
    if key not in sessions:
        if len(sessions) >= 100:
            idle = next((k for k, s in sessions.items() if not s.lock.locked()), None)
            if idle is None:
                raise HTTPException(503, "会话容量已满，请稍后重试")
            del sessions[idle]
        sessions[key] = Session()
    sessions.move_to_end(key)
    return sessions[key]


@app.post("/api/chat")
async def chat(request: ChatRequest):
    if not request.message.strip():
        raise HTTPException(422, "消息不能为空")
    session = get_session(str(request.conversation_id))
    if session.lock.locked():
        raise HTTPException(409, "当前会话仍在运行，请等待完成")
    await session.lock.acquire()

    async def events():
        def encode(event):
            return "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
        try:
            request_id = uuid4().hex
            yield encode({"type": "meta", "mode": settings.mode, "rag": rag_status(),
                          "conversation_id": str(request.conversation_id),
                          "request_id": request_id})
            # OpenWebUI owns edited/branched history. An explicit empty list
            # resets context too; never combine it with cached tool messages.
            history = ([m.model_dump() for m in request.history]
                       if request.history is not None
                       else [m for turn in session.turns for m in turn])
            rag = rag_runtime or RagRuntime(RagSettings(), RagModelAdapter(settings))
            async for event in stream_chat_turn(
                graph, rag, history, request.message.strip(),
                conversation_id=str(request.conversation_id), request_id=request_id,
            ):
                if event["type"] == "completed":
                    if request.history is None:
                        session.turns = [*session.turns[-9:], event["messages"]]
                    yield encode({"type": "done", **{
                        key: event[key] for key in ("refused", "retrieval_count", "intent")
                        if key in event
                    }})
                else:
                    yield encode(event)
        except TimeoutError:
            yield encode({"type": "error", "message": "请求超过 60 秒，已停止"})
        except RuntimeError as exc:
            yield encode({"type": "error", "message": str(exc)})
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            yield encode({"type": "error", "message": "模型连接或事件解析失败，请检查后端配置"})
        finally:
            session.touched = time.monotonic()
            session.lock.release()

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# ── NocoDB planning with human approval ──────────────────────────────────
class PlanRequest(BaseModel):
    conversation_id: UUID
    request: str = Field(min_length=1, max_length=2000)
    base_id: str | None = None


class ApprovalRequest(BaseModel):
    conversation_id: UUID
    token: str = Field(min_length=1)
    approved: bool


@app.get("/api/nocodb")
def nocodb_status():
    """Reports real state so the UI never claims a capability we do not have."""
    return {
        "configured": writer is not None,
        "writes_enabled": bool(writer and writer.allow_writes),
        "pending": writer.pending_count() if writer else 0,
        "allowlist": sorted(ALLOWED_WRITES),
        "checkpointer": "sqlite" if writer is not None else None,
    }


def _plan_config(conversation_id: UUID) -> dict:
    return {"configurable": {"thread_id": str(conversation_id)}}


@app.post("/api/plan")
async def plan(request: PlanRequest):
    """Generate a table plan. Stops at the approval gate; writes nothing."""
    if plan_graph is None:
        raise HTTPException(503, "NocoDB 未配置：请设置 NOCODB_MCP_URL 与 NOCODB_MCP_API_KEY")
    if not request.request.strip():
        raise HTTPException(422, "需求描述不能为空")

    async def events():
        def encode(event):
            return "data: " + json.dumps(event, ensure_ascii=False) + "\n\n"
        try:
            state = {"messages": [], "request": request.request.strip(),
                     "plan": None, "confirmation_token": None, "outcome": None}
            if request.base_id:
                state["base_id"] = request.base_id
            async with asyncio.timeout(90):
                async for event in plan_graph.astream(
                    state, _plan_config(request.conversation_id), stream_mode="custom",
                ):
                    yield encode(event)
        except TimeoutError:
            yield encode({"type": "error", "message": "规划超过 90 秒，已停止"})
        except (httpx.HTTPError, RuntimeError, ValueError, KeyError, TypeError):
            yield encode({"type": "error", "message": "规划失败，请检查模型与 NocoDB 配置"})
    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/approve")
async def approve(request: ApprovalRequest):
    """Resume the suspended graph. The only path that can commit a write."""
    if plan_graph is None:
        raise HTTPException(503, "NocoDB 未配置")
    events: list[dict] = []

    async def collect():
        async with asyncio.timeout(60):
            async for event in plan_graph.astream(
                Command(resume={"approved": request.approved, "token": request.token}),
                _plan_config(request.conversation_id),
                stream_mode="custom",
            ):
                events.append(event)

    await collect()
    outcome = next((e["outcome"] for e in events if e.get("type") == "outcome"), None)
    gate = next((e for e in reversed(events) if e.get("type") == "gate"), None)
    return {"outcome": outcome, "gate": gate}

