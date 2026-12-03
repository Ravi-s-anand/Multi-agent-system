"""Public REST API consumed by the React frontend. The frontend never talks to agents directly."""
from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, status

from ..models import Execution
from ..schemas import (
    AgentExecutionOut,
    AgentsResponse,
    AnalyzeRequest,
    AnalyzeResponse,
    ExecutionDetail,
    ExecutionList,
    ExecutionSummary,
    HealthResponse,
    SampleRequirement,
    StatsResponse,
)
from ..services.orchestrator_client import OrchestratorUnavailable
from ..services.samples import SAMPLES

router = APIRouter(prefix="/api")
_AGENT_KEY = re.compile(r"^[a-z_]{1,64}$")
_EXEC_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
VERSION = "1.0.0"


def _summary(e: Execution) -> ExecutionSummary:
    return ExecutionSummary(
        id=e.id,
        title=(e.final_response or {}).get("title"),
        user_input=e.user_input,
        execution_status=e.execution_status,
        created_at=e.created_at,
        completed_at=e.completed_at,
        duration_seconds=e.duration_seconds,
        agents_completed=sum(a.agent_status == "COMPLETED" for a in e.agent_executions),
        agents_total=len(e.agent_executions),
    )


@router.post("/analyze", response_model=AnalyzeResponse, status_code=status.HTTP_202_ACCEPTED,
             summary="Submit a business requirement and start orchestration")
async def analyze(body: AnalyzeRequest, request: Request) -> AnalyzeResponse:
    svc = request.app.state.executions
    execution = await svc.create(body.requirement)
    svc.start(execution.id, body.requirement)
    return AnalyzeResponse(execution_id=execution.id, execution_status=execution.execution_status, created_at=execution.created_at)


@router.get("/executions", response_model=ExecutionList, summary="Execution history (newest first)")
async def list_executions(
    request: Request,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    status_filter: str | None = Query(None, alias="status", pattern="^(PENDING|RUNNING|COMPLETED|PARTIAL|FAILED)$"),
    q: str | None = Query(None, max_length=200, description="Case-insensitive text search in the requirement"),
) -> ExecutionList:
    search = (q or "").strip() or None
    total, rows = await request.app.state.executions.list(limit, offset, status_filter, search)
    return ExecutionList(total=total, items=[_summary(e) for e in rows])


@router.get("/executions/{execution_id}", response_model=ExecutionDetail, summary="Execution details, agent responses and report")
async def get_execution(execution_id: str, request: Request) -> ExecutionDetail:
    if not _EXEC_ID.match(execution_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "execution not found")
    e = await request.app.state.executions.get(execution_id)
    if e is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "execution not found")
    return ExecutionDetail(
        id=e.id, user_input=e.user_input, execution_status=e.execution_status, final_response=e.final_response,
        error_message=e.error_message, logs=e.logs or [], duration_seconds=e.duration_seconds,
        created_at=e.created_at, completed_at=e.completed_at,
        agent_executions=[AgentExecutionOut.model_validate(a) for a in e.agent_executions],
    )


@router.get("/agents", response_model=AgentsResponse, summary="Registered agents and their health (via A2A Agent Cards)")
async def list_agents(request: Request) -> AgentsResponse:
    orchestrator_status, agents = await request.app.state.agents.refresh()
    return AgentsResponse(orchestrator_status=orchestrator_status, agents=agents)


@router.get("/agents/{agent_name}/card", summary="Full A2A Agent Card of one agent (proxied through the orchestrator)")
async def agent_card(agent_name: str, request: Request) -> dict[str, Any]:
    if not _AGENT_KEY.match(agent_name):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "unknown agent")
    try:
        return await request.app.state.orchestrator.agent_card(agent_name)
    except OrchestratorUnavailable as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


@router.get("/workflow", summary="Orchestrator LangGraph workflow (Mermaid)")
async def workflow(request: Request) -> dict[str, Any]:
    try:
        return await request.app.state.orchestrator.workflow()
    except OrchestratorUnavailable as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc


@router.get("/stats", response_model=StatsResponse, summary="Dashboard counters")
async def stats(request: Request) -> StatsResponse:
    return StatsResponse(**await request.app.state.executions.stats())


@router.get("/samples", response_model=list[SampleRequirement], summary="Predefined sample requirements")
async def samples() -> list[SampleRequirement]:
    return SAMPLES


@router.get("/health", response_model=HealthResponse, summary="Backend health")
async def health(request: Request) -> HealthResponse:
    db_ok = await request.app.state.db.ping()
    orch_ok = await request.app.state.orchestrator.healthy()
    return HealthResponse(
        status="ok" if db_ok else "degraded",
        database="up" if db_ok else "down",
        orchestrator="up" if orch_ok else "down",
        version=VERSION,
    )
