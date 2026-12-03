"""Architecture Design Agent: proposes a high-level solution architecture from the requirement analysis."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from agent_common import AgentSpec
from agent_common.mock_profile import profile_request
from agent_common.prompting import ARCHITECTURE, REQUIREMENT, build_contextual_prompt, get_list

# --------------------------------------------------------------------------- schema


class Component(BaseModel):
    name: str
    responsibility: str
    technology: str
    addresses: list[str] = Field(default_factory=list, description="Requirement IDs (FR-xx / NFR-xx) this component satisfies")


class TechnologyChoice(BaseModel):
    layer: str
    technology: str
    rationale: str


class Integration(BaseModel):
    system: str
    purpose: str
    protocol: str


class ArchitectureDecision(BaseModel):
    decision: str
    rationale: str
    alternatives_considered: str


class ArchitectureDesign(BaseModel):
    architecture_style: str
    overview: str = Field(description="4-6 sentence description of the target architecture")
    components: list[Component]
    technology_stack: list[TechnologyChoice]
    integrations: list[Integration]
    data_flow: list[str] = Field(description="Ordered steps of the main request flow")
    deployment_model: str
    key_decisions: list[ArchitectureDecision]
    diagram_mermaid: str = Field(description="Mermaid 'flowchart LR' diagram of the components")


# --------------------------------------------------------------------------- prompt

SYSTEM_PROMPT = """You are a principal solution architect.
Using the requirement analysis, propose a pragmatic, production-grade high-level architecture.
Rules:
- 7-11 logical components, each with responsibility, concrete technology and the FR/NFR IDs it addresses.
- A technology stack per layer with a one-line rationale each.
- External integrations with protocol, the main request data flow as ordered steps,
  the deployment model, and 3-5 key architecture decisions with alternatives considered.
