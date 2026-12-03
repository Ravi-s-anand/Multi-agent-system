# One Dockerfile for all four specialist agents (Podman compatible).
# Build one image per agent:
#   podman build -f agents/Dockerfile --build-arg AGENT_MODULE=requirement_agent -t map-requirement-agent agents
FROM docker.io/library/python:3.12-slim

ARG AGENT_MODULE
RUN test -n "$AGENT_MODULE" || (echo "AGENT_MODULE build-arg is required" && false)

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    OTEL_INSTRUMENTATION_A2A_SDK_ENABLED=false \
    AGENT_MODULE=${AGENT_MODULE}

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY agent_common/ ./agent_common/
COPY scripts/ ./scripts/
COPY ${AGENT_MODULE}/ ./${AGENT_MODULE}/

RUN useradd --system --uid 10001 --no-create-home agent && chown -R agent /app
USER agent

# AGENT_PORT / AGENT_PUBLIC_URL are provided by the compose file.
CMD ["sh", "-c", "exec python -m ${AGENT_MODULE}"]
