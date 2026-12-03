# Multi-Agent Orchestration Platform (A2A + LangGraph)

An **AI project analysis and recommendation platform**. You describe a business requirement, and four specialist AI agents analyse it one after another, each building on the previous agents' output:

1. **Requirement Analysis**
2. **Architecture Design**
3. **Security & Risk**
4. **Project Planning**

The agents communicate with a **Master Orchestrator** over Google's **Agent2Agent (A2A) protocol**. The orchestrator then combines their results into one consolidated report, which you can watch being built live in the browser.

The proof of concept runs as **8 Podman containers**:

- React frontend
- FastAPI backend
- LangGraph orchestrator
- 4 A2A agents
- PostgreSQL

It runs fully offline in **mock LLM mode** by default, or against any OpenAI-compatible LLM, including Gemini through its OpenAI endpoint.

```mermaid
flowchart LR
  U([Browser]) --> FE[frontend<br/>nginx :8080] -->|/api| BE[backend<br/>FastAPI :8000] --> DB[(PostgreSQL)]
  BE -->|NDJSON stream| O[orchestrator<br/>LangGraph]
  O -->|A2A JSON-RPC| A1[Requirement<br/>agent] & A2[Architecture<br/>agent] & A3[Security and Risk<br/>agent] & A4[Planning<br/>agent]
```

## Quick start

Prerequisites: Podman 5 with a running machine, and Python 3.12. The full guide is in [docs/setup.md](docs/setup.md).

```powershell
py -3.12 -m venv .venv
```
```powershell
.\.venv\Scripts\pip install podman-compose==1.6.0
```
```powershell
Copy-Item .env.example .env
```

Set `POSTGRES_PASSWORD` in `.env`, then:

```powershell
.\infrastructure\podman.ps1 up
```
```powershell
.\infrastructure\podman.ps1 smoke
```

Open **http://localhost:8080**. The API docs are at http://localhost:8000/docs.

Run the failure demo, in which one agent goes down and the run ends `PARTIAL`:

```powershell
.\infrastructure\podman.ps1 fail security-agent
```

## What it shows

| Area | Highlights |
|---|---|
| **A2A protocol** | a2a-sdk 1.4 / A2A 1.0 over JSON-RPC. Each agent publishes an **Agent Card** with a **skill**. The orchestrator uses cards for discovery and health checks. `SendMessage` carries a TextPart (the request) and DataParts (upstream outputs) with a shared `contextId`. Agents go through the A2A Task lifecycle and return **Artifacts** (JSON plus Markdown). Calls have timeouts and retries with backoff. |
| **Orchestration** | A LangGraph `StateGraph`: discover → requirements → architecture → security → planning → aggregate, with a conditional skip when requirement analysis fails. Later failures still produce a `PARTIAL` result. |
| **UI** | Dashboard with agent health and an Agent Card viewer; New Analysis; **live execution graph** with per-agent A2A details and logs; six-section **final report** with an architecture diagram and Markdown/PDF export; searchable **history**. |
| **Persistence** | PostgreSQL tables `executions`, `agent_executions` and `agents`, holding every input, output, A2A task id, log line and report. |
| **Containers** | 8 containers on 3 networks (the DB network is internal). All app containers run as non-root, with health checks and start ordering. Only the UI and API ports are published. |
| **Security** | Secrets only in `.env` (gitignored). Input validation. Untrusted LLM output is rendered safely (no raw HTML, strict Mermaid, CSP). Least-privilege DB role. |
| **Tests** | 39 unit tests: 21 agent, 10 orchestrator, 8 backend. They run without containers. |

## Repository

```
frontend/        React 19 + Vite + Tailwind 4, React Flow, Mermaid; Dockerfile (node → nginx)
backend/         FastAPI REST API, SQLAlchemy 2 async models, execution service
orchestrator/    LangGraph workflow, A2A client, agent registry, report aggregator
agents/          agent_common (A2A server/executor, LLM client) + 4 agent packages
infrastructure/  podman-compose.yml, podman.ps1 helper, database/init.sql
scripts/         export_execution.py (export a run as JSON + Markdown)
docs/            architecture.md, setup.md, demo-script.md, samples/
```

## Documentation

- [docs/architecture.md](docs/architecture.md): container view, request flow, LangGraph workflow, how A2A is used, data model, API, security.
- [docs/setup.md](docs/setup.md): installation, configuration, helper commands, tests, troubleshooting.
- [docs/demo-script.md](docs/demo-script.md): a 15-minute presentation walkthrough, including the failure scenario.
- [docs/samples/](docs/samples/): sample inputs, two recorded runs, and an example Agent Card:
  - a complete run, as [report](docs/samples/hr-rag-chatbot.report.md) and [JSON](docs/samples/hr-rag-chatbot.execution.json);
  - a partial run, as [report](docs/samples/retail-order-portal-partial.report.md) and [JSON](docs/samples/retail-order-portal-partial.execution.json);
  - an [example Agent Card](docs/samples/agent-card.requirement-agent.json).

## Using a real LLM

In `.env`:

```ini
LLM_PROVIDER=openai
LLM_BASE_URL=https://api.openai.com/v1     # or Gemini / Groq / OpenRouter / Ollama, see .env.example
LLM_API_KEY=<your key>
LLM_MODEL=gpt-4o-mini
```

Then run `.\infrastructure\podman.ps1 up`. Each agent sends its Pydantic output schema to the model, validates the JSON it gets back, and repairs or retries it if needed. The orchestrator also uses the LLM to write the executive summary.

## Known limitations (POC scope)

- No user authentication. The UI is meant for a local or demo network.
- The schema is created with `create_all` at startup; there are no Alembic migrations.
- The UI polls every second for progress instead of using server-sent events (SSE).
- Agents run one after another by design. Each depends on the previous agents' output.
