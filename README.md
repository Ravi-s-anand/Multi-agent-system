# Multi-agent-system
Four independent specialist agents, each in its own container with its own A2A Agent Card and skill. A Master Orchestrator coordinates them with a LangGraph state graph.

The project lives in [`multi-agent-platform/`](multi-agent-platform/). Start with its [README](multi-agent-platform/README.md) for the overview and quick start.

## Documentation

- [Project README](multi-agent-platform/README.md): what the platform does, quick start, what it shows.
- [Architecture](multi-agent-platform/docs/architecture.md): containers and networks, request flow, LangGraph workflow, A2A usage, data model, API, security.
- [Setup guide](multi-agent-platform/docs/setup.md): installation, configuration, helper commands, tests, troubleshooting.
- [Demo script](multi-agent-platform/docs/demo-script.md): a 15-minute walkthrough, including the failure scenario.
- [Samples](multi-agent-platform/docs/samples/): sample inputs, recorded runs (a [complete report](multi-agent-platform/docs/samples/hr-rag-chatbot.report.md) and a [partial report](multi-agent-platform/docs/samples/retail-order-portal-partial.report.md)) and an [example Agent Card](multi-agent-platform/docs/samples/agent-card.requirement-agent.json).

## Quick start

From `multi-agent-platform/`, in PowerShell, with Podman running:

```powershell
Copy-Item .env.example .env   # then set POSTGRES_PASSWORD
.\infrastructure\podman.ps1 up
```

Then open http://localhost:8080. Full prerequisites are in the [setup guide](multi-agent-platform/docs/setup.md).
