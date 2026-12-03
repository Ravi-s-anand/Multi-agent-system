# Master Orchestrator (LangGraph + A2A client). Podman compatible.
FROM docker.io/library/python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    OTEL_INSTRUMENTATION_A2A_SDK_ENABLED=false \
    ORCHESTRATOR_PORT=8100

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY app/ ./app/

RUN useradd --system --uid 10001 --no-create-home orchestrator && chown -R orchestrator /app
USER orchestrator

EXPOSE 8100
CMD ["python", "-m", "app"]
