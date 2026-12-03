# Demo script (about 15 minutes)

A step-by-step walkthrough for presenting the platform. Commands run in PowerShell from `multi-agent-platform/`.

## Business use case: AI project analysis and recommendation

**The problem.** A new project idea usually arrives as a few sentences, such as "we need an HR chatbot" or "we need an order tracking portal". Before anyone can approve or estimate it, several specialists each have to work on it:

1. A business analyst writes down the requirements.
2. An architect proposes a design and a technology stack.
3. A security architect assesses the risks and compliance needs.
4. A delivery lead drafts a plan.

These steps run one after another, often take days or weeks, and depend on people who are already busy. The results end up in separate documents that don't always agree with each other. For example, the security review may not cover the components the architect actually proposed.

**The solution.** The platform turns one free-text business request into a consistent first-pass project analysis in minutes. Four specialist AI agents each play one of those roles:

| Agent | Role it stands in for | What it produces |
|---|---|---|
| Requirement Analysis | Business analyst | Objectives, stakeholders, functional and non-functional requirements (with priorities), assumptions, open questions, success metrics |
| Architecture Design | Solution architect | Architecture style, components, technology stack with rationale, integrations, key decisions, architecture diagram |
| Security & Risk | Security architect | Threats, risk register with severity and mitigations, privacy and compliance considerations, overall risk level |
| Project Planning | Delivery lead | Phases, milestones, effort and team, critical path, delivery risks, total duration |

A Master Orchestrator runs the agents in order and passes each agent's output to the next ones. The security review therefore covers the components the architect actually proposed, and the plan schedules mitigations for the risks the security agent actually found. The result is one **consolidated report** with an executive summary and six sections, stored with its full history.

**Who uses it**
- **Pre-sales and solution teams** answering a customer request or an RFP who need a credible first design quickly.
- **IT leadership and portfolio boards** triaging incoming project ideas before committing architects to them.
- **Architects and delivery leads**, who get a structured starting point to review and refine instead of a blank page.

**Business value**
- **Speed:** the first-pass analysis for a request is ready in minutes instead of days of hand-offs.
- **Consistency:** every request is analysed with the same structure and depth, so ideas can be compared fairly.
- **Traceability:** every agent's input and output, every hand-off and every log line is stored and can be reviewed later.
- **Experts focus on judgement:** specialists review and correct a draft instead of writing it from scratch.
- **Resilience:** if one specialist agent is unavailable, the platform still delivers a partial report and marks clearly what is missing.

**Example scenario (used in this demo).** An HR director asks: *"Analyze the requirements for building an enterprise HR chatbot using RAG. Identify the architecture, technology stack, security considerations, implementation plan, and estimated risks."* The platform returns one report containing:
- the requirements;
- a RAG-based architecture with a diagram;
- a technology stack;
- a risk register covering prompt injection and personal-data handling;
- a phased roadmap with milestones;
- final recommendations and next steps.

**Scope of the POC.** The output is a **decision-support draft**, not a final design. Experts are expected to review it. In the default mock mode, the agents produce realistic, request-specific outputs without calling an LLM. Pointing the platform at a real LLM (OpenAI-compatible, including Gemini) switches to model-generated analysis without any code changes.

## Before the audience arrives (5 min)

1. Start the Podman machine if needed (`podman machine start`), then:
   ```powershell
   .\infrastructure\podman.ps1 up
   ```
   ```powershell
   .\infrastructure\podman.ps1 status
   ```
   All 8 containers should be `(healthy)`.
2. Run one analysis so the dashboard isn't empty, and so you know the stack works end to end:
   ```powershell
   .\infrastructure\podman.ps1 smoke
   ```
   Expected: `Result : COMPLETED in ~10s, 6 report sections`.
3. Open http://localhost:8080 in the browser, and http://localhost:8000/docs in a second tab.
4. Keep `.env` at `LLM_PROVIDER=mock` for a predictable, offline-safe demo. With a real key set, each agent takes about 10 to 30 s instead of 2.5 s.

## 1. Problem and architecture (3 min)

