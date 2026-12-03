# Architecture

The **Multi-Agent Orchestration Platform** is an AI project analysis and recommendation service. A user submits a business requirement. A **Master Orchestrator** built on LangGraph coordinates four specialist agents over Google's **Agent2Agent (A2A) protocol**. The agents' results are combined into one six-section report, and every step is stored in PostgreSQL and shown live in the UI.

## 1. Container view (8 containers, 3 networks)

```mermaid
flowchart LR
  user([Browser])

  subgraph edge["edge network"]
    fe["frontend<br/>React + Vite + Tailwind<br/>nginx :8080 (published)"]
    be["backend<br/>FastAPI + SQLAlchemy<br/>:8000 (published)"]
  end

  subgraph agentnet["agentnet network (A2A traffic)"]
    orch["orchestrator<br/>FastAPI + LangGraph<br/>A2A client :8100"]
    ra["requirement-agent<br/>A2A server :9001"]
    aa["architecture-agent<br/>A2A server :9002"]
    sa["security-agent<br/>A2A server :9003"]
    pa["planning-agent<br/>A2A server :9004"]
  end

  subgraph datanet["datanet network (internal, no egress)"]
    db[("postgres 16")]
  end

  llm[["LLM provider<br/>OpenAI-compatible, or mock"]]

  user -->|HTTPS/HTTP| fe
  fe -->|"/api reverse proxy"| be
  be -->|"POST /orchestrate (NDJSON stream)"| orch
  be --> db
  orch -->|"A2A JSON-RPC SendMessage"| ra & aa & sa & pa
  ra & aa & sa & pa -.->|optional| llm
```

| Container | Image / tech | Networks | Host port | Runs as |
|---|---|---|---|---|
| `map-frontend` | node 22 build → nginx-unprivileged 1.27 | edge | 8080 | uid 101 |
| `map-backend` | Python 3.12, FastAPI, SQLAlchemy 2 (async), asyncpg | edge, agentnet, datanet | 8000 | uid 10001 |
| `map-orchestrator` | Python 3.12, FastAPI, LangGraph 1.2, a2a-sdk 1.4 | agentnet | none | uid 10001 |
| `map-requirement-agent` | Python 3.12, a2a-sdk 1.4 (Starlette) | agentnet | none | uid 10001 |
| `map-architecture-agent` | same image recipe, different `AGENT_MODULE` | agentnet | none | uid 10001 |
| `map-security-agent` | same | agentnet | none | uid 10001 |
| `map-planning-agent` | same | agentnet | none | uid 10001 |
| `map-postgres` | postgres:16-alpine + named volume `pgdata` | datanet | none | postgres |

Network rules, all checked against the running stack:

- The **browser only talks to nginx.** nginx serves the static bundle and proxies `/api/*` to the backend. Nothing else is reachable from the browser.
- **PostgreSQL** is only on `datanet`, which is `internal: true`. Only the backend can reach it. From the orchestrator, the agents or the frontend, the name `postgres` does not resolve.
- The **agents** are only on `agentnet`. Only the orchestrator calls them; the backend reaches them only through the orchestrator.
- Every container has a health check, and `depends_on: service_healthy` sets the start order: agents → orchestrator → postgres + backend → frontend.

## 2. Request flow

```mermaid
sequenceDiagram
  autonumber
  participant U as Browser
  participant N as nginx (frontend)
  participant B as Backend API
  participant DB as PostgreSQL
  participant O as Orchestrator (LangGraph)
  participant A as Specialist agents (A2A)

  U->>N: POST /api/analyze {requirement}
  N->>B: proxy
  B->>DB: INSERT execution (PENDING) + 4 agent_executions
  B-->>U: 202 {execution_id}
  B->>O: POST /orchestrate {execution_id, requirement}
  O->>A: GET /.well-known/agent-card.json (x4, discovery and health)
  loop for each agent in the pipeline
    O->>A: A2A SendMessage (TextPart requirement + DataPart upstream outputs, contextId = execution_id)
    A-->>O: Task COMPLETED + Artifact (DataPart JSON + TextPart Markdown)
    O-->>B: NDJSON events (agent_started, a2a_message, agent_completed, log)
    B->>DB: update agent_executions + logs
  end
  O-->>B: execution_completed {status, final_report}
  B->>DB: UPDATE execution (COMPLETED / PARTIAL / FAILED)
  U->>N: GET /api/executions/{id} (polled every second by the UI)
```

