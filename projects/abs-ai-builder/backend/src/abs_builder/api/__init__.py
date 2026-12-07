import asyncio
import fcntl
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from abs_builder.api import auth, builds, plans, runs, sessions, target
from abs_builder.api.errors import error, http_error
from abs_builder.builds.worker import run_worker
from abs_builder.persistence.database import create_database_engine
from abs_builder.plans.service import recover_interrupted_turns
from abs_builder.settings import Settings

API_PREFIX = "/api/v1"
SCHEMA_REVISION = "0001"


class Health(BaseModel):
    status: Literal["ok", "unavailable"]
    schema_status: Literal["ready", "stale"] = Field(serialization_alias="schema")
    operator_configured: bool
    model_configured: bool
    nocodb_configured: bool


def schema_ready(database_path: Path) -> bool:
    if not database_path.is_file():
        return False
    engine = create_database_engine(database_path, read_only=True)
    try:
        with engine.connect() as connection:
            revisions = (
                connection.execute(text("SELECT version_num FROM alembic_version"))
                .scalars()
                .all()
            )
        return revisions == [SCHEMA_REVISION]
    except SQLAlchemyError:
        return False
    finally:
        engine.dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()
    database = create_database_engine(config.resolve_path(config.database_path))

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        path = config.resolve_path(config.database_path).resolve()
        try:
            if not schema_ready(path):
                yield
                return
            with path.with_name(path.name + ".lock").open("a+b") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                recover_interrupted_turns(database)
                stop = asyncio.Event()
                task = (
                    asyncio.create_task(run_worker(database, config, stop))
                    if config.enable_nocodb_write and not config.validation_only
                    else None
                )
                try:
                    yield
                finally:
                    stop.set()
                    if task is not None:
                        await task
        finally:
            database.dispose()

    app = FastAPI(
        title="ABS AI Builder",
        version="0.1.0",
        docs_url=None,
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = config
    app.state.database = database
    app.state.login_attempts = auth.LoginAttempts()
    app.add_exception_handler(StarletteHTTPException, http_error)
    app.include_router(auth.router, prefix=API_PREFIX)
    app.include_router(target.router, prefix=API_PREFIX)
    app.include_router(sessions.router, prefix=API_PREFIX)
    app.include_router(plans.router, prefix=API_PREFIX)
    app.include_router(builds.router, prefix=API_PREFIX)
    app.include_router(runs.router, prefix=API_PREFIX)

    @app.middleware("http")
    async def prevent_caching(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(
        request: Request, _: RequestValidationError
    ) -> JSONResponse:
        return await http_error(request, error(422, "INVALID_INPUT", "请求输入无效。"))

    @app.get(f"{API_PREFIX}/healthz", response_model=Health)
    def health(response: Response, config: auth.AppSettings) -> Health:
        ready = schema_ready(config.resolve_path(config.database_path))
        response.status_code = 200 if ready else 503
        return Health(
            status="ok" if ready else "unavailable",
            schema_status="ready" if ready else "stale",
            operator_configured=config.operator_configured,
            model_configured=config.model_configured,
            nocodb_configured=config.nocodb_configured,
        )

    return app


app = create_app()
