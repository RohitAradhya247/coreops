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

### What runs today (after Phase 2)

```mermaid
flowchart LR
  K[(Kaggle<br/>olistbr/brazilian-ecommerce)] -->|"make data-download<br/>zip + manifest checks"| F[CSV files<br/>DATA_DIR, outside git]
  F -->|"make data-load<br/>as coreops_dbt"| RAW[(raw)]
  RAW -->|"make dbt-build<br/>COREOPS_AS_OF_DATE"| STG[(staging)] --> INT[(intermediate)] --> MARTS[(marts<br/>+ meta_as_of)]
  SETUP[setup, one-shot<br/>roles · Alembic · demo users] -->|"as coreops_migrator"| APPS[(app<br/>users · audit_log)]
  B((Browser / curl)) -->|":8001 POST /v1/auth/login<br/>GET /v1/... Bearer JWT"| API[api<br/>FastAPI, as coreops_app]
  API -->|"SELECT, read-only tx"| MARTS
  API -->|"read users<br/>INSERT audit row per request"| APPS
  MARTS -.->|"SELECT only<br/>make access-check"| BOT[coreops_chatbot_ro]
  B -->|":3001"| WEB[web<br/>Next.js dev server]
```

All schemas live in the same `db` container (host port 5433). The web app doesn't call the data endpoints yet; that's Phase 3.

The home page is static HTML; the "API online" badge is fetched from the browser, which is why the web app uses `http://localhost:8001` (the host port), not the compose service name.

## 3. Modules

| Folder | Purpose | Language | Becomes real in | Status |
|---|---|---|---|---|
| `apps/web/` | Dashboards, chat UI, admin pages | TypeScript, Next.js | Phase 3 | Scaffold: home page + API badge |
| `services/api/` | Auth, mart read endpoints, chatbot and agent endpoints, audit log | Python, FastAPI | Phase 2 | Working: JWT login, 4 roles, 18 data/admin routes, audit log, Alembic migrations |
| `services/agents/` | Agent graphs, tools, verifier. A library the API imports, not a separate service | Python, LangGraph | Phase 5 | Placeholder package |
| `packages/core/` | Code shared by the Python packages: logging, Postgres roles and grants (`db_roles`), the placeholder-secret check, test helpers; later the LLM wrapper (`coreops_core.llm`) | Python | Phase 1–4 | Shared code working; LLM wrapper still `TODO(stub)` |
| `pipelines/` | Olist download and load, Postgres roles, dbt project, DQ report; later document chunking/embedding | Python, SQL (dbt) | Phase 1 | Working: download, raw load, 27 dbt models, DQ report |
| `evals/` | Chatbot and agent eval sets and scoring scripts | Python | Phase 4 | Empty |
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
4. **Documents (Phase 4).** Synthetic docs in `pipelines/docs/` are chunked, embedded locally (bge-small or similar) and stored with pgvector in the `rag` schema.
5. **Filings (Phase 8).** SEC 10-K/10-Q filings follow the same path with section-aware chunking.

## 5. Request flow

**Data request (Phase 2):** client → FastAPI → request id → JWT check (HS256, 30 min, user re-read from `app.users` on every request) → permission check (`require(Permission.X)`, one role map) → query `marts` → one row in `app.audit_log` → JSON response. If the audit insert fails, the client gets 503 and no data. Login (`POST /v1/auth/login`) is rate limited per email and per client IP, counted from failed-login rows in the audit log.

Role access (approved 2026-11-13): exec sees sales, seller metrics and summaries; support sees order, delivery, review and customer records but no revenue; analyst sees every mart; admin also reads the audit log and user list. The OpenAPI spec is committed at `docs/api/openapi.json`.

**Chatbot (Phase 4–5):** question → router decides SQL, RAG or both →
- SQL tool: LLM writes SQL, checked against an allow-list, run as a read-only DB user over `marts`
- RAG tool: vector search over `rag` chunks, answer cites sources

→ verifier checks the answer's claims against the data → answer shown with citations and any flags. Every LLM call goes through `coreops_core.llm` and is logged with user, feature and token cost.

`/health`, `/health/db` and login are the only routes without a token; `/v1/auth/me` needs a token but no permission. A test walks the route table and fails on any other route without a permission.

## 6. Database

One Postgres 16 database with the `vector` extension.

