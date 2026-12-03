"""Requirement Analysis Agent: turns a free-text business request into structured requirements."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from agent_common import AgentSpec
from agent_common.mock_profile import profile_request

# --------------------------------------------------------------------------- schema


class FunctionalRequirement(BaseModel):
    id: str = Field(description="Identifier such as FR-01")
    title: str
    description: str
    priority: Literal["Must", "Should", "Could"]


class NonFunctionalRequirement(BaseModel):
    id: str = Field(description="Identifier such as NFR-01")
    category: str = Field(description="e.g. Performance, Security, Availability, Scalability, Usability, Compliance")
    requirement: str


class RequirementAnalysis(BaseModel):
    project_title: str
    domain: str
    summary: str = Field(description="3-5 sentence executive summary of what is being asked")
    business_objectives: list[str]
    stakeholders: list[str]
    functional_requirements: list[FunctionalRequirement]
    non_functional_requirements: list[NonFunctionalRequirement]
    assumptions: list[str]
    missing_information: list[str] = Field(description="Questions that must be clarified with the business")
    success_metrics: list[str]


# --------------------------------------------------------------------------- prompt

SYSTEM_PROMPT = """You are a senior business analyst in an enterprise architecture team.
Analyse the business request and produce a precise, structured requirement analysis.
Rules:
- Extract 6-10 functional requirements (FR-01..), prioritised with MoSCoW (Must/Should/Could).
- Extract 5-8 non-functional requirements (NFR-01..) covering performance, security, availability,
  scalability, usability and compliance where relevant.
