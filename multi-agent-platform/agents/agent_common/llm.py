"""Provider-agnostic LLM client returning schema-validated structured output.

Providers:
  * ``mock``   - deterministic canned output from the agent spec (no network).
  * ``openai`` - any OpenAI-compatible Chat Completions endpoint (OpenAI, Groq,
                 OpenRouter, Gemini's OpenAI endpoint, Ollama, ...).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any

import openai
from pydantic import BaseModel, ValidationError

from .config import Settings
from .spec import AgentSpec

log = logging.getLogger(__name__)

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.MULTILINE)
_RETRYABLE = (
    openai.APITimeoutError,
    openai.APIConnectionError,
    openai.RateLimitError,
    openai.InternalServerError,
)


class LLMError(RuntimeError):
    """Raised when the LLM cannot produce a valid result."""


def _extract_json(content: str) -> str:
    text = _FENCE_RE.sub("", content.strip()).strip()
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text


class LLMClient:
    def __init__(self, settings: Settings, openai_client: Any | None = None) -> None:
        self.settings = settings
        self.provider = settings.llm_provider
        self._client = openai_client
        if self.provider not in ("mock", "openai"):
            raise ValueError(f"Unsupported LLM_PROVIDER '{self.provider}' (use 'mock' or 'openai')")
        if self.provider == "openai" and self._client is None:
            if not settings.llm_api_key:
                raise ValueError("LLM_PROVIDER=openai requires LLM_API_KEY")
            self._client = openai.AsyncOpenAI(
                base_url=settings.llm_base_url,
                api_key=settings.llm_api_key,
                timeout=settings.llm_timeout_seconds,
                max_retries=0,  # retries handled here so we control logging/backoff
            )

    @property
    def description(self) -> str:
        return "mock" if self.provider == "mock" else f"openai-compatible:{self.settings.llm_model}"

    async def generate(self, spec: AgentSpec, requirement: str, context: dict[str, Any]) -> BaseModel:
        if self.provider == "mock":
            await asyncio.sleep(max(self.settings.mock_latency_seconds, 0))
            result = spec.mock_output(requirement, context)
            return result if isinstance(result, BaseModel) else spec.output_model.model_validate(result)
        return await self._generate_openai(spec, requirement, context)

    async def _generate_openai(self, spec: AgentSpec, requirement: str, context: dict[str, Any]) -> BaseModel:
        schema = json.dumps(spec.output_model.model_json_schema(), indent=None)
        messages: list[dict[str, str]] = [
            {
                "role": "system",
                "content": (
                    f"{spec.system_prompt}\n\n"
                    "Respond ONLY with a single JSON object (no prose, no markdown fences) "
                    f"that validates against this JSON Schema:\n{schema}"
                ),
            },
            {"role": "user", "content": spec.build_prompt(requirement, context)},
        ]
        attempts = self.settings.llm_max_retries + 1
        last_error: Exception | None = None
        for attempt in range(1, attempts + 1):
            try:
                resp = await self._client.chat.completions.create(
                    model=self.settings.llm_model,
                    messages=messages,
                    temperature=self.settings.llm_temperature,
                    response_format={"type": "json_object"},
                )
                content = resp.choices[0].message.content or ""
                return spec.output_model.model_validate_json(_extract_json(content))
            except (ValidationError, json.JSONDecodeError) as exc:
                last_error = exc
                log.warning("%s: invalid JSON from LLM (attempt %d/%d)", spec.key, attempt, attempts)
                messages = messages[:2] + [
                    {"role": "assistant", "content": content},
                    {
                        "role": "user",
                        "content": f"Your JSON did not match the schema: {str(exc)[:800]}. "
                        "Return the corrected JSON object only.",
                    },
                ]
            except _RETRYABLE as exc:
                last_error = exc
                log.warning("%s: transient LLM error %s (attempt %d/%d)", spec.key, type(exc).__name__, attempt, attempts)
                await asyncio.sleep(min(2 ** attempt, 10))
            except openai.APIError as exc:  # auth, bad request, model not found: not retryable
                raise LLMError(f"LLM API error: {type(exc).__name__}: {getattr(exc, 'message', exc)}") from exc
        raise LLMError(f"LLM failed after {attempts} attempts: {type(last_error).__name__}: {str(last_error)[:300]}")
