from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from .adapters import LocalABSAdapter, NocoDBApplicationBuilder, NocoDBMCPProbe
from .mcp import MCPClient, MCPConnectionConfig, MCPError
from .models import ConfirmRequest, CreateTaskRequest, ExecuteRequest, RealExecuteRequest, TaskSummary
from .plan_markdown import render_plan_markdown
from .service import ABSAgentService, AgentError
from .store import JsonTaskStore


def create_app(
    data_dir: Path | None = None,
    nocodb_probe: NocoDBMCPProbe | None = None,
    canary_evidence_path: Path | None = None,
    nocodb_app_builder: NocoDBApplicationBuilder | None = None,
    real_app_evidence_path: Path | None = None,
) -> FastAPI:
    resolved_data_dir = data_dir or Path(os.getenv("ABS_DATA_DIR", ".runtime"))
    service = ABSAgentService(JsonTaskStore(resolved_data_dir), LocalABSAdapter(resolved_data_dir))
    app = FastAPI(title="ABS 智能助手", version="0.1.0")
    app.state.agent_service = service
    app.state.nocodb_probe = nocodb_probe
    app.state.canary_evidence_path = canary_evidence_path or _canary_evidence_from_environment()
    app.state.nocodb_app_builder = nocodb_app_builder
    app.state.real_app_evidence_path = real_app_evidence_path or _real_app_evidence_from_environment()
    app.state.data_dir = resolved_data_dir

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "adapter": service.adapter.platform_name, "version": "0.1.0"}

    @app.get("/api/platform/probe")
    def platform_probe() -> dict:
        probe = app.state.nocodb_probe
        if probe is None:
            try:
                probe = _probe_from_environment()
            except (MCPError, OSError, ValueError) as exc:
                raise HTTPException(
                    status_code=503,
                    detail={"code": "PROBE_NOT_CONFIGURED", "message": str(exc)},
                ) from exc
        if probe is None:
            raise HTTPException(
                status_code=503,
                detail={
                    "code": "PROBE_NOT_CONFIGURED",
                    "message": "未配置 ABS_NOCODB_MCP_CONFIG 和 ABS_NOCODB_BASE_ID",
                },
            )
        try:
            return probe.probe()
        except MCPError as exc:
            raise HTTPException(
                status_code=502,
                detail={"code": "PROBE_FAILED", "message": str(exc)},
            ) from exc

    @app.get("/api/evidence/nocodb-canary")
    def nocodb_canary_evidence() -> dict:
        path = app.state.canary_evidence_path
        if path is None or not path.is_file():
            raise HTTPException(
                status_code=404,
                detail={"code": "CANARY_EVIDENCE_NOT_FOUND", "message": "未配置真实写入证据"},
            )
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HTTPException(
                status_code=500,
                detail={"code": "CANARY_EVIDENCE_INVALID", "message": "真实写入证据无法读取"},
            ) from exc
        if not isinstance(value, dict) or value.get("mode") != "controlled_live_write":
            raise HTTPException(
                status_code=500,
                detail={"code": "CANARY_EVIDENCE_INVALID", "message": "真实写入证据格式无效"},
            )
        return value

    @app.get("/api/evidence/real-application")
    def real_application_evidence() -> dict:
        path = app.state.real_app_evidence_path
        if path is None or not path.is_file():
            raise HTTPException(
                status_code=404,
                detail={"code": "REAL_APP_EVIDENCE_NOT_FOUND", "message": "未配置真实应用证据"},
            )
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HTTPException(
                status_code=500,
                detail={"code": "REAL_APP_EVIDENCE_INVALID", "message": "真实应用证据无法读取"},
            ) from exc
        if not isinstance(value, dict) or value.get("mode") != "confirmed_plan_execution":
            raise HTTPException(
                status_code=500,
                detail={"code": "REAL_APP_EVIDENCE_INVALID", "message": "真实应用证据格式无效"},
            )
        return value

    @app.post("/api/tasks", response_model=TaskSummary)
    def create_task(request: CreateTaskRequest) -> dict:
        return service.create_task(request)

    @app.get("/api/tasks/{task_id}", response_model=TaskSummary)
    def get_task(task_id: str) -> dict:
        return _handle(lambda: service.get_task(task_id))

    @app.get("/api/tasks/{task_id}/plan.md", response_class=PlainTextResponse)
    def get_plan_markdown(task_id: str) -> str:
        task = _handle(lambda: service.get_task(task_id))
        return render_plan_markdown(task["plan"])

    @app.post("/api/tasks/{task_id}/confirm", response_model=TaskSummary)
    def confirm(task_id: str, request: ConfirmRequest) -> dict:
        return _handle(lambda: service.confirm(task_id, request.plan_hash, request.actor_ref))

    @app.post("/api/tasks/{task_id}/execute", response_model=TaskSummary)
    def execute(task_id: str, request: ExecuteRequest) -> dict:
        return _handle(lambda: service.execute(task_id, request.confirmation_id))

    @app.post("/api/tasks/{task_id}/execute/nocodb", response_model=TaskSummary)
    def execute_nocodb(task_id: str, request: RealExecuteRequest) -> dict:
        builder = app.state.nocodb_app_builder
        if builder is None:
            try:
                builder = _nocodb_app_builder_from_environment(app.state.data_dir, task_id)
            except (MCPError, OSError, ValueError) as exc:
                raise HTTPException(
                    status_code=503,
                    detail={"code": "LIVE_EXECUTION_NOT_CONFIGURED", "message": str(exc)},
                ) from exc
        return _handle(lambda: service.execute_live(task_id, request.confirmation_id, builder))

    static_dir = Path(__file__).parent / "static"

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    app.mount("/static", StaticFiles(directory=static_dir), name="static")
    return app


