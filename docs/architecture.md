# CoreOps architecture

> Living document. The [status table](#8-status) at the end says what actually works today; everything else describes the target design. Updated at the end of every phase.

## 1. Overview

CoreOps is an operations platform for one fictional mid-size e-commerce company. It gives the company one place for its data, dashboards, a chatbot and AI agents.

- **Real:** order, delivery, customer, seller, product and review data from the [Olist Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) (~100k orders, 2016–2018, CC BY-NC-SA 4.0).
- **Synthetic, and labelled as such:** the company documents used for RAG (refund policy, shipping SOP, seller onboarding guide, support playbook) and the user accounts.

Four roles use it:

| Role | Uses CoreOps for |
|---|---|
| `exec` | Dashboards, weekly management summary, high-level chatbot questions |
| `analyst` | Dashboards, chatbot (SQL + documents), forecasts, anomaly reports |
| `support` | Review triage queue and drafted replies, policy questions |
| `admin` | Users, audit log, LLM cost page |

## 2. System diagram

### Target system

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

### What runs today (after Phase 4.5)

```mermaid
flowchart LR
  K[(Kaggle<br/>olistbr/brazilian-ecommerce)] -->|"make data-download<br/>zip + manifest checks"| F[CSV files<br/>DATA_DIR, outside git]
  F -->|"make data-load<br/>as coreops_dbt"| RAW[(raw)]
  RAW -->|"make dbt-build<br/>COREOPS_AS_OF_DATE"| STG[(staging)] --> INT[(intermediate)] --> MARTS[(marts<br/>+ meta_as_of)]
  SETUP[setup, one-shot<br/>roles · Alembic · demo users] -->|"as coreops_migrator"| APPS[(app<br/>users · audit_log)]
  B((Browser)) -->|":3001 pages, Server Actions<br/>httpOnly session cookie"| SRV[web: server.mjs<br/>strips client-address headers,<br/>sets one X-Forwarded-For]
  SRV --> NEXT[Next.js server<br/>proxy.ts: CSP nonce, session check<br/>pages render server-side]
  NEXT -->|"api:8000 Bearer JWT from the cookie<br/>X-Forwarded-For (trusted from 172.31.250.10 only)"| API[api<br/>FastAPI, as coreops_app]
  C((curl / Swagger)) -->|":8001"| API
  API -->|"SELECT, read-only tx"| MARTS
  API -->|"read users<br/>INSERT audit row per request"| APPS
  MARTS -->|"dbt views, column grants per role"| CHAT[(chat<br/>12 views)]
  DOCS[pipelines/docs<br/>5 synthetic docs] -->|"make rag-index<br/>bge-small ONNX, as coreops_migrator"| RAG[(rag<br/>documents · chunks)]
  API -->|"checked SELECT as coreops_chat_exec / _support / _analyst<br/>read-only, 10 s"| CHAT
  API -->|"hybrid search, SELECT only"| RAG
  API -->|"INSERT chat_turns, llm_calls"| APPS
  API -->|"HTTPS, ANTHROPIC_API_KEY"| LLM[Anthropic API, Sonnet 5.5<br/>router · SQL writer · answer]
```

Phase 4.5 changed no arrow here. The web app gained an Overview page, two state maps (Brazil's 27 outlines ship in the bundle, so drawing them makes no request), light and dark themes from one token module, and a Cmd+K palette. In the API, each route now opens and closes its read connection itself, so a connection is always returned by the thread that holds it. Pool sizes are set in `.env`, and a startup check fits them to Postgres's limits (`services/api/src/coreops_api/connection_budget.py`).

All schemas live in the same `db` container (host port 5433). The browser never calls the API and never sees the token: the Next.js server holds it in an httpOnly cookie and makes every API call itself, so the CSP can say `connect-src 'self'`. Charts are client components that get plain data as props.

## 3. Modules

| Folder | Purpose | Language | Becomes real in | Status |
|---|---|---|---|---|
| `apps/web/` | Dashboards, chat UI, admin pages | TypeScript, Next.js | Phase 3 | Working: sign-in, four dashboards (16 chart sections, 18 registry entries), custom server, typed client generated from the OpenAPI spec |
| `services/api/` | Auth, mart read endpoints, chatbot and agent endpoints, audit log | Python, FastAPI | Phase 2 | Working: JWT login, 4 roles, data/admin routes, audit log, Alembic migrations, chat pipeline (`/v1/chat/*`, `/v1/docs/*`) |
| `services/agents/` | Agent graphs, tools, verifier. A library the API imports, not a separate service | Python, LangGraph | Phase 5 | Placeholder package |
| `packages/core/` | Code shared by the Python packages: logging, Postgres roles and grants (`db_roles`), the placeholder-secret check, the chat catalog (`chat_access`), the SQL checker (`sqlsafe`), the LLM wrapper (`llm`), document retrieval (`rag`), test helpers | Python | Phase 1–4 | Working |
| `pipelines/` | Olist download and load, Postgres roles, dbt project, DQ report; later document chunking/embedding | Python, SQL (dbt) | Phase 1 | Working: download, raw load, 27 dbt models, DQ report |
| `evals/` | Chatbot and agent eval sets and scoring scripts | Python | Phase 4 | Chatbot: 66 questions (dev and held-out splits), reference SQL, deterministic scorer, runner, committed results |
| `powerbi/` | Power BI model notes, views, DAX definitions | DAX, SQL | Phase 6 | Empty |
| `infra/` | docker-compose, Postgres init SQL, Bicep | YAML, SQL, Bicep | Phase 0 / 7 | Compose working; Bicep empty |

The three Python packages are members of one uv workspace (root `pyproject.toml`, one `uv.lock`). Dependencies point one way: `api → core`, `agents → core`, and later `api → agents`. The agents never import from the API.

## 4. Data flow

1. **Download and load (Phase 1).** `coreops_pipelines.download` fetches the Kaggle zip, checks its members, and verifies every CSV against a committed manifest (size, SHA-256, header, row count). `coreops_pipelines.load` writes the nine CSVs to `raw` with source column names, one transaction per table. Bad rows go to `raw._load_rejects`, and every run is logged in `raw._load_log`. Unchanged files are skipped, so reruns are idempotent. Raw files stay outside git.
2. **Transform (Phase 1).** dbt (`pipelines/dbt`, run through `coreops_pipelines.dbt_run`) builds three layers:
   - `staging`: one view per raw table: renamed columns, cast types, money columns ending in `_brl`, fixed source typos.
   - `intermediate`: per-order logic. Window and maturity flags (`int_orders__windowed`), English categories (translation table, then a two-row override seed), order totals, delivery timings and anomaly flags, one review per order, a median point per zip.
   - `marts`: `fct_orders`, `fct_order_items`, `fct_deliveries`, `fct_reviews`, `dim_customers`, `dim_sellers`, `dim_products`, `dim_date`, `fct_daily_sales`, `fct_daily_sales_by_category_state`, `meta_as_of`.
   Business rules, approved 2026-11-13:
   - The as-of date is `COREOPS_AS_OF_DATE=2018-08-19`, and nothing calls `now()`.
   - Every order carries a `window_period`: `launch_2016`, `core` or `censored_tail_2018`.
   - GMV (`gmv_brl`) is item prices of orders that are not canceled or unavailable, with freight kept separate.
   - GMV and order counts use the core window only.
   - Delivery and review metrics use `is_outcome_mature` only: core orders purchased at least N = 49 days before the as-of date. N is the p99 of delivery time for delivered core orders purchased before 2018-05-01, an uncensored reference period.
   - `marts.meta_as_of` stores these values, so every consumer reads the same ones.
   dbt tests cover keys, nulls, FKs, enums and ranges. Singular tests reconcile counts and GMV across models, and dbt unit tests pin the window and maturity boundaries. All tests are hard errors.
3. **Serve (Phase 2).** The API reads only from `marts` and `app`, as `coreops_app`, in read-only transactions for mart reads. Mart tables are declared column by column in `coreops_api.marts.tables`; a contract test checks the declarations against dbt's output in CI. One module (`coreops_api.marts.scope`) turns the window and maturity rules into filters on the marts' own flag columns, and every response carries a `scope` read from `meta_as_of`:
   - Records default to the core window; delivery and review records default to mature orders, and callers must ask for immature ones explicitly.
   - Delivery and review summaries always count mature orders only (no parameter changes that), clip date ranges at the maturity cut, and return null with n = 0 instead of 0.
   - Sales endpoints default to the core window; the response names the window used.
   Dashboards, the chatbot's SQL tool, the agents and Power BI all sit on the same marts, so every number has one source.
4. **Show (Phase 3).** The dashboards call the API from the Next.js server with types generated from `docs/api/openapi.json`. Every chart is registered in `apps/web/src/lib/trace/charts.json` with its endpoint, parameters, mart and equivalent SQL; `docs/dashboards/traceability.md` is generated from it, each chart's Source panel shows the exact request, and `make trace-check` runs the SQL and compares it with the API. Money stays as decimal strings and is added as integer cents; every rate shows its n; the one grouping over the 1,000-row cap (category × month) is requested a year at a time.
5. **Documents (Phase 4).** Five synthetic docs in `pipelines/docs/` (refund policy, shipping SOP, seller onboarding, support playbook, metrics glossary) are split on H2/H3 headings (target 350 tokens, cap 480), embedded locally with fastembed (Qdrant's quantized ONNX export of `BAAI/bge-small-en-v1.5`, 384 dimensions, fetched once by `make rag-model`, checked against `rag/embedding_manifest.json`) and stored with pgvector in `rag.chunks` by `make rag-index`, which re-indexes a document only when its SHA-256 changes.
6. **Chat views (Phase 4).** dbt builds a `chat` schema of 12 views over the marts that already apply the rules: sales and order views hold core-window rows only, delivery and review outcome views hold core *and* mature rows only, and the sales views carry no outcome columns. A generated query can't count immature deliveries or 2016 GMV however it is written.
7. **Filings (Phase 8).** SEC 10-K/10-Q filings follow the same path with section-aware chunking.

## 5. Request flow

**Data request (Phase 2):** client → FastAPI → request id → JWT check (HS256, 30 min, user re-read from `app.users` on every request) → permission check (`require(Permission.X)`, one role map) → query `marts` → one row in `app.audit_log` → JSON response. If the audit insert fails, the client gets 503 and no data. Login (`POST /v1/auth/login`) is rate limited per email and per client IP, counted from failed-login rows in the audit log.

Role access (approved 2026-11-13): exec sees sales, seller metrics and summaries; support sees order, delivery, review and customer records but no revenue; analyst sees every mart; admin also reads the audit log and user list. The OpenAPI spec is committed at `docs/api/openapi.json`.

**Dashboard page (Phase 3):** browser → `server.mjs` (drops every client-address header, sets `X-Forwarded-For` to the socket peer or the nearest untrusted hop behind `WEB_TRUSTED_PROXIES`) → `proxy.ts` (CSP nonce, security headers; no cookie → sign in; expired token → "your session ended") → page → `GET /v1/auth/me` (role and permissions from the database) → page guard (`forbidden()` → HTTP 403 if the role lacks the page's permission) → each chart, in its own Suspense boundary, calls its endpoint with the cookie's token → any 401 sends the user to sign in and back to the same URL. Sign-in and sign-out are Server Actions: same-origin POSTs only (Next compares `Origin` with `Host`), and the cookie is `SameSite=Lax`.

**Chatbot (Phase 4):** browser → Server Action on `/ask` → `POST /v1/chat/ask` with the cookie's token (`chat:use`, every role) → spend guards (per-user daily questions, daily overall budget; eval runs and scripted-model calls excluded) → the user's role, read from the database, picks the data scope and the chat login → **router** (one structured-output call: `sql`, `docs`, `both`, `refuse` or `clarify`, plus the purchase-date period the question names). A refusal as out of window stands only if code finds that period wholly outside the core window; a period inside it that runs past the maturity cut goes to SQL and gets the clipping note →
- **SQL path:** the SQL writer sees the question, the role's catalog and the caller's previous two questions with their SQL, never rows or document text → `coreops_core.sqlsafe` checks the AST (one `SELECT`, only `chat` views and columns the role may read, function allow-list, every rate or average with its count); a rejection gets one repair attempt, except an out-of-role one, which is refused at once → run as the role's chat login in a read-only transaction, at most 200 rows shown → rule notes (core window, maturity, clipping) and filters are read from the SQL by code.
- **Docs path:** hybrid retrieval (vector top 8 + full-text top 8, reciprocal rank fusion, best 5, minimum similarity) → chunks go to the answer model as document blocks with citations on.
- **Refusals** (out of role, out of window, out of scope, unsafe) are fixed templates: no model text, no data.

→ **answer** (plain text) → **grounding check** (deterministic): every number must come from the result, the rule notes, the question, a constant the answer prompt itself supplies (the small-sample threshold of 30, the word limit) or a document the answer *cites*; a small number with a unit ("7 days", "10%") needs a source like any other; a docs answer needs a citation. One retry, then the summary is withheld and only the table is shown → one `app.chat_turns` row (append-only; if it fails, 503 and no answer). Every LLM call goes through `coreops_core.llm` and is logged in `app.llm_calls` with user, role, feature, provider, tokens and cost. All three steps use Claude Sonnet 5.5 by default (`LLM_MODEL_ROUTER`, `LLM_MODEL_SQL`, `LLM_MODEL_ANSWER`), chosen on 2026-11-19 from a three-way comparison on the eval's dev split (see `docs/phase-reports/phase-4.md`). Phase 5 adds the LLM verifier on top of the grounding check.

**Support and money (approval item 12, 2026-11-15):** the API shows support per-order values (an order's items value, freight and payments) because support needs them for case work on one order at a time. The chatbot withholds every money column from support, because a chatbot that can read per-order values makes adding them up across all orders trivial, which would give support the revenue figures its role is not meant to see.

`/health`, `/health/db` and login are the only routes without a token; `/v1/auth/me` needs a token but no permission. A test walks the route table and fails on any other route without a permission.

## 6. Database

One Postgres 16 database with the `vector` extension.

| Schema | Contents | Written by | Read by |
|---|---|---|---|
| `raw` | Olist tables as loaded | Load script | dbt |
| `staging`, `intermediate` | dbt models | dbt | dbt |
| `marts` | Analytics tables | dbt | API, Power BI (the chatbot reads `chat`, not `marts`) |
| `chat` | 12 views over the marts with the rules applied | dbt | Chatbot, through three per-role logins with column grants |
| `app` | Users, append-only `audit_log`, `chat_turns` (one row per question) and `llm_calls` (one row per model call, with cost) | Migrations and seeding (`coreops_migrator`); API appends audit, chat-turn and LLM-call rows and stamps `last_login_at` | API |
| `rag` | `documents`, `chunks` (text, 384-d embedding with an HNSW cosine index, `tsvector` with a GIN index) | `make rag-index` as `coreops_migrator` | API (`SELECT` only) |

Phase 0 creates the `vector` extension and the `raw` and `app` schemas (`infra/postgres/init/01-extensions.sql`). Roles come from the idempotent `make db-roles` (Phase 1):

- `coreops_dbt` owns `raw`, `staging`, `intermediate` and `marts`, and is used by the loader and dbt.
- `coreops_app` (the API, since Phase 2) can `SELECT` on `marts`, read `app.users` and update only its `last_login_at` column, and `INSERT`/`SELECT` on `app.audit_log`. It has no DDL anywhere and a 15 s statement timeout.
- `coreops_chat_exec`, `coreops_chat_support`, `coreops_chat_analyst` (Phase 4; admin uses analyst's): one login per data scope, so the role is a property of the connection and SQL can't switch it. Each has `USAGE` on `chat` only and `SELECT` on the columns `coreops_core.chat_access` grants it, `default_transaction_read_only = on`, a 10 s statement timeout, a 15 s idle-in-transaction timeout, `search_path = chat`, 5 connections, no memberships. Exec reads aggregate views only; support reads no money column. The views run with their owner's rights, so these logins have no grant on `marts`.
- `coreops_chatbot_ro` (Phase 1) was retired in Phase 4: grants revoked, role dropped.
- `coreops_migrator` (Phase 2) owns the `app` schema and its tables and runs the Alembic migrations (`make db-migrate`). Triggers make `app.audit_log` refuse `UPDATE`, `DELETE` and `TRUNCATE` even for this owner.

The role definitions live once in `coreops_core.db_roles`; `make db-roles` and the compose `setup` service both apply them. Commands that use a secret refuse `.env.example` placeholder values unless `ALLOW_PLACEHOLDER_SECRETS=true` (set only in CI).

Mart grants survive dbt's drop-and-recreate through `ALTER DEFAULT PRIVILEGES` plus a dbt `on-run-end` grant. Chat column grants can't use default privileges (those grant whole tables), so `coreops_pipelines.dbt_run` re-applies them after every build; a plain `dbt build` outside `make dbt-build` leaves the chat logins with no access, which fails closed. `make access-check` proves the chat logins' and the API role's limits against the built views and marts. The DB tests use their own roles (`coreops_test_*`) in their own database and never alter the real ones (roles are cluster-wide). The `db` container gets `shm_size: 512mb`, because the 64 MB Docker default fails parallel queries during a dbt build.

## 7. Local vs cloud

| Local (docker-compose, project `coreops`) | Host port | Azure (Phase 7) |
|---|---|---|
| `db`: `pgvector/pgvector:0.8.2-pg16-trixie` | 5433 | Azure Database for PostgreSQL Flexible Server (`vector` in `azure.extensions`) |
| `setup`: one-shot, API image, `python -m coreops_api.setup all` | — | Container Apps job (Phase 7) |
| `api`: `services/api/Dockerfile` | 8001 | Azure Container Apps |
| `web`: `apps/web/Dockerfile`, `node server.mjs` (`dev` target locally; `prod` standalone build in the e2e stack and the cloud); fixed address 172.31.250.10 so the API trusts its `X-Forwarded-For` | 3001 | Azure Container Apps, reachable only through the ingress (`WEB_TRUSTED_PROXIES`) |
| `.env` | — | Azure Key Vault |

Ports are non-default because another project uses the defaults on the dev machine. All three come from `.env`.

## 8. Status

| Component | Status | Since |
|---|---|---|
| docker-compose stack (db, setup, api, web) with healthchecks | Working | Phase 0 / 2 |
| API `/health`, `/health/db` | Working | Phase 0 |
| Web home page with live API badge | Replaced by sign-in and dashboards | Phase 0 / 3 |
| CI: gitleaks, Python, web, compose smoke test | Working | Phase 0 |
| CI: data pipeline job (fixture load ×3, dbt build, meta_as_of counts, chat-login access) | Working | Phase 1 / 4 |
| `packages/core` (shared code, chat catalog, SQL checker, LLM wrapper, RAG) | Working | Phase 0 / 4 |
| `services/agents` | Placeholder | Phase 0 |
| Olist download with manifest checks; idempotent raw load with rejects and load log | Working | Phase 1 |
| Postgres roles and grants (`make db-roles`, `make access-check`) | Working | Phase 1 |
| dbt staging, intermediate and marts with `meta_as_of` (151 nodes passing) | Working | Phase 1 |
| Data quality report (`make dq-report`) | Working | Phase 1 |
| Branch protection on `main` | JSON committed, not applied (private repo on free plan returns 403) | Phase 1 |
| Auth (JWT, 4 roles, login rate limit), mart read endpoints, append-only audit log, Alembic migrations | Working | Phase 2 |
| API on `coreops_app`; compose `setup` service; committed OpenAPI spec with CI drift check | Working | Phase 2 |
| CI: API contract tests on dbt-built marts; smoke-test logins per role | Working | Phase 2 |
| Sign-in with an httpOnly session cookie, role-filtered navigation, 403 pages, CSP and security headers | Working | Phase 3 |
| Dashboards: sales, delivery, satisfaction, sellers; filters in the URL; traceability doc and `make trace-check` | Working | Phase 3 |
| CI: generated-types and traceability drift checks; `Web end-to-end (Playwright)` job | Working | Phase 3 |
| Per-IP login limit through the web server | Works, but locally every browser shares the Docker gateway address; meaningful from Phase 7 | Phase 3 |
| Chatbot: chat views and logins, SQL checker, LLM wrapper with cost logging, RAG with citations, router, grounding check, Ask CoreOps page, eval set and runner | Working (eval results in `docs/phase-reports/phase-4.md`) | Phase 4 |
| Design system (light and dark tokens, type scale, motion), app shell with Cmd+K palette and theme toggle | Working | Phase 4.5 |
| Overview landing page (90 days vs the 90 before, per role), state maps for GMV and late rate | Working | Phase 4.5 |
| API connection handling: routes own their read connection; configurable pool with a startup budget check | Working | Phase 4.5 |
| e2e guards: no overlapping figures at five widths, charts drawn before screenshots, concurrent Overview load | Working | Phase 4.5 |
| Agents, verifier, LLM cost tracking | Planned | Phase 5 |
| Power BI | Planned | Phase 6 |
| Azure deployment | Planned | Phase 7 |
| FilingsIQ | Planned | Phase 8 |
