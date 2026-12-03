"""Project Planning Agent: turns requirements, architecture and risks into a phased delivery roadmap."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from agent_common import AgentSpec
from agent_common.mock_profile import profile_request
from agent_common.prompting import ARCHITECTURE, PLANNING, REQUIREMENT, SECURITY, build_contextual_prompt, get_list

# --------------------------------------------------------------------------- schema


class Phase(BaseModel):
    name: str
    start_week: int = Field(ge=1)
    duration_weeks: int = Field(ge=1)
    objectives: list[str]
    key_tasks: list[str]
    deliverables: list[str]
    depends_on: list[str] = Field(default_factory=list, description="Names of phases this phase depends on")


class Milestone(BaseModel):
    name: str
    week: int = Field(ge=1)
    acceptance_criteria: str


class TeamRole(BaseModel):
    role: str
    count: int = Field(ge=1)


class ProjectPlan(BaseModel):
    summary: str
    delivery_approach: str
    total_duration_weeks: int = Field(ge=1)
    phases: list[Phase]
    milestones: list[Milestone]
    team: list[TeamRole]
    critical_path: list[str]
    delivery_risks: list[str]
    assumptions: list[str]


# --------------------------------------------------------------------------- prompt

SYSTEM_PROMPT = """You are an experienced technical programme manager.
Using the requirement analysis, the proposed architecture and the security/risk assessment, produce a realistic
phased implementation roadmap.
Rules:
- 5-7 sequential or overlapping phases with start_week, duration_weeks, objectives, key tasks, deliverables and dependencies.
- Schedule mitigations for High/Critical security risks explicitly (reference their SR-xx IDs) and
  deliver Must-have requirements (FR-xx) in the MVP.
