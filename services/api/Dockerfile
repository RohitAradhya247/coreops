# CoreOps API image. Build context is the repo root (the API depends on the
# workspace package packages/core), e.g.:
#   docker build -f services/api/Dockerfile .

FROM ghcr.io/astral-sh/uv:0.13.8 AS uv

FROM python:3.12.16-slim-trixie

COPY --from=uv /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH"

WORKDIR /app

# 1) Dependencies only (cached layer): workspace metadata + lockfile.
COPY pyproject.toml uv.lock .python-version ./
COPY services/api/pyproject.toml services/api/pyproject.toml
COPY services/agents/pyproject.toml services/agents/pyproject.toml
COPY packages/core/pyproject.toml packages/core/pyproject.toml
# Every workspace member's metadata must be present for a --frozen sync.
COPY pipelines/pyproject.toml pipelines/pyproject.toml
RUN uv sync --frozen --no-dev --package coreops-api --no-install-workspace

# 2) Source code, then install the workspace packages themselves.
COPY packages/core packages/core
COPY services/agents services/agents
COPY services/api services/api
RUN uv sync --frozen --no-dev --package coreops-api

RUN useradd --create-home --uid 10001 app && chown -R app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=5 \
  CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2).status == 200 else 1)"]

CMD ["uvicorn", "--factory", "coreops_api.main:create_app", "--host", "0.0.0.0", "--port", "8000"]
