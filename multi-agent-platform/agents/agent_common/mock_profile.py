"""Keyword profiling used by mock mode so canned answers still track the user's request.

Only used when LLM_PROVIDER=mock. It keeps the four agents' mock outputs
consistent with each other (same subject, same feature flags).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_SUBJECT_RE = re.compile(
    r"\b(?:build|building|develop|developing|create|creating|implement|implementing|design|designing|for)\s+"
    r"(?:an?\s+|the\s+)?(?P<subject>[^.,;:\n]{3,80}?)(?=\s+(?:using|with|that|which|to|for|on|in)\b|[.,;:\n]|$)",
    re.IGNORECASE,
)


def _has(text: str, *words: str) -> bool:
    return any(re.search(rf"\b{re.escape(w)}\b", text) for w in words)


@dataclass(frozen=True)
class RequestProfile:
    subject: str
    title: str
    is_ai: bool
    is_rag: bool
    is_chat: bool
    is_hr: bool
    is_finance: bool
    is_health: bool
    is_ecommerce: bool
    handles_pii: bool
    is_enterprise: bool

    @property
    def a_subject(self) -> str:
        """Subject with an indefinite article, e.g. 'an enterprise HR chatbot'."""
        if self.subject.lower().startswith("the "):
            return self.subject
        first = self.subject.split()[0] if self.subject.split() else ""
        # Acronyms are read letter by letter: "an HR chatbot", "an SAP portal", but "a CRM".
        if first.isupper() and len(first) > 1:
            vowel_sound = first[0] in "AEFHILMNORSX"
        else:
            vowel_sound = first[:1].lower() in "aeiou"
        return ("an " if vowel_sound else "a ") + self.subject

    @property
    def domain(self) -> str:
        if self.is_hr:
            return "Human Resources"
        if self.is_finance:
            return "Financial Services"
        if self.is_health:
            return "Healthcare"
        if self.is_ecommerce:
            return "E-commerce / Retail"
        return "Enterprise IT"


_LEADING_NOISE_RE = re.compile(
    r"^(?:(?:the\s+)?requirements\s+for\s+|(?:build|building|develop|developing|create|creating|implement|"
    r"implementing|design|designing)\s+|an?\s+|the\s+)+",
    re.IGNORECASE,
)
_GENERIC_SUBJECTS = {"", "requirements", "the requirements", "solution", "system", "it", "this", "us", "our"}


def _extract_subject(requirement: str) -> str:
    for match in _SUBJECT_RE.finditer(requirement):
        subject = _LEADING_NOISE_RE.sub("", match.group("subject").strip()).strip()
        if subject.lower() not in _GENERIC_SUBJECTS:
            return subject
    return "the requested business solution"


def profile_request(requirement: str) -> RequestProfile:
    text = requirement.lower()
    subject = _extract_subject(requirement)
    is_rag = _has(text, "rag", "retrieval", "knowledge base", "vector", "embedding", "embeddings")
    is_chat = _has(text, "chatbot", "chat", "assistant", "conversational", "copilot", "bot")
    is_ai = is_rag or is_chat or _has(text, "ai", "llm", "genai", "machine learning", "ml", "model", "agent", "agents")
    is_hr = _has(text, "hr", "human resources", "employee", "employees", "payroll", "leave", "onboarding")
    is_finance = _has(text, "bank", "banking", "finance", "financial", "payment", "payments", "loan", "trading")
    is_health = _has(text, "health", "healthcare", "patient", "clinical", "hospital", "medical")
    is_ecommerce = _has(text, "ecommerce", "e-commerce", "shop", "retail", "cart", "order", "orders", "catalog")
    handles_pii = is_hr or is_finance or is_health or _has(text, "pii", "personal data", "customer", "customers", "gdpr")
    return RequestProfile(
        subject=subject,
        title=" ".join(w if w.isupper() else w.capitalize() for w in subject.split()),
        is_ai=is_ai,
        is_rag=is_rag,
        is_chat=is_chat,
        is_hr=is_hr,
        is_finance=is_finance,
        is_health=is_health,
        is_ecommerce=is_ecommerce,
        handles_pii=handles_pii,
        is_enterprise=_has(text, "enterprise", "organisation", "organization", "company", "corporate") or is_hr,
    )