| Schema | Contents | Written by | Read by |
|---|---|---|---|
| `raw` | Olist tables as loaded | Load script | dbt |
| `staging`, `intermediate` | dbt models | dbt | dbt |
| `marts` | Analytics tables | dbt | API, chatbot (read-only user), Power BI |
| `app` | Users, append-only audit log; LLM cost from Phase 5 | Migrations and seeding (`coreops_migrator`); API appends audit rows and stamps `last_login_at` | API |
| `rag` | Document chunks + embeddings | Embedding script | API (RAG tool) |

Phase 0 creates the `vector` extension and the `raw` and `app` schemas (`infra/postgres/init/01-extensions.sql`). Roles come from the idempotent `make db-roles` (Phase 1):

- `coreops_dbt` owns `raw`, `staging`, `intermediate` and `marts`, and is used by the loader and dbt.
- `coreops_app` (the API, since Phase 2) can `SELECT` on `marts`, read `app.users` and update only its `last_login_at` column, and `INSERT`/`SELECT` on `app.audit_log`. It has no DDL anywhere and a 15 s statement timeout.
- `coreops_chatbot_ro` can only `SELECT` on `marts`, in read-only sessions with a 10 s statement timeout.
- `coreops_migrator` (Phase 2) owns the `app` schema and its tables and runs the Alembic migrations (`make db-migrate`). Triggers make `app.audit_log` refuse `UPDATE`, `DELETE` and `TRUNCATE` even for this owner.

The role definitions live once in `coreops_core.db_roles`; `make db-roles` and the compose `setup` service both apply them. Commands that use a secret refuse `.env.example` placeholder values unless `ALLOW_PLACEHOLDER_SECRETS=true` (set only in CI).

Mart grants survive dbt's drop-and-recreate through `ALTER DEFAULT PRIVILEGES` plus a dbt `on-run-end` grant. `make access-check` proves the chatbot and API roles' limits against the built marts. The DB tests use their own roles (`coreops_test_*`) in their own database and never alter the real ones (roles are cluster-wide). The `db` container gets `shm_size: 512mb`, because the 64 MB Docker default fails parallel queries during a dbt build.

## 7. Local vs cloud

| Local (docker-compose, project `coreops`) | Host port | Azure (Phase 7) |
|---|---|---|
| `db`: `pgvector/pgvector:0.8.2-pg16-trixie` | 5433 | Azure Database for PostgreSQL Flexible Server (`vector` in `azure.extensions`) |
| `setup`: one-shot, API image, `python -m coreops_api.setup all` | — | Container Apps job (Phase 7) |
| `api`: `services/api/Dockerfile` | 8001 | Azure Container Apps |
| `web`: `apps/web/Dockerfile` (`dev` target locally, `prod` standalone target in cloud) | 3001 | Azure Container Apps |
| `.env` | — | Azure Key Vault |

Ports are non-default because another project uses the defaults on the dev machine. All three come from `.env`.

## 8. Status

| Component | Status | Since |
|---|---|---|
| docker-compose stack (db, setup, api, web) with healthchecks | Working | Phase 0 / 2 |
| API `/health`, `/health/db` | Working | Phase 0 |
| Web home page with live API badge | Working | Phase 0 |
| CI: gitleaks, Python, web, compose smoke test | Working | Phase 0 |
| CI: data pipeline job (fixture load ×3, dbt build, meta_as_of counts, chatbot access) | Working | Phase 1 |
| `packages/core`, `services/agents` | Placeholder | Phase 0 |
| Olist download with manifest checks; idempotent raw load with rejects and load log | Working | Phase 1 |
| Postgres roles and grants (`make db-roles`, `make access-check`) | Working | Phase 1 |
| dbt staging, intermediate and marts with `meta_as_of` (151 nodes passing) | Working | Phase 1 |
| Data quality report (`make dq-report`) | Working | Phase 1 |
| Branch protection on `main` | JSON committed, not applied (private repo on free plan returns 403) | Phase 1 |
| Auth (JWT, 4 roles, login rate limit), mart read endpoints, append-only audit log, Alembic migrations | Working | Phase 2 |
| API on `coreops_app`; compose `setup` service; committed OpenAPI spec with CI drift check | Working | Phase 2 |
| CI: API contract tests on dbt-built marts; smoke-test logins per role | Working | Phase 2 |
| Dashboards | Planned | Phase 3 |
| Chatbot (SQL + RAG + router) | Planned | Phase 4 |
| Agents, verifier, LLM cost tracking | Planned | Phase 5 |
| Power BI | Planned | Phase 6 |
| Azure deployment | Planned | Phase 7 |
| FilingsIQ | Planned | Phase 8 |
