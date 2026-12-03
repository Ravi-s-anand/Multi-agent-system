"""Security and Risk Assessment Agent: evaluates requirements + architecture for security and delivery risks."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from agent_common import AgentSpec
from agent_common.mock_profile import profile_request
from agent_common.prompting import ARCHITECTURE, REQUIREMENT, SECURITY, build_contextual_prompt, get_list

Level = Literal["Low", "Medium", "High", "Critical"]

# --------------------------------------------------------------------------- schema


class SecurityRisk(BaseModel):
    id: str = Field(description="Identifier such as SR-01")
    title: str
    category: str = Field(description="e.g. Data Privacy, Access Control, API Security, AI Safety, Supply Chain, Operations")
    description: str
    affected_components: list[str]
    likelihood: Literal["Low", "Medium", "High"]
    impact: Literal["Low", "Medium", "High"]
    severity: Level
    mitigation: str


class SecurityAssessment(BaseModel):
    overall_risk_level: Level
    summary: str
    risks: list[SecurityRisk]
    data_privacy: list[str]
    authentication_authorization: list[str]
    api_security: list[str]
    compliance_considerations: list[str]
    implementation_challenges: list[str]
    top_recommendations: list[str] = Field(description="The 3-5 most important actions, in priority order")


# --------------------------------------------------------------------------- prompt

SYSTEM_PROMPT = """You are a senior security architect performing a design-time threat and risk assessment.
Review the requirement analysis and the proposed architecture.
Rules:
- Identify 6-10 concrete risks (SR-01..) tied to named architecture components, with likelihood, impact,
  severity (Low/Medium/High/Critical) and a specific mitigation.
- Cover data privacy, authentication/authorisation, API security, AI-specific threats (prompt injection,
  data leakage, hallucination) when AI is involved, supply chain and operational risks.
