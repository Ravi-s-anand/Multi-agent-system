"""Predefined sample requirements offered in the UI."""
from ..schemas import SampleRequirement

SAMPLES: list[SampleRequirement] = [
    SampleRequirement(
        id="hr-rag-chatbot",
        title="Enterprise HR chatbot (RAG)",
        requirement=(
            "Analyze the requirements for building an enterprise HR chatbot using RAG. Identify the architecture, "
            "technology stack, security considerations, implementation plan, and estimated risks."
        ),
    ),
    SampleRequirement(
        id="banking-fraud",
        title="Real-time fraud detection for a bank",
        requirement=(
            "Design a real-time fraud detection platform for our retail bank that scores card payments in under 100 ms "
            "using machine learning, integrates with the core banking system, and gives analysts a case management UI. "
            "Identify architecture, security, compliance risks and a delivery plan."
        ),
    ),
    SampleRequirement(
        id="retail-order-portal",
        title="Customer order tracking portal",
        requirement=(
            "We need to build a customer order tracking portal for our retail stores where customers can see order "
            "status, delivery updates and returns, integrated with our ERP and courier APIs. Provide requirements, "
            "architecture, risks and an implementation roadmap."
        ),
    ),
    SampleRequirement(
        id="healthcare-assistant",
        title="Clinical knowledge assistant",
        requirement=(
            "Build an AI assistant for hospital clinicians that answers questions from clinical guidelines and internal "
            "protocols using retrieval over approved documents, with strict patient data protection. Assess architecture, "
            "security, compliance and a phased rollout plan."
        ),
    ),
]
