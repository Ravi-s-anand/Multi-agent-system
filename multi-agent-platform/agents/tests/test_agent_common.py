"""Exercises agent_common end-to-end over the real A2A JSON-RPC protocol (in-process ASGI)."""
from __future__ import annotations

import json
from dataclasses import replace
from types import SimpleNamespace

import httpx
import pytest
from a2a.client import A2ACardResolver, ClientConfig, ClientFactory
from a2a.helpers import get_data_parts, new_data_part, new_text_part
from a2a.types import a2a_pb2 as a2a
from pydantic import BaseModel

from agent_common import AgentSpec, LLMClient, Settings, build_app

BASE = "http://testserver/"


class EchoOutput(BaseModel):
    summary: str
    seen_context: list[str]


def _spec() -> AgentSpec:
    return AgentSpec(
        key="echo",
        name="Echo Agent",
        description="Test agent",
        skill_id="echo",
        skill_name="Echo",
        skill_description="Echoes the requirement",
        system_prompt="You echo.",
        output_model=EchoOutput,
        build_prompt=lambda req, ctx: f"{req}\n{json.dumps(ctx)}",
        mock_output=lambda req, ctx: {"summary": f"echo: {req}", "seen_context": sorted(ctx)},
        to_markdown=lambda out: f"## Echo\n{out.summary}",
        skill_tags=("test",),
        required_context=("upstream",),
    )


def _settings(**overrides) -> Settings:
    base = Settings(
        llm_provider="mock", llm_base_url="", llm_api_key="", llm_model="m", llm_temperature=0.0,
        llm_timeout_seconds=5, llm_max_retries=1, mock_latency_seconds=0, host="127.0.0.1",
        port=9999, public_url=BASE, log_level="INFO",
    )
    return replace(base, **overrides)


async def _send(app, text: str, data: dict) -> a2a.Task:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE, timeout=10) as hc:
        card = await A2ACardResolver(hc, BASE).get_agent_card()
        client = ClientFactory(ClientConfig(httpx_client=hc, streaming=False)).create(card)
        msg = a2a.Message(
            role=a2a.Role.ROLE_USER, message_id="m-1", context_id="exec-1",
            parts=[new_text_part(text), new_data_part(data)],
        )
        async for resp in client.send_message(a2a.SendMessageRequest(message=msg)):
            if resp.HasField("task"):
                return resp.task
    raise AssertionError("no task returned")


async def test_agent_card_exposes_skill_and_jsonrpc_interface():
    app = build_app(_spec(), _settings())
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=BASE) as hc:
        card = (await hc.get("/.well-known/agent-card.json")).json()
        health = (await hc.get("/health")).json()
    assert card["name"] == "Echo Agent"
    assert card["skills"][0]["id"] == "echo"
    assert card["supportedInterfaces"][0]["protocolBinding"] == "JSONRPC"
    assert health["status"] == "ok"


async def test_send_message_returns_completed_task_with_structured_artifact():
    task = await _send(build_app(_spec(), _settings()), "Build an HR bot", {"execution_id": "e1", "context": {"upstream": {"a": 1}}})
    assert task.status.state == a2a.TaskState.TASK_STATE_COMPLETED
    assert task.context_id == "exec-1"
    artifact = task.artifacts[0]
    assert artifact.name == "echo_result"
    data = get_data_parts(artifact.parts)[0]
    assert data["output"] == {"summary": "echo: Build an HR bot", "seen_context": ["upstream"]}
    assert data["missing_context"] == []
    assert any(p.text.startswith("## Echo") for p in artifact.parts if p.HasField("text"))


class _FakeCompletions:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])


def _fake_openai(replies):
    completions = _FakeCompletions(replies)
    return SimpleNamespace(chat=SimpleNamespace(completions=completions)), completions


async def test_llm_repairs_invalid_json_then_succeeds():
    fake, completions = _fake_openai(["not json", '```json\n{"summary": "ok", "seen_context": []}\n```'])
    llm = LLMClient(_settings(llm_provider="openai"), openai_client=fake)
    out = await llm.generate(_spec(), "req", {})
    assert out.summary == "ok" and completions.calls == 2


async def test_llm_failure_yields_failed_a2a_task():
    fake, _ = _fake_openai(["bad", "still bad"])
    llm = LLMClient(_settings(llm_provider="openai"), openai_client=fake)
    task = await _send(build_app(_spec(), _settings(), llm=llm), "req", {"context": {}})
    assert task.status.state == a2a.TaskState.TASK_STATE_FAILED
    assert "failed" in task.status.message.parts[0].text


def test_openai_provider_requires_key():
    with pytest.raises(ValueError):
        LLMClient(_settings(llm_provider="openai", llm_api_key=""))


@pytest.mark.parametrize("request_text, expected", [
    ("Build an HR chatbot using RAG for employees", "an HR"),
    ("Build a CRM portal for the sales team", "a CRM"),
    ("Build an enterprise HR chatbot using RAG", "an enterprise"),
    ("Create a customer order tracking portal for stores", "a customer"),
])
def test_indefinite_article_handles_acronyms(request_text, expected):
    from agent_common.mock_profile import profile_request

    assert profile_request(request_text).a_subject.startswith(expected)
