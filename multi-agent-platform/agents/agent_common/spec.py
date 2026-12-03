"""Declarative description of a specialist agent.

Each agent package only defines an ``AgentSpec`` (identity, skill, prompt,
output schema, mock output, markdown renderer). Everything A2A-related lives
in ``agent_common`` so the four agents stay identical in structure.

A2A message contract (orchestrator -> agent, ``SendMessage``):
  * TextPart  : the original business requirement written by the user.
  * DataPart  : {"execution_id": str, "context": {<agent_key>: <output>, ...}}
                 i.e. structured outputs of the upstream agents.

A2A response (agent -> orchestrator): a Task in TASK_STATE_COMPLETED with one
Artifact named ``<key>_result`` holding
  * DataPart  : {"agent": <key>, "output": <structured JSON>}
  * TextPart  : the same result rendered as Markdown (media type text/markdown).
On failure the Task ends in TASK_STATE_FAILED with an explanatory status message.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import BaseModel

PromptBuilder = Callable[[str, dict[str, Any]], str]
MockBuilder = Callable[[str, dict[str, Any]], BaseModel | dict[str, Any]]
MarkdownRenderer = Callable[[BaseModel], str]


@dataclass(frozen=True)
class AgentSpec:
    key: str                      # machine id, also the context key of its output
    name: str                     # human readable name shown on the Agent Card
    description: str
    skill_id: str
    skill_name: str
    skill_description: str
    system_prompt: str
    output_model: type[BaseModel]
    build_prompt: PromptBuilder
    mock_output: MockBuilder
    to_markdown: MarkdownRenderer
    default_port: int = 9000
    skill_tags: tuple[str, ...] = ()
    skill_examples: tuple[str, ...] = ()
    required_context: tuple[str, ...] = field(default_factory=tuple)
    version: str = "1.0.0"
