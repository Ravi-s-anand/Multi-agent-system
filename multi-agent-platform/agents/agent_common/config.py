"""Environment-driven settings shared by every specialist agent."""
from __future__ import annotations

import os
from dataclasses import dataclass


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    try:
        return float(raw) if raw not in (None, "") else default
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    try:
        return int(raw) if raw not in (None, "") else default
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    llm_base_url: str
    llm_api_key: str
    llm_model: str
    llm_temperature: float
    llm_timeout_seconds: float
    llm_max_retries: int
    mock_latency_seconds: float
    host: str
    port: int
    public_url: str
    log_level: str

    @classmethod
    def from_env(cls, default_port: int = 9000) -> "Settings":
        port = _env_int("AGENT_PORT", default_port)
        public_url = os.getenv("AGENT_PUBLIC_URL") or f"http://localhost:{port}/"
        if not public_url.endswith("/"):
            public_url += "/"
        return cls(
            llm_provider=os.getenv("LLM_PROVIDER", "mock").strip().lower(),
            llm_base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
            llm_api_key=os.getenv("LLM_API_KEY", ""),
            llm_model=os.getenv("LLM_MODEL", "gpt-4o-mini"),
            llm_temperature=_env_float("LLM_TEMPERATURE", 0.2),
            llm_timeout_seconds=_env_float("LLM_TIMEOUT_SECONDS", 90.0),
            llm_max_retries=_env_int("LLM_MAX_RETRIES", 2),
            mock_latency_seconds=_env_float("MOCK_LATENCY_SECONDS", 2.5),
            host=os.getenv("AGENT_HOST", "0.0.0.0"),
            port=port,
            public_url=public_url,
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
        )
