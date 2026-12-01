# CoreOps

An operations platform for one fictional e-commerce company: its data, dashboards and a chatbot in one place, on 99,441 real orders from the Olist Brazilian e-commerce dataset.

![Overview page in the dark theme: headline figures with sparklines, and a map of GMV by Brazilian state](docs/phase-reports/phase-4.5/after/overview-1280-dark.png)

| Sales overview | Delivery performance | Ask CoreOps |
|---|---|---|
| ![Sales overview](docs/phase-reports/phase-4.5/after/sales-1280-light.png) | ![Delivery performance](docs/phase-reports/phase-4.5/after/delivery-1280-dark.png) | ![Ask CoreOps](docs/phase-reports/phase-4.5/after/ask-1280-light.png) |

## What it is

CoreOps runs on the real [Olist Brazilian E-Commerce Public Dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce): 99,441 orders placed between 2016 and 2018 on a Brazilian marketplace, with their items, payments, deliveries, sellers and customer reviews. The data is loaded into Postgres, modelled with dbt and served through an authenticated API. A web app shows the dashboards, and a chatbot answers questions from the data and from company documents.

The company is fictional. Its documents (refund policy, shipping SOP, seller onboarding guide, support playbook, metrics glossary) are synthetic and say so at the top. The numbers are real: for example, the core window (1 Jan 2017 to 19 Aug 2018) holds 97,891 orders and BRL 13,312,577.43 of merchandise value.

Four roles see different things:

- **Executive:** the Overview, the four dashboards, and the chatbot on aggregates only.
- **Analyst:** everything an executive sees, plus order-level records.
- **Support:** Overview, Delivery and Satisfaction, and order records, but never revenue.
- **Admin:** what an analyst sees, plus the audit log and the user list.

## Key features

- **Overview landing page** per role: the last 90 days against the 90 before, with sparklines. Rates and averages come from the API for each period; the browser only sums additive figures.
- **Every number is traceable.** Each chart has a Source panel with the request, mart and equivalent SQL. `make trace-check` runs that SQL and compares it with the API: 29 checks, 4,345 values, none different.
- **Four dashboards and two state maps** (Sales, Delivery, Satisfaction, Sellers), with filters in the URL. The maps are drawn from Brazil's 27 state outlines, shipped with the app.
- **Ask CoreOps chatbot:** text-to-SQL over role-scoped views and retrieval over the documents, with the SQL, the n and the citations shown. 19/20 and 20/20 on two unseen held-out runs.
- **Light and dark themes** and a Cmd+K palette for pages and questions. axe (WCAG 2.2 A and AA rules) reports no serious or critical issue on any page, in either theme or with the palette open.
- **Tested end to end:** 324 web unit tests, 633 Python tests and 46 Playwright tests against the production build.

## Architecture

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

The browser never calls the API: the Next.js server holds the token and makes every call itself. More in [docs/architecture.md](docs/architecture.md).

## The interesting problem: a censored tail

The dataset stops on 19 Aug 2018, so the most recent orders haven't finished. Many haven't been delivered or reviewed yet, and the ones that have are the fast ones. Averaging over them makes delivery look better than it was.

On the core window, the late-delivery rate is **6.85%** over all orders but **7.07%** over mature orders, and average delivery time is 12.63 days against 13.16.

The fix is one rule, applied everywhere. An order counts towards delivery and review figures only once it is 49 days old (purchases up to 1 Jul 2018). 49 is the 99th percentile of delivery time (48.4 days) over a reference period whose deliveries have all settled. The as-of date, the 49 days and the cut-off live in one table, `marts.meta_as_of`. Every API response reports the rule it applied, and every dashboard shows the data clock and says when a range was cut short. The evidence is in the [data quality report](docs/phase-reports/phase-1-data-quality.md).

## Security model

- **Per-role database logins.**
  - dbt, the migrator, the API and three chatbot logins are separate Postgres roles.
  - The API reads the marts in read-only transactions.
  - Each chatbot login sees only a `chat` schema of views with column grants for its role (support never sees money) and is capped at 5 connections.
  - `make access-check` proves the limits.
- **Append-only audit log.** Every API call writes who called what and when. Database triggers refuse UPDATE, DELETE and TRUNCATE on the audit log and on the chatbot's call log.
- **The token never reaches the browser.** Sign-in is a Server Action, and the JWT lives in an httpOnly, SameSite cookie. Pages use a per-request nonce CSP with `connect-src 'self'`.
- **Placeholder secrets are refused.** The API won't start with the `change-me` values from `.env.example`; only CI may override that.
- **The connection pool is budgeted.** At startup the API checks its pool, the chat logins' limits and the headroom against Postgres's `max_connections`, and refuses to start if they don't fit.

## Chatbot evaluation

68 questions with reference SQL (48 dev, 20 held-out), scored by a script against a committed snapshot of expected results. Model comparison on the dev split:

| Config | Accuracy | Cost / question | p50 / p95 latency |
|---|---|---|---|
| Opus 5.5, all steps | 46/48 (96%) | USD 0.0175 | 6.9 / 16.4 s |
| Opus 5.5, Haiku 5.5 router | 45/48 (94%) | USD 0.0125 | 5.7 / 13.8 s |
| **Sonnet 5.5, all steps (chosen)** | 46/48 (96%) | USD 0.0076 | 4.8 / 9.7 s |

Held-out split, Sonnet 5.5, run twice: **19/20 (95%)** and **20/20 (100%)**.

