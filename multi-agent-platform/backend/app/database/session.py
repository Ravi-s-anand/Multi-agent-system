"""Async engine/session management and schema initialisation."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from ..models import AGENT_PIPELINE, Agent, AgentExecution, Base, Execution
from ..models.models import utcnow

log = logging.getLogger(__name__)


class Database:
    def __init__(self, url: str) -> None:
        self.engine = create_async_engine(url, pool_pre_ping=True)
        self.sessionmaker = async_sessionmaker(self.engine, expire_on_commit=False)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.sessionmaker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def init(self, retries: int = 15, delay: float = 2.0) -> None:
        """Create tables (idempotent), seed the agent registry and recover interrupted executions."""
        for attempt in range(1, retries + 1):
            try:
                async with self.engine.begin() as conn:
                    await conn.run_sync(Base.metadata.create_all)
                break
            except (OSError, ConnectionError) as exc:  # database container still starting
                if attempt == retries:
                    raise
                log.warning("Database not ready (%s), retry %d/%d", type(exc).__name__, attempt, retries)
                await asyncio.sleep(delay)
        async with self.session() as s:
            existing = set((await s.execute(select(Agent.agent_name))).scalars())
            for key, name in AGENT_PIPELINE:
                if key not in existing:
                    s.add(Agent(agent_name=key, display_name=name, agent_status="UNKNOWN", skills=[]))
            # Executions left running by a previous process can never finish: close them.
            interrupted = (await s.execute(
                select(Execution.id).where(Execution.execution_status.in_(("PENDING", "RUNNING")))
            )).scalars().all()
            if interrupted:
                now = utcnow()
                await s.execute(update(Execution).where(Execution.id.in_(interrupted)).values(
                    execution_status="FAILED", error_message="Interrupted by a backend restart", completed_at=now))
                await s.execute(update(AgentExecution).where(
                    AgentExecution.execution_id.in_(interrupted),
                    AgentExecution.agent_status.in_(("PENDING", "RUNNING")),
                ).values(agent_status="FAILED", error_message="Interrupted by a backend restart", completed_at=now))
                log.warning("Marked %d interrupted executions as FAILED", len(interrupted))

    async def ping(self) -> bool:
        try:
            async with self.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True
        except Exception:
            return False

    async def dispose(self) -> None:
        await self.engine.dispose()
