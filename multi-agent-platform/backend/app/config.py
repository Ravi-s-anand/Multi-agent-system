"""Backend settings (environment driven). Secrets are read from the environment only."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from urllib.parse import quote_plus


def _database_url() -> str:
    explicit = os.getenv("DATABASE_URL")
    if explicit:
        return explicit
    user = quote_plus(os.getenv("POSTGRES_USER", "agentplatform"))
    password = quote_plus(os.getenv("POSTGRES_PASSWORD", ""))
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = os.getenv("POSTGRES_PORT", "5432")
    db = os.getenv("POSTGRES_DB", "agentplatform")
    return f"postgresql+asyncpg://{user}:{password}@{host}:{port}/{db}"


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=_database_url)
    orchestrator_url: str = field(default_factory=lambda: os.getenv("ORCHESTRATOR_URL", "http://localhost:8100").rstrip("/"))
    execution_timeout_seconds: float = field(default_factory=lambda: _float("EXECUTION_TIMEOUT_SECONDS", 900.0))
    cors_origins: list[str] = field(default_factory=lambda: [
        o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080").split(",") if o.strip()
    ])
    port: int = field(default_factory=lambda: int(os.getenv("BACKEND_PORT", "8000")))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").upper())

    @property
    def database_url_safe(self) -> str:
        """Database URL with the password masked, for logging."""
        if "@" not in self.database_url or "://" not in self.database_url:
            return self.database_url
        scheme, rest = self.database_url.split("://", 1)
        creds, host = rest.rsplit("@", 1)
        user = creds.split(":", 1)[0]
        return f"{scheme}://{user}:***@{host}"
