# CoreOps: AI operations platform for an e-commerce company

## What this project is

CoreOps is an end-to-end enterprise platform for one fictional mid-size e-commerce company. It runs on real data (the Olist Brazilian e-commerce dataset) and gives the company a single place for its data, dashboards, a chatbot and AI agents that handle day-to-day work.

Owner: Rohit Aradhya (MS in AI, Northeastern). This is a portfolio project, so code quality, honesty about what works, and clear documentation matter more than feature count.

## How we work (read this first, every session)

Rohit and a separate reviewer check every phase before the next one starts. Follow these rules without exception.

1. Work one phase at a time. Start every phase in plan mode and present the plan before writing code.
2. When a phase is done, write the phase report (format below) to `docs/phase-reports/phase-N.md`, print it in the terminal, and STOP. Do not start the next phase until Rohit says so.
3. Never mark an acceptance criterion as passed unless you ran the check and can show the output.
4. Never fake results. No hardcoded answers to eval questions, no mock data presented as real, no stubbed functions left without a clear `TODO(stub)` comment and a mention in the report.
5. If a requirement is unclear, ask. Don't guess and carry on.
6. Commit in small, logical steps with clear messages. One phase lives on its own branch (`phase-N-short-name`) until it's approved. Branches named `claude/*` are throwaway tool branches; the phase branches (and their PRs) are the record.
7. Secrets go in `.env` only. `.env` is gitignored. Commit a `.env.example` with placeholder values.
   Never export the whole `.env` into a shell (no `set -a && . ./.env`, no `export $(cat .env)`). Pass only the variables a command needs, e.g. `DEMO_ADMIN_PASSWORD="$(grep '^DEMO_ADMIN_PASSWORD=' .env | cut -d= -f2-)" cmd`. Exported secrets leak into every child process and change what tests see.
8. Raw data files are gitignored. Scripts download or load them.
9. After each phase, write `docs/learning/phase-N.md`: a plain-language walkthrough of what was built, why each piece exists, how the pieces connect, and three or four points Rohit could use to explain it in an interview.

## Phase report format

```
# Phase N report: <name>

## What was built
<short summary>

## Files added or changed
<list>

## How to run it
<exact commands>

## Tests
<command run> → <result, with counts>

## Acceptance criteria
- [PASS/FAIL] <criterion> — <evidence: command output, screenshot path, metric>

## Shortcuts, stubs or anything faked
<be specific, or write "None">

## Open questions for Rohit
<list, or "None">

## Suggested next step
<one or two lines>
```

## Tech stack

- Frontend: Next.js (App Router), TypeScript, Tailwind, shadcn/ui, Apache ECharts for charts
- Backend: FastAPI, Python 3.12, SQLAlchemy, Pydantic
- Database: PostgreSQL 16 with pgvector
- Transforms: dbt-core with dbt-postgres (staging → intermediate → marts)
- Agents: LangGraph (or Pydantic AI if a phase plan argues for it)
- LLM: Anthropic API behind a thin provider wrapper in `packages/core/llm/` (shared by the API and the agents) so the model can be swapped
- Embeddings: open-source model run locally (e.g. bge-small via sentence-transformers)
- Auth: JWT with roles `exec`, `analyst`, `support`, `admin`
- Tooling: uv, ruff, mypy, pytest for Python. ESLint, Prettier, Vitest for the frontend
- Containers: Docker and docker-compose for local dev
- CI: GitHub Actions (lint, type-check, tests on push to `main` and on pull requests to `main`)
- Cloud: Azure Container Apps, Azure Database for PostgreSQL, Azure Key Vault, infra as Bicep in `infra/`
- BI: Power BI report built separately (Phase 6), embedded in the web app

## Repo layout

