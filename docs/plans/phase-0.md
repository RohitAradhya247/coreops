> Copied on 2026-11-13 from Claude Code's saved plan file for Phase 0 (last saved 2026-11-13 00:49, unedited). It is the only Phase 0 plan file found; any change agreed later in conversation isn't reflected here. `docs/phase-reports/phase-0.md` says what was built.

# Phase 0 plan: Spec and scaffold

## Context
The repo contains only `CLAUDE.md` (one commit). Rohit has created a private GitHub repo and added the remote. Phase 0 sets up the skeleton every later phase builds on: an architecture doc, the repo layout, a one-command local stack (Postgres + API + web), CI, and the hygiene files. No business logic, no data, no auth. Done = the five Phase 0 acceptance criteria pass with evidence, then the phase report and learning doc are written and work stops.

Work happens on a new branch `phase-0-scaffold` (cut from `main`), not the current worktree branch `claude/phase-0-planning-61d924`. The branch is pushed and a draft PR to `main` is opened early so CI runs on it.

---

## 1. Architecture doc (`docs/architecture.md`)

Sections:
1. **Overview**: what CoreOps is, who uses it (the four roles), what's real vs synthetic.
2. **System diagram** (Mermaid, below).
3. **Module list**: one row per top-level folder: purpose, language, phase it becomes real, current status (Phase 0: "scaffold only").
4. **Data flow**: Olist CSVs → load script → `raw` schema → dbt `staging` → `intermediate` → `marts` → API → web / chatbot / agents / Power BI. Plus the RAG path: synthetic docs → chunk → local embeddings → pgvector.
5. **Request flow**: browser → Next.js → FastAPI (JWT check, role check, audit log) → Postgres; chatbot path → router → SQL tool / RAG tool → verifier → response.
6. **Database schemas**: `raw`, `staging`, `intermediate`, `marts`, `app` (users, audit log, LLM cost), `rag` (chunks + vectors). Which DB roles touch which (app user, read-only chatbot user, dbt user).
7. **Local vs cloud**: compose services map to Azure Container Apps / Azure DB for PostgreSQL / Key Vault.
8. **Status table**: each component marked Planned / Scaffold / Working, updated per phase so the doc never overstates.

Draft diagram:

```mermaid
flowchart LR
  subgraph Sources
    OL[Olist CSVs<br/>Kaggle]
    SD[Synthetic company docs<br/>pipelines/docs]
    SEC[SEC EDGAR filings<br/>Phase 8]
  end
  subgraph Pipelines
    LD[Load script]
    DBT[dbt: staging → intermediate → marts]
    EMB[Chunk + embed<br/>bge-small, local]
  end
  subgraph Postgres16[PostgreSQL 16 + pgvector]
    RAW[(raw)]
    MARTS[(staging / intermediate / marts)]
    APP[(app: users, audit, llm_cost)]
    VEC[(rag: chunks + vectors)]
  end
  subgraph Services
    API[FastAPI<br/>auth · data API · chatbot]
    AG[Agents + verifier<br/>LangGraph]
    CORE[packages/core<br/>LLM wrapper → Anthropic API]
  end
  WEB[Next.js web app<br/>dashboards · chat · admin]
  PBI[Power BI report<br/>embedded]
  USERS((exec / analyst / support / admin))

  OL --> LD --> RAW --> DBT --> MARTS
  SD --> EMB --> VEC
  SEC -.-> EMB
  MARTS --> API
  VEC --> API
  API <--> AG
  AG --> CORE
  API --> CORE
  API --> APP
  MARTS --> PBI
  USERS --> WEB --> API
  PBI -.embed.-> WEB
```

A second smaller diagram shows the Phase 0 runtime only (3 containers + host ports 3001 / 8001 / 5433) so the reviewer can see exactly what exists today.

---

## 2. Files and folders

