"""Master Orchestrator workflow, modelled as a LangGraph state machine.

    START -> discover_agents -> requirement_analysis --(failed)--> skip_downstream -> aggregate -> END
                                        |(ok)
                                        v
                                  architecture -> security_risk -> project_plan -> aggregate -> END

Every specialist node calls its agent over A2A (``A2AAgentClient``) and passes the
upstream outputs it depends on as the message's DataPart context. Progress is pushed
to an async ``emit`` callback (streamed to the backend as NDJSON).
"""
from __future__ import annotations

import logging
import operator
import time
from datetime import datetime, timezone
from typing import Annotated, Any, Awaitable, Callable, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph

from .a2a_client import COMPLETED, UNAVAILABLE, A2AAgentClient, AgentCallResult
from .agent_registry import HEALTHY, AgentRegistry
from .aggregator import ARCH, PLAN, REQ, SEC, build_final_report, compute_highlights

log = logging.getLogger(__name__)

Emit = Callable[[dict[str, Any]], Awaitable[None]]

# agent key -> upstream context keys it consumes (the A2A hand-offs)
PIPELINE: list[tuple[str, tuple[str, ...]]] = [
    (REQ, ()),
    (ARCH, (REQ,)),
    (SEC, (REQ, ARCH)),
    (PLAN, (REQ, ARCH, SEC)),
]
SKIPPED = "SKIPPED"


