# CoreOps

An AI operations platform for one fictional mid-size e-commerce company, built on real public data (the Olist Brazilian e-commerce dataset). One place for the company's data, dashboards, a chatbot and AI agents that handle day-to-day work.

> **Status: Phase 3 (dashboards).** The data warehouse (Phase 1), an authenticated read API over it (Phase 2) and four dashboards on top of the API (Phase 3) work. There is no chatbot or agent yet. See [docs/architecture.md](docs/architecture.md) for what is planned and what is working, and [docs/phase-reports/](docs/phase-reports/) for each phase's evidence.

## Quickstart

Requirements: Docker, plus `uv`, Node 24 and `pnpm` for running tests and linters outside containers.

```bash
cp .env.example .env      # then replace EVERY change-me value (the API refuses placeholders)
make up                   # Postgres, one-shot setup (roles, migrations, demo users), API, web
```

| Service | URL |
|---|---|
| Web (sign in with a demo user) | http://localhost:3001 |
| API health | http://localhost:8001/health |
| API docs (Swagger, "Authorize" logs in) | http://localhost:8001/docs |
| Postgres | localhost:5433 |

Host ports are non-default on purpose (another project uses the defaults on the dev machine) and can be changed in `.env`.

Other commands: `make down`, `make logs`, `make test`, `make lint`, `make fmt`. Run `make help` for the list.

### Build the data warehouse (Phase 1)

Put a Kaggle API token in `.env` (`KAGGLE_API_TOKEN`), or place `brazilian-ecommerce.zip` in `$DATA_DIR/olist/download/` yourself. Then:

```bash
make db-up           # Postgres only
make db-roles        # coreops_dbt, coreops_app, coreops_chatbot_ro, coreops_migrator
make data-download   # fetch + verify against the committed manifest
make data-load       # CSVs -> raw (idempotent)
make dbt-deps        # dbt_utils
make dbt-build       # staging -> intermediate -> marts, with tests
make access-check    # prove the chatbot and API roles' limits (after make db-migrate)
make dq-report       # docs/phase-reports/phase-1-data-quality.md
```

Every "current" figure uses `COREOPS_AS_OF_DATE` (2018-08-19). The rules behind it are in the [data quality report](docs/phase-reports/phase-1-data-quality.md).

### Use the API (Phase 2)

`make up` runs the setup for you. To do it from the host instead: `make db-roles && make db-migrate && make seed-users` (or `make api-setup`). Four demo users exist, `exec@`, `analyst@`, `support@` and `admin@coreops.example`, with the passwords you set in `DEMO_*_PASSWORD`.

```bash
TOKEN=$(curl -s -X POST localhost:8001/v1/auth/login \
  --data-urlencode username=analyst@coreops.example \
  --data-urlencode "password=$DEMO_ANALYST_PASSWORD" | jq -r .access_token)
curl -s localhost:8001/v1/deliveries/summary -H "Authorization: Bearer $TOKEN" | jq
```

Tokens last 30 minutes and there is no refresh token. What each role can read, and how the window and maturity rules apply to each endpoint, is in [docs/plans/phase-2.md](docs/plans/phase-2.md). The OpenAPI spec is committed at [docs/api/openapi.json](docs/api/openapi.json) (`make openapi` regenerates it). `make contract-test` checks the API against your built marts.

### Use the dashboards (Phase 3)

Open http://localhost:3001 and sign in as one of the demo users. Each role sees only its pages: exec, analyst and admin see Sales overview, Delivery performance, Customer satisfaction and Seller performance; support sees Delivery and Satisfaction. Filters live in the URL, so a view can be bookmarked or shared. Every chart has a **Source** panel with the request it made, the mart and the equivalent SQL; all of them are listed in [docs/dashboards/traceability.md](docs/dashboards/traceability.md). Screenshots are in [docs/phase-reports/phase-3/](docs/phase-reports/phase-3/).

The browser never sees the API token: the Next.js server keeps it in an httpOnly cookie and calls the API itself. Sessions end after 30 minutes, and signing in again returns you to the same view.

```bash
cd apps/web && pnpm e2e                               # end-to-end tests against the running stack
make trace-check                                      # every chart's SQL against the API (real marts)
docker compose -f infra/docker-compose.yml -f infra/docker-compose.e2e.yml --env-file .env up -d --build --wait
                                                      # the web app as the production build
```

## Repo layout

```
apps/web/          Next.js frontend
services/api/      FastAPI backend
services/agents/   Agent graphs, tools, verifier (Phase 5)
packages/core/     Shared Python code, including the LLM wrapper (Phase 4)
pipelines/         Olist download and load, dbt project, DQ report (Phase 1)
evals/             Chatbot and agent eval sets (Phase 4+)
powerbi/           Power BI model notes (Phase 6)
infra/             docker-compose, Postgres init, Bicep (Phase 7)
docs/              Architecture, phase reports, learning notes
```

## Tech choices

Next.js + TypeScript + Tailwind + shadcn/ui, FastAPI on Python 3.12, PostgreSQL 16 with pgvector, dbt, LangGraph, Anthropic API behind a swappable wrapper. Python 3.12 is pinned deliberately (broad library support for dbt and ML packages) rather than tracking the newest release.

## Sections to come

- Architecture overview and screenshots in the README (Phase 7)
- Eval results (Phases 4, 5)
- Deployment (Phase 7)
- Known limitations (Phase 7)

## Licensing and data credit

- **Code:** MIT, see [LICENSE](LICENSE).
- **Data:** [Olist Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) by Olist, licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The data is not stored in this repo and stays under its own license; anything derived from it is shared under the same terms and for non-commercial use only.
- **Company documents** used for RAG (refund policy, shipping SOP, etc.) are synthetic and labelled as such.