- List compliance considerations and implementation challenges.
- Give an overall risk level and the top 3-5 prioritised recommendations."""


def build_prompt(requirement: str, context: dict[str, Any]) -> str:
    return build_contextual_prompt(requirement, context, (REQUIREMENT, ARCHITECTURE), "Produce the security and risk assessment.")


# --------------------------------------------------------------------------- mock

_SEVERITY = {("High", "High"): "Critical", ("High", "Medium"): "High", ("Medium", "High"): "High",
             ("Medium", "Medium"): "Medium", ("Low", "High"): "Medium", ("High", "Low"): "Medium"}


def _component(components: list[str], *keywords: str, default: str) -> str:
    for name in components:
        if any(k in name.lower() for k in keywords):
            return name
    return default


def mock_output(requirement: str, context: dict[str, Any]) -> SecurityAssessment:
    p = profile_request(requirement)
    comps = [c.get("name", "") for c in get_list(context, ARCHITECTURE, "components") if isinstance(c, dict)]
    gw = _component(comps, "gateway", default="API Gateway")
    idp = _component(comps, "identity", default="Identity & Access")
    ret = _component(comps, "retrieval", "search", default="Retrieval Service")
    llm = _component(comps, "llm", default="LLM Gateway")
    orc = _component(comps, "orchestrator", "domain", default="Application Services")
    store = _component(comps, "data store", "database", default="Operational Data Store")
    integ = _component(comps, "integration", default="Integration Adapter")
    obs = _component(comps, "observability", default="Observability Stack")
    ing = _component(comps, "ingestion", default="Ingestion Pipeline")

    raw: list[tuple[str, str, str, list[str], str, str, str]] = []
    if p.is_ai:
        raw += [
            ("Prompt injection and jailbreak", "AI Safety",
             "Malicious user input or poisoned documents instruct the model to ignore policies or reveal data.",
             [orc, llm], "High", "High",
             "Input/output guardrails (e.g. Azure AI Content Safety, Prompt Shields), strict system prompts, treat retrieved text as data, red-team testing."),
            ("Sensitive data leakage via retrieval", "Data Privacy",
             "Retrieval returns documents the user is not entitled to (e.g. salary bands, investigations).",
             [ret, ing], "Medium", "High",
             "Index document ACLs at ingestion and enforce security trimming at query time; classify and exclude restricted content."),
            ("Hallucinated or outdated answers", "AI Safety",
             "Model fabricates policy details, leading to wrong employee decisions or legal exposure." if p.is_hr
             else "Model fabricates facts, leading to wrong business decisions.",
             [llm, ret], "Medium", "High",
             "Grounded-only answering with citations, confidence thresholds with human escalation, evaluation set in CI, content freshness SLAs."),
            ("PII sent to or retained by the LLM provider", "Data Privacy",
             "Personal data in prompts may be logged or retained outside the approved region.",
             [llm, obs], "Medium", "High",
             "Enterprise LLM endpoint with zero data retention and regional hosting, PII redaction in the LLM Gateway, mask logs."),
        ]
    raw += [
        ("Broken access control", "Access Control",
         "Missing or inconsistent authorisation checks expose other users' data (OWASP A01).",
         [gw, idp, orc], "Medium", "High",
         "Central policy enforcement (OPA/ABAC) with deny-by-default, per-request token validation, authorisation tests in CI."),
        ("API abuse and denial of wallet" if p.is_ai else "API abuse and denial of service", "API Security",
         "Automated or excessive requests degrade service" + (" and drive up LLM token cost." if p.is_ai else "."),
         [gw], "Medium", "Medium",
         "Rate limiting and quotas per user, WAF rules, request size limits, token budgets and cost alerts."),
        ("Insecure integration credentials", "Secrets Management",
         f"Service credentials for back-end systems are long-lived or stored in configuration.",
         [integ], "Medium", "High",
         "Managed identities / OAuth2 client credentials, Key Vault with rotation, least-privilege API scopes."),
        ("Insufficient audit trail", "Operations",
         "Inability to reconstruct who asked/accessed what hampers incident response and compliance.",
         [store, obs], "Low", "High",
         "Immutable audit log of access and answers, retention aligned with policy, SIEM integration."),
        ("Third-party and open-source supply chain", "Supply Chain",
         "Vulnerable dependencies or container images introduce exploitable weaknesses.",
         [orc], "Medium", "Medium",
         "SBOM, dependency and image scanning in CI (Dependabot/Trivy), pinned versions, signed images."),
    ]
    risks = []
    for i, (title, cat, desc, affected, like, imp, mit) in enumerate(raw[:10], 1):
        risks.append(SecurityRisk(id=f"SR-{i:02d}", title=title, category=cat, description=desc,
                                  affected_components=list(dict.fromkeys(affected)), likelihood=like, impact=imp,
                                  severity=_SEVERITY.get((like, imp), "Low"), mitigation=mit))
    critical = sum(r.severity == "Critical" for r in risks)
    high = sum(r.severity == "High" for r in risks)
    overall: Level = "High" if (critical or high >= 3) else "Medium"

    compliance = ["GDPR / local data-protection law: lawful basis, DPIA, data minimisation, right of access."] if p.handles_pii else []
    if p.is_hr:
        compliance.append("Works council / employee-representative consultation for employee-facing AI and monitoring.")
    if p.is_ai:
        compliance.append("EU AI Act transparency obligations: disclose AI use, keep technical documentation and human oversight.")
    if p.is_finance:
        compliance.append("Financial-sector regulation (e.g. DORA, PCI DSS where card data is involved).")
    if p.is_health:
        compliance.append("Health-data regulation (e.g. HIPAA / national health-data rules).")
    compliance.append("ISO 27001 / SOC 2 aligned controls for hosting, change management and access reviews.")

    return SecurityAssessment(
        overall_risk_level=overall,
        summary=(
            f"The proposed {p.subject} has an overall {overall.lower()} risk profile, driven mainly by "
            + ("AI-specific threats (prompt injection, data leakage, hallucination) and " if p.is_ai else "")
            + ("the processing of personal data. " if p.handles_pii else "access control and integration security. ")
            + f"{len(risks)} risks were identified ({critical} critical, {high} high); all are mitigable with the controls below "
            "if they are built in from the first sprint rather than added before go-live."
        ),
        risks=risks,
        data_privacy=[
            "Classify data sources; exclude highly confidential content from indexing by default." if p.is_rag else "Classify data and apply data minimisation.",
            "Redact or pseudonymise PII before it reaches the LLM and in logs." if p.is_ai else "Pseudonymise personal data in non-production environments.",
            "Define retention periods for conversation history and provide deletion on request." if p.is_chat else "Define retention periods and deletion procedures.",
            "Keep all data and model endpoints in the approved region.",
        ],
        authentication_authorization=[
            f"SSO through {idp} with MFA and conditional access.",
            "Role- and attribute-based authorisation enforced server-side on every request.",
            "Propagate user identity end-to-end so retrieval and integrations act on behalf of the user." if p.is_rag
            else "Propagate user identity end-to-end to downstream services.",
            "Short-lived tokens; service-to-service auth via managed identities / mTLS.",
        ],
        api_security=[
            f"All traffic via {gw} with TLS 1.2+, WAF and schema validation.",
            "Rate limiting, quotas and payload size limits per client.",
            "No secrets in code or images; Key Vault with rotation.",
            "OWASP API Top 10 testing (automated DAST + manual pen test) before go-live.",
        ],
        compliance_considerations=compliance,
        implementation_challenges=[
            "Mapping source-document permissions into the search index and keeping them in sync." if p.is_rag
            else "Keeping authorisation rules consistent across services.",
            "Building a representative evaluation set to measure answer quality and safety." if p.is_ai
            else "Building realistic test data without copying production personal data.",
            "Obtaining approvals (DPIA, works council, security architecture board) within the timeline." if p.is_hr
            else "Obtaining security and data-protection approvals within the timeline.",
            "Integration access to systems of record owned by other teams.",
        ],
        top_recommendations=[
            "Run a DPIA and threat model in week 1 and track risks in the delivery backlog." if p.handles_pii
            else "Run a threat-modelling workshop in week 1 and track risks in the backlog.",
            "Enforce document-level security trimming in retrieval from day one." if p.is_rag
            else "Enforce deny-by-default authorisation centrally from day one.",
            "Put guardrails, PII redaction and audit logging in the LLM Gateway before any pilot." if p.is_ai
            else "Implement centralised audit logging before any pilot.",
            "Automate security testing (SAST, dependency, container and DAST scans) in CI/CD.",
            "Commission an independent penetration test before production go-live.",
        ],
    )


# --------------------------------------------------------------------------- markdown


def to_markdown(out: SecurityAssessment) -> str:
    lines = ["## Security and Risk Assessment", f"**Overall risk level:** {out.overall_risk_level}", "", out.summary, "",
             "### Risk register", "| ID | Risk | Category | L / I | Severity | Mitigation |", "|---|---|---|---|---|---|"]
    lines += [f"| {r.id} | **{r.title}** — {r.description} _(Affects: {', '.join(r.affected_components)})_ | {r.category} | "
              f"{r.likelihood} / {r.impact} | {r.severity} | {r.mitigation} |" for r in out.risks]
    for title, items in (("Data privacy", out.data_privacy), ("Authentication & authorisation", out.authentication_authorization),
                         ("API security", out.api_security), ("Compliance", out.compliance_considerations),
                         ("Implementation challenges", out.implementation_challenges)):
        lines += ["", f"### {title}"] + [f"- {i}" for i in items]
    lines += ["", "### Top recommendations"] + [f"{n}. {r}" for n, r in enumerate(out.top_recommendations, 1)]
    return "\n".join(lines)


SPEC = AgentSpec(
    key=SECURITY,
    name="Security and Risk Assessment Agent",
    description="Evaluates requirements and the proposed architecture for security, privacy, compliance and "
    "implementation risks, and recommends mitigations.",
    skill_id="assess_security_risk",
    skill_name="Security and risk assessment",
    skill_description="Given a business request plus context.requirement_analysis and context.architecture "
    "(A2A DataPart), returns a risk register with severities and mitigations, privacy/authN/API controls and compliance notes.",
    skill_tags=("security", "risk", "privacy", "compliance", "threat-modelling"),
    skill_examples=("Assess the security risks of an enterprise HR chatbot that uses RAG over HR policies.",),
    system_prompt=SYSTEM_PROMPT,
    output_model=SecurityAssessment,
    build_prompt=build_prompt,
    mock_output=mock_output,
    to_markdown=to_markdown,
    required_context=(REQUIREMENT, ARCHITECTURE),
    default_port=9003,
)
