"""Backend test harness: SQLite database + a scripted fake orchestrator speaking the NDJSON event protocol."""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.responses import StreamingResponse

from app.config import Settings
from app.main import create_app

AGENTS = [("requirement_analysis", "Requirement Analysis Agent"), ("architecture", "Architecture Design Agent"),
          ("security_risk", "Security and Risk Assessment Agent"), ("project_plan", "Project Planning Agent")]
SAMPLE = "Analyze the requirements for building an enterprise HR chatbot using RAG and estimate the risks."
TERMINAL = {"COMPLETED", "PARTIAL", "FAILED"}


def scripted_events(execution_id: str, statuses: dict[str, str] | None = None, finish: bool = True) -> list[dict]:
    statuses = statuses or {}
    ts = "2026-12-03T10:00:00+00:00"
    events: list[dict] = [
        {"type": "execution_started", "execution_id": execution_id, "ts": ts},
        {"type": "agents_discovered", "agents": [
            {"key": k, "name": n, "url": f"http://{k}:9000", "status": "HEALTHY", "protocol": "A2A 1.0 / JSONRPC",
             "description": f"{n} description", "skills": [{"id": f"skill_{k}", "name": "Skill", "description": "d", "tags": []}],
             "last_health_check": ts, "error": None} for k, n in AGENTS]},
    ]
    for i, (key, name) in enumerate(AGENTS):
        status = statuses.get(key, "COMPLETED")
        events.append({"type": "agent_started", "agent": key, "name": name, "ts": ts,
                       "input": {"requirement": "x", "context_from": [k for k, _ in AGENTS[:i]], "a2a": {"endpoint": f"http://{key}:9000"}}})
        ok = status == "COMPLETED"
        events.append({"type": "agent_completed", "agent": key, "name": name, "status": status, "ts": ts,
                       "output": {"result": key} if ok else None, "markdown": f"## {name}" if ok else None,
                       "error": None if ok else "simulated problem", "task_id": f"task-{key}" if ok else None,
                       "task_state": "TASK_STATE_COMPLETED" if ok else None, "attempts": 1 if ok else 3,
                       "duration_seconds": 1.5, "input": None, "metadata": {}})
        events.append({"type": "log", "level": "INFO" if ok else "ERROR", "agent": key, "message": f"{name} {status}"})
    if finish:
        overall = "COMPLETED" if all(statuses.get(k, "COMPLETED") == "COMPLETED" for k, _ in AGENTS) else "PARTIAL"
        events.append({"type": "execution_completed", "execution_id": execution_id, "status": overall, "duration_seconds": 6.0,
                       "ts": ts, "final_report": {"title": "Analysis Report — Enterprise HR Chatbot", "status": overall,
                                                  "sections": [{"id": "business_requirement_analysis", "available": True}]}})
    return events


def fake_orchestrator(statuses: dict[str, str] | None = None, finish: bool = True) -> FastAPI:
    app = FastAPI()

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/agents")
    async def agents():
        return scripted_events("x")[1]["agents"]

    @app.get("/agents/{key}/card")
    async def card(key: str):
        return {"name": key, "skills": [{"id": f"skill_{key}"}]}

    @app.get("/workflow")
    async def workflow():
        return {"engine": "LangGraph", "mermaid": "graph TD;"}

    @app.post("/orchestrate")
    async def orchestrate(body: dict):
        async def gen():
            for e in scripted_events(body["execution_id"], statuses, finish):
                await asyncio.sleep(0)
                yield json.dumps(e) + "\n"
        return StreamingResponse(gen(), media_type="application/x-ndjson")

    return app


class DownTransport(httpx.AsyncBaseTransport):
    async def handle_async_request(self, request):
        raise httpx.ConnectError("connection refused", request=request)


@asynccontextmanager
async def backend(tmp_path, *, statuses=None, finish=True, orchestrator_down=False, timeout=30.0):
    transport = DownTransport() if orchestrator_down else httpx.ASGITransport(app=fake_orchestrator(statuses, finish))
    orch_http = httpx.AsyncClient(transport=transport)
    settings = Settings(database_url=f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
                        orchestrator_url="http://orchestrator.test", execution_timeout_seconds=timeout)
    app = create_app(settings, http_client=orch_http)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://backend.test") as client:
            yield app, client
    await orch_http.aclose()


async def wait_terminal(client: httpx.AsyncClient, execution_id: str, timeout: float = 10.0) -> dict:
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while loop.time() < deadline:
        body = (await client.get(f"/api/executions/{execution_id}")).json()
        if body["execution_status"] in TERMINAL:
            return body
        await asyncio.sleep(0.05)
    raise AssertionError("execution did not finish")
