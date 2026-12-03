"""Helpers for building prompts and reading upstream agent outputs."""
from __future__ import annotations

import json
from typing import Any

# Context keys produced by each agent (AgentSpec.key) - the A2A DataPart contract.
REQUIREMENT = "requirement_analysis"
ARCHITECTURE = "architecture"
SECURITY = "security_risk"
PLANNING = "project_plan"

_LABELS = {
    REQUIREMENT: "Requirement analysis (from Requirement Analysis Agent)",
    ARCHITECTURE: "Proposed architecture (from Architecture Design Agent)",
    SECURITY: "Security and risk assessment (from Security and Risk Agent)",
}


def build_contextual_prompt(requirement: str, context: dict[str, Any], keys: tuple[str, ...], task: str) -> str:
    parts = [f'Original business request:\n"""\n{requirement}\n"""']
    for key in keys:
        label = _LABELS.get(key, key)
        if key in context:
            parts.append(f"{label}:\n```json\n{json.dumps(context[key], indent=1, ensure_ascii=False)}\n```")
        else:
            parts.append(f"{label}: NOT AVAILABLE (upstream agent failed) - make reasonable assumptions and say so.")
    parts.append(task)
    return "\n\n".join(parts)


def get_list(context: dict[str, Any], key: str, field: str) -> list[Any]:
    """Safely read context[key][field] as a list (upstream may be missing or partial)."""
    value = (context.get(key) or {}).get(field)
    return value if isinstance(value, list) else []
