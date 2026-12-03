"""FastAPI application factory for the backend API (Swagger UI at /docs)."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import router
from .config import Settings
from .database import Database
from .services.agent_service import AgentService
from .services.execution_service import ExecutionService
from .services.orchestrator_client import OrchestratorClient

log = logging.getLogger("backend")


def create_app(settings: Settings | None = None, http_client: httpx.AsyncClient | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db = Database(settings.database_url)
        log.info("Connecting to database %s", settings.database_url_safe)
        await db.init()
        http = http_client or httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=5.0))
        orchestrator = OrchestratorClient(http, settings.orchestrator_url)
        agents = AgentService(db, orchestrator)
        app.state.db = db
        app.state.orchestrator = orchestrator
        app.state.agents = agents
        app.state.executions = ExecutionService(db, orchestrator, agents, settings.execution_timeout_seconds)
        log.info("Backend ready (orchestrator at %s)", settings.orchestrator_url)
        yield
        await app.state.executions.shutdown()
        if http_client is None:
            await http.aclose()
        await db.dispose()

    app = FastAPI(
        title="Multi-Agent Orchestration Platform API",
        version="1.0.0",
        description="REST API for submitting business requirements, tracking multi-agent executions and reading reports. "
        "Agent work is delegated to the Master Orchestrator, which talks to the specialist agents over the A2A protocol.",
        lifespan=lifespan,
    )
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET", "POST"], allow_headers=["*"])

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Return field + message only (never echo the submitted input back).
        errors = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": "Invalid request", "errors": errors})

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("Unhandled error")
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    app.include_router(router)
    return app


def run() -> None:
    import uvicorn

    settings = Settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s - %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run(create_app(settings), host="0.0.0.0", port=settings.port, log_level=settings.log_level.lower())