```
coreops/
  apps/web/              Next.js frontend
  services/api/          FastAPI backend (auth, data API, chatbot, agent endpoints)
  services/agents/       Agent graphs, tools, verifier
  packages/core/         Shared Python code used by api and agents (LLM wrapper in packages/core/llm/)
  pipelines/             Data loading scripts and dbt project
  evals/                 Chatbot and agent test sets, scoring scripts
  powerbi/               .pbix file and notes on the data model
  infra/                 Dockerfiles, docker-compose, Bicep
  docs/
    phase-reports/
    learning/
    architecture.md
  CLAUDE.md
  README.md
```

## Local ports

OpsPilot runs on this machine on the default ports, so CoreOps uses different host ports, all read from `.env`:

- Web: 3001
- API: 8001
- Postgres: 5433

## Data

- Main source: Olist Brazilian E-Commerce Public Dataset (Kaggle). License CC BY-NC-SA 4.0, credit it in the README.
- Company documents for RAG (refund policy, shipping SOP, seller onboarding guide, support playbook) are synthetic. Store them in `pipelines/docs/` and label each one as synthetic at the top.
- Translate Portuguese category names to English using the translation table that ships with the dataset.

## Phases and acceptance criteria

### Phase 0: Spec and scaffold
- `docs/architecture.md` with a system diagram (Mermaid), module list and data flow
- Repo layout above created, docker-compose brings up Postgres, API and web with one command
- API `/health` returns 200, web home page loads
- CI runs lint and tests on push to `main` and on pull requests to `main`, and passes
- `.env.example`, README skeleton, `.gitignore` in place

### Phase 1: Data platform
- Load script pulls all Olist tables into a `raw` schema
- dbt models for staging, intermediate and marts (orders, deliveries, customers, sellers, reviews, daily sales)
- dbt tests on keys, nulls and accepted values, all passing
- A data quality summary (row counts, null rates, rejected rows) written to `docs/phase-reports/phase-1-data-quality.md`
- One configured as-of date (a single setting) that every "current" metric, report and forecast uses
- An explicit rule for the sparse Sep–Oct 2018 tail (trim, flag or keep), decided from the data with the evidence shown in the data quality summary

### Phase 2: Backend API and auth
- Login, JWT, role-based access on every route except `/health` and login
- Read endpoints for each mart, with pagination and filters
- Audit log table recording who called what and when
- Tests cover auth failures and role restrictions

### Phase 3: Dashboards
- Pages for sales overview, delivery performance, customer satisfaction and seller performance
- Date, state and category filters that work across charts
- Every number on screen traceable to a mart query (document the query per chart)
- Screenshots saved in `docs/phase-reports/phase-3/`

### Phase 4: Chatbot
- Text-to-SQL over the marts with read-only DB user and query allow-listing
- RAG over the synthetic company documents with source citations
- Router that decides SQL, RAG or both
- Eval set of at least 40 questions with expected answers in `evals/chatbot/`, scored by a script. Report accuracy honestly

### Phase 4.5: Design refresh
- Three visual directions prototyped on the login page and Sales overview (real data, desktop and phone, light and dark) on a throwaway branch; Rohit picks one before the full refresh is planned
- Design system: tokens for colour (light and dark mode), type scale, spacing, radius, elevation and motion. Chart colours validated for contrast and colour blindness in both themes
- App shell: navigation, top bar, and a Cmd+K command palette for pages and Ask CoreOps
- An Overview landing page per role: headline figures with sparklines and change against the previous period. Changes in rates use the API's figures for both periods; the browser only sums additive fields
- A Brazil map by state for GMV and late rate, with the state shapes embedded locally (source and licence stated). No external requests
- Restyled KPI cards, charts, tables, filter bar, Ask CoreOps and login, with subtle motion that respects `prefers-reduced-motion`
- Every trust feature stays visible: the data clock, n, small-sample marks, clipping and maturity notes, "Filters applied" and Source panels. Restyle, never hide
- No hard-coded numbers. Every new chart goes in the chart registry and `make trace-check` covers it
- WCAG 2.2 AA in both themes, axe clean, keyboard navigation, usable at 360 px wide
- CSP unchanged: no external fonts, scripts or images
- All existing tests and e2e pass. Before and after screenshots in `docs/phase-reports/phase-4.5/`

