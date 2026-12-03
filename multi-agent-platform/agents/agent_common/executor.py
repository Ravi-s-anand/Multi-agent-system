"""Generic A2A AgentExecutor that runs an ``AgentSpec`` through the LLM."""
from __future__ import annotations

import logging
import time
from typing import Any

from a2a.helpers import get_data_parts, new_data_part, new_task_from_user_message, new_text_part
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.tasks import TaskUpdater

from .llm import LLMClient, LLMError
from .spec import AgentSpec

log = logging.getLogger(__name__)


def _merge_data_parts(parts: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {}
    for item in get_data_parts(parts):
        if isinstance(item, dict):
            payload.update(item)
    return payload


class SpecialistExecutor(AgentExecutor):
    def __init__(self, spec: AgentSpec, llm: LLMClient) -> None:
        self.spec = spec
        self.llm = llm

    async def execute(self, context: RequestContext, event_queue) -> None:
        task = context.current_task
        if task is None:
            task = new_task_from_user_message(context.message)
            await event_queue.enqueue_event(task)
        updater = TaskUpdater(event_queue, task.id, task.context_id)

        requirement = context.get_user_input().strip()
        payload = _merge_data_parts(context.message.parts)
        upstream: dict[str, Any] = payload.get("context") or {}
        execution_id = payload.get("execution_id", "-")

        if not requirement:
            await updater.failed(updater.new_agent_message([new_text_part("Rejected: no requirement text supplied.")]))
            return

        missing = [k for k in self.spec.required_context if k not in upstream]
        if missing:
            log.warning("[%s] execution=%s missing upstream context: %s (continuing)", self.spec.key, execution_id, missing)

        await updater.start_work(
            updater.new_agent_message([new_text_part(f"{self.spec.name} is working ({self.llm.description}).")])
        )
        started = time.perf_counter()
        log.info("[%s] execution=%s task=%s started", self.spec.key, execution_id, task.id)
        try:
            output = await self.llm.generate(self.spec, requirement, upstream)
        except (LLMError, ValueError) as exc:
            log.error("[%s] execution=%s failed: %s", self.spec.key, execution_id, exc)
            await updater.failed(updater.new_agent_message([new_text_part(f"{self.spec.name} failed: {exc}")]))
            return

        duration = round(time.perf_counter() - started, 2)
        result = output.model_dump(mode="json")
        await updater.add_artifact(
            [
                new_data_part({"agent": self.spec.key, "output": result, "missing_context": missing}),
                new_text_part(self.spec.to_markdown(output), media_type="text/markdown"),
            ],
            name=f"{self.spec.key}_result",
            metadata={"duration_seconds": duration, "llm": self.llm.description},
        )
        await updater.complete()
        log.info("[%s] execution=%s completed in %.2fs", self.spec.key, execution_id, duration)

    async def cancel(self, context: RequestContext, event_queue) -> None:
        task = context.current_task
        if task is not None:
            await TaskUpdater(event_queue, task.id, task.context_id).cancel()