- Clearly separate explicit requirements from your assumptions.
- List the concrete information that is missing and must be clarified.
- Be specific to the request; avoid generic filler."""


def build_prompt(requirement: str, context: dict[str, Any]) -> str:
    return f"Business request:\n\"\"\"\n{requirement}\n\"\"\"\n\nProduce the requirement analysis."


# --------------------------------------------------------------------------- mock


def mock_output(requirement: str, context: dict[str, Any]) -> RequirementAnalysis:
    p = profile_request(requirement)
    fr: list[tuple[str, str, str]] = []
    if p.is_chat:
        fr += [
            ("Conversational interface", f"Users interact with the {p.subject} in natural language via web and Microsoft Teams/Slack.", "Must"),
            ("Context-aware multi-turn dialogue", "The assistant keeps conversation context and supports follow-up questions.", "Must"),
        ]
    if p.is_rag:
        fr += [
            ("Knowledge ingestion pipeline", "Ingest, chunk and index policy documents (PDF, DOCX, SharePoint, Confluence) with scheduled re-indexing.", "Must"),
            ("Grounded answers with citations", "Every answer is generated from retrieved documents and cites the source document and section.", "Must"),
        ]
    if p.is_hr:
        fr += [
            ("HR policy and benefits Q&A", "Answer questions on leave, benefits, payroll, travel and code-of-conduct policies.", "Must"),
            ("Personalised employee answers", "Use the employee's location, grade and entitlement data from the HRIS to tailor answers.", "Should"),
            ("Escalation to HR case", "Hand the conversation over to an HR agent / ServiceNow ticket when confidence is low.", "Should"),
        ]
    fr += [
        ("Role-based access", "Users only see information they are entitled to based on their enterprise role.", "Must"),
        ("Administration console", "Administrators manage content sources, users and configuration.", "Should"),
        ("Feedback and analytics", "Users rate responses; dashboards show usage, deflection rate and unanswered questions.", "Should"),
        ("Multilingual support", "Support the main corporate languages for queries and answers.", "Could"),
    ]
    functional = [
        FunctionalRequirement(id=f"FR-{i:02d}", title=t, description=d, priority=pr)
        for i, (t, d, pr) in enumerate(fr[:10], start=1)
    ]
    nfr = [
        ("Performance", "P95 end-to-end response time below 5 seconds for 200 concurrent users."),
        ("Availability", "99.5% availability during business hours with graceful degradation if the LLM is unavailable."),
        ("Security", "SSO via the corporate identity provider (OIDC/SAML); TLS 1.2+ in transit and AES-256 at rest."),
        ("Compliance", "GDPR-compliant handling of personal data with audit logging and data-retention policies." if p.handles_pii
         else "Comply with corporate information-security and data-retention policies."),
        ("Scalability", "Horizontally scalable stateless services; support 10x user growth without redesign."),
        ("Observability", "Centralised logs, metrics and traces for every request, including LLM token usage and cost."),
    ]
    if p.is_ai:
        nfr.append(("Responsible AI", "Hallucination rate under 5% on the evaluation set; guardrails for toxic or out-of-scope prompts."))
    non_functional = [NonFunctionalRequirement(id=f"NFR-{i:02d}", category=c, requirement=r) for i, (c, r) in enumerate(nfr, 1)]

    stakeholders = ["Executive sponsor", "Enterprise architecture", "Information security / CISO office", "IT operations"]
    if p.is_hr:
        stakeholders = ["CHRO / HR leadership", "HR operations & shared services", "Employees (end users)"] + stakeholders + ["Data protection officer", "Works council / employee representatives"]

    objectives = [
        f"Deliver {p.a_subject} that provides fast, accurate, self-service answers.",
        "Reduce repetitive tickets and manual effort for the support team by at least 30% within 6 months.",
        "Improve user satisfaction and time-to-answer for common questions.",
        "Establish a reusable, secure platform pattern for future AI use cases." if p.is_ai
        else "Establish a reusable, secure platform pattern for future digital services.",
    ]
    return RequirementAnalysis(
        project_title=p.title,
        domain=p.domain,
        summary=(
            f"The organisation wants to build {p.a_subject} for the {p.domain} domain. "
            + ("Answers must be grounded in approved enterprise documents using Retrieval-Augmented Generation. " if p.is_rag else "")
            + "The solution must integrate with existing enterprise identity and business systems, protect sensitive data, "
            "and be delivered with a clear architecture, security posture and phased implementation plan."
        ),
        business_objectives=objectives,
        stakeholders=stakeholders,
        functional_requirements=functional,
        non_functional_requirements=non_functional,
        assumptions=[
            "A corporate identity provider (e.g. Azure AD / Entra ID or Okta) is available for SSO.",
            "Source documents are reasonably up to date and owned by named content owners.",
            "A managed cloud environment (Azure, AWS or GCP) is approved for hosting.",
            "An enterprise-approved LLM provider with a data-processing agreement can be used." if p.is_ai
            else "Existing integration middleware/APIs can be reused.",
        ],
        missing_information=[
            "Expected number of users, peak concurrency and geographic distribution.",
            "Inventory, formats and volume of source documents and systems of record." if p.is_rag
            else "List of systems of record that must be integrated.",
            "Data residency and regulatory constraints (e.g. EU-only hosting).",
            "Target go-live date, budget envelope and team capacity.",
            "Preferred cloud provider and any mandated technology standards.",
        ],
        success_metrics=[
            "≥ 30% ticket deflection within 6 months",
            "≥ 85% answer accuracy on a curated evaluation set",
            "CSAT ≥ 4.2 / 5 from user feedback",
            "P95 latency < 5 s",
        ],
    )


# --------------------------------------------------------------------------- markdown


def to_markdown(out: RequirementAnalysis) -> str:
    lines = [f"## Requirement Analysis — {out.project_title}", f"**Domain:** {out.domain}", "", out.summary, "", "### Business objectives"]
    lines += [f"- {o}" for o in out.business_objectives]
    lines += ["", "### Functional requirements", "| ID | Requirement | Priority |", "|---|---|---|"]
    lines += [f"| {r.id} | **{r.title}** — {r.description} | {r.priority} |" for r in out.functional_requirements]
    lines += ["", "### Non-functional requirements", "| ID | Category | Requirement |", "|---|---|---|"]
    lines += [f"| {r.id} | {r.category} | {r.requirement} |" for r in out.non_functional_requirements]
    lines += ["", "### Stakeholders"] + [f"- {s}" for s in out.stakeholders]
    lines += ["", "### Assumptions"] + [f"- {a}" for a in out.assumptions]
    lines += ["", "### Missing information / open questions"] + [f"- {m}" for m in out.missing_information]
    lines += ["", "### Success metrics"] + [f"- {m}" for m in out.success_metrics]
    return "\n".join(lines)


SPEC = AgentSpec(
    key="requirement_analysis",
    name="Requirement Analysis Agent",
    description="Analyses business requests and extracts objectives, functional and non-functional requirements, "
    "assumptions and missing information as a structured requirement summary.",
    skill_id="analyze_requirements",
    skill_name="Business requirement analysis",
    skill_description="Given a free-text business request, returns a structured requirement analysis "
    "(objectives, stakeholders, FR/NFR with priorities, assumptions, open questions, success metrics).",
    skill_tags=("requirements", "business-analysis", "moscow"),
    skill_examples=(
        "Analyze the requirements for building an enterprise HR chatbot using RAG.",
        "What are the functional and non-functional requirements for a customer self-service portal?",
    ),
    system_prompt=SYSTEM_PROMPT,
    output_model=RequirementAnalysis,
    build_prompt=build_prompt,
    mock_output=mock_output,
    to_markdown=to_markdown,
    default_port=9001,
)
