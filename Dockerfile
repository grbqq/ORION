# syntax=docker/dockerfile:1.7
# ORION API/worker image. Build from the repository root.
FROM python:3.12-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.13.14 /uv /bin/uv

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_CACHE_DIR=/tmp/uv-cache \
    PATH="/app/.venv/bin:${PATH}"

WORKDIR /app

# Install dependencies from the locked workspace before copying application source
# where possible, to keep Docker layer caching useful.
COPY pyproject.toml uv.lock README.md .python-version alembic.ini ./
COPY apps/api/pyproject.toml apps/api/pyproject.toml
COPY apps/worker/pyproject.toml apps/worker/pyproject.toml
COPY packages/core/pyproject.toml packages/core/pyproject.toml
COPY packages/auditor/pyproject.toml packages/auditor/pyproject.toml
COPY packages/benchmarks/pyproject.toml packages/benchmarks/pyproject.toml
COPY packages/evaluation/pyproject.toml packages/evaluation/pyproject.toml
COPY packages/experiments/pyproject.toml packages/experiments/pyproject.toml
COPY packages/hypotheses/pyproject.toml packages/hypotheses/pyproject.toml
COPY packages/agents/pyproject.toml packages/agents/pyproject.toml
COPY packages/knowledge/pyproject.toml packages/knowledge/pyproject.toml
COPY packages/literature/pyproject.toml packages/literature/pyproject.toml
COPY packages/providers/pyproject.toml packages/providers/pyproject.toml
COPY packages/research/pyproject.toml packages/research/pyproject.toml
COPY packages/reporting/pyproject.toml packages/reporting/pyproject.toml
COPY packages/storage/pyproject.toml packages/storage/pyproject.toml
COPY infrastructure/pyproject.toml infrastructure/pyproject.toml

RUN --mount=type=cache,target=/tmp/uv-cache \
    uv sync --frozen --no-dev --no-install-workspace

COPY apps/api apps/api
COPY apps/worker apps/worker
COPY packages packages
COPY infrastructure infrastructure

RUN --mount=type=cache,target=/tmp/uv-cache \
    uv sync --frozen --no-dev

RUN groupadd --system --gid 10001 orion \
    && useradd --system --uid 10001 --gid orion --home-dir /app --shell /usr/sbin/nologin orion \
    && mkdir -p /app/data \
    && chown -R orion:orion /app

USER orion

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health', timeout=3)"

CMD ["uvicorn", "orion_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
