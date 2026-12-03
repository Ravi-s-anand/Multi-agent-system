"""Agent registry: configured endpoints + discovered A2A Agent Cards + health status.

Discovery is A2A-native: an agent is HEALTHY when its Agent Card can be fetched from
``<url>/.well-known/agent-card.json`` and it advertises at least one skill.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from a2a.types import a2a_pb2 as a2a
from a2a.utils.constants import AGENT_CARD_WELL_KNOWN_PATH

from .a2a_client import A2AAgentClient, card_to_dict
from .config import AgentEndpoint

log = logging.getLogger(__name__)

HEALTHY, UNHEALTHY, UNKNOWN = "HEALTHY", "UNHEALTHY", "UNKNOWN"


@dataclass
class AgentInfo:
    endpoint: AgentEndpoint
    card: a2a.AgentCard | None = None
    status: str = UNKNOWN
    last_health_check: datetime | None = None
    error: str | None = None

    @property
    def key(self) -> str:
        return self.endpoint.key

    @property
    def name(self) -> str:
        return self.card.name if self.card else self.endpoint.display_name

    def to_dict(self, include_card: bool = False) -> dict[str, Any]:
        card = self.card
        data: dict[str, Any] = {
            "key": self.key,
            "name": self.name,
            "url": self.endpoint.url,
            "card_url": self.endpoint.url.rstrip("/") + AGENT_CARD_WELL_KNOWN_PATH,
            "status": self.status,
            "last_health_check": self.last_health_check.isoformat() if self.last_health_check else None,
            "error": self.error,
            "description": card.description if card else None,
            "version": card.version if card else None,
            "protocol": (
                f"A2A {card.supported_interfaces[0].protocol_version} / {card.supported_interfaces[0].protocol_binding}"
                if card and card.supported_interfaces else None
            ),
            "skills": [
                {"id": s.id, "name": s.name, "description": s.description, "tags": list(s.tags)}
                for s in (card.skills if card else [])
            ],
        }
        if include_card and card is not None:
            data["agent_card"] = card_to_dict(card)
        return data


class AgentRegistry:
    def __init__(self, endpoints: list[AgentEndpoint], client: A2AAgentClient) -> None:
        self.client = client
        self._agents: dict[str, AgentInfo] = {e.key: AgentInfo(e) for e in endpoints}

    @property
    def keys(self) -> list[str]:
        return list(self._agents)

    def get(self, key: str) -> AgentInfo:
        return self._agents[key]

    def all(self) -> list[AgentInfo]:
        return list(self._agents.values())

    async def check(self, key: str) -> AgentInfo:
        info = self._agents[key]
        try:
            card = await self.client.fetch_card(info.endpoint.url)
            if not card.skills:
                raise ValueError("Agent Card advertises no skills")
            info.card, info.status, info.error = card, HEALTHY, None
        except Exception as exc:  # unreachable, timeout, invalid card
            info.status, info.error = UNHEALTHY, f"{type(exc).__name__}: {exc}"[:300]
            log.warning("Agent %s (%s) unhealthy: %s", key, info.endpoint.url, info.error)
        info.last_health_check = datetime.now(timezone.utc)
        return info

    async def refresh(self) -> list[AgentInfo]:
        await asyncio.gather(*(self.check(k) for k in self._agents))
        return self.all()

    async def card_for(self, key: str) -> a2a.AgentCard:
        """Return the cached Agent Card, re-discovering it if missing or the agent was unhealthy."""
        info = self._agents[key]
        if info.card is None or info.status != HEALTHY:
            await self.check(key)
        if info.card is None:
            raise LookupError(info.error or f"Agent Card for {key} unavailable")
        return info.card
