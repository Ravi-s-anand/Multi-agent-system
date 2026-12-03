"""Agent registry persistence: mirrors the orchestrator's A2A Agent Card discovery into the agents table."""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import Database
from ..models import AGENT_PIPELINE, Agent
from ..models.models import utcnow
from .orchestrator_client import OrchestratorClient, OrchestratorUnavailable

log = logging.getLogger(__name__)
_ORDER = {key: i for i, (key, _) in enumerate(AGENT_PIPELINE)}


def _ts(value: Any) -> datetime:
    try:
        return datetime.fromisoformat(value) if isinstance(value, str) else utcnow()
    except ValueError:
        return utcnow()


def agent_to_dict(a: Agent, status_override: str | None = None) -> dict[str, Any]:
    return {
        "agent_name": a.agent_name,
        "display_name": a.display_name,
        "agent_endpoint": a.agent_endpoint,
        "card_url": f"{a.agent_endpoint.rstrip('/')}/.well-known/agent-card.json" if a.agent_endpoint else None,
        "agent_status": status_override or a.agent_status,
        "description": a.description,
        "protocol": a.protocol,
        "skills": a.skills or [],
        "last_error": a.last_error,
        "last_health_check": a.last_health_check,
    }


class AgentService:
    def __init__(self, db: Database, orchestrator: OrchestratorClient) -> None:
        self.db = db
        self.orchestrator = orchestrator

    async def upsert(self, session: AsyncSession, agents: list[dict[str, Any]]) -> None:
        existing = {a.agent_name: a for a in (await session.execute(select(Agent))).scalars()}
        for data in agents:
            key = data.get("key")
            if not key:
                continue
            row = existing.get(key) or Agent(agent_name=key, display_name=data.get("name") or key, skills=[])
            row.display_name = data.get("name") or row.display_name
            row.agent_endpoint = data.get("url")
            row.agent_status = data.get("status", "UNKNOWN")
            row.description = data.get("description") or row.description
            row.protocol = data.get("protocol") or row.protocol
            row.skills = data.get("skills") or row.skills or []
            row.last_error = data.get("error")
            row.last_health_check = _ts(data.get("last_health_check"))
            if key not in existing:
                session.add(row)

    async def refresh(self) -> tuple[str, list[dict[str, Any]]]:
        """Ask the orchestrator to re-read every Agent Card; fall back to last known state if it is down."""
        orchestrator_status = "UP"
        try:
            discovered = await self.orchestrator.agents()
            async with self.db.session() as s:
                await self.upsert(s, discovered)
        except OrchestratorUnavailable as exc:
            log.warning("Agent refresh failed: %s", exc)
            orchestrator_status = "UNREACHABLE"
        async with self.db.session() as s:
            rows = sorted((await s.execute(select(Agent))).scalars(), key=lambda a: _ORDER.get(a.agent_name, 99))
            # Without the orchestrator we cannot vouch for agent health.
            override = "UNKNOWN" if orchestrator_status != "UP" else None
            return orchestrator_status, [agent_to_dict(a, override) for a in rows]