The backend runs each execution as a background task with an overall timeout (`EXECUTION_TIMEOUT_SECONDS`, 900 s by default). It writes every streamed event to the database as it arrives, so the UI's 1-second polling shows live progress. Restarting the browser or the backend never loses state. Executions that were still running when the backend restarted are marked `FAILED` ("Interrupted by a backend restart") on startup.

## 3. Orchestration workflow (LangGraph)

The orchestrator is a compiled LangGraph `StateGraph`. The diagram below is exported from the running graph (`GET /api/workflow`):

```mermaid
graph TD;
  __start__([start]) --> discover_agents;
  discover_agents --> requirement_analysis;
  requirement_analysis -.->|ok| architecture;
  requirement_analysis -.->|failed| skip_downstream;
  architecture --> security_risk;
  security_risk --> project_plan;
  project_plan --> aggregate;
  skip_downstream --> aggregate;
  aggregate --> __end__([end]);
```

| Step | Agent | A2A skill | Context it receives (A2A DataParts) |
|---|---|---|---|
| 1 | Requirement Analysis Agent | `analyze_requirements` | none (only the request) |
| 2 | Architecture Design Agent | `design_architecture` | requirement analysis |
| 3 | Security & Risk Agent | `assess_security_risk` | requirement analysis, architecture |
| 4 | Project Planning Agent | `plan_project` | requirement analysis, architecture, security |

Design decisions:

- **The pipeline is sequential on purpose.** Each agent builds on the previous agents' structured output. For example, the security agent threat-models the actual components the architecture agent proposed, and the planner schedules mitigations for the risk IDs the security agent produced.
- **Failures degrade the result instead of stopping it.** If the requirement analysis fails there is nothing to build on, so the graph routes to `skip_downstream`; the other agents are marked `SKIPPED` and the execution is `FAILED`. If any later agent fails, the rest still run with the context that is available. Their prompts mark the missing input as `NOT AVAILABLE`, and the execution ends as `PARTIAL`.
- **Aggregation is deterministic** and builds the six report sections:
  1. Business Requirement Analysis
  2. Proposed Architecture (with a Mermaid diagram)
  3. Recommended Technology Stack
  4. Security and Risk Assessment
  5. Implementation Roadmap
  6. Final Recommendations

  When a real LLM is configured, the orchestrator also asks it to write the executive summary and recommendations. On any LLM error it falls back to deterministic synthesis.
- **Progress is reported through a callback** (`config["configurable"]["emit"]`), so graph nodes stay pure and testable. Every event carries a timestamp.

## 4. A2A implementation

The platform uses **a2a-sdk 1.4.0 (A2A protocol 1.0)** for real. It is not REST under an A2A label.

- **Agent Cards.** Every agent publishes `/.well-known/agent-card.json` with:
  - its name, description, version and provider;
  - its JSON-RPC interface (`protocolBinding: JSONRPC`, `protocolVersion: 1.0`);
  - its capabilities and input/output modes;
  - one **skill** with id, tags and examples.

  See [samples/agent-card.requirement-agent.json](samples/agent-card.requirement-agent.json).
