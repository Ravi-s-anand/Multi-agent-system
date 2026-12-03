"""All four specialist agents: spec validity, Agent Cards, and a full A2A context-passing chain."""
from __future__ import annotations

from dataclasses import replace

import httpx
import pytest
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.helpers import get_data_parts, new_data_part, new_text_part
from a2a.types import a2a_pb2 as a2a

from agent_common import Settings, build_app
from architecture_agent import SPEC as ARCH
from planning_agent import SPEC as PLAN
from requirement_agent import SPEC as REQ
from security_agent import SPEC as SEC

ALL = [REQ, ARCH, SEC, PLAN]
HR = ("Analyze the requirements for building an enterprise HR chatbot using RAG. Identify the architecture, "
      "technology stack, security considerations, implementation plan, and estimated risks.")
RETAIL = "We need to build a customer order tracking portal for our retail stores."
BASE = "http://testserver/"
SETTINGS = Settings(
    llm_provider="mock", llm_base_url="", llm_api_key="", llm_model="m", llm_temperature=0.0,
    llm_timeout_seconds=5, llm_max_retries=0, mock_latency_seconds=0, host="127.0.0.1",
    port=9000, public_url=BASE, log_level="INFO",
)


def _chain_mock(requirement: str) -> dict:
    """Run every mock in order, feeding outputs forward (no network)."""
    ctx: dict = {}
    for spec in ALL:
        ctx[spec.key] = spec.mock_output(requirement, ctx).model_dump(mode="json")
    return ctx


@pytest.mark.parametrize("requirement", [HR, RETAIL])
def test_every_mock_validates_and_renders(requirement):
    ctx = {}
    for spec in ALL:
        out = spec.mock_output(requirement, ctx)
        spec.output_model.model_validate(out.model_dump())
        assert spec.to_markdown(out).startswith("## ")
        assert requirement in spec.build_prompt(requirement, ctx)
        ctx[spec.key] = out.model_dump(mode="json")


def test_specs_have_unique_keys_ports_and_skills():
    assert len({s.key for s in ALL}) == 4
    assert [s.default_port for s in ALL] == [9001, 9002, 9003, 9004]
    assert len({s.skill_id for s in ALL}) == 4


def test_downstream_mocks_use_upstream_context():
    ctx = _chain_mock(HR)
    arch_ids = {i for c in ctx["architecture"]["components"] for i in c["addresses"]}
    assert {"FR-03", "FR-04"} <= arch_ids  # ingestion + grounded answers mapped to components
    affected = {a for r in ctx["security_risk"]["risks"] for a in r["affected_components"]}
    assert "Retrieval Service" in affected and "LLM Gateway" in affected
    tasks = [t for ph in ctx["project_plan"]["phases"] for t in ph["key_tasks"]]
    assert any(t.startswith("Mitigate SR-") for t in tasks)
    assert any("FR-01" in t for t in tasks)


def test_plan_timeline_is_consistent():
    plan = _chain_mock(HR)["project_plan"]
    last = plan["phases"][-1]
    assert plan["total_duration_weeks"] == last["start_week"] + last["duration_weeks"] - 1
    assert plan["milestones"][-1]["week"] == plan["total_duration_weeks"]


def test_missing_upstream_context_degrades_gracefully():
    out = PLAN.mock_output(HR, {})  # e.g. security agent failed
    assert out.phases and "NOT AVAILABLE" in PLAN.build_prompt(HR, {})


async def _call(spec, text: str, context: dict) -> a2a.Task:
    app = build_app(spec, replace(SETTINGS, port=spec.default_port))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE, timeout=10) as hc:
        card = await A2ACardResolver(hc, BASE).get_agent_card()
        assert card.name == spec.name and card.skills[0].id == spec.skill_id
        client = ClientFactory(ClientConfig(httpx_client=hc, streaming=False)).create(card)
        msg = a2a.Message(role=a2a.Role.ROLE_USER, message_id=f"m-{spec.key}", context_id="exec-chain",
                          parts=[new_text_part(text), new_data_part({"execution_id": "chain", "context": context})])
        async for resp in client.send_message(a2a.SendMessageRequest(message=msg)):
            if resp.HasField("task"):
                return resp.task
    raise AssertionError("no task")


async def test_full_chain_over_a2a():
    ctx: dict = {}
    for spec in ALL:
        task = await _call(spec, HR, ctx)
        assert task.status.state == a2a.TaskState.TASK_STATE_COMPLETED, spec.key
        data = get_data_parts(task.artifacts[0].parts)[0]
        assert data["agent"] == spec.key and data["missing_context"] == []
        spec.output_model.model_validate(data["output"])  # floats from protobuf coerce back to ints
        ctx[spec.key] = data["output"]
    assert set(ctx) == {"requirement_analysis", "architecture", "security_risk", "project_plan"}
