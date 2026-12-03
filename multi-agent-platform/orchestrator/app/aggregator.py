"""Response aggregation: turns the four agent results into the consolidated six-section report."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any

log = logging.getLogger(__name__)

REQ, ARCH, SEC, PLAN = "requirement_analysis", "architecture", "security_risk", "project_plan"
AGENT_LABEL = {REQ: "Requirement Analysis Agent", ARCH: "Architecture Design Agent",
               SEC: "Security and Risk Assessment Agent", PLAN: "Project Planning Agent"}

_TECH_SECTION_RE = re.compile(r"### Technology stack\n.*?(?=\n### |\Z)", re.DOTALL)


def _out(results: dict[str, dict], key: str) -> dict[str, Any]:
    r = results.get(key) or {}
    return (r.get("output") or {}) if r.get("status") == "COMPLETED" else {}


def _unavailable(results: dict[str, dict], key: str) -> str:
    r = results.get(key) or {}
    reason = r.get("error") or r.get("status", "not executed")
    return f"> ⚠️ This section is unavailable: the {AGENT_LABEL[key]} did not complete ({reason})."


def compute_highlights(results: dict[str, dict]) -> dict[str, Any]:
    req, arch, sec, plan = (_out(results, k) for k in (REQ, ARCH, SEC, PLAN))
    risks = sec.get("risks") or []
    return {
        "project_title": req.get("project_title"),
        "domain": req.get("domain"),
        "functional_requirements": len(req.get("functional_requirements") or []),
        "non_functional_requirements": len(req.get("non_functional_requirements") or []),
        "architecture_style": arch.get("architecture_style"),
        "components": len(arch.get("components") or []),
        "overall_risk_level": sec.get("overall_risk_level"),
        "risks": len(risks),
        "critical_high_risks": sum(1 for r in risks if r.get("severity") in ("Critical", "High")),
        "duration_weeks": plan.get("total_duration_weeks"),
        "phases": len(plan.get("phases") or []),
        "milestones": len(plan.get("milestones") or []),
    }


def deterministic_recommendations(requirement: str, results: dict[str, dict], h: dict[str, Any]) -> dict[str, Any]:
    req, arch, sec, plan = (_out(results, k) for k in (REQ, ARCH, SEC, PLAN))
    title = h.get("project_title") or "The requested solution"
    parts = [f"{title}" + (f" ({h['domain']})" if h.get("domain") else "") + " is feasible"]
    if arch:
        parts.append(f"with the proposed architecture ({arch.get('architecture_style', 'cloud-native architecture')}, "
                     f"{h['components']} components)")
    summary = " ".join(parts) + "."
    if sec:
        summary += (f" The overall risk level is {h['overall_risk_level']} with {h['critical_high_risks']} high/critical "
                    f"risks out of {h['risks']}, all of which have defined mitigations.")
    if plan:
        summary += f" Delivery is estimated at {h['duration_weeks']} weeks across {h['phases']} phases with {h['milestones']} milestones."
    if req:
        summary += f" Scope covers {h['functional_requirements']} functional and {h['non_functional_requirements']} non-functional requirements."

    recs: list[str] = []
    if req:
        recs.append("Approve the MVP scope limited to the Must-have requirements and confirm success metrics: "
                    + "; ".join((req.get("success_metrics") or [])[:2]) + ".")
    for d in (arch.get("key_decisions") or [])[:2]:
        recs.append(f"Adopt architecture decision: {d.get('decision')} — {d.get('rationale')}")
    recs += list((sec.get("top_recommendations") or [])[:3])
    if plan:
        recs.append(f"Follow the {plan.get('delivery_approach', 'phased delivery approach').split(';')[0].lower()} "
                    f"and manage the critical path: {', '.join((plan.get('critical_path') or [])[:3])}.")
    if not recs:
        recs.append("Re-run the analysis once the specialist agents are available.")

    steps: list[str] = []
    first_phase = (plan.get("phases") or [{}])[0]
    steps += [f"{t} ({first_phase.get('name')})" for t in (first_phase.get("key_tasks") or [])[:3]]
    steps += [f"Clarify with the business: {q}" for q in (req.get("missing_information") or [])[:3]]
    if sec.get("overall_risk_level") in ("High", "Critical"):
        steps.append("Present the risk register to the security architecture board for early review.")
    return {"executive_summary": summary, "recommendations": recs, "next_steps": steps or ["Resolve agent failures and re-run."],
            "generated_by": "orchestrator (deterministic synthesis)"}


def recommendations_markdown(rec: dict[str, Any]) -> str:
    lines = ["## Final Recommendations", "", rec["executive_summary"], "", "### Recommendations"]
    lines += [f"{n}. {r}" for n, r in enumerate(rec["recommendations"], 1)]
    lines += ["", "### Immediate next steps"] + [f"- {s}" for s in rec["next_steps"]]
    lines += ["", f"_Synthesised by: {rec.get('generated_by', 'orchestrator')}_"]
    return "\n".join(lines)


def tech_stack_markdown(arch: dict[str, Any]) -> str:
    lines = ["## Recommended Technology Stack", "", "| Layer | Technology | Rationale |", "|---|---|---|"]
    lines += [f"| {t.get('layer')} | **{t.get('technology')}** | {t.get('rationale')} |" for t in arch.get("technology_stack") or []]
    return "\n".join(lines)


def build_final_report(requirement: str, results: dict[str, dict], status: str,
                       recommendations: dict[str, Any] | None = None) -> dict[str, Any]:
    h = compute_highlights(results)
    rec = recommendations or deterministic_recommendations(requirement, results, h)
    arch = _out(results, ARCH)

    def md(key: str) -> str:
        r = results.get(key) or {}
        return (r.get("markdown") or "") if r.get("status") == "COMPLETED" else _unavailable(results, key)

    arch_md = _TECH_SECTION_RE.sub("", md(ARCH)).replace("\n\n\n", "\n\n") if arch else md(ARCH)
    sections = [
        {"id": "business_requirement_analysis", "title": "Business Requirement Analysis", "source_agent": REQ, "markdown": md(REQ)},
        {"id": "proposed_architecture", "title": "Proposed Architecture", "source_agent": ARCH, "markdown": arch_md},
        {"id": "technology_stack", "title": "Recommended Technology Stack", "source_agent": ARCH,
         "markdown": tech_stack_markdown(arch) if arch else _unavailable(results, ARCH)},
        {"id": "security_risk_assessment", "title": "Security and Risk Assessment", "source_agent": SEC, "markdown": md(SEC)},
        {"id": "implementation_roadmap", "title": "Implementation Roadmap", "source_agent": PLAN, "markdown": md(PLAN)},
        {"id": "final_recommendations", "title": "Final Recommendations", "source_agent": "orchestrator",
         "markdown": recommendations_markdown(rec)},
    ]
    for s in sections:
        src = s["source_agent"]
        s["available"] = src == "orchestrator" or (results.get(src) or {}).get("status") == "COMPLETED"
    return {
        "title": f"Analysis Report — {h['project_title']}" if h.get("project_title") else "Analysis Report",
        "status": status,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "requirement": requirement,
        "highlights": h,
        "final_recommendations": rec,
        "architecture_diagram": arch.get("diagram_mermaid"),
        "sections": sections,
    }


class LLMSummarizer:
    """Optional: let a real LLM write the final recommendations (falls back to deterministic on any error)."""

    def __init__(self, base_url: str, api_key: str, model: str, timeout: float) -> None:
        import openai

        self._client = openai.AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=timeout, max_retries=1)
        self._model = model

    async def __call__(self, requirement: str, results: dict[str, dict], highlights: dict[str, Any]) -> dict[str, Any] | None:
        digest = {k: (results.get(k) or {}).get("output") for k in (REQ, ARCH, SEC, PLAN)}
        prompt = (
            "You are the lead architect consolidating the work of four specialist agents. Using their outputs, write the "
            "final recommendation for executives. Return JSON with keys: executive_summary (4-6 sentences), "
            "recommendations (5-7 prioritised, specific items), next_steps (4-6 concrete actions for the next 2 weeks).\n\n"
            f"Request: {requirement}\n\nHighlights: {json.dumps(highlights)}\n\nAgent outputs: {json.dumps(digest)[:24000]}"
        )
        try:
            resp = await self._client.chat.completions.create(
                model=self._model, messages=[{"role": "user", "content": prompt}],
                temperature=0.2, response_format={"type": "json_object"},
            )
            data = json.loads(resp.choices[0].message.content or "{}")
            if not (isinstance(data.get("executive_summary"), str) and isinstance(data.get("recommendations"), list)
                    and isinstance(data.get("next_steps"), list)):
                raise ValueError("unexpected JSON shape")
            return {"executive_summary": data["executive_summary"], "recommendations": [str(x) for x in data["recommendations"]],
                    "next_steps": [str(x) for x in data["next_steps"]], "generated_by": f"orchestrator LLM ({self._model})"}
        except Exception as exc:
            log.warning("LLM summarisation failed, using deterministic synthesis: %s", type(exc).__name__)
            return None