### Phase 5: Agents and verifier
- Support triage agent: classifies review complaints and drafts replies
- Delivery anomaly agent: flags sellers and regions with unusual delays
- Weekly report agent: writes the management summary from the marts
- Demand forecast agent: forecasts category demand and explains drivers
- Verifier agent: checks every chatbot and agent answer against the data before it's shown, and flags unsupported claims
- LLM cost tracking per user and per feature, visible on an admin page
- Eval results for each agent and for the verifier's catch rate

### Phase 6: Power BI
- Power BI model built on the marts (Rohit builds this in a Windows VM, Claude Code prepares views, DAX measure definitions and documentation)
- Report embedded in the web app, with a fallback message if embedding is unavailable

### Phase 7: Deploy and polish
- Bicep deploys the full stack to Azure
- Secrets in Key Vault, logs and basic monitoring set up
- README with architecture, setup, screenshots, eval results and known limitations
- Demo script for a 3 to 5 minute video

### Phase 8 (upgrade): FilingsIQ competitor intelligence
- Pull 10-K and 10-Q filings from SEC EDGAR for public e-commerce competitors (start with MercadoLibre, then Amazon, eBay, Etsy)
- RAG over filings with section-aware chunking and citations to filing and section
- Chatbot can compare CoreOps metrics with competitor disclosures, with the verifier checking every figure

### Phase 9 (optional upgrade): Shelf and product image CV
- Scope to be agreed with Rohit before any work starts

## Open decisions

To be settled in the plan for the phase named, before that phase's code is written:

- Kaggle download method: Kaggle API token vs manual download (Phase 1)
- Embedding runtime: sentence-transformers vs a lighter runtime such as fastembed/ONNX (Phase 4)
- Verifier: what counts as a claim to check, and its LLM cost (Phase 5)
- Power BI embedding approach: Embedded capacity, Pro/PPU workspace, or fallback only (Phase 6)
- Azure budget alert and teardown script (Phase 7)
- Web client addresses (Phase 7): set `WEB_TRUSTED_PROXIES` to Azure's ingress, and make the web app reachable only through that ingress (see `docs/plans/phase-3.md`, section 1)
- Web container loopback (Phase 7): nothing else may share the web container's network namespace or loopback (no sidecars, no co-located processes), because the client-address module always trusts 127.0.0.1 and ::1 (see `docs/phase-reports/phase-3.md`)
- Chat eval key (Phase 7): `CHAT_EVAL_KEY` must never be set on a deployed server. Leave it unset (blank) there, so eval mode, which skips the daily budget and per-user caps and accepts injected test data, is impossible; the eval runs only against a local stack
- Overview request fan-out and connection budget (Phase 7): one Overview view makes about 11 API calls (meta, then for each of sales, deliveries and reviews the current period, the previous period and a monthly series, plus the state map), each audited. Decide whether a single `/v1/overview` summary endpoint (one request, one audit row, the same per-period figures from the marts) would be better before scaling out. Size `DB_POOL_SIZE` and `DB_MAX_OVERFLOW` per API replica so that replicas × (pool + overflow + `DB_CHAT_IN_FLIGHT`) plus the chat roles' limits and headroom fit Azure Postgres's `max_connections`; the startup budget check counts one process only (see `services/api/src/coreops_api/connection_budget.py`)
- EDGAR User-Agent contact email, supplied by Rohit (Phase 8)

## Coding standards

- Type hints everywhere in Python, strict TypeScript in the frontend
- No function longer than about 50 lines without a reason
- Every module has tests. Aim for meaningful coverage, not a number
- Log with structured logging, never print in service code
- Prefer clear code over clever code. Rohit needs to understand and explain all of it