```
coreops/
  .github/workflows/ci.yml
  .gitignore                     Python, Node, .env, data/, dbt target/, .venv, .next, OS junk
  .env.example                   POSTGRES_*, DATABASE_URL, DB_HOST_PORT=5433, API_HOST_PORT=8001,
                                 WEB_HOST_PORT=3001, NEXT_PUBLIC_API_URL=http://localhost:8001,
                                 CORS_ORIGINS=http://localhost:3001, JWT_SECRET, ANTHROPIC_API_KEY
                                 (all secrets as placeholders)
  .editorconfig
  .pre-commit-config.yaml        ruff, ruff-format, prettier, end-of-file, gitleaks
  LICENSE                        MIT (code only)
  Makefile                       up, down, logs, test, lint, fmt (thin wrappers, documented)
  README.md                      skeleton: one-line pitch, status, quickstart, layout, licensing
                                 (code MIT; Olist data stays under CC BY-NC-SA 4.0, credited),
                                 "sections to come"
  pyproject.toml                 uv workspace root (members: services/api, services/agents,
                                 packages/core) + shared ruff/mypy/pytest config
  uv.lock
  CLAUDE.md                      edited (first commit, see §6 and commit sequence)

  apps/web/
    package.json, pnpm-lock.yaml
    next.config.ts, tsconfig.json (strict), eslint.config.mjs, .prettierrc
    tailwind / postcss config, components.json (shadcn init)
    vitest.config.ts, vitest.setup.ts
    src/app/layout.tsx, src/app/page.tsx      home page: name, short description, API status badge
    src/app/globals.css
    src/lib/api.ts                            typed fetch helper for the API base URL
    src/components/ui/                        shadcn base (button, card only)
    src/app/page.test.tsx                     renders home page
    Dockerfile                                multi-stage (dev target + prod target), pinned node tag
    .dockerignore

  services/api/
    pyproject.toml                            fastapi, uvicorn, pydantic-settings, sqlalchemy, psycopg, structlog
    src/coreops_api/__init__.py
    src/coreops_api/main.py                   app factory, CORS for web origin (http://localhost:3001 from env)
    src/coreops_api/config.py                 Settings from env (pydantic-settings)
    src/coreops_api/logging.py                structlog JSON setup
    src/coreops_api/routes/health.py          GET /health → {"status":"ok"}; GET /health/db → SELECT 1
    tests/test_health.py                      /health 200; /health/db 200 with DB, 503 without
    Dockerfile                                uv-based, non-root user, pinned python tag
    .dockerignore

  services/agents/
    pyproject.toml
    src/coreops_agents/__init__.py            package marker only, docstring says Phase 5
    tests/test_import.py                      package imports (keeps CI honest about the workspace)

  packages/core/
    pyproject.toml
    src/coreops_core/__init__.py              shared code used by both api and agents
    src/coreops_core/llm/__init__.py          placeholder + TODO(stub) note: provider wrapper lands Phase 4
    tests/test_import.py                      smoke test: package and llm subpackage import

  pipelines/
    README.md                                 what goes here (loader Phase 1, dbt Phase 1)
    docs/.gitkeep                             synthetic RAG docs land here later
  evals/README.md
  powerbi/README.md
  infra/
    docker-compose.yml                        (see §3)
    postgres/init/01-extensions.sql           CREATE EXTENSION vector; CREATE SCHEMA raw, app;
    bicep/.gitkeep
  docs/
    architecture.md
    phase-reports/phase-0.md                  written at end (includes CLAUDE.md diff)
    phase-reports/phase-0/                    home page screenshot
    learning/phase-0.md                       written at end
```

Empty-by-design folders get a short README saying which phase fills them, so nothing looks half-built without explanation. No `TODO(stub)` code beyond the `packages/core/.../llm/` note.

---

## 3. docker-compose services and ports