- 4-6 milestones with measurable acceptance criteria, a lean team composition, the critical path and delivery risks.
- total_duration_weeks must equal the end of the last phase."""


def build_prompt(requirement: str, context: dict[str, Any]) -> str:
    return build_contextual_prompt(requirement, context, (REQUIREMENT, ARCHITECTURE, SECURITY), "Produce the implementation roadmap.")


# --------------------------------------------------------------------------- mock


def mock_output(requirement: str, context: dict[str, Any]) -> ProjectPlan:
    p = profile_request(requirement)
    must = [f"{r.get('id')} {r.get('title')}" for r in get_list(context, REQUIREMENT, "functional_requirements")
            if isinstance(r, dict) and r.get("priority") == "Must"]
    should = [f"{r.get('id')} {r.get('title')}" for r in get_list(context, REQUIREMENT, "functional_requirements")
              if isinstance(r, dict) and r.get("priority") == "Should"]
    comps = [c.get("name") for c in get_list(context, ARCHITECTURE, "components") if isinstance(c, dict) and c.get("name")]
    serious = [f"{r.get('id')} {r.get('title')}" for r in get_list(context, SECURITY, "risks")
               if isinstance(r, dict) and r.get("severity") in ("High", "Critical")]

    build_weeks = 6 if p.is_ai else 5
    plan = [
        ("Discovery & Mobilisation", 2, [], ["Confirm scope, success metrics and constraints", "Mobilise team and governance"],
         ["Stakeholder workshops and resolution of open questions", "Threat model / DPIA kick-off" if p.handles_pii else "Threat-modelling workshop",
          "Backlog creation and release plan"] + (["Source-document inventory and content-owner assignment"] if p.is_rag else []),
         ["Approved scope and backlog", "Architecture & security sign-off plan"]),
        ("Platform Foundation", 3, ["Discovery & Mobilisation"], ["Production-like environments and delivery pipeline ready"],
         ["Landing zone, networking and IaC (Terraform)", "CI/CD with security scanning", "SSO integration and authorisation framework"]
         + [f"Provision {c}" for c in comps if any(k in c.lower() for k in ("gateway", "data store", "observability"))][:3],
         ["Dev/test/prod environments", "Pipeline with automated quality gates"]),
        ("MVP Build", build_weeks, ["Platform Foundation"], ["Deliver all Must-have capabilities end-to-end"],
         ([f"Implement {m}" for m in must[:6]] or ["Implement Must-have user stories", "Implement core user journeys"])
         + (["Build ingestion pipeline and retrieval with security trimming", "Prompt engineering and evaluation harness"] if p.is_rag else []),
         ["Working MVP in test environment", "Automated test suite" + (" and answer-quality evaluation set" if p.is_ai else "")]),
        ("Integration & Security Hardening", 3, ["MVP Build"], ["Integrate systems of record and close high/critical risks"],
         ([f"Mitigate {s}" for s in serious[:5]] or ["Implement security controls from the risk assessment"])
         + [f"Implement {s}" for s in should[:2]],
         ["Integrated solution", "Penetration test report with no open critical findings"]),
        ("Testing, UAT & Pilot", 3, ["Integration & Security Hardening"], ["Validate quality with real users before scale-out"],
         ["Performance and resilience testing against NFR targets", "User acceptance testing with business representatives",
          f"Pilot with a limited user group ({'one country / business unit' if p.is_enterprise else 'selected users'})",
          "Tune " + ("prompts, retrieval and guardrails" if p.is_ai else "features") + " from pilot feedback"],
         ["UAT sign-off", "Pilot report with KPIs"]),
        ("Rollout & Hypercare", 2, ["Testing, UAT & Pilot"], ["Production launch and stable operations"],
         ["Production go-live and phased rollout", "Runbooks, support model and training", "Hypercare with daily KPI review"],
         ["Production release", "Handover to operations"]),
    ]
    phases, week = [], 1
    for idx, (name, dur, deps, objectives, tasks, deliverables) in enumerate(plan):
        # Hardening overlaps the last week of the MVP build to keep the timeline realistic.
        start = week - 1 if name.startswith("Integration") else week
        phases.append(Phase(name=name, start_week=start, duration_weeks=dur, objectives=objectives,
                            key_tasks=tasks, deliverables=deliverables, depends_on=deps))
        week = start + dur
    total = week - 1

    by_name = {ph.name: ph for ph in phases}

    def end(name: str) -> int:
        ph = by_name[name]
        return ph.start_week + ph.duration_weeks - 1

    milestones = [
        Milestone(name="M1 Scope & architecture approved", week=end("Discovery & Mobilisation"),
                  acceptance_criteria="Signed-off scope, architecture and security plan; backlog prioritised."),
        Milestone(name="M2 Platform ready", week=end("Platform Foundation"),
                  acceptance_criteria="Environments provisioned via IaC; SSO working; pipeline green with security scans."),
        Milestone(name="M3 MVP feature-complete", week=end("MVP Build"),
                  acceptance_criteria="All Must-have requirements demoed end-to-end" + ("; ≥ 80% accuracy on evaluation set." if p.is_ai else ".")),
        Milestone(name="M4 Security sign-off", week=end("Integration & Security Hardening"),
                  acceptance_criteria="No open critical/high findings; DPIA approved." if p.handles_pii else "No open critical/high findings."),
        Milestone(name="M5 Pilot complete", week=end("Testing, UAT & Pilot"),
                  acceptance_criteria="UAT signed off; pilot KPIs (CSAT, accuracy, latency) meet targets."),
        Milestone(name="M6 Production go-live", week=total, acceptance_criteria="Rollout complete; hypercare exit criteria met."),
    ]
    team = [TeamRole(role="Product owner", count=1), TeamRole(role="Solution architect", count=1),
            TeamRole(role="Full-stack / backend engineers", count=3), TeamRole(role="DevOps / platform engineer", count=1),
            TeamRole(role="QA / test engineer", count=1), TeamRole(role="Security engineer (part-time)", count=1)]
    if p.is_ai:
        team.insert(3, TeamRole(role="AI / ML engineer", count=2))
    if p.is_hr:
        team.append(TeamRole(role="HR content owner / SME (part-time)", count=1))

    return ProjectPlan(
        summary=(f"Deliver {p.a_subject} in {total} weeks across {len(phases)} phases, reaching a feature-complete MVP in week "
                 f"{end('MVP Build')} and production go-live in week {total}. "
                 + (f"{len(serious)} high/critical security risks are scheduled for mitigation before the pilot. " if serious else "")
                 + "Delivery is agile with two-week sprints and a pilot before full rollout."),
        delivery_approach="Agile (Scrum, 2-week sprints) with stage gates at each milestone; security and compliance work runs in parallel from week 1.",
        total_duration_weeks=total,
        phases=phases,
        milestones=milestones,
        team=team,
        critical_path=["SSO and authorisation framework", "Access to systems of record / source content"]
        + (["Document ingestion with permission sync", "Evaluation set and guardrail tuning"] if p.is_rag else ["Core domain services"])
        + ["Security sign-off and penetration test", "UAT sign-off"],
        delivery_risks=[
            "Delays in data-protection / works-council approvals." if p.is_hr else "Delays in security and compliance approvals.",
            "Late access to integration endpoints owned by other teams.",
            "Source content quality is poor or outdated, reducing answer quality." if p.is_rag else "Unclear or changing requirements during the build.",
            "Key-person dependency on scarce AI/ML skills." if p.is_ai else "Key-person dependency on domain experts.",
        ],
        assumptions=["Dedicated team available from week 1.", "Cloud subscription and tooling approved before Platform Foundation starts.",
                     "Business SMEs available for at least 20% of their time during UAT."],
    )


# --------------------------------------------------------------------------- markdown


def to_markdown(out: ProjectPlan) -> str:
    lines = ["## Implementation Roadmap", f"**Total duration:** {out.total_duration_weeks} weeks", "", out.summary, "",
             f"**Approach:** {out.delivery_approach}", "", "### Phases", "| Phase | Weeks | Key tasks | Deliverables |", "|---|---|---|---|"]
    for ph in out.phases:
        lines.append(f"| **{ph.name}** | {ph.start_week}–{ph.start_week + ph.duration_weeks - 1} | "
                     f"{'<br>'.join(ph.key_tasks)} | {'<br>'.join(ph.deliverables)} |")
    lines += ["", "### Milestones", "| Milestone | Week | Acceptance criteria |", "|---|---|---|"]
    lines += [f"| {m.name} | {m.week} | {m.acceptance_criteria} |" for m in out.milestones]
    lines += ["", "### Team"] + [f"- {t.count} × {t.role}" for t in out.team]
    lines += ["", "### Critical path"] + [f"{n}. {c}" for n, c in enumerate(out.critical_path, 1)]
    lines += ["", "### Delivery risks"] + [f"- {r}" for r in out.delivery_risks]
    lines += ["", "### Assumptions"] + [f"- {a}" for a in out.assumptions]
    return "\n".join(lines)


SPEC = AgentSpec(
    key=PLANNING,
    name="Project Planning Agent",
    description="Consumes requirements, architecture and risk assessment and produces a phased implementation roadmap "
    "with tasks, dependencies, milestones, team and timeline.",
    skill_id="plan_project",
    skill_name="Implementation roadmap planning",
    skill_description="Given a business request plus context.requirement_analysis, context.architecture and "
    "context.security_risk (A2A DataPart), returns phases, milestones, team, critical path and an estimated timeline.",
    skill_tags=("planning", "roadmap", "milestones", "estimation"),
    skill_examples=("Create an implementation plan for an enterprise HR chatbot using RAG.",),
    system_prompt=SYSTEM_PROMPT,
    output_model=ProjectPlan,
    build_prompt=build_prompt,
    mock_output=mock_output,
    to_markdown=to_markdown,
    required_context=(REQUIREMENT, ARCHITECTURE, SECURITY),
    default_port=9004,
)
