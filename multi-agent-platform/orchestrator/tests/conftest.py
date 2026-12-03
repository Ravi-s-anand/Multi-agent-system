"""Test harness: the four REAL agent A2A apps served in-process, routed by host name.

The orchestrator talks genuine A2A JSON-RPC to them through an httpx transport, so these
tests cover discovery, message passing, retries, timeouts and failure handling end to end
without opening network ports.
"""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

AGENTS_DIR = Path(__file__).resolve().parents[2] / "agents"
sys.path.insert(0, str(AGENTS_DIR))

from agent_common import Settings as AgentSettings, build_app  # noqa: E402
from architecture_agent import SPEC as ARCH  # noqa: E402
from planning_agent import SPEC as PLAN  # noqa: E402
from requirement_agent import SPEC as REQ  # noqa: E402
from security_agent import SPEC as SEC  # noqa: E402

from app.config import AgentEndpoint, Settings  # noqa: E402

SPECS = {REQ.key: REQ, ARCH.key: ARCH, SEC.key: SEC, PLAN.key: PLAN}
HOSTS = {REQ.key: "req.test", ARCH.key: "arch.test", SEC.key: "sec.test", PLAN.key: "plan.test"}
SAMPLE = ("Analyze the requirements for building an enterprise HR chatbot using RAG. Identify the architecture, "
          "technology stack, security considerations, implementation plan, and estimated risks.")


class HostRouter(httpx.AsyncBaseTransport):
    """Dispatch requests to in-process ASGI apps by host; unknown hosts behave like a down container."""

    def __init__(self, apps: dict[str, object], flaky_posts: dict[str, int] | None = None):
        self.transports = {h: httpx.ASGITransport(app=a) for h, a in apps.items()}
        self.flaky_posts = dict(flaky_posts or {})  # host -> number of POSTs to fail with ConnectError
        self.posts: dict[str, int] = {}

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        host = request.url.host
        if request.method == "POST":
            self.posts[host] = self.posts.get(host, 0) + 1
            if self.flaky_posts.get(host, 0) > 0:
                self.flaky_posts[host] -= 1
                raise httpx.ConnectError("simulated transient network failure", request=request)
        transport = self.transports.get(host)
        if transport is None:
            raise httpx.ConnectError(f"connection refused: {host}", request=request)
        return await transport.handle_async_request(request)


def _boom(requirement, context):
    raise ValueError("simulated LLM outage")


def make_env(*, fail: set[str] = frozenset(), down: set[str] = frozenset(), slow: dict[str, float] | None = None,
             flaky_posts: dict[str, int] | None = None, timeout: float = 10.0, retries: int = 1):
    slow = slow or {}
    apps = {}
    for key, spec in SPECS.items():
        if key in down:
            continue
        host = HOSTS[key]
        agent_settings = AgentSettings(
            llm_provider="mock", llm_base_url="", llm_api_key="", llm_model="m", llm_temperature=0.0,
            llm_timeout_seconds=5, llm_max_retries=0, mock_latency_seconds=slow.get(key, 0.0), host="127.0.0.1",
            port=spec.default_port, public_url=f"http://{host}/", log_level="INFO",
        )
        apps[host] = build_app(replace(spec, mock_output=_boom) if key in fail else spec, agent_settings)
    router = HostRouter(apps, flaky_posts)
    http = httpx.AsyncClient(transport=router, timeout=30)
    settings = Settings(
        agents=[AgentEndpoint(k, SPECS[k].name, f"http://{HOSTS[k]}") for k in SPECS],
        call_timeout_seconds=timeout, call_retries=retries, card_timeout_seconds=2.0,
        llm_provider="mock", port=8100,
    )
    return http, settings, router


@pytest.fixture
def sample() -> str:
    return SAMPLE
