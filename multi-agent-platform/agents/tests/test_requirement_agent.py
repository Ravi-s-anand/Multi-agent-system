"""Requirement Analysis Agent: spec, mock output and A2A round trip."""
from __future__ import annotations

from dataclasses import replace

import httpx
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.helpers import get_data_parts, new_data_part, new_text_part
from a2a.types import a2a_pb2 as a2a

from agent_common import Settings, build_app
from agent_common.mock_profile import profile_request
from requirement_agent import SPEC
from requirement_agent.spec import RequirementAnalysis

SAMPLE = (
    "Analyze the requirements for building an enterprise HR chatbot using RAG. Identify the architecture, "
    "technology stack, security considerations, implementation plan, and estimated risks."
)
BASE = "http://testserver/"
SETTINGS = Settings(
    llm_provider="mock", llm_base_url="", llm_api_key="", llm_model="m", llm_temperature=0.0,
    llm_timeout_seconds=5, llm_max_retries=0, mock_latency_seconds=0, host="127.0.0.1",
    port=9001, public_url=BASE, log_level="INFO",
)


def test_profile_extracts_subject_and_flags():
    p = profile_request(SAMPLE)
    assert p.subject == "enterprise HR chatbot"
    assert p.title == "Enterprise HR Chatbot"
    assert p.is_rag and p.is_chat and p.is_hr and p.handles_pii


def test_mock_output_is_specific_and_valid():
    out = SPEC.mock_output(SAMPLE, {})
    RequirementAnalysis.model_validate(out.model_dump())
    titles = [r.title for r in out.functional_requirements]
    assert "Grounded answers with citations" in titles
    assert "HR policy and benefits Q&A" in titles
    assert len(out.functional_requirements) <= 10
    assert out.domain == "Human Resources"
    md = SPEC.to_markdown(out)
    assert md.startswith("## Requirement Analysis — Enterprise HR Chatbot")
    assert "| FR-01 |" in md


def test_mock_output_for_non_ai_request():
    out = SPEC.mock_output("We need to build a customer order tracking portal for our retail stores.", {})
    titles = [r.title for r in out.functional_requirements]
    assert "Grounded answers with citations" not in titles
    assert out.domain == "E-commerce / Retail"


def test_prompt_contains_requirement():
    assert SAMPLE in SPEC.build_prompt(SAMPLE, {})


async def test_requirement_agent_over_a2a():
    app = build_app(SPEC, replace(SETTINGS))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE, timeout=10) as hc:
        card = await A2ACardResolver(hc, BASE).get_agent_card()
        assert card.skills[0].id == "analyze_requirements"
        client = ClientFactory(ClientConfig(httpx_client=hc, streaming=False)).create(card)
        msg = a2a.Message(role=a2a.Role.ROLE_USER, message_id="m", context_id="exec-42",
                          parts=[new_text_part(SAMPLE), new_data_part({"execution_id": "42", "context": {}})])
        task = None
        async for resp in client.send_message(a2a.SendMessageRequest(message=msg)):
            if resp.HasField("task"):
                task = resp.task
    assert task.status.state == a2a.TaskState.TASK_STATE_COMPLETED
    data = get_data_parts(task.artifacts[0].parts)[0]
    assert data["agent"] == "requirement_analysis"
    assert RequirementAnalysis.model_validate(data["output"]).project_title == "Enterprise HR Chatbot"
