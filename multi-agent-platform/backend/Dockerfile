# Backend API (FastAPI + SQLAlchemy/asyncpg). Podman compatible.
FROM docker.io/library/python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    BACKEND_PORT=8000

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY app/ ./app/

RUN useradd --system --uid 10001 --no-create-home backend && chown -R backend /app
USER backend

EXPOSE 8000
CMD ["python", "-m", "app"]
