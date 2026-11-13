# Phase 0 learning notes: spec and scaffold

Phase 0 has no features. It builds the frame that every later phase plugs into, and it makes the rules (ports, versions, lint, tests, secrets) automatic instead of something to remember.

## What was built, piece by piece

### 1. The architecture doc (`docs/architecture.md`)
A map of the whole system before any of it exists: where data comes from, which schemas it passes through, which service reads what, and how the local stack maps to Azure. It ends with a status table (Working / Placeholder / Planned) so the doc can't quietly overstate what's built. It has two Mermaid diagrams: the target system, and only what runs today.

**Why:** later phases make choices (where the LLM wrapper lives, which DB user the chatbot uses) that are easy to get wrong without a map. Reviewers also read this first.

### 2. Three containers, one command (`infra/docker-compose.yml`, `make up`)
- **db**: Postgres 16 with the pgvector extension (for RAG embeddings later). A small SQL file runs on first start, enabling `vector` and creating the `raw` and `app` schemas.
- **api**: FastAPI served by uvicorn. Reloads when you edit the source, because the source folder is mounted into the container.
- **web**: Next.js dev server, also hot-reloading.

Each container has a **healthcheck**, and each waits for the one before it to be *healthy* (not just started): web waits for api, api waits for db. `docker compose up --wait` exits only when all three are healthy, which is what the CI smoke test relies on.

The compose project is named `coreops` and uses host ports **5433 / 8001 / 3001**, all from `.env`, so it never clashes with OpsPilot, which uses the defaults on the same machine.

### 3. The API (`services/api/`)
Small on purpose:
- `config.py`: reads settings from environment variables into a typed object (pydantic-settings). No setting is read anywhere else.
- `logging.py`: structured JSON logs via structlog, one line per event. A middleware logs every request with method, path, status and duration.
- `db.py`: builds the SQLAlchemy engine once per app and hands it to routes through a FastAPI dependency.
- `routes/health.py`: `GET /health` says "the process is up" (liveness). `GET /health/db` runs `SELECT 1` and returns 503 if Postgres can't be reached (readiness).
- `main.py`: an **app factory**, `create_app(settings)`. Tests build an app with their own settings (e.g. a deliberately unreachable DB) without touching environment variables.

### 4. Shared code and agents (`packages/core/`, `services/agents/`)
Both are empty packages with smoke tests. They exist now to lock in the **dependency direction**: `api → core` and `agents → core`. The LLM wrapper will live in `coreops_core.llm` (marked `TODO(stub)`) so the agents never have to import from the API. All three are members of one **uv workspace**: one lockfile, one virtualenv, one set of lint and type rules.

### 5. The web app (`apps/web/`)
Next.js 16 with strict TypeScript, Tailwind 4 and two shadcn/ui components. The home page is static, plus a small client component that calls `/health` from the browser and shows "API online" or "API unreachable". The API URL is `NEXT_PUBLIC_API_URL`, which Next.js inlines at build time. It's `localhost:8001` (as seen by the browser), not `api:8000` (as seen inside Docker). System fonts are used so builds never need to download anything.

### 6. Guard rails
- **CI** (`.github/workflows/ci.yml`), on push to `main` and PRs to `main`, four jobs in parallel:
  1. gitleaks scans the full git history for secrets
  2. Python: ruff lint + format check, strict mypy, pytest, with a real Postgres service so the DB health test actually runs
  3. Web: eslint, prettier, tsc, vitest, production build
  4. Compose smoke test: brings the whole stack up exactly as `make up` does and curls all three endpoints
- **pre-commit**: the same ruff/prettier/gitleaks checks run before every local commit, so CI failures are rare.
- **Pinned versions**: lockfiles (`uv.lock`, `pnpm-lock.yaml`) and exact Docker image tags, so a build next month produces the same thing.
- **Secrets**: only in `.env` (gitignored); `.env.example` has placeholders.

## How the pieces connect

```
make up → docker compose → db (healthy) → api (healthy) → web (healthy)
browser → localhost:3001 (web) → page JS calls localhost:8001/health (api)
api /health/db → SQLAlchemy engine → db:5432 inside the compose network
git push / PR → CI runs the same lint, tests and compose stack in GitHub Actions
```

## Interview talking points

1. **"Liveness vs readiness."** `/health` only proves the process is serving; `/health/db` proves it can do useful work. Container healthchecks use the first so a database blip doesn't restart the API; the second is what you'd point a load balancer or deploy gate at. Both are tested, including the 503 path, using an app factory that injects a deliberately unreachable database.
2. **"CI tests the real thing, not just units."** Besides lint and unit tests, a job boots the full docker-compose stack and curls every service. The Python job runs against a real Postgres container rather than a mock. If "one command brings it up" ever breaks, CI fails.
3. **"Dependency direction is a design decision made on day one."** The LLM wrapper sits in a shared `packages/core` package, not inside the API, so agents and API both depend on core and never on each other's internals. A uv workspace keeps one lockfile across the three packages.
4. **"Reproducible and safe by default."** Every version is pinned (lockfiles plus exact image tags), secrets live only in `.env`, and gitleaks runs both before each commit and across the full history in CI.
