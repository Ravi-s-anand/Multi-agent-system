"""Backend API + persistence tests (SQLite, fake orchestrator)."""
from __future__ import annotations

from datetime import datetime, timezone

from app.database import Database
from app.models import AgentExecution, Execution
from conftest import SAMPLE, backend, wait_terminal


async def test_analyze_persists_full_execution(tmp_path):
    async with backend(tmp_path) as (_, c):
        r = await c.post("/api/analyze", json={"requirement": SAMPLE})
        assert r.status_code == 202
        exec_id = r.json()["execution_id"]
        body = await wait_terminal(c, exec_id)

        assert body["execution_status"] == "COMPLETED"
        assert body["final_response"]["title"].endswith("Enterprise HR Chatbot")
        agents = body["agent_executions"]
        assert [a["agent_name"] for a in agents] == ["requirement_analysis", "architecture", "security_risk", "project_plan"]
        assert all(a["agent_status"] == "COMPLETED" for a in agents)
        assert agents[1]["output_payload"]["output"] == {"result": "architecture"}
        assert agents[1]["markdown"] == "## Architecture Design Agent"
        assert agents[1]["a2a_task_id"] == "task-architecture"
        assert agents[3]["input_payload"]["context_from"] == ["requirement_analysis", "architecture", "security_risk"]
        assert agents[0]["started_at"] and agents[0]["completed_at"] and agents[0]["duration_seconds"] == 1.5
        levels = {log["level"] for log in body["logs"]}
        assert {"INFO", "A2A"} <= levels

        history = (await c.get("/api/executions")).json()
        assert history["total"] == 1
        item = history["items"][0]
        assert item["id"] == exec_id and item["agents_completed"] == 4 and item["title"]

        stats = (await c.get("/api/stats")).json()
        assert stats["total_executions"] == 1 and stats["successful_executions"] == 1
        assert stats["active_agents"] == 4 and stats["average_duration_seconds"] == 6.0

        agents_resp = (await c.get("/api/agents")).json()
        assert agents_resp["orchestrator_status"] == "UP"
        assert agents_resp["agents"][0]["agent_name"] == "requirement_analysis"
        assert agents_resp["agents"][0]["skills"][0]["id"] == "skill_requirement_analysis"


async def test_agent_failure_maps_to_failed_and_partial(tmp_path):
    async with backend(tmp_path, statuses={"security_risk": "TIMEOUT"}) as (_, c):
        exec_id = (await c.post("/api/analyze", json={"requirement": SAMPLE})).json()["execution_id"]
        body = await wait_terminal(c, exec_id)
        assert body["execution_status"] == "PARTIAL"
        sec = next(a for a in body["agent_executions"] if a["agent_name"] == "security_risk")
        assert sec["agent_status"] == "FAILED"
        assert sec["error_message"] == "TIMEOUT: simulated problem"
        assert sec["attempts"] == 3 and sec["output_payload"] is None
        assert (await c.get("/api/executions", params={"status": "PARTIAL"})).json()["total"] == 1


async def test_orchestrator_unreachable(tmp_path):
    async with backend(tmp_path, orchestrator_down=True) as (_, c):
        exec_id = (await c.post("/api/analyze", json={"requirement": SAMPLE})).json()["execution_id"]
        body = await wait_terminal(c, exec_id)
        assert body["execution_status"] == "FAILED"
        assert "orchestrator unreachable" in body["error_message"]
        assert {a["agent_status"] for a in body["agent_executions"]} == {"SKIPPED"}
        agents = (await c.get("/api/agents")).json()
        assert agents["orchestrator_status"] == "UNREACHABLE"
        assert {a["agent_status"] for a in agents["agents"]} == {"UNKNOWN"}
        health = (await c.get("/api/health")).json()
        assert health == {"status": "ok", "database": "up", "orchestrator": "down", "version": "1.0.0"}
        assert (await c.get("/api/agents/architecture/card")).status_code == 503


async def test_truncated_stream_marks_execution_failed(tmp_path):
    async with backend(tmp_path, finish=False) as (_, c):
        exec_id = (await c.post("/api/analyze", json={"requirement": SAMPLE})).json()["execution_id"]
        body = await wait_terminal(c, exec_id)
        assert body["execution_status"] == "FAILED"
        assert "stream ended" in body["error_message"]
        # agents that had completed keep their results
        assert all(a["agent_status"] == "COMPLETED" for a in body["agent_executions"])


async def test_validation_and_not_found(tmp_path):
    async with backend(tmp_path) as (_, c):
        r = await c.post("/api/analyze", json={"requirement": "too short"})
        assert r.status_code == 422
        assert r.json()["errors"][0]["field"] == "requirement"
        assert "too short" not in r.text  # input is not echoed back
        assert (await c.post("/api/analyze", json={"requirement": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"})).status_code == 422
        assert (await c.post("/api/analyze", json={})).status_code == 422
        assert (await c.get("/api/executions/does-not-exist")).status_code == 404
        assert (await c.get("/api/executions/bad id")).status_code == 404
        assert (await c.get("/api/executions", params={"limit": 0})).status_code == 422


async def test_samples_workflow_and_card(tmp_path):
    async with backend(tmp_path) as (_, c):
        samples = (await c.get("/api/samples")).json()
        assert len(samples) >= 3 and samples[0]["id"] == "hr-rag-chatbot"
        assert (await c.get("/api/workflow")).json()["engine"] == "LangGraph"
        assert (await c.get("/api/agents/architecture/card")).json()["name"] == "architecture"
        assert (await c.get("/api/agents/Bad-Key!/card")).status_code == 404
        assert (await c.get("/docs")).status_code == 200


async def test_interrupted_executions_are_failed_on_startup(tmp_path):
    url = f"sqlite+aiosqlite:///{(tmp_path / 'restart.db').as_posix()}"
    db = Database(url)
    await db.init()
    async with db.session() as s:
        e = Execution(id="stale1", user_input="x", execution_status="RUNNING", logs=[], created_at=datetime.now(timezone.utc))
        e.agent_executions = [AgentExecution(agent_name="requirement_analysis", display_name="R", sequence=1,
                                             agent_status="RUNNING", attempts=0)]
        s.add(e)
    await db.dispose()

    db2 = Database(url)
    await db2.init()
    async with db2.session() as s:
        e = await s.get(Execution, "stale1")
        assert e.execution_status == "FAILED" and "restart" in e.error_message
        assert e.agent_executions[0].agent_status == "FAILED"
    await db2.dispose()


async def test_history_text_search(tmp_path):
    async with backend(tmp_path) as (_, c):
        a = (await c.post("/api/analyze", json={"requirement": SAMPLE})).json()["execution_id"]
        b = (await c.post("/api/analyze", json={"requirement": "Build a retail order tracking portal for 100% of stores"})).json()["execution_id"]
        await wait_terminal(c, a)
        await wait_terminal(c, b)
        found = (await c.get("/api/executions", params={"q": "RETAIL order"})).json()
        assert found["total"] == 1 and found["items"][0]["id"] == b
        # LIKE wildcards are matched literally, not as patterns
        assert (await c.get("/api/executions", params={"q": "100%"})).json()["total"] == 1
        assert (await c.get("/api/executions", params={"q": "%"})).json()["total"] == 1
        assert (await c.get("/api/executions", params={"q": "_"})).json()["total"] == 0
        assert (await c.get("/api/executions", params={"q": "   "})).json()["total"] == 2
        assert (await c.get("/api/executions", params={"q": "retail", "status": "FAILED"})).json()["total"] == 0
