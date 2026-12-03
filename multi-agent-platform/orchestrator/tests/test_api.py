"""Orchestrator HTTP API: NDJSON streaming, agent registry, validation."""
from __future__ import annotations

import json

from fastapi.testclient import TestClient

from app.main import create_app
from conftest import make_env


def _client(**kwargs) -> TestClient:
    http, settings, _ = make_env(**kwargs)
    return TestClient(create_app(settings, http_client=http))


def test_health_agents_and_workflow():
    with _client(down={"project_plan"}) as c:
        assert c.get("/health").json()["status"] == "ok"
        agents = {a["key"]: a for a in c.get("/agents").json()}
        assert agents["requirement_analysis"]["status"] == "HEALTHY"
        assert agents["requirement_analysis"]["skills"][0]["id"] == "analyze_requirements"
        assert agents["requirement_analysis"]["protocol"] == "A2A 1.0 / JSONRPC"
        assert agents["project_plan"]["status"] == "UNHEALTHY"
        card = c.get("/agents/architecture/card").json()
        assert card["name"] == "Architecture Design Agent"
        assert c.get("/agents/project_plan/card").status_code == 503
        assert c.get("/agents/nope/card").status_code == 404
        assert "requirement_analysis" in c.get("/workflow").json()["mermaid"]


def test_orchestrate_streams_ndjson(sample):
    with _client() as c:
        with c.stream("POST", "/orchestrate", json={"requirement": sample, "execution_id": "abc123"}) as r:
            assert r.status_code == 200
            assert r.headers["x-execution-id"] == "abc123"
            events = [json.loads(line) for line in r.iter_lines() if line]
    assert events[0]["type"] == "execution_started"
    assert events[-1]["type"] == "execution_completed" and events[-1]["status"] == "COMPLETED"
    assert sum(e["type"] == "agent_completed" for e in events) == 4


def test_orchestrate_sync_and_validation(sample):
    with _client() as c:
        body = c.post("/orchestrate/sync", json={"requirement": sample}).json()
        assert body["status"] == "COMPLETED" and len(body["agents"]) == 4 and body["logs"]
        assert c.post("/orchestrate/sync", json={"requirement": "   short   "}).status_code == 422
        assert c.post("/orchestrate", json={"requirement": sample, "execution_id": "bad id!"}).status_code == 422
