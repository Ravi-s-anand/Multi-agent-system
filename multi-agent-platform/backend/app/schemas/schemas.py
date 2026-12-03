"""Pydantic request/response models for the public REST API."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class AnalyzeRequest(BaseModel):
    requirement: str = Field(min_length=20, max_length=8000, description="Business requirement / project request in plain text")

    @field_validator("requirement")
    @classmethod
    def clean(cls, v: str) -> str:
        v = _CONTROL_CHARS.sub("", v).strip()
        if len(v) < 20:
            raise ValueError("requirement must contain at least 20 meaningful characters")
        if len(v.split()) < 4:
            raise ValueError("requirement must contain at least 4 words")
        return v


class AnalyzeResponse(BaseModel):
    execution_id: str
    execution_status: str
    created_at: datetime


class AgentExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    agent_name: str
    display_name: str
    sequence: int
    agent_status: str
    input_payload: dict[str, Any] | None = None
    output_payload: dict[str, Any] | None = None
    markdown: str | None = None
    a2a_task_id: str | None = None
    attempts: int = 0
    duration_seconds: float | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error_message: str | None = None


class ExecutionSummary(BaseModel):
    id: str
    title: str | None
    user_input: str
    execution_status: str
    created_at: datetime
    completed_at: datetime | None
    duration_seconds: float | None
    agents_completed: int
    agents_total: int


class ExecutionList(BaseModel):
    total: int
    items: list[ExecutionSummary]


class ExecutionDetail(BaseModel):
    id: str
    user_input: str
    execution_status: str
    final_response: dict[str, Any] | None
    error_message: str | None
    logs: list[dict[str, Any]]
    duration_seconds: float | None
    created_at: datetime
    completed_at: datetime | None
    agent_executions: list[AgentExecutionOut]


class AgentOut(BaseModel):
    agent_name: str
    display_name: str
    agent_endpoint: str | None
    card_url: str | None = None
    agent_status: str
    description: str | None
    protocol: str | None
    skills: list[dict[str, Any]]
    last_error: str | None
    last_health_check: datetime | None


class AgentsResponse(BaseModel):
    orchestrator_status: str
    agents: list[AgentOut]


class StatsResponse(BaseModel):
    total_executions: int
    successful_executions: int
    partial_executions: int
    failed_executions: int
    running_executions: int
    active_agents: int
    total_agents: int
    average_duration_seconds: float | None


class HealthResponse(BaseModel):
    status: str
    database: str
    orchestrator: str
    version: str


class SampleRequirement(BaseModel):
    id: str
    title: str
    requirement: str
