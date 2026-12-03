# Setup and operations guide

All commands are run from the `multi-agent-platform/` folder in **PowerShell**. Bash equivalents are given where they differ.

## 1. Prerequisites

| Tool | Version used | Needed for |
|---|---|---|
| Podman (Desktop or CLI, with a running Podman machine on Windows/macOS) | 5.x | Running the 8 containers |
| Python | 3.12 | `podman-compose`, local tests, helper scripts |
| Node.js | 20.19+ or 22 | Local frontend development only; the container build has its own Node |

Check that Podman works:

```powershell
podman info --format "{{.Host.OS}} {{.Version.Version}}"
```

## 2. One-time setup

1. Create the Python virtual environment and install `podman-compose`:

   ```powershell
   py -3.12 -m venv .venv
   ```
   ```powershell
   .\.venv\Scripts\pip install podman-compose==1.6.0
   ```
   (Bash: `python3.12 -m venv .venv && .venv/bin/pip install podman-compose==1.6.0`)

2. Create your `.env` from the template and set a database password:

   ```powershell
   Copy-Item .env.example .env
   ```
   Edit `.env` and replace `POSTGRES_PASSWORD=change-me-local-only` with a long random value. `.env` is gitignored, so never commit it.

3. Optionally, use a real LLM instead of the mock. In `.env`, set:

   ```ini
   LLM_PROVIDER=openai
   LLM_BASE_URL=https://api.openai.com/v1        # or any OpenAI-compatible endpoint (see .env.example)
   LLM_API_KEY=<your key>
   LLM_MODEL=gpt-4o-mini
   ```
   Gemini can be used through its OpenAI-compatible endpoint (`https://generativelanguage.googleapis.com/v1beta/openai/`, model `gemini-2.5-flash`). A local Ollama works too (`http://host.containers.internal:11434/v1`).

## 3. Start the platform

```powershell
.\infrastructure\podman.ps1 up
```

This builds the six application images and starts all 8 containers. They start in dependency order and wait on health checks: agents → orchestrator → postgres → backend → frontend. The first build downloads the base images and takes a few minutes; later builds use the cache.

```powershell
.\infrastructure\podman.ps1 status
```

Every container should show `(healthy)`. Then open:

- **UI:** http://localhost:8080
- **API docs (Swagger):** http://localhost:8000/docs

To run the stack without the helper script, use podman-compose directly:

```powershell
cd infrastructure
```
```powershell
..\.venv\Scripts\podman-compose --env-file ..\.env -f podman-compose.yml up -d --build
```

## 4. Helper script reference (`infrastructure/podman.ps1`)

| Command | What it does |
|---|---|
| `up` | Build all images and (re)create all containers |
| `rebuild <service>` | Rebuild one image and recreate that container. Example services: `backend`, `frontend`, `orchestrator`, `security-agent` |
| `status` | Container health and backend health (via the UI proxy) |
| `logs [service]` | Last 100 log lines of one container, e.g. `logs orchestrator`, or of all containers |
| `smoke` | End-to-end test through nginx: health → agents → one analysis, expected to end `COMPLETED` |
| `fail [agent]` | Failure demo: stop an agent (default `security-agent`), run an analysis (ends `PARTIAL`), restart the agent |
| `cards` | Print every agent's A2A Agent Card, fetched from inside the agent network |
| `restart [service]` | Restart one container or the whole stack |
| `down` | Stop and remove the containers. The PostgreSQL volume is kept |
| `reset` | `down` and delete the PostgreSQL volume. Asks for confirmation |

> `up` and `rebuild` pass `--force-recreate`: podman-compose doesn't replace a running container when only its image has changed.

## 5. Ports and configuration