def _handle(action):
    try:
        return action()
    except AgentError as exc:
        raise HTTPException(status_code=exc.status_code, detail={"code": exc.code, "message": str(exc)}) from exc


def _probe_from_environment() -> NocoDBMCPProbe | None:
    config_path = os.getenv("ABS_NOCODB_MCP_CONFIG")
    base_id = os.getenv("ABS_NOCODB_BASE_ID")
    if not config_path or not base_id:
        return None
    config = MCPConnectionConfig.from_toml(
        Path(config_path),
        os.getenv("ABS_NOCODB_MCP_SERVER"),
    )
    return NocoDBMCPProbe(MCPClient(config), base_id)


def _canary_evidence_from_environment() -> Path | None:
    configured = os.getenv("ABS_NOCODB_CANARY_EVIDENCE")
    if configured:
        return Path(configured)
    default = Path("evidence/nocodb-write-canary-2026-10-28.json")
    return default if default.is_file() else None


def _real_app_evidence_from_environment() -> Path | None:
    configured = os.getenv("ABS_NOCODB_REAL_APP_EVIDENCE")
    if configured:
        return Path(configured)
    default = Path("evidence/real-application-execution-2026-10-29.json")
    return default if default.is_file() else None


def _nocodb_app_builder_from_environment(data_dir: Path, task_id: str) -> NocoDBApplicationBuilder:
    if os.getenv("ABS_ENABLE_NOCODB_WRITE") != "YES":
        raise ValueError("真实写入未启用：需要 ABS_ENABLE_NOCODB_WRITE=YES")
    config_path = os.getenv("ABS_NOCODB_MCP_CONFIG")
    base_id = os.getenv("ABS_NOCODB_BASE_ID")
    expected_title = os.getenv("ABS_NOCODB_EXPECTED_BASE_TITLE")
    if not config_path or not base_id or not expected_title:
        raise ValueError(
            "缺少 ABS_NOCODB_MCP_CONFIG、ABS_NOCODB_BASE_ID 或 ABS_NOCODB_EXPECTED_BASE_TITLE"
        )
    config = MCPConnectionConfig.from_toml(
        Path(config_path),
        os.getenv("ABS_NOCODB_MCP_SERVER"),
    )
    journal = data_dir / "nocodb-live" / f"{task_id}.jsonl"
    journal.parent.mkdir(parents=True, exist_ok=True)

    def checkpoint(event: dict) -> None:
        item = {"recorded_at": datetime.now(UTC).isoformat(), **event}
        with journal.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(item, ensure_ascii=False, sort_keys=True) + "\n")
        journal.chmod(0o600)

    return NocoDBApplicationBuilder(
        MCPClient(config),
        base_id,
        expected_title,
        enabled=True,
        checkpoint=checkpoint,
    )


app = create_app()


def main() -> None:
    uvicorn.run(
        "abs_agent.api:app",
        host=os.getenv("ABS_HOST", "127.0.0.1"),
        port=int(os.getenv("ABS_PORT", "8000")),
        reload=False,
    )


if __name__ == "__main__":
    main()

