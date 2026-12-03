"""HTTP client for the internal Master Orchestrator service."""
from __future__ import annotations

import json
import logging
from collections.abc import AsyncIterator
from typing import Any

import httpx

log = logging.getLogger(__name__)


class OrchestratorUnavailable(RuntimeError):
    pass


class OrchestratorClient:
    def __init__(self, http: httpx.AsyncClient, base_url: str) -> None:
        self.http = http
        self.base_url = base_url.rstrip("/")

    async def stream_execution(self, execution_id: str, requirement: str) -> AsyncIterator[dict[str, Any]]:
        """POST /orchestrate and yield NDJSON progress events as they arrive."""
        try:
            async with self.http.stream(
                "POST", f"{self.base_url}/orchestrate",
                json={"execution_id": execution_id, "requirement": requirement},
                timeout=httpx.Timeout(None, connect=5.0),  # long-running stream; overall timeout enforced by caller
            ) as resp:
                if resp.status_code != 200:
                    body = (await resp.aread()).decode(errors="replace")[:300]
                    raise OrchestratorUnavailable(f"orchestrator returned HTTP {resp.status_code}: {body}")
                async for line in resp.aiter_lines():
                    if line.strip():
                        yield json.loads(line)
        except httpx.HTTPError as exc:
            raise OrchestratorUnavailable(f"orchestrator unreachable: {type(exc).__name__}: {exc}") from exc

    async def _get(self, path: str, timeout: float = 15.0) -> Any:
        try:
            resp = await self.http.get(f"{self.base_url}{path}", timeout=timeout)
        except httpx.HTTPError as exc:
            raise OrchestratorUnavailable(f"orchestrator unreachable: {type(exc).__name__}") from exc
        if resp.status_code >= 400:
            raise OrchestratorUnavailable(f"orchestrator returned HTTP {resp.status_code} for {path}")
        return resp.json()

    async def agents(self) -> list[dict[str, Any]]:
        return await self._get("/agents?refresh=true")

    async def agent_card(self, key: str) -> dict[str, Any]:
        return await self._get(f"/agents/{key}/card")

    async def workflow(self) -> dict[str, Any]:
        return await self._get("/workflow")

    async def healthy(self) -> bool:
        try:
            return (await self._get("/health", timeout=3.0)).get("status") == "ok"
        except OrchestratorUnavailable:
            return False
