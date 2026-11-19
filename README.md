# CoreOps

An AI operations platform for one fictional mid-size e-commerce company, built on real public data (the Olist Brazilian e-commerce dataset). One place for the company's data, dashboards, a chatbot and AI agents that handle day-to-day work.

> **Status: Phase 4 (chatbot).** The data warehouse (Phase 1), an authenticated read API over it (Phase 2), four dashboards (Phase 3) and the Ask CoreOps chatbot (Phase 4: questions answered from the data with the SQL shown, and from synthetic company documents with citations) work. There are no agents yet. See [docs/architecture.md](docs/architecture.md) for what is planned and what is working, and [docs/phase-reports/](docs/phase-reports/) for each phase's evidence.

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
make db-roles        # coreops_dbt, coreops_app, coreops_migrator, three chat logins (Phase 4)
make data-download   # fetch + verify against the committed manifest
make data-load       # CSVs -> raw (idempotent)
make dbt-deps        # dbt_utils
make dbt-build       # staging -> intermediate -> marts, with tests
make access-check    # prove the chat logins' and API role's limits (after make db-migrate)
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

### Ask CoreOps, the chatbot (Phase 4)

Set a real `ANTHROPIC_API_KEY` in `.env` (with the placeholder the API still runs and the chatbot answers "not configured"). Then:

```bash
make rag-model       # once: download the embedding model (bge-small-en-v1.5, ONNX) and check it
make rag-index       # embed the five synthetic documents in pipelines/docs/ (again after editing them)
make up              # or restart the api container so it reads the key
```

Open http://localhost:3001/ask as any demo user. Each role queries its own read-only database login, which can see only a `chat` schema of views with the window and maturity rules already applied, and only the columns that role may read: support never sees money, exec sees aggregates only. Every answer shows the SQL that ran, the n beside each rate, the rules applied and, for document answers, the cited passages with links to `/docs/<slug>#<section>`. Numbers in the written answer are checked against the result and the cited documents; if one doesn't match, only the table is shown. Questions and every model call (tokens, cost) are recorded in `app.chat_turns` and `app.llm_calls`. Screenshots of real answers are in [docs/phase-reports/phase-4/](docs/phase-reports/phase-4/).

```bash
make chat-parity     # the chat views give the API's numbers, as each chat login
make eval-chatbot ARGS="--split dev --label my-run --budget-usd 2"   # costs money; needs the stack and a key
```

#### Eval results (2026-11-19, Claude Sonnet 5.5 for all three steps)

68 questions (`evals/chatbot/questions.yaml`) in a dev split (48, used for tuning and the model comparison) and a held-out split (20), scored deterministically against reference SQL on the marts. Full results, failures included, are committed in `evals/chatbot/results/`; the [Phase 4 report](docs/phase-reports/phase-4.md) explains every failure.

| Run | Dev (48) | Held-out (20) |
|---|---|---|
| Model comparison: Opus 5.5 / Opus with Haiku router / Sonnet 5.5 | 46 / 45 / 46 | — |
| Chosen config (Sonnet 5.5), two held-out runs | — | 19, 20 |
| After the rules-03 and grounding fixes | 45 | 18 (not fully blind: one fixed bug was found on held-out) |

With 20 held-out items, 95% confidence intervals are wide (18/20 is roughly 70–97%). The eval runs cost USD 2.55 in total, about USD 0.007 per question on Sonnet 5.5.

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
- Eval results for the agents (Phase 5)
- Deployment (Phase 7)
- Full known limitations (Phase 7)

## Known limitations (so far)

- The chatbot's grounding check rejects a number the model derives itself (a ratio of two result columns, for example), so a correct answer can lose its summary and show only the table. Seen twice in the eval.
- The model sometimes names an injected instruction while refusing it; the eval's word checks count that as a failure.
- Cited passages are shown as raw document text, so markdown emphasis appears as `**…**`.
- Retrieval quality is tuned on seven dev document questions; the documents are short (810–974 words each).
- `CHAT_EVAL_KEY` must never be set on a deployed server (it lets eval runs skip the spend guards).

## Licensing and data credit

- **Code:** MIT, see [LICENSE](LICENSE).
- **Data:** [Olist Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) by Olist, licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). The data is not stored in this repo and stays under its own license; anything derived from it is shared under the same terms and for non-commercial use only.
- **Company documents** used for RAG (refund policy, shipping SOP, etc.) are synthetic and labelled as such.
