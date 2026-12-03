"""Orchestration workflow over real A2A: happy path, context hand-offs, failures, timeouts, retries."""
from __future__ import annotations

from app.a2a_client import A2AAgentClient, normalize_numbers
from app.agent_registry import AgentRegistry
from app.orchestrator import Orchestrator
from conftest import HOSTS, make_env


async def _run(sample: str, **env_kwargs):
    http, settings, router = make_env(**env_kwargs)
    client = A2AAgentClient(http, settings.call_timeout_seconds, settings.call_retries, settings.card_timeout_seconds)
    orch = Orchestrator(AgentRegistry(settings.agents, client), client)
    events: list[dict] = []

    async def emit(e):
        events.append(e)

    async with http:
        final = await orch.run("exec-test", sample, emit)
    agents = {e["agent"]: e for e in events if e["type"] == "agent_completed"}
    return final, agents, events, router


async def test_happy_path_runs_all_agents_in_order_and_builds_report(sample):
    final, agents, events, _ = await _run(sample)
    assert final["status"] == "COMPLETED"
    types = [e["type"] for e in events]
    assert types[0] == "execution_started" and types[-1] == "execution_completed"
    assert "agents_discovered" in types
    started = [e["agent"] for e in events if e["type"] == "agent_started"]
    assert started == ["requirement_analysis", "architecture", "security_risk", "project_plan"]
    assert all(a["status"] == "COMPLETED" and a["task_state"] == "TASK_STATE_COMPLETED" for a in agents.values())

    # A2A hand-offs: each agent received exactly its upstream outputs
    assert agents["architecture"]["input"]["context_from"] == ["requirement_analysis"]
    assert agents["project_plan"]["input"]["context_from"] == ["requirement_analysis", "architecture", "security_risk"]
    assert agents["project_plan"]["input"]["a2a"]["skill"] == "plan_project"
    assert sum(e["type"] == "a2a_message" for e in events) == 6
    stamps = [e["ts"] for e in events]  # every event is timestamped, in emission order
    assert all(stamps) and stamps == sorted(stamps)

    report = final["final_report"]
    assert [s["id"] for s in report["sections"]] == [
        "business_requirement_analysis", "proposed_architecture", "technology_stack",
        "security_risk_assessment", "implementation_roadmap", "final_recommendations"]
    assert all(s["available"] for s in report["sections"])
    assert report["title"] == "Analysis Report — Enterprise HR Chatbot"
    assert isinstance(report["highlights"]["duration_weeks"], int)  # protobuf float normalised
    assert "### Technology stack" not in report["sections"][1]["markdown"]  # moved to its own section
    assert report["architecture_diagram"].startswith("flowchart LR")


async def test_requirement_failure_skips_downstream_agents(sample):
    final, agents, _, router = await _run(sample, fail={"requirement_analysis"})
    assert final["status"] == "FAILED"
    assert agents["requirement_analysis"]["status"] == "FAILED"
    assert "simulated LLM outage" in agents["requirement_analysis"]["error"]
    assert {agents[k]["status"] for k in ("architecture", "security_risk", "project_plan")} == {"SKIPPED"}
    assert router.posts.get(HOSTS["architecture"], 0) == 0  # never called over A2A


async def test_unavailable_agent_yields_partial_result(sample):
    final, agents, _, _ = await _run(sample, down={"security_risk"}, retries=1)
    assert final["status"] == "PARTIAL"
    assert agents["security_risk"]["status"] == "UNAVAILABLE"
    assert agents["project_plan"]["status"] == "COMPLETED"
    assert agents["project_plan"]["input"]["missing_context"] == ["security_risk"]
    sections = {s["id"]: s for s in final["final_report"]["sections"]}
    assert sections["security_risk_assessment"]["available"] is False
    assert "unavailable" in sections["security_risk_assessment"]["markdown"]


async def test_slow_agent_times_out(sample):
    final, agents, _, _ = await _run(sample, slow={"project_plan": 3.0}, timeout=0.5, retries=0)
    assert agents["project_plan"]["status"] == "TIMEOUT"
    assert final["status"] == "PARTIAL"


async def test_transient_failure_is_retried(sample):
    final, agents, _, router = await _run(sample, flaky_posts={HOSTS["architecture"]: 1}, retries=2)
    assert final["status"] == "COMPLETED"
    assert agents["architecture"]["attempts"] == 2
    assert router.posts[HOSTS["architecture"]] == 2


def test_normalize_numbers():
    assert normalize_numbers({"a": 4.0, "b": [1.5, 2.0], "c": "x"}) == {"a": 4, "b": [1.5, 2], "c": "x"}


def test_workflow_graph_is_exported_as_mermaid():
    http, settings, _ = make_env()
    client = A2AAgentClient(http, 1, 0)
    mermaid = Orchestrator(AgentRegistry(settings.agents, client), client).mermaid()
    for node in ("discover_agents", "requirement_analysis", "skip_downstream", "aggregate"):
        assert node in mermaid
