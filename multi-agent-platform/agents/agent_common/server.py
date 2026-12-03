"""Builds the A2A server (Agent Card + JSON-RPC endpoint + /health) for a spec."""
from __future__ import annotations

import logging

import uvicorn
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.tasks import InMemoryTaskStore
from a2a.types import a2a_pb2 as a2a
from a2a.utils.constants import PROTOCOL_VERSION_CURRENT, TransportProtocol
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.routing import Route

from .config import Settings
from .executor import SpecialistExecutor
from .llm import LLMClient
from .spec import AgentSpec


def build_agent_card(spec: AgentSpec, public_url: str) -> a2a.AgentCard:
    return a2a.AgentCard(
        name=spec.name,
        description=spec.description,
        version=spec.version,
        provider=a2a.AgentProvider(organization="Multi-Agent Orchestration Platform", url=public_url),
        supported_interfaces=[
            a2a.AgentInterface(
                url=public_url,
                protocol_binding=TransportProtocol.JSONRPC.value,
                protocol_version=PROTOCOL_VERSION_CURRENT,
            )
        ],
        capabilities=a2a.AgentCapabilities(streaming=False, push_notifications=False),
        default_input_modes=["text/plain", "application/json"],
        default_output_modes=["application/json", "text/markdown"],
        skills=[
            a2a.AgentSkill(
                id=spec.skill_id,
                name=spec.skill_name,
                description=spec.skill_description,
                tags=list(spec.skill_tags),
                examples=list(spec.skill_examples),
                input_modes=["text/plain", "application/json"],
                output_modes=["application/json", "text/markdown"],
            )
        ],
    )


def build_app(spec: AgentSpec, settings: Settings | None = None, llm: LLMClient | None = None) -> Starlette:
    settings = settings or Settings.from_env(spec.default_port)
    llm = llm or LLMClient(settings)
    card = build_agent_card(spec, settings.public_url)
    handler = DefaultRequestHandler(
        agent_executor=SpecialistExecutor(spec, llm),
        task_store=InMemoryTaskStore(),
        agent_card=card,
    )

    async def health(_: Request) -> JSONResponse:
        return JSONResponse({"status": "ok", "agent": spec.key, "name": spec.name, "llm": llm.description})

    routes = [
        *create_agent_card_routes(card),
        *create_jsonrpc_routes(handler, rpc_url="/"),
        Route("/health", health, methods=["GET"]),
    ]
    return Starlette(routes=routes)


def serve(spec: AgentSpec) -> None:
    settings = Settings.from_env(spec.default_port)
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
    )
    # Keep third-party HTTP client logs quiet (they can echo request headers).
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("openai").setLevel(logging.WARNING)
    logging.getLogger(spec.key).info(
        "Starting %s on %s:%d (public url %s, llm=%s)",
        spec.name, settings.host, settings.port, settings.public_url, settings.llm_provider,
    )
    uvicorn.run(build_app(spec, settings), host=settings.host, port=settings.port, log_level=settings.log_level.lower())
