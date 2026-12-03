"""Execution lifecycle: create records, drive the orchestrator stream, persist every progress event."""
from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select

from ..database import Database
from ..models import AGENT_PIPELINE, Agent, AgentExecution, Execution
from ..models.models import utcnow
from .agent_service import AgentService
from .orchestrator_client import OrchestratorClient

log = logging.getLogger(__name__)

# orchestrator call status -> UI agent status (Pending / Running / Completed / Failed / Skipped)
_AGENT_STATUS = {"COMPLETED": "COMPLETED", "SKIPPED": "SKIPPED", "FAILED": "FAILED", "TIMEOUT": "FAILED", "UNAVAILABLE": "FAILED"}
_MAX_LOGS = 500


def _parse_ts(value: Any) -> datetime:
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            pass
    return utcnow()


class ExecutionService:
    def __init__(self, db: Database, orchestrator: OrchestratorClient, agents: AgentService, timeout_seconds: float) -> None:
        self.db = db
        self.orchestrator = orchestrator
        self.agents = agents
        self.timeout_seconds = timeout_seconds
        self._tasks: set[asyncio.Task] = set()

    # ------------------------------------------------------------------ create / start
    async def create(self, requirement: str) -> Execution:
        execution = Execution(id=uuid.uuid4().hex, user_input=requirement, execution_status="PENDING", logs=[])
        execution.agent_executions = [
            AgentExecution(agent_name=key, display_name=name, sequence=i, agent_status="PENDING", attempts=0)
            for i, (key, name) in enumerate(AGENT_PIPELINE, start=1)
        ]
        async with self.db.session() as s:
            s.add(execution)
        log.info("Execution %s created", execution.id)
        return execution

    def start(self, execution_id: str, requirement: str) -> asyncio.Task:
        task = asyncio.create_task(self.run(execution_id, requirement), name=f"execution-{execution_id}")
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    async def shutdown(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    # ------------------------------------------------------------------ run
    async def run(self, execution_id: str, requirement: str) -> None:
        await self._update_execution(execution_id, execution_status="RUNNING")
        finished = False
        try:
            async with asyncio.timeout(self.timeout_seconds):
                async for event in self.orchestrator.stream_execution(execution_id, requirement):
                    await self.apply_event(execution_id, event)
                    if event.get("type") == "execution_completed":
                        finished = True
            if not finished:
                raise RuntimeError("orchestrator stream ended before the execution completed")
        except TimeoutError:
            await self._fail(execution_id, f"Execution exceeded {self.timeout_seconds:.0f}s timeout")
        except asyncio.CancelledError:
            await self._fail(execution_id, "Execution cancelled (backend shutting down)")
            raise
        except Exception as exc:
            log.error("Execution %s failed: %s", execution_id, exc)
            await self._fail(execution_id, str(exc)[:1000])

    async def apply_event(self, execution_id: str, event: dict[str, Any]) -> None:
        etype = event.get("type")
        ts = _parse_ts(event.get("ts"))
        async with self.db.session() as s:
            execution = await s.get(Execution, execution_id)
            if execution is None:
                return
            if etype in ("agent_started", "agent_completed"):
                row = next((a for a in execution.agent_executions if a.agent_name == event.get("agent")), None)
                if row is not None:
                    if etype == "agent_started":
                        row.agent_status, row.started_at, row.input_payload = "RUNNING", ts, event.get("input")
                    else:
                        status = event.get("status", "FAILED")
                        row.agent_status = _AGENT_STATUS.get(status, "FAILED")
                        row.completed_at = ts
                        row.started_at = row.started_at or ts
                        row.input_payload = event.get("input") or row.input_payload
                        row.output_payload = {"output": event.get("output"), "task_state": event.get("task_state"),
                                              "metadata": event.get("metadata") or {}} if event.get("output") is not None else None
                        row.markdown = event.get("markdown")
                        row.a2a_task_id = event.get("task_id")
                        row.attempts = int(event.get("attempts") or 0)
                        row.duration_seconds = event.get("duration_seconds")
                        error = event.get("error")
                        row.error_message = (f"{status}: {error}" if status in ("TIMEOUT", "UNAVAILABLE") else error) if error else None
            elif etype == "execution_completed":
                execution.execution_status = event.get("status", "FAILED")
                execution.final_response = event.get("final_report")
                execution.duration_seconds = event.get("duration_seconds")
                execution.completed_at = ts
                if execution.execution_status == "FAILED" and not execution.error_message:
                    failed = [a.display_name for a in execution.agent_executions if a.agent_status == "FAILED"]
                    execution.error_message = "Failed agents: " + ", ".join(failed) if failed else "Orchestration failed"
            elif etype == "agents_discovered":
                await self.agents.upsert(s, event.get("agents") or [])

            entry = self._log_entry(event, ts)
            if entry:
                execution.logs = [*(execution.logs or []), entry][-_MAX_LOGS:]

    @staticmethod
    def _log_entry(event: dict[str, Any], ts: datetime) -> dict[str, Any] | None:
        etype = event.get("type")
        base = {"ts": ts.isoformat(), "agent": event.get("agent")}
        if etype == "log":
            return {**base, "level": event.get("level", "INFO"), "message": event.get("message", "")}
        if etype == "a2a_message":
            return {**base, "level": "A2A", "agent": event.get("to"), "message": event.get("message", "")}
        if etype == "agent_started":
            return {**base, "level": "A2A", "message": f"SendMessage -> {event.get('name')} ({(event.get('input') or {}).get('a2a', {}).get('endpoint')})"}
        if etype == "execution_started":
            return {**base, "level": "INFO", "message": "Execution started; request handed to the Master Orchestrator"}
        if etype == "execution_completed":
            return {**base, "level": "INFO" if event.get("status") == "COMPLETED" else "WARNING",
                    "message": f"Execution finished with status {event.get('status')} in {event.get('duration_seconds')}s"}
        return None

    async def _update_execution(self, execution_id: str, **values: Any) -> None:
        async with self.db.session() as s:
            execution = await s.get(Execution, execution_id)
            if execution is not None:
                for k, v in values.items():
                    setattr(execution, k, v)

    async def _fail(self, execution_id: str, message: str) -> None:
        now = utcnow()
        async with self.db.session() as s:
            execution = await s.get(Execution, execution_id)
            if execution is None or execution.execution_status in ("COMPLETED", "PARTIAL", "FAILED"):
                return
            execution.execution_status = "FAILED"
            execution.error_message = message
            execution.completed_at = now
            execution.duration_seconds = round((now - execution.created_at.replace(tzinfo=now.tzinfo)).total_seconds(), 2)
            for row in execution.agent_executions:
                if row.agent_status in ("PENDING", "RUNNING"):
                    row.agent_status = "FAILED" if row.agent_status == "RUNNING" else "SKIPPED"
                    row.error_message = message
                    row.completed_at = now
            execution.logs = [*(execution.logs or []), {"ts": now.isoformat(), "level": "ERROR", "agent": None, "message": message}]

    # ------------------------------------------------------------------ queries
    async def list(self, limit: int, offset: int, status: str | None, search: str | None = None) -> tuple[int, list[Execution]]:
        async with self.db.session() as s:
            conditions = []
            if status:
                conditions.append(Execution.execution_status == status)
            if search:
                # Escape LIKE wildcards so the search term is matched literally.
                term = search.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_")
                conditions.append(Execution.user_input.ilike(f"%{term}%", escape="\\"))
            query = select(Execution).where(*conditions)
            count = select(func.count()).select_from(Execution).where(*conditions)
            total = (await s.execute(count)).scalar_one()
            rows = (await s.execute(query.order_by(Execution.created_at.desc()).limit(limit).offset(offset))).scalars().all()
            return total, list(rows)

    async def get(self, execution_id: str) -> Execution | None:
        async with self.db.session() as s:
            return await s.get(Execution, execution_id)

    async def stats(self) -> dict[str, Any]:
        async with self.db.session() as s:
            counts = dict((await s.execute(
                select(Execution.execution_status, func.count()).group_by(Execution.execution_status))).all())
            avg = (await s.execute(select(func.avg(Execution.duration_seconds)).where(
                Execution.execution_status.in_(("COMPLETED", "PARTIAL"))))).scalar()
            agent_counts = dict((await s.execute(select(Agent.agent_status, func.count()).group_by(Agent.agent_status))).all())
        return {
            "total_executions": sum(counts.values()),
            "successful_executions": counts.get("COMPLETED", 0),
            "partial_executions": counts.get("PARTIAL", 0),
            "failed_executions": counts.get("FAILED", 0),
            "running_executions": counts.get("RUNNING", 0) + counts.get("PENDING", 0),
            "active_agents": agent_counts.get("HEALTHY", 0),
            "total_agents": sum(agent_counts.values()),
            "average_duration_seconds": round(float(avg), 2) if avg is not None else None,
        }