- **Discovery and health.** At the start of every execution, and whenever `GET /api/agents` is called, the orchestrator resolves all four cards with `A2ACardResolver`. An agent counts as `HEALTHY` only if its card resolves and declares at least one skill. The dashboard's agent tiles show this status and can open each card.
- **Messages.** The client comes from `ClientFactory(ClientConfig(streaming=False))`. Each call is one `SendMessage` with:
  - a **TextPart** holding the business requirement;
  - a **DataPart** `{"execution_id", "context": {agent_key: upstream_output}}`;
  - `contextId` set to the execution id, so all four tasks of one analysis share an A2A context.
- **Server side.** On the agent, `SpecialistExecutor`, an `AgentExecutor`, drives the task lifecycle through `TaskUpdater`: `submitted → working → completed | failed`. On success it attaches one **Artifact** named `<agent>_result`, containing a DataPart (the structured JSON output) and a TextPart (`text/markdown`).
- **Timeouts and retries.**
  - Each A2A call is wrapped in `AGENT_CALL_TIMEOUT_SECONDS` (default 120 s).
  - Transport errors and timeouts are retried `AGENT_CALL_RETRIES` times (default 2) with exponential backoff of 0.5 s, 1 s and so on, capped at 4 s.
  - An agent that answers with task state `failed` is **not** retried, because the agent already retried its own LLM call.
  - Every result records `attempts` and a status of `COMPLETED`, `FAILED`, `TIMEOUT` or `UNAVAILABLE`. The UI shows both.
- **Agents are independent.** Each agent has its own process, container, port and Agent Card, and runs only through its A2A endpoint. You can call any agent directly with the CLI client `agents/scripts/a2a_call.py`.

## 5. Agents and LLM access

All four agents share `agent_common`, which provides:

- config;
- an LLM client;
- the A2A executor and server;
- an `AgentSpec` dataclass.

Each agent package only declares its `AgentSpec`:

- its **Pydantic output schema**;
- its system prompt;
- a prompt builder that adds the upstream context;
- a Markdown renderer;
- a context-aware **mock output**.

The LLM provider is set with `LLM_PROVIDER`:

- **`mock` (default).** No API key is needed. Agents return realistic outputs generated from the actual request and the actual upstream outputs: a domain and subject profile, the upstream FR IDs, components and risk IDs. A short simulated think-time makes the live UI visible.
- **`openai`.** Works with any OpenAI-compatible Chat Completions endpoint: OpenAI, Gemini's OpenAI endpoint, Groq, OpenRouter, or a local Ollama.
  - The JSON schema of the output model goes into the system prompt, and the call uses `response_format=json_object`.
  - The output is validated with Pydantic. If it is invalid, the agent sends a repair prompt. Transient errors are retried with backoff.

## 6. Data model (PostgreSQL)

```mermaid
erDiagram
  executions ||--o{ agent_executions : has
  executions {
    string id PK "uuid hex, also the A2A contextId"
    text user_input
    string execution_status "PENDING RUNNING COMPLETED PARTIAL FAILED"
    jsonb final_response "6-section report + highlights"
    text error_message
    jsonb logs "timestamped INFO, A2A, WARNING, ERROR entries"
    float duration_seconds
    timestamptz created_at
    timestamptz completed_at
  }
  agent_executions {
    int id PK
    string execution_id FK
    string agent_name
    int sequence
    string agent_status "PENDING RUNNING COMPLETED FAILED SKIPPED"
    jsonb input_payload "A2A endpoint, skill, context_from, missing_context"
    jsonb output_payload "structured artifact"
    text markdown
    string a2a_task_id
    int attempts
    float duration_seconds
    timestamptz started_at
    timestamptz completed_at
    text error_message
  }
  agents {
    int id PK
    string agent_name UK
    string display_name
    string agent_endpoint
    string agent_status "HEALTHY UNHEALTHY UNKNOWN"
    text description
    string protocol
    jsonb skills
    text last_error
    timestamptz last_health_check
  }
```

Tables are created on backend startup with SQLAlchemy `create_all`, which retries until the database is ready, and the `agents` table is seeded. `infrastructure/database/init.sql` hardens the database on first start: it revokes `CREATE` on the `public` schema from `PUBLIC`, sets UTC, and sets a 30 s `statement_timeout`.

