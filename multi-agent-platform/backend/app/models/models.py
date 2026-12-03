"""SQLAlchemy ORM models: executions, agent_executions, agents."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# JSONB on PostgreSQL, plain JSON elsewhere (SQLite in unit tests).
JSONType = JSON().with_variant(JSONB(), "postgresql")

# (agent key, display name) in execution order - mirrors the orchestrator's LangGraph pipeline.
AGENT_PIPELINE: list[tuple[str, str]] = [
    ("requirement_analysis", "Requirement Analysis Agent"),
    ("architecture", "Architecture Design Agent"),
    ("security_risk", "Security and Risk Assessment Agent"),
    ("project_plan", "Project Planning Agent"),
]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Execution(Base):
    __tablename__ = "executions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_input: Mapped[str] = mapped_column(Text, nullable=False)
    # PENDING | RUNNING | COMPLETED | PARTIAL | FAILED
    execution_status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING", index=True)
    final_response: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    logs: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    agent_executions: Mapped[list["AgentExecution"]] = relationship(
        back_populates="execution", cascade="all, delete-orphan", order_by="AgentExecution.sequence", lazy="selectin"
    )


class AgentExecution(Base):
    __tablename__ = "agent_executions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    execution_id: Mapped[str] = mapped_column(ForeignKey("executions.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)          # agent key
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    # PENDING | RUNNING | COMPLETED | FAILED | SKIPPED
    agent_status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    input_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    output_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONType, nullable=True)
    markdown: Mapped[str | None] = mapped_column(Text, nullable=True)
    a2a_task_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    execution: Mapped[Execution] = relationship(back_populates="agent_executions")


class Agent(Base):
    __tablename__ = "agents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)   # agent key
    display_name: Mapped[str] = mapped_column(String(128), nullable=False)
    agent_endpoint: Mapped[str | None] = mapped_column(String(256), nullable=True)
    # HEALTHY | UNHEALTHY | UNKNOWN
    agent_status: Mapped[str] = mapped_column(String(16), nullable=False, default="UNKNOWN")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    protocol: Mapped[str | None] = mapped_column(String(64), nullable=True)
    skills: Mapped[list[dict[str, Any]]] = mapped_column(JSONType, nullable=False, default=list)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_health_check: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