File: `infra/docker-compose.yml`, starting with `name: coreops` (so it never collides with OpsPilot's containers/volumes on this machine). Run with `make up` → `docker compose -f infra/docker-compose.yml --env-file .env up --build`. All host ports come from `.env`.

| Service | Image / build | Host:container port | Notes |
|---|---|---|---|
| `db` | `pgvector/pgvector:<pinned pg16 tag>` | `${DB_HOST_PORT:-5433}:5432` | Named volume `pgdata`. Healthcheck `pg_isready`. Init SQL mounted from `infra/postgres/init/`. |
| `api` | build `services/api` | `${API_HOST_PORT:-8001}:8000` | `depends_on: db (service_healthy)`. Healthcheck curls `/health`. CORS origin `http://localhost:3001`. Source mounted + `uvicorn --reload` for dev. |
| `web` | build `apps/web` (dev target) | `${WEB_HOST_PORT:-3001}:3000` | `depends_on: api (service_healthy)`. `NEXT_PUBLIC_API_URL=http://localhost:8001`. Source mounted, hot reload. |

All on one default network. No pgAdmin/Adminer.

---

## 4. CI workflow (`.github/workflows/ci.yml`)

Triggers: `push` to `main` and `pull_request` to `main` only (the draft PR gives the phase branch CI). Concurrency group cancels superseded runs.

Jobs (run in parallel):

1. **secrets**: checkout (full history) → gitleaks scan.
2. **python**: checkout → `astral-sh/setup-uv` (Python 3.12, cache) → `uv sync --all-packages --frozen` → `ruff check .` → `ruff format --check .` → `mypy services/ packages/` → `pytest` with a Postgres 16+pgvector service container (so `/health/db` is really tested).
3. **web**: checkout → setup Node 24 LTS + pnpm cache → install (frozen lockfile) → `eslint` → `prettier --check` → `tsc --noEmit` → `vitest run` → `next build`.
4. **compose-smoke**: copy `.env.example` to `.env` → `docker compose up -d --build --wait` → `curl -f localhost:8001/health` → `curl -f localhost:8001/health/db` → `curl -f localhost:3001` → `docker compose down -v`. This proves the "one command" criterion in CI, not just on my machine.

Evidence for the report: a green run URL on the draft PR.

---

## 5. Decisions (all resolved)

1. **GitHub repo** — RESOLVED: private repo created and remote added by Rohit. I push `phase-0-scaffold` and open a draft PR to `main`.
2. **Compose location** — RESOLVED: `infra/docker-compose.yml` + `make up`.
3. **Web package manager** — RESOLVED: pnpm.
4. **Versions** — RESOLVED: Python 3.12, Node 24 LTS, latest stable Next.js at install time, Postgres 16. Exact versions pinned through lockfiles (`uv.lock`, `pnpm-lock.yaml`) and Docker image tags.
5. **mypy strictness** — RESOLVED: `strict = true`.
6. **Pre-commit hooks** — RESOLVED: yes (ruff, prettier, gitleaks).
7. **Python workspace shape** — RESOLVED: one uv workspace, members `services/api`, `services/agents`, `packages/core`, one lockfile. Agents are a library, not a separate container.
8. **Home page content** — RESOLVED: project name + live API health badge.
9. **Branch flow** — RESOLVED: `phase-0-scaffold` from `main`, draft PR to `main`, Rohit and reviewer approve and merge.

---

## 6. Things in CLAUDE.md that looked wrong, risky or unclear

**Unclear / inconsistent**
- **CI trigger** — FIXED in CLAUDE.md: push to main and PRs to main.
- **LLM wrapper location** — FIXED in CLAUDE.md: wrapper lives in `packages/core/llm/`; `packages/` added to repo layout.
- **"Role-based access on every route"** — FIXED in CLAUDE.md: every route except `/health` and login.
- **Branch naming** — FIXED in CLAUDE.md: note that `claude/*` branches are throwaway and phase branches are the record.
- **Phase 1 data quality summary** — FIXED in CLAUDE.md: `docs/phase-reports/phase-1-data-quality.md`.
- **"As of" date** — FIXED in CLAUDE.md: Phase 1 criterion for one configured as-of date.

**Risky**
- **Olist tail data** (sparse Sep–Oct 2018) — FIXED in CLAUDE.md: Phase 1 criterion for an explicit tail rule, decided from the data with evidence.
- **Kaggle download** — MOVED to Open decisions (Phase 1).
- **Power BI embedding** — MOVED to Open decisions (Phase 6).
- **Verifier on every answer** — MOVED to Open decisions (Phase 5): claim definition and cost.
- **Local embeddings in the API image** — MOVED to Open decisions (Phase 4): embedding runtime such as fastembed/ONNX.
- **Azure cost** — MOVED to Open decisions (Phase 7): budget alert and teardown script.
- **License** — RESOLVED in Phase 0: MIT LICENSE for code; README states Olist data stays under CC BY-NC-SA 4.0.
- **SEC EDGAR User-Agent email** — MOVED to Open decisions (Phase 8).

**Minor**
- **Ports** — FIXED in CLAUDE.md: ports note added (web 3001, API 8001, Postgres 5433).
- "Every module has tests" is impossible for placeholder packages in Phase 0; I'll add smoke tests only and say so in the report.
- Python 3.12 is fine but no longer newest; pinning it is a deliberate choice worth a one-line note in the README.

---

## Commit sequence (small, logical)
1. CLAUDE.md edits only (CI wording, `packages/core/llm/` + `packages/` in layout, Phase 2 RBAC exception, `claude/*` branch note, Phase 1 DQ filename, Phase 1 as-of date + Sep–Oct 2018 tail criteria, ports note, Open decisions section)
2. `.gitignore`, `.editorconfig`, `.env.example`, `LICENSE` (MIT), README skeleton, `.pre-commit-config.yaml` (incl. gitleaks)
3. uv workspace + `services/api` with `/health` and tests
4. `packages/core` placeholder (incl. `llm/`) + smoke test
5. `services/agents` placeholder package
6. `apps/web` Next.js + Tailwind + shadcn + Vitest
7. Dockerfiles + `infra/docker-compose.yml` + init SQL + Makefile
8. CI workflow (push branch, open draft PR to main)
9. `docs/architecture.md`
10. Placeholder READMEs for pipelines/evals/powerbi
11. Phase report (with CLAUDE.md diff) + learning doc

## Verification (each becomes evidence in the report)
- `make up` from a clean clone → all three containers healthy (`docker compose ps` output).
- `curl -i localhost:8001/health` → 200; `curl -i localhost:8001/health/db` → 200.
- `curl -s localhost:3001` returns the home page HTML; screenshot of the page with green API badge saved to `docs/phase-reports/phase-0/`.
- `uv run pytest` and `pnpm vitest run` locally with counts.
- `ruff`, `mypy`, `eslint`, `tsc`, `gitleaks` clean.
- Green GitHub Actions run on the draft PR (link in report).
- `git check-ignore .env` confirms secrets are ignored.

Then: write `docs/phase-reports/phase-0.md` (including the CLAUDE.md diff) and `docs/learning/phase-0.md`, print the report, stop.
