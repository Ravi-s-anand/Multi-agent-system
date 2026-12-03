"""Orchestrator settings (environment driven)."""
from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgentEndpoint:
    key: str           # context key / AgentSpec.key of the agent
    display_name: str  # fallback name until the Agent Card is fetched
    url: str           # base URL; the Agent Card is read from <url>/.well-known/agent-card.json


def _default_agents() -> list[AgentEndpoint]:
    return [
        AgentEndpoint("requirement_analysis", "Requirement Analysis Agent",
                      os.getenv("REQUIREMENT_AGENT_URL", "http://localhost:9001")),
        AgentEndpoint("architecture", "Architecture Design Agent",
                      os.getenv("ARCHITECTURE_AGENT_URL", "http://localhost:9002")),
        AgentEndpoint("security_risk", "Security and Risk Assessment Agent",
                      os.getenv("SECURITY_AGENT_URL", "http://localhost:9003")),
        AgentEndpoint("project_plan", "Project Planning Agent",
                      os.getenv("PLANNING_AGENT_URL", "http://localhost:9004")),
    ]


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    agents: list[AgentEndpoint] = field(default_factory=_default_agents)
    call_timeout_seconds: float = field(default_factory=lambda: _float("AGENT_CALL_TIMEOUT_SECONDS", 120.0))
    call_retries: int = field(default_factory=lambda: _int("AGENT_CALL_RETRIES", 2))
    card_timeout_seconds: float = field(default_factory=lambda: _float("AGENT_CARD_TIMEOUT_SECONDS", 5.0))
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "mock").strip().lower())
    llm_base_url: str = field(default_factory=lambda: os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"))
    llm_api_key: str = field(default_factory=lambda: os.getenv("LLM_API_KEY", ""))
    llm_model: str = field(default_factory=lambda: os.getenv("LLM_MODEL", "gpt-4o-mini"))
    llm_timeout_seconds: float = field(default_factory=lambda: _float("LLM_TIMEOUT_SECONDS", 90.0))
    port: int = field(default_factory=lambda: _int("ORCHESTRATOR_PORT", 8100))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").upper())