| Variable (`.env`) | Default | Meaning |
|---|---|---|
| `FRONTEND_HOST_PORT` | 8080 | UI port on the host |
| `BACKEND_HOST_PORT` | 8000 | API port on the host (Swagger at `/docs`) |
| `LLM_PROVIDER` | `mock` | `mock` or `openai` (any OpenAI-compatible endpoint) |
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | | LLM endpoint, key and model |
| `LLM_TEMPERATURE`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_RETRIES` | 0.2 / 90 / 2 | LLM call tuning, per agent |
| `MOCK_LATENCY_SECONDS` | 2.5 | Simulated think-time per agent in mock mode |
| `AGENT_CALL_TIMEOUT_SECONDS` | 120 | Timeout for one A2A call from the orchestrator |
| `AGENT_CALL_RETRIES` | 2 | Retries for an A2A call after a timeout or transport error |
| `EXECUTION_TIMEOUT_SECONDS` | 900 | Overall timeout per execution, enforced by the backend |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | | Database settings. The password is required |
| `LOG_LEVEL` | INFO | Python log level for all services |

Only the frontend and backend are published to the host. The orchestrator (8100), the agents (9001 to 9004) and PostgreSQL (5432) are reachable only inside their Podman networks.

## 6. Run the unit tests

The tests need no containers. They use in-process A2A agents, a fake orchestrator and SQLite.

```powershell
.\.venv\Scripts\pip install -r agents\requirements-dev.txt -r orchestrator\requirements-dev.txt -r backend\requirements-dev.txt
```
```powershell
foreach ($d in "agents","orchestrator","backend") { Push-Location $d; ..\.venv\Scripts\python -m pytest -q; Pop-Location }
```

Expected: 21 agent tests, 10 orchestrator tests and 8 backend tests, 39 in total, all passing.

| Suite | Covers |
|---|---|
| `agents/tests` | Agent Card contents, A2A round-trip through the real JSON-RPC app, mock outputs per domain, contextual hand-off, LLM JSON repair and retry, error to `failed` task state |
| `orchestrator/tests` | Full LangGraph run over real A2A agent apps, context passing, partial and failed paths, timeout and retry behaviour, NDJSON streaming API |
| `backend/tests` | Persistence of a full execution, status mapping, orchestrator down, truncated stream, validation without echoing input, restart recovery, history search |

## 7. Local development (without containers)

Run the backend stack in Podman and the UI with hot reload:

```powershell
.\infrastructure\podman.ps1 up
```
```powershell
cd frontend; npm ci; npm run dev
```

Vite serves the UI on http://localhost:5173 and proxies `/api` to `http://localhost:8000`.

To call a single agent directly over A2A, you need a port published to the host. Agents are internal by default, so the simplest option is to run the agent on the host:

```powershell
cd agents; ..\.venv\Scripts\pip install -r requirements.txt; ..\.venv\Scripts\python -m requirement_agent
```
```powershell
cd agents; ..\.venv\Scripts\python scripts\a2a_call.py http://localhost:9001 "Analyze the requirements for an HR chatbot using RAG"
```

## 8. Export a sample

```powershell
.\.venv\Scripts\python scripts\export_execution.py latest --name my-run
```

This writes `docs/samples/my-run.execution.json`, the full API payload, and `docs/samples/my-run.report.md`, the consolidated report.

## 9. Troubleshooting

| Symptom | Fix |
|---|---|
| `podman.ps1` says "No .env found" | `Copy-Item .env.example .env` and set `POSTGRES_PASSWORD` |
| Podman commands fail with "cannot connect" | Start the Podman machine: `podman machine start` |
| A container stays `(starting)` or `(unhealthy)` | `.\infrastructure\podman.ps1 logs <service>`, e.g. `logs backend` |
| Backend log shows "password authentication failed" | The `pgdata` volume was created with a different password. Run `.\infrastructure\podman.ps1 reset` (deletes the data), then `up` |
| Port 8080 or 8000 is already in use | Set `FRONTEND_HOST_PORT` / `BACKEND_HOST_PORT` in `.env`, then run `up` |
| Code changes don't show up | `.\infrastructure\podman.ps1 rebuild <service>` |
| UI shows "Backend is not reachable" | Check `status`. While the backend restarts, nginx returns 502 and the UI recovers on its own |
| An agent is `UNHEALTHY` on the dashboard | Its Agent Card couldn't be fetched. `podman start map-<name>-agent`, then press **Refresh** on the dashboard |