## 7. Backend API

| Method and path | Purpose |
|---|---|
| `POST /api/analyze` | Validate and store the request, start orchestration in the background, return `202 {execution_id}` |
| `GET /api/executions?limit&offset&status&q` | History, newest first, with status filter and text search |
| `GET /api/executions/{id}` | Full execution: agent inputs and outputs, A2A task ids, logs, final report |
| `GET /api/agents` | Agents and their health, re-read from their A2A Agent Cards |
| `GET /api/agents/{name}/card` | One agent's full Agent Card (proxied through the orchestrator) |
| `GET /api/workflow` | The LangGraph workflow as Mermaid |
| `GET /api/stats` | Dashboard counters |
| `GET /api/samples` | Predefined sample requirements |
| `GET /api/health` | Backend, database and orchestrator health |

Interactive OpenAPI docs are at `http://localhost:8000/docs`.

## 8. Frontend

The frontend is React 19, Vite and Tailwind 4, with React Flow for the execution graph, Mermaid for diagrams (lazy-loaded) and react-markdown. It has these screens:

- **Dashboard.** KPIs, the health of each agent (with an Agent Card viewer) and recent executions.
- **New Analysis.** A validated textarea, sample requests, and a live tracker that appears after you submit.
- **Execution view.** A live graph of orchestrator → agents (the A2A calls) and agent → agent (context hand-offs). It also has a per-agent detail panel showing the A2A task id, endpoint, skill, the input received, and the output both rendered and as JSON, plus a live execution log.
- **Final report.** An executive summary, highlight tiles, the six sections with a scroll-synced table of contents, a full-width architecture diagram, and export to Markdown or print/PDF.
- **History.** Search, status filter and pagination, with the filters kept in the URL.

## 9. Security

| Concern | Measure |
|---|---|
| Secrets | LLM key and DB password come only from `.env` (gitignored) via environment variables. Nothing is hard-coded. `.env.example` holds placeholders only. Log output masks the DB password (`database_url_safe`) and never prints the LLM key. |
| Input validation | Requirement must be 20 to 8000 characters with at least 4 words; control characters are stripped. Validation errors never echo the input back. Path ids and agent keys are checked with regexes. nginx limits request bodies to 64 KB. |
| Untrusted LLM output | The Markdown renderer skips raw HTML. Mermaid runs with `securityLevel: strict`. nginx sends a CSP (`script-src 'self'`), `X-Frame-Options: DENY`, `nosniff` and `no-referrer`. |
| Network isolation | Three networks, as described in section 1. The DB is on an internal network reachable only by the backend. Agents and the orchestrator are not published to the host. |
| Least privilege | Every application container runs as a non-root user. The DB role cannot create objects in `public` and has a statement timeout. |
| Error handling | A generic 500 handler means stack traces never reach the client. An agent's failure is reported with a short reason; prompt contents are not included. |

Next steps for production (out of scope for the POC): SSO in front of the UI, mTLS or signed Agent Cards between orchestrator and agents, a secrets manager, Alembic migrations, and OpenTelemetry tracing across A2A calls.

## 10. Repository layout

```
multi-agent-platform/
├── frontend/          React app, Dockerfile (node → nginx), nginx/default.conf.template
├── backend/           FastAPI API, SQLAlchemy models, services, tests
├── orchestrator/      LangGraph workflow, A2A client, agent registry, aggregator, tests
├── agents/
│   ├── agent_common/  shared A2A server, executor, LLM client, mock profiler
│   ├── requirement_agent/  architecture_agent/  security_agent/  planning_agent/
│   ├── scripts/a2a_call.py   standalone A2A CLI client
│   └── tests/
├── infrastructure/    podman-compose.yml, podman.ps1 helper, database/init.sql
├── scripts/           export_execution.py
└── docs/              architecture.md, setup.md, demo-script.md, samples/
```