class OrchestrationState(TypedDict):
    execution_id: str
    requirement: str
    context: Annotated[dict[str, Any], operator.or_]   # agent key -> structured output (fed downstream)
    results: Annotated[dict[str, Any], operator.or_]   # agent key -> call result incl. status/error/timing
    final_report: dict[str, Any] | None
    status: str


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Orchestrator:
    def __init__(self, registry: AgentRegistry, client: A2AAgentClient, summarizer: Any | None = None) -> None:
        self.registry = registry
        self.client = client
        self.summarizer = summarizer
        self.graph = self._build_graph()

    # ------------------------------------------------------------------ graph
    def _build_graph(self):
        g = StateGraph(OrchestrationState)
        g.add_node("discover_agents", self._discover)
        for key, needs in PIPELINE:
            g.add_node(key, self._make_agent_node(key, needs))
        g.add_node("skip_downstream", self._skip_downstream)
        g.add_node("aggregate", self._aggregate)

        g.add_edge(START, "discover_agents")
        g.add_edge("discover_agents", REQ)
        g.add_conditional_edges(REQ, self._after_requirements, [ARCH, "skip_downstream"])
        g.add_edge(ARCH, SEC)
        g.add_edge(SEC, PLAN)
        g.add_edge(PLAN, "aggregate")
        g.add_edge("skip_downstream", "aggregate")
        g.add_edge("aggregate", END)
        return g.compile()

    def mermaid(self) -> str:
        return self.graph.get_graph().draw_mermaid()

    @staticmethod
    def _emit(config: RunnableConfig) -> Emit:
        return config["configurable"]["emit"]

    # ------------------------------------------------------------------ nodes
    async def _discover(self, state: OrchestrationState, config: RunnableConfig) -> dict:
        emit = self._emit(config)
        agents = await self.registry.refresh()
        healthy = [a for a in agents if a.status == HEALTHY]
        await emit({"type": "log", "level": "INFO",
                    "message": f"Discovered {len(healthy)}/{len(agents)} agents via A2A Agent Cards: "
                               + ", ".join(f"{a.name} [{a.status}]" for a in agents)})
        await emit({"type": "agents_discovered", "agents": [a.to_dict() for a in agents]})
        return {}

    def _make_agent_node(self, key: str, needs: tuple[str, ...]):
        async def node(state: OrchestrationState, config: RunnableConfig) -> dict:
            emit = self._emit(config)
            info = self.registry.get(key)
            context = {k: state["context"][k] for k in needs if k in state["context"]}
            missing = [k for k in needs if k not in context]
            input_payload = {
                "requirement": state["requirement"],
                "context_from": list(context),
                "missing_context": missing,
                "a2a": {"method": "SendMessage", "endpoint": info.endpoint.url, "context_id": state["execution_id"]},
            }
            await emit({"type": "agent_started", "agent": key, "name": info.name, "input": input_payload, "ts": _now()})
            if missing:
                await emit({"type": "log", "level": "WARNING", "agent": key,
                            "message": f"{info.name}: upstream context unavailable ({', '.join(missing)}); continuing with partial context"})
            for src in context:
                await emit({"type": "a2a_message", "from": src, "to": key,
                            "message": f"Passing {src} output to {info.name} as A2A DataPart"})

            started = time.perf_counter()
            try:
                card = await self.registry.card_for(key)
                input_payload["a2a"]["skill"] = card.skills[0].id if card.skills else None
                result = await self.client.send_task(card, state["requirement"], context, state["execution_id"])
            except LookupError as exc:
                result = AgentCallResult(status=UNAVAILABLE, error=f"Agent Card not reachable: {exc}",
                                         duration_seconds=round(time.perf_counter() - started, 2))
            except Exception as exc:  # defensive: never let one agent crash the workflow
                log.exception("Unexpected error calling %s", key)
                result = AgentCallResult(status="FAILED", error=f"{type(exc).__name__}: {exc}",
                                         duration_seconds=round(time.perf_counter() - started, 2))

            record = {
                "agent": key, "name": info.name, "status": result.status, "output": result.output,
                "markdown": result.markdown, "error": result.error, "task_id": result.task_id,
                "task_state": result.task_state, "attempts": result.attempts,
                "duration_seconds": result.duration_seconds, "input": input_payload, "metadata": result.metadata,
            }
            await emit({"type": "agent_completed", **record, "ts": _now()})
            level = "INFO" if result.ok else "ERROR"
            msg = (f"{info.name} completed in {result.duration_seconds}s (A2A task {result.task_id}, attempts {result.attempts})"
                   if result.ok else f"{info.name} {result.status}: {result.error}")
            await emit({"type": "log", "level": level, "agent": key, "message": msg})
            update: dict[str, Any] = {"results": {key: record}}
            if result.ok:
                update["context"] = {key: result.output}
            return update
        node.__name__ = f"call_{key}"
        return node

    @staticmethod
    def _after_requirements(state: OrchestrationState) -> str:
        ok = (state["results"].get(REQ) or {}).get("status") == COMPLETED
        return ARCH if ok else "skip_downstream"

    async def _skip_downstream(self, state: OrchestrationState, config: RunnableConfig) -> dict:
        emit = self._emit(config)
        skipped = {}
        for key, _ in PIPELINE[1:]:
            name = self.registry.get(key).name
            record = {"agent": key, "name": name, "status": SKIPPED, "output": None, "markdown": None,
                      "error": "Skipped: Requirement Analysis failed, downstream agents have no input.",
                      "task_id": None, "task_state": None, "attempts": 0, "duration_seconds": 0.0, "input": None, "metadata": {}}
            skipped[key] = record
            await emit({"type": "agent_completed", **record, "ts": _now()})
        await emit({"type": "log", "level": "ERROR", "message": "Requirement Analysis failed - downstream agents skipped."})
        return {"results": skipped}

    async def _aggregate(self, state: OrchestrationState, config: RunnableConfig) -> dict:
        emit = self._emit(config)
        results = state["results"]
        completed = [k for k, _ in PIPELINE if (results.get(k) or {}).get("status") == COMPLETED]
        status = "COMPLETED" if len(completed) == len(PIPELINE) else ("FAILED" if REQ not in completed else "PARTIAL")
        await emit({"type": "log", "level": "INFO",
                    "message": f"Aggregating {len(completed)}/{len(PIPELINE)} agent responses into the final report"})
        recommendations = None
        if self.summarizer is not None and completed:
            recommendations = await self.summarizer(state["requirement"], results, compute_highlights(results))
        report = build_final_report(state["requirement"], results, status, recommendations)
        return {"final_report": report, "status": status}

    # ------------------------------------------------------------------ entry point
    async def run(self, execution_id: str, requirement: str, emit: Emit) -> dict[str, Any]:
        started = time.perf_counter()
        raw_emit = emit

        async def emit(event: dict[str, Any]) -> None:
            # Every event carries the time it happened, so logs sort correctly downstream.
            event.setdefault("ts", _now())
            await raw_emit(event)

        await emit({"type": "execution_started", "execution_id": execution_id, "ts": _now()})
        initial: OrchestrationState = {"execution_id": execution_id, "requirement": requirement, "context": {},
                                       "results": {}, "final_report": None, "status": "RUNNING"}
        try:
            final = await self.graph.ainvoke(initial, config={"configurable": {"emit": emit}})
            status, report = final["status"], final["final_report"]
        except Exception as exc:
            log.exception("Orchestration %s crashed", execution_id)
            status, report = "FAILED", None
            await emit({"type": "log", "level": "ERROR", "message": f"Orchestration error: {type(exc).__name__}: {exc}"})
        duration = round(time.perf_counter() - started, 2)
        event = {"type": "execution_completed", "execution_id": execution_id, "status": status,
                 "duration_seconds": duration, "final_report": report, "ts": _now()}
        await emit(event)
        return event
