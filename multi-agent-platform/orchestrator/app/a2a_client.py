"""A2A client used by the orchestrator: resolves Agent Cards and sends tasks with timeout + retry.

This is the only module that talks the A2A protocol (a2a-sdk 1.x, JSON-RPC binding).
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.helpers import get_data_parts, new_data_part, new_text_part
from a2a.server.request_handlers.response_helpers import agent_card_to_dict
from a2a.types import a2a_pb2 as a2a
from google.protobuf.json_format import MessageToDict

log = logging.getLogger(__name__)

COMPLETED, FAILED, TIMEOUT, UNAVAILABLE = "COMPLETED", "FAILED", "TIMEOUT", "UNAVAILABLE"


def normalize_numbers(value: Any) -> Any:
    """google.protobuf.Value stores all numbers as doubles: turn 4.0 back into 4."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, dict):
        return {k: normalize_numbers(v) for k, v in value.items()}
    if isinstance(value, list):
        return [normalize_numbers(v) for v in value]
    return value


def card_to_dict(card: a2a.AgentCard) -> dict[str, Any]:
    return agent_card_to_dict(card)


@dataclass
class AgentCallResult:
    status: str                      # COMPLETED | FAILED | TIMEOUT | UNAVAILABLE
    output: dict[str, Any] | None = None
    markdown: str | None = None
    error: str | None = None
    task_id: str | None = None
    task_state: str | None = None
    attempts: int = 0
    duration_seconds: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == COMPLETED


class A2AAgentClient:
    def __init__(self, http: httpx.AsyncClient, timeout_seconds: float, retries: int, card_timeout_seconds: float = 5.0):
        self.http = http
        self.timeout_seconds = timeout_seconds
        self.retries = max(retries, 0)
        self.card_timeout_seconds = card_timeout_seconds
        self._factory = ClientFactory(ClientConfig(httpx_client=http, streaming=False))

    async def fetch_card(self, base_url: str) -> a2a.AgentCard:
        resolver = A2ACardResolver(self.http, base_url)
        return await asyncio.wait_for(resolver.get_agent_card(), timeout=self.card_timeout_seconds)

    async def _send_once(self, card: a2a.AgentCard, message: a2a.Message) -> a2a.Task:
        client = self._factory.create(card)
        task: a2a.Task | None = None
        async for resp in client.send_message(a2a.SendMessageRequest(message=message)):
            if resp.HasField("task"):
                task = resp.task
            elif resp.HasField("message"):
                # Agent answered with a bare Message instead of a Task: wrap it.
                task = a2a.Task(id="", context_id=message.context_id,
                                status=a2a.TaskStatus(state=a2a.TaskState.TASK_STATE_COMPLETED, message=resp.message))
        if task is None:
            raise RuntimeError("agent returned no task")
        return task

    async def send_task(
        self,
        card: a2a.AgentCard,
        requirement: str,
        context: dict[str, Any],
        execution_id: str,
    ) -> AgentCallResult:
        """Send one A2A message (TextPart requirement + DataPart context) and parse the resulting Task."""
        message = a2a.Message(
            role=a2a.Role.ROLE_USER,
            message_id=str(uuid.uuid4()),
            context_id=execution_id,  # one A2A context per platform execution
            parts=[new_text_part(requirement), new_data_part({"execution_id": execution_id, "context": context})],
        )
        started = time.perf_counter()
        last_error = ""
        status = UNAVAILABLE
        attempts = 0
        for attempt in range(1, self.retries + 2):
            attempts = attempt
            try:
                task = await asyncio.wait_for(self._send_once(card, message), timeout=self.timeout_seconds)
                result = self._parse_task(task)
                result.attempts = attempt
                result.duration_seconds = round(time.perf_counter() - started, 2)
                return result  # COMPLETED or FAILED reported by the agent: no retry (agent already retried its LLM)
            except asyncio.TimeoutError:
                status, last_error = TIMEOUT, f"no response within {self.timeout_seconds:.0f}s"
            except (httpx.HTTPError, OSError) as exc:
                status, last_error = UNAVAILABLE, f"{type(exc).__name__}: {exc}"
            except Exception as exc:  # A2A client errors (JSON-RPC errors, HTTP 5xx mapped by the SDK, ...)
                status, last_error = UNAVAILABLE, f"{type(exc).__name__}: {exc}"
            log.warning("A2A call to %s failed (attempt %d/%d): %s", card.name, attempt, self.retries + 1, last_error)
            if attempt <= self.retries:
                await asyncio.sleep(min(0.5 * 2 ** (attempt - 1), 4))
        return AgentCallResult(status=status, error=last_error, attempts=attempts,
                               duration_seconds=round(time.perf_counter() - started, 2))

    @staticmethod
    def _parse_task(task: a2a.Task) -> AgentCallResult:
        state = a2a.TaskState.Name(task.status.state)
        status_text = " ".join(p.text for p in task.status.message.parts if p.HasField("text"))
        if task.status.state != a2a.TaskState.TASK_STATE_COMPLETED:
            return AgentCallResult(status=FAILED, error=status_text or f"task ended in {state}", task_id=task.id, task_state=state)
        output, markdown, metadata = None, None, {}
        for artifact in task.artifacts:
            for item in get_data_parts(artifact.parts):
                if isinstance(item, dict) and "output" in item:
                    output = normalize_numbers(item["output"])
            texts = [p.text for p in artifact.parts if p.HasField("text")]
            if texts:
                markdown = "\n".join(texts)
            if artifact.HasField("metadata"):
                metadata = normalize_numbers(MessageToDict(artifact.metadata))
        if output is None:
            return AgentCallResult(status=FAILED, error="completed task carried no structured output", task_id=task.id, task_state=state)
        return AgentCallResult(status=COMPLETED, output=output, markdown=markdown, task_id=task.id, task_state=state, metadata=metadata)