- diagram_mermaid must be a valid Mermaid 'flowchart LR' using simple alphanumeric node ids.
- Prefer managed cloud services and proven open-source; avoid over-engineering."""


def build_prompt(requirement: str, context: dict[str, Any]) -> str:
    return build_contextual_prompt(requirement, context, (REQUIREMENT,), "Design the solution architecture.")


# --------------------------------------------------------------------------- mock


def _ids(items: list[dict], *keywords: str) -> list[str]:
    """IDs of upstream FR/NFR items whose text mentions any keyword."""
    hits = []
    for item in items:
        text = " ".join(str(v) for v in item.values()).lower()
        if item.get("id") and any(k in text for k in keywords):
            hits.append(item["id"])
    return hits


def mock_output(requirement: str, context: dict[str, Any]) -> ArchitectureDesign:
    p = profile_request(requirement)
    frs = get_list(context, REQUIREMENT, "functional_requirements")
    nfrs = get_list(context, REQUIREMENT, "non_functional_requirements")
    nfr_sec = _ids(nfrs, "sso", "security", "tls")
    nfr_obs = _ids(nfrs, "log", "observab", "metric")

    components: list[Component] = [
        Component(name="Web & Collaboration Clients", responsibility="Responsive web UI and Teams/Slack channel adapters for end users.",
                  technology="React + TypeScript, Microsoft Bot Framework", addresses=_ids(frs, "interface", "conversational", "portal", "multilingual")),
        Component(name="API Gateway", responsibility="Single entry point: TLS termination, authentication, rate limiting, routing.",
                  technology="Azure API Management / Kong", addresses=nfr_sec),
        Component(name="Identity & Access", responsibility="SSO, token issuance and role/attribute-based authorisation.",
                  technology="Entra ID (OIDC) + OPA policies", addresses=_ids(frs, "role", "access") + nfr_sec),
    ]
    if p.is_ai:
        components += [
            Component(name="Conversation Orchestrator", responsibility="Manages dialogue state, prompt construction, guardrails and tool calls.",
                      technology="Python FastAPI + LangGraph", addresses=_ids(frs, "dialogue", "context", "escalat")),
            Component(name="Retrieval Service", responsibility="Hybrid (vector + keyword) search with per-user document ACL filtering and re-ranking.",
                      technology="Azure AI Search / pgvector + cross-encoder re-ranker", addresses=_ids(frs, "grounded", "citation", "q&a")),
            Component(name="Ingestion Pipeline", responsibility="Connects to SharePoint/Confluence, extracts, chunks, embeds and indexes documents on schedule.",
                      technology="Python workers + Azure Functions, Document Intelligence", addresses=_ids(frs, "ingest", "index")),
            Component(name="LLM Gateway", responsibility="Model routing, prompt/response filtering, PII redaction, token budgeting and caching.",
                      technology="Azure OpenAI (GPT-4o family) behind LiteLLM proxy", addresses=_ids(nfrs, "responsible", "hallucination")),
        ]
    else:
        components += [
            Component(name="Domain Services", responsibility="Business logic exposed as REST APIs, organised by bounded context.",
                      technology="Python FastAPI / Java Spring Boot containers", addresses=[r.get("id", "") for r in frs[:4] if r.get("id")]),
            Component(name="Cache & Messaging", responsibility="Response caching and asynchronous event processing between services.",
                      technology="Redis + Azure Service Bus / Kafka", addresses=_ids(nfrs, "performance", "scal")),
        ]
    components += [
        Component(name="Operational Data Store", responsibility="Conversation history, feedback, configuration and audit records." if p.is_ai
                  else "Transactional data, configuration and audit records.",
                  technology="PostgreSQL (managed)", addresses=_ids(frs, "feedback", "analytics")),
        Component(name="Enterprise Integration Adapter", responsibility="Secure connectors to systems of record " + ("(HRIS, ITSM)." if p.is_hr else "(ERP/CRM, ITSM)."),
                  technology="REST/Graph API adapters, Workday/ServiceNow connectors" if p.is_hr else "REST adapters via integration middleware",
                  addresses=_ids(frs, "hris", "personalised", "escalat", "integrat")),
        Component(name="Admin Console & Analytics", responsibility="Content source management, configuration and usage dashboards.",
                  technology="React admin UI + Power BI / Grafana", addresses=_ids(frs, "admin", "analytics")),
        Component(name="Observability Stack", responsibility="Centralised logs, metrics, traces and LLM cost tracking." if p.is_ai
                  else "Centralised logs, metrics and traces.",
                  technology="OpenTelemetry + Azure Monitor / Grafana", addresses=nfr_obs),
    ]

    stack = [
        TechnologyChoice(layer="Frontend", technology="React + TypeScript, Tailwind CSS", rationale="Mainstream, fast to build, strong component ecosystem."),
        TechnologyChoice(layer="API / Services", technology="Python 3.12 + FastAPI", rationale="Async, typed, best-in-class AI/ML library support."),
        TechnologyChoice(layer="Identity", technology="Microsoft Entra ID (OIDC/SAML)", rationale="Reuses the corporate identity provider and conditional access."),
        TechnologyChoice(layer="Data", technology="PostgreSQL (managed)", rationale="Reliable relational store; pgvector option avoids an extra database."),
        TechnologyChoice(layer="Hosting", technology="Kubernetes (AKS) or Azure Container Apps", rationale="Container-based, autoscaling, portable across clouds."),
        TechnologyChoice(layer="CI/CD & IaC", technology="GitHub Actions + Terraform", rationale="Repeatable environments and automated, auditable releases."),
        TechnologyChoice(layer="Observability", technology="OpenTelemetry + Azure Monitor", rationale="Vendor-neutral instrumentation with managed back end."),
    ]
    if p.is_ai:
        stack[3:3] = [
            TechnologyChoice(layer="LLM", technology="Azure OpenAI GPT-4o / GPT-4o-mini", rationale="Enterprise data-processing terms, regional hosting, no training on prompts."),
            TechnologyChoice(layer="Retrieval", technology="Azure AI Search (hybrid) or pgvector", rationale="Hybrid search with security trimming; pgvector for lower cost."),
            TechnologyChoice(layer="Orchestration", technology="LangGraph", rationale="Explicit, testable state machine for multi-step LLM workflows."),
        ]

    integrations = [Integration(system="Corporate Identity Provider", purpose="Single sign-on and group/role claims", protocol="OIDC / SAML 2.0")]
    if p.is_hr:
        integrations += [
            Integration(system="HRIS (e.g. Workday / SAP SuccessFactors)", purpose="Employee profile, location, grade and entitlements", protocol="REST API (OAuth2 client credentials)"),
            Integration(system="ITSM (ServiceNow HR Service Delivery)", purpose="Escalation and HR case creation", protocol="REST API"),
        ]
    if p.is_rag:
        integrations.append(Integration(system="SharePoint / Confluence", purpose="Source policy documents and permissions for indexing", protocol="Microsoft Graph / REST"))
    if p.is_chat:
        integrations.append(Integration(system="Microsoft Teams", purpose="Conversational channel for employees", protocol="Bot Framework / Graph"))
    if not (p.is_hr or p.is_rag):
        integrations.append(Integration(system="ERP / CRM systems of record", purpose="Master and transactional data", protocol="REST / event streaming"))

    if p.is_ai:
        flow = [
            "User authenticates via SSO; client obtains an access token.",
            "Request passes through the API Gateway (authN, rate limiting) to the Conversation Orchestrator.",
            "Orchestrator applies input guardrails and enriches the query with the user's profile from the HRIS adapter." if p.is_hr
            else "Orchestrator applies input guardrails and loads conversation context.",
            "Retrieval Service runs hybrid search, filtered by the user's document permissions, and re-ranks results.",
            "LLM Gateway redacts PII, calls the LLM with retrieved context and returns a grounded answer with citations.",
            "Output guardrails validate the answer; low-confidence answers are escalated to a human.",
            "Conversation, citations, latency and token usage are stored and emitted to observability.",
        ]
        diagram = (
            "flowchart LR\n  U[Users / Teams] --> GW[API Gateway]\n  GW --> IDP[Identity SSO]\n  GW --> ORC[Conversation Orchestrator]\n"
            "  ORC --> RET[Retrieval Service]\n  RET --> VDB[(Vector Index)]\n  ING[Ingestion Pipeline] --> VDB\n  SP[SharePoint / Confluence] --> ING\n"
            "  ORC --> LLM[LLM Gateway]\n  LLM --> AOAI[Azure OpenAI]\n  ORC --> INT[Integration Adapter]\n  INT --> HRIS[HRIS / ITSM]\n"
            "  ORC --> DB[(PostgreSQL)]\n  ORC -.-> OBS[Observability]"
        )
    else:
        flow = [
            "User authenticates via SSO; client obtains an access token.",
            "Request passes through the API Gateway to the relevant domain service.",
            "Domain service applies business rules, reading/writing the operational data store.",
            "Integration adapter synchronises with systems of record via APIs/events.",
            "Responses are cached where possible; all actions are audited and traced.",
        ]
        diagram = (
            "flowchart LR\n  U[Users] --> GW[API Gateway]\n  GW --> IDP[Identity SSO]\n  GW --> SVC[Domain Services]\n"
            "  SVC --> CACHE[(Redis)]\n  SVC --> DB[(PostgreSQL)]\n  SVC --> MQ[Service Bus]\n  MQ --> INT[Integration Adapter]\n"
            "  INT --> SOR[ERP / CRM]\n  SVC -.-> OBS[Observability]"
        )

    decisions = [
        ArchitectureDecision(decision="Containerised stateless services on a managed platform",
                             rationale="Horizontal scaling and zero-downtime deployments with low operational overhead.",
                             alternatives_considered="VM-based deployment; fully serverless functions."),
        ArchitectureDecision(decision="Reuse corporate SSO with role/attribute-based authorisation",
                             rationale="No new identity silo; access follows existing HR/IT joiner-mover-leaver processes.",
                             alternatives_considered="Application-managed accounts."),
    ]
    if p.is_ai:
        decisions += [
            ArchitectureDecision(decision="RAG instead of fine-tuning",
                                 rationale="Answers stay current with documents, are citable and respect document permissions.",
                                 alternatives_considered="Fine-tuning a model on policy content; prompt-only approach."),
            ArchitectureDecision(decision="Central LLM Gateway",
                                 rationale="One place for PII redaction, model switching, cost control and audit.",
                                 alternatives_considered="Direct LLM SDK calls from each service."),
        ]

    return ArchitectureDesign(
        architecture_style="Cloud-native microservices with a Retrieval-Augmented Generation (RAG) pipeline" if p.is_rag
        else "Cloud-native microservices with an AI orchestration layer" if p.is_ai
        else "Cloud-native, API-first microservices",
        overview=(
            f"The {p.subject} is delivered as a set of containerised services behind an API gateway, secured by the corporate identity provider. "
            + ("A conversation orchestrator coordinates retrieval over indexed enterprise documents and calls an enterprise LLM through a central gateway that enforces redaction and guardrails. "
               if p.is_rag else "")
            + "Enterprise systems are reached through dedicated integration adapters, and all activity is persisted, audited and observable. "
            f"The design covers {len(frs) or 'all'} functional requirements identified by the Requirement Analysis Agent."
        ),
        components=components,
        technology_stack=stack,
        integrations=integrations,
        data_flow=flow,
        deployment_model="Single cloud region (EU or home region) on managed Kubernetes / Container Apps, separate dev/test/prod "
        "environments, private networking to data stores and the LLM endpoint, infrastructure as code.",
        key_decisions=decisions,
        diagram_mermaid=diagram,
    )


# --------------------------------------------------------------------------- markdown


def to_markdown(out: ArchitectureDesign) -> str:
    lines = [f"## Proposed Architecture", f"**Style:** {out.architecture_style}", "", out.overview, "", "### Components",
             "| Component | Responsibility | Technology | Addresses |", "|---|---|---|---|"]
    lines += [f"| **{c.name}** | {c.responsibility} | {c.technology} | {', '.join(c.addresses) or '-'} |" for c in out.components]
    lines += ["", "### Technology stack", "| Layer | Technology | Rationale |", "|---|---|---|"]
    lines += [f"| {t.layer} | {t.technology} | {t.rationale} |" for t in out.technology_stack]
    lines += ["", "### Integrations"] + [f"- **{i.system}** — {i.purpose} ({i.protocol})" for i in out.integrations]
    lines += ["", "### Main data flow"] + [f"{n}. {s}" for n, s in enumerate(out.data_flow, 1)]
    lines += ["", "### Deployment", out.deployment_model, "", "### Key decisions"]
    lines += [f"- **{d.decision}** — {d.rationale} _(Alternatives: {d.alternatives_considered})_" for d in out.key_decisions]
    lines += ["", "### Diagram", "```mermaid", out.diagram_mermaid, "```"]
    return "\n".join(lines)


SPEC = AgentSpec(
    key=ARCHITECTURE,
    name="Architecture Design Agent",
    description="Consumes a requirement analysis and proposes a high-level solution architecture: components, "
    "technology stack, integrations, data flow, deployment model and key decisions.",
    skill_id="design_architecture",
    skill_name="Solution architecture design",
    skill_description="Given a business request and its structured requirement analysis (A2A DataPart "
    "context.requirement_analysis), returns a structured high-level architecture with a Mermaid diagram.",
    skill_tags=("architecture", "solution-design", "technology-stack"),
    skill_examples=("Propose an architecture for an enterprise HR chatbot using RAG.",),
    system_prompt=SYSTEM_PROMPT,
    output_model=ArchitectureDesign,
    build_prompt=build_prompt,
    mock_output=mock_output,
    to_markdown=to_markdown,
    required_context=(REQUIREMENT,),
    default_port=9002,
)
