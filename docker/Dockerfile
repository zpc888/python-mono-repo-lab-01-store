# syntax=docker/dockerfile:1
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ARG SERVICE_NAME
RUN test -n "$SERVICE_NAME" || (echo "SERVICE_NAME build arg is required" && exit 1)

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy

# 1. Copy workspace root & pyproject.toml files first to cache third-party dependencies
COPY pyproject.toml uv.lock ./
COPY shared/store-logging/pyproject.toml ./shared/store-logging/
COPY services/${SERVICE_NAME}/pyproject.toml ./services/${SERVICE_NAME}/

# Install third-party dependencies only (cached until uv.lock or pyproject.toml changes)
RUN uv sync --frozen --no-dev --no-editable --package ${SERVICE_NAME} --no-install-workspace

# 2. Copy shared library and target service source code
COPY shared/store-logging/src ./shared/store-logging/src
COPY services/${SERVICE_NAME}/src ./services/${SERVICE_NAME}/src

# Install store-logging and the target service into .venv
RUN uv sync --frozen --no-dev --no-editable --package ${SERVICE_NAME}

# ---------------------------------------------------------------------------
# Final Lean GKE Runtime Image (no uv, no build tools, no raw source folders)
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

ARG SERVICE_NAME
# Convert hyphenated service name (billing-service) to Python module (billing_service)
ENV SERVICE_NAME=${SERVICE_NAME} \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# Create non-root user for GKE security best practices
RUN useradd --create-home --shell /bin/bash appuser
COPY --from=builder --chown=appuser:appuser /app/.venv /app/.venv

USER appuser

# Example entrypoint for FastAPI/Uvicorn (override CMD in K8s deployment for Pub/Sub workers)
CMD ["sh", "-c", "exec uvicorn $(echo ${SERVICE_NAME} | tr '-' '_').main:app --host 0.0.0.0 --port 8080"]
