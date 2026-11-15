# pipelines

Python package `coreops_pipelines` plus the dbt project. Everything runs on the host
against Postgres on `localhost:$DB_HOST_PORT`; settings come from the repo's `.env`
(`coreops_pipelines.config.PipelineSettings` is the only reader).

| Module / folder | What it does | Make target |
|---|---|---|
| `download.py`, `manifest.py`, `olist_manifest.json` | Fetch the Kaggle zip (or use one placed by hand), check its members, verify every CSV against the committed manifest | `make data-download` |
| `roles.py` | Create or update `coreops_dbt`, `coreops_app`, `coreops_migrator` and the chatbot's three read-only logins `coreops_chat_exec` / `_support` / `_analyst` (names are settings, so tests use their own), schemas and grants (idempotent); drops Phase 1's `coreops_chatbot_ro` | `make db-roles` |
| `load.py`, `olist.py`, `csvread.py` | CSVs → `raw`, one transaction per table, rejects and load log, skip unchanged files | `make data-load` |
| `dbt_run.py`, `dbt/` | Run dbt with the as-of date and credentials from `.env` (refuses without `COREOPS_AS_OF_DATE`); after a build, re-grant the chat logins their columns of the `chat` views | `make dbt-build`, `make dbt ARGS=...` |
| `access_check.py` | Prove what each chat login and the API role can and cannot do (probes generated from `coreops_core.chat_access`) | `make access-check` |
| `rag_index.py` | Download and verify the embedding model (fastembed, `bge-small-en-v1.5`); chunk, embed and store `docs/*.md` in `rag.*` as the migrator | `make rag-model`, `make rag-index` |
| `dq_report.py`, `dq_models.py` | Write the data quality report from live queries and dbt artifacts | `make dq-report` |
| `tests/` | pytest (DB tests need `TEST_DATABASE_URL`); `tests/fixtures/` holds **synthetic** Olist-shaped CSVs built by `make_olist_fixtures.py` | `make test-py` |

## dbt project (`dbt/`)

- `models/staging`: one view per raw table (renames, casts, `_brl` money columns)
- `models/intermediate`: per-order logic, including `int_orders__windowed`, the only model
  that assigns `window_period`, `is_core_window`, `is_outcome_mature`, `is_gmv_eligible`
- `models/marts`: facts, dimensions, daily sales and `meta_as_of`
- `models/chat` (Phase 4): views for the chatbot in schema `chat`, already filtered by the window
  and maturity rules; columns and per-scope grants are defined in `coreops_core.chat_access`
- `tests/`: singular reconciliation and rule tests; unit tests live in the model YAML
- `seeds/category_translation_overrides.csv`: two English category names Olist's table lacks
- Business-rule vars (`core_window_start`, `outcome_maturity_days`) are in `dbt_project.yml`;
  the as-of date is only ever read from `COREOPS_AS_OF_DATE`

## Test isolation

The DB tests (need `TEST_DATABASE_URL`) run in their own database (`<name>_pipelines_test`,
recreated each session) under their own roles (`coreops_test_dbt`, `coreops_test_app`, `coreops_test_migrator`,
`coreops_test_chat_*`). Roles are cluster-wide, so the real roles are never created,
altered or dropped by a test; `test_real_roles_untouched` runs last and proves it.

## Company documents (`docs/`, Phase 4)

Five **synthetic** documents for RAG, each with front matter (`title`, `slug`, `version`,
`synthetic: true`) and a "Synthetic document" banner: refund policy, shipping SOP, seller
onboarding guide, support playbook, metrics glossary. `make rag-index` loads, chunks (by H2/H3
heading, one section per chunk), embeds and stores them; the chunker and retrieval live in
`coreops_core.rag`.
