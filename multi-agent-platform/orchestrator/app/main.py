"""Master Orchestrator service (internal). Called only by the backend, never by the frontend.

Endpoints
  GET  /health                 liveness
  GET  /agents                 registered agents + health (from their A2A Agent Cards)
  GET  /agents/{key}/card      full A2A Agent Card of one agent
  GET  /workflow               LangGraph workflow as Mermaid
  POST /orchestrate            run an execution, streaming progress events as NDJSON
  POST /orchestrate/sync       run an execution and return only the final event (for curl/Swagger demos)
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from .a2a_client import A2AAgentClient
from .agent_registry import AgentRegistry
from .aggregator import LLMSummarizer
from .config import Settings
from .orchestrator import Orchestrator

log = logging.getLogger("orchestrator")


class OrchestrateRequest(BaseModel):
    requirement: str = Field(min_length=10, max_length=10_000)
    execution_id: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")

    @field_validator("requirement")
    @classmethod
    def strip(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 10:
            raise ValueError("requirement must contain at least 10 non-blank characters")
        return v


def create_app(settings: Settings | None = None, http_client: httpx.AsyncClient | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        http = http_client or httpx.AsyncClient(timeout=httpx.Timeout(settings.call_timeout_seconds + 10, connect=5))
        client = A2AAgentClient(http, settings.call_timeout_seconds, settings.call_retries, settings.card_timeout_seconds)
        registry = AgentRegistry(settings.agents, client)
        summarizer = None
        if settings.llm_provider == "openai" and settings.llm_api_key:
            summarizer = LLMSummarizer(settings.llm_base_url, settings.llm_api_key, settings.llm_model, settings.llm_timeout_seconds)
        app.state.registry = registry
        app.state.orchestrator = Orchestrator(registry, client, summarizer)
        refresh = asyncio.create_task(registry.refresh())  # warm the card cache without blocking startup
        log.info("Orchestrator ready: %d agents configured, final-summary LLM=%s",
                 len(settings.agents), "on" if summarizer else "off (deterministic)")
        yield
        refresh.cancel()
        if http_client is None:
            await http.aclose()

    app = FastAPI(
        title="Master Orchestrator",
        version="1.0.0",
        description="Coordinates the specialist agents over the A2A protocol using a LangGraph workflow.",
        lifespan=lifespan,
    )

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok", "service": "orchestrator"}

    @app.get("/agents")
    async def agents(refresh: bool = Query(True, description="Re-read every Agent Card before answering")) -> list[dict[str, Any]]:
        registry: AgentRegistry = app.state.registry
        if refresh:
            await registry.refresh()
        return [a.to_dict() for a in registry.all()]

    @app.get("/agents/{key}/card")
    async def agent_card(key: str) -> dict[str, Any]:
        registry: AgentRegistry = app.state.registry
        if key not in registry.keys:
            raise HTTPException(404, f"unknown agent '{key}'")
        info = await registry.check(key)
        if info.card is None:
            raise HTTPException(503, info.error or "agent unavailable")
        return info.to_dict(include_card=True)["agent_card"]

    @app.get("/workflow")
    async def workflow() -> dict[str, str]:
        return {"engine": "LangGraph", "mermaid": app.state.orchestrator.mermaid()}

    @app.post("/orchestrate")
    async def orchestrate(req: OrchestrateRequest) -> StreamingResponse:
        execution_id = req.execution_id or uuid.uuid4().hex
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue()

        async def emit(event: dict[str, Any]) -> None:
            await queue.put(event)

        async def runner() -> None:
            try:
                await app.state.orchestrator.run(execution_id, req.requirement, emit)
            finally:
                await queue.put(None)

        task = asyncio.create_task(runner())

        async def stream() -> AsyncIterator[bytes]:
            try:
                while (event := await queue.get()) is not None:
                    yield (json.dumps(event, default=str) + "\n").encode()
            finally:
                if not task.done():
                    log.warning("Client disconnected; execution %s continues in background", execution_id)

        return StreamingResponse(stream(), media_type="application/x-ndjson", headers={"X-Execution-Id": execution_id})

    @app.post("/orchestrate/sync")
    async def orchestrate_sync(req: OrchestrateRequest) -> dict[str, Any]:
        events: list[dict[str, Any]] = []

        async def emit(event: dict[str, Any]) -> None:
            events.append(event)

        final = await app.state.orchestrator.run(req.execution_id or uuid.uuid4().hex, req.requirement, emit)
        final["agents"] = [e for e in events if e["type"] == "agent_completed"]
        final["logs"] = [e for e in events if e["type"] == "log"]
        return final

    return app


def run() -> None:
    import uvicorn

    settings = Settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s - %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    uvicorn.run(create_app(settings), host="0.0.0.0", port=settings.port, log_level=settings.log_level.lower())