20 items give wide intervals. The Wilson 95% intervals are 76–99% for 19/20 and 84–100% for 20/20, so differences of one or two items between configurations or runs are within the noise. A later held-out run after two fixes scored 18/20, but it isn't fully blind, because one fix was found through that set. Every failure and its cause is in the [Phase 4 report](docs/phase-reports/phase-4.md).

## How it's built

CoreOps is built in phases with [Claude Code](https://claude.com/claude-code), under a fixed process:
- Every phase starts with a written plan that is reviewed before any code is written.
- Every phase ends with a report whose acceptance criteria are marked passed only with the command output to show for it.
- Nothing merges until the phase is verified and reviewed.

- [docs/plans/](docs/plans/): the plan for each phase, as approved.
- [docs/phase-reports/](docs/phase-reports/): what was built, test results, every shortcut, and screenshots.
- [docs/learning/](docs/learning/): a plain-language walkthrough of each phase.

## Quickstart

You need Docker, plus `uv`, Node 24 and `pnpm` to run tests and linters outside containers.

1. Copy the settings file and replace every `change-me` value (the API refuses placeholders):
   ```bash
   cp .env.example .env
   ```
2. Get the data. Put a Kaggle API token in `.env` as `KAGGLE_API_TOKEN` (from your Kaggle account settings). Or download `brazilian-ecommerce.zip` yourself into `$DATA_DIR/olist/download/`.
3. Build the warehouse:
   ```bash
   make db-up && make db-roles
   make data-download && make data-load
   make dbt-deps && make dbt-build
   ```
4. Start everything (one-shot setup, API and web):
   ```bash
   make up
   ```
5. For the chatbot, set `ANTHROPIC_API_KEY` in `.env`, then:
   ```bash
   make rag-model && make rag-index
   ```
   Restart the API container so it reads the key.
6. Open http://localhost:3001 and sign in as `exec@`, `analyst@`, `support@` or `admin@coreops.example`, with the passwords you set in `DEMO_*_PASSWORD`. The API is on http://localhost:8001 (Swagger at `/docs`). Ports are set in `.env`.

## Status and roadmap

| Phase | What | Status |
|---|---|---|
| 0 | Spec, scaffold, CI | Done |
| 1 | Data platform: load, dbt marts, data quality, maturity rule | Done |
| 2 | API, auth, roles, audit log | Done |
| 3 | Dashboards with traceability | Done |
| 4 | Ask CoreOps chatbot and its evaluation | Done |
| 4.5 | Design refresh: themes, Overview, maps, Cmd+K | Done |
| 5 | Agents (support triage, delivery anomalies, weekly report, demand forecast) and a verifier | Next |
| 6 | Power BI report on the marts, embedded | Planned |
| 7 | Azure deployment (Bicep, Key Vault, monitoring) | Planned |
| 8 | Competitor filings (SEC EDGAR) with cited comparisons | Planned |

Known limitations:
- The chatbot's grounding check rejects a number the model works out itself (a ratio of two result columns), so a correct answer can lose its summary and show only the table.
- Cited passages show raw document text.
- Locally, every browser shares the Docker gateway's address, so the per-IP login limit only means something behind a real ingress.

## Repo layout, testing and CI

```
apps/web/          Next.js frontend (dashboards, Overview, Ask CoreOps)
services/api/      FastAPI backend (auth, mart endpoints, chatbot, audit log)
services/agents/   Agents and verifier (Phase 5)
packages/core/     Shared Python: LLM wrapper, SQL checker, RAG
pipelines/         Olist download and load, dbt project, trace-check
evals/             Chatbot eval set, runner and results
infra/             docker-compose, Postgres init, Bicep (Phase 7)
docs/              Architecture, plans, phase reports, learning notes
```

- `make test`: Python (pytest) and web (Vitest) unit tests.
- `cd apps/web && pnpm e2e`: Playwright end to end. Run it against the production build with `docker compose -f infra/docker-compose.yml -f infra/docker-compose.e2e.yml --env-file .env up -d --build --wait`.
- `make trace-check`: every chart's SQL against the API on the real marts.
- `make contract-test`: the API's declared columns against the built marts.
- **CI** (GitHub Actions) runs six checks on every push and pull request to `main`: secret scan, Python (ruff, mypy, pytest), data pipeline (fixture load and dbt build), web (lint, types, unit tests, build), the docker-compose smoke test, and Playwright end to end on the production build.

## Licences

- **Code:** MIT, see [LICENSE](LICENSE).
- **Olist data and anything derived from it:** [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), credit Olist, non-commercial use only. The data itself isn't stored in this repo. What is here and derived from it stays under CC BY-NC-SA 4.0, not MIT:
  - the chatbot eval's expected snapshot and results (`evals/chatbot/expected_snapshot.json`, `evals/chatbot/results/`);
  - the screenshots in `docs/phase-reports/`;
  - figures quoted from the data in the docs.
- **Test fixtures** (`pipelines/tests/fixtures/olist/`, `services/api/tests/mart_fixture.py`) are synthetic, invented rows with Olist's column names. They are not copied from the dataset and are covered by MIT.
- **Company documents** in `pipelines/docs/` are synthetic, written for this project.
- **Map shapes:** [Natural Earth](https://www.naturalearthdata.com/), public domain (source, version and rebuild steps in [apps/web/src/lib/geo/README.md](apps/web/src/lib/geo/README.md)).
- **Font:** Instrument Sans, SIL Open Font License 1.1.

## Author

Rohit Aradhya, MS in Artificial Intelligence at Northeastern University.
[github.com/RohitAradhya247](https://github.com/RohitAradhya247) · [rohitaradhya247.github.io](https://rohitaradhya247.github.io)