Open with the business problem from [Business use case](#business-use-case-ai-project-analysis-and-recommendation): turning a few sentences of business request into a reviewed project proposal takes several specialists and many hand-offs. The platform produces a consistent first draft in minutes.

Then show [architecture.md](architecture.md), section 1 (container view) and section 3 (LangGraph workflow).

Talking points:

- Four **independent specialist agents**, each in its own container with its own **A2A Agent Card** and skill. A **Master Orchestrator** coordinates them with a **LangGraph** state graph.
- The agents speak **A2A 1.0 over JSON-RPC** (a2a-sdk 1.4). This is the real protocol, not REST with A2A naming: Agent Cards, `SendMessage`, a Task lifecycle, and Artifacts with Text and Data parts.
- There are three isolated networks. The browser reaches only nginx, the agents are reachable only by the orchestrator, and the database is reachable only by the backend.

## 2. Dashboard and agent discovery (2 min)

Open **Dashboard**.

- Point out the KPI cards: total, successful and failed runs (with the partial count), active agents, and average duration.
- **Agent health:** each tile is live. The orchestrator reads every agent's Agent Card from `/.well-known/agent-card.json`, and an agent is `HEALTHY` only if its card resolves and declares a skill.
- Click **View Agent Card** on the *Architecture Design Agent* tile to show the real card JSON: name, version, the `JSONRPC` interface with `protocolVersion 1.0`, capabilities, the skill `design_architecture` with tags and examples.
- Optionally, run this in a terminal to show the cards are fetched from inside the private agent network:
  ```powershell
  .\infrastructure\podman.ps1 cards
  ```

## 3. Submit a requirement (1 min)

Open **New Analysis**.

- Click the sample **"Enterprise HR chatbot (RAG)"**, or paste:
  > Analyze the requirements for building an enterprise HR chatbot using RAG. Identify the architecture, technology stack, security considerations, implementation plan, and estimated risks.
- Click **Submit for analysis**. The live tracker appears straight away. The API returned `202` with an execution id, and the work runs in the background.
- Click **Open live view**.

## 4. Live agent execution (3 min)

On the **execution view**:

- **Graph.** The request goes to the orchestrator over REST, then the orchestrator calls the agents over A2A, numbered A2A #1 to #4.
  - The edge to the running agent is animated. Nodes turn green as they complete.
  - The dashed **context** edges show each agent's structured output being passed to the next agent as an A2A **DataPart**.
- **Agent detail.** Click the *Security & Risk* node and show:
  - the **A2A task id**, endpoint, skill and **context id**. The context id is the execution id, shared by all four tasks;
  - the input chips: the TextPart is the business requirement, and the DataParts are the Requirements and Architecture outputs;
  - the output, under **Rendered** (risk register table) and **Structured JSON**, which is the artifact's DataPart.
- **Execution log.** It shows timestamped `INFO` and `A2A` entries, such as `SendMessage -> Architecture Design Agent` and `Passing requirement_analysis output ... as A2A DataPart`.

## 5. Final report (2 min)

Click **View report**.

- The executive summary and highlight tiles show the number of requirements, components, overall risk level and the delivery estimate in weeks.
- Use the contents list on the left to jump through the six sections:
  1. Business Requirement Analysis
  2. Proposed Architecture (show the **architecture diagram**, which you can open full screen)
  3. Technology Stack
  4. Security and Risk
  5. Implementation Roadmap
  6. Final Recommendations
- Each section says which agent produced it.
- **Download Markdown** and **Print / PDF** export the report.

## 6. Resilience: an agent goes down (3 min)

In a terminal:

```powershell
.\infrastructure\podman.ps1 fail security-agent
```

The script stops the security agent container, runs the retail sample, then restarts the agent. Expected output:

```
security_risk=FAILED  project_plan=RUNNING
PARTIAL | ... security_risk=FAILED  project_plan=COMPLETED
Failed : security_risk after 3 attempt(s): UNAVAILABLE: A2AClientError: Network communication error ...
```

Open the printed UI link, or go to **History**, filter by **Partial** and open the newest run.

- The graph shows **A2A #3 in red**. Security is *Failed after 3 attempts*: 1 call plus 2 retries with exponential backoff.
- The log shows an `ERROR` for the security call, then a `WARNING`: *"Project Planning Agent: upstream context unavailable (security_risk); continuing with partial context"*. In its prompt, the planner sees the missing input marked `NOT AVAILABLE`.
- The **report** opens with an amber "Partial report" banner, and section 4 explains why it's unavailable. Every other section is still complete.
- Back on the **Dashboard**, press **Refresh**. The security agent is healthy again, because the script restarted it.

Talking point: the system degrades gracefully. Only a failure of the first agent (requirement analysis) stops the pipeline; the graph then routes to `skip_downstream` and marks the others `SKIPPED`.

## 7. History and persistence (1 min)

- Open **History**. Search for "chatbot" and filter by status. Every run is stored in PostgreSQL with its agent inputs and outputs, A2A task ids, logs and report.
- Optionally, show persistence by restarting the backend, then reloading the page. All runs are still there:
  ```powershell
  .\infrastructure\podman.ps1 restart backend
  ```

## 8. Under the hood (optional, 2 min)

- Swagger at http://localhost:8000/docs: `POST /api/analyze`, `GET /api/executions/{id}`, `GET /api/workflow` (the LangGraph graph exported as Mermaid).
- Code tour:
  - `orchestrator/app/orchestrator.py`: the LangGraph graph.
  - `orchestrator/app/a2a_client.py`: timeouts and retries.
  - `agents/agent_common/executor.py`: the A2A Task lifecycle and Artifacts.
  - `agents/requirement_agent/spec.py`: one agent's schema and prompt.
- Tests:
  ```powershell
  foreach ($d in "agents","orchestrator","backend") { Push-Location $d; ..\.venv\Scripts\python -m pytest -q; Pop-Location }
  ```

## Fallbacks if something goes wrong live

| Problem | Quick recovery |
|---|---|
| UI shows "Backend is not reachable" | `.\infrastructure\podman.ps1 status`, then `restart backend` |
| An agent is stuck `UNHEALTHY` after the failure demo | `podman start map-security-agent`, then **Refresh** on the dashboard |
| A real LLM is slow or rate-limited | Set `LLM_PROVIDER=mock` in `.env`, then `.\infrastructure\podman.ps1 up` |
| No network or Podman problems | Show the recorded outputs in [samples/](samples/): `hr-rag-chatbot.report.md`, `retail-order-portal-partial.report.md` and the full `*.execution.json` payloads |
