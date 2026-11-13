> Copied on 2026-11-13 from the working plan file, in its final form: the rules approved at the checkpoint (window flag, as-of date, maturity flag with N = 49) and the review answers (test roles) are in the body. `docs/phase-reports/phase-1.md` says what was built.

# Phase 1 plan: Data platform

## Context
Phase 0 (scaffold) is merged into `main` (bddf2c8). Phase 1 turns the Olist CSVs into a tested warehouse: a `raw` schema loaded by a script, dbt `staging → intermediate → marts`, one as-of date setting, an evidence-based rule for the sparse Sep–Oct 2018 tail, Postgres roles, and a data quality summary. Rohit wants a hard stop after the raw load to approve the tail rule before any marts are built.

What exists today that this plan builds on:
- `infra/postgres/init/01-extensions.sql` already creates schemas `raw` and `app` (runs only on a fresh volume).
- `.env.example`, `Makefile` (thin wrappers), uv workspace in root `pyproject.toml` (members: api, agents, core), strict mypy/ruff config, `.gitignore` already ignores `data/` and dbt `target/`, `logs/`, `dbt_packages/`.
- CI (`.github/workflows/ci.yml`) has four jobs whose check names are, verified with `gh api .../check-runs`: `Secret scan (gitleaks)`, `Python (ruff, mypy, pytest)`, `Web (eslint, prettier, tsc, vitest, build)`, `docker-compose smoke test`.
- `services/api/src/coreops_api/config.py` uses pydantic-settings; the pipelines settings will follow the same pattern.

Found while reading (important): **`gh api repos/RohitAradhya247/coreops/branches/main/protection` returns 403 "Upgrade to GitHub Pro or make this repository public"** — the repo is private on a free plan, and rulesets give the same 403. The JSON can be committed, but it cannot be applied until that changes (see Decisions).

---

## 0. First commit on `phase-1-data-platform`
Branch `phase-1-data-platform` from `main` (this worktree's `claude/*` branch is a tool branch only).

- `infra/github/branch-protection.json` — body for `PUT /repos/{owner}/{repo}/branches/main/protection`:
  - `required_status_checks.strict: true` (branch must be up to date)
  - `required_status_checks.checks`: the four names above, each with `app_id: 15368` (GitHub Actions, so a status from another source can't satisfy it)
  - `enforce_admins: true`
  - `required_pull_request_reviews: null`, `restrictions: null`, `allow_force_pushes: false`, `allow_deletions: false`
- `infra/github/README.md` — what each setting does, the apply command, how to verify, and the 403 caveat:
  ```bash
  gh api -X PUT repos/RohitAradhya247/coreops/branches/main/protection --input infra/github/branch-protection.json
  gh api repos/RohitAradhya247/coreops/branches/main/protection --jq '.required_status_checks'
  ```
- I won't run the PUT myself (it changes repo settings); Rohit runs it once the plan/visibility allows.
- When the Phase 1 CI job is added (section 7), the JSON gets a fifth check in the same commit.

---

## 1. Getting the data — **recommend the Kaggle API, with checksum checks either way**

| | Kaggle API | Manual download |
|---|---|---|
| Reproducible from a fresh clone | Yes, one command | Needs a human click |
| Secret to manage | Token in `.env` | None |
| Risk | Kaggle CLI auth changes; extra dependency | Wrong file/version dropped in silently |

Recommendation: **Kaggle API**, with the manual path supported as a fallback (if the zip is already in place, the script skips the download and still verifies it). Checksums are what make either path trustworthy.

Design:
- Kaggle API with a manual fallback (decided). When the token is needed, Rohit is told the exact `.env` path to put it in; he is never asked to paste it.
- `.env`: `DATA_DIR=~/dev/coreops-data` (expanded with `expanduser`, outside the repo so worktree cleanup can't delete it) and `KAGGLE_API_TOKEN=` (newer Kaggle token style; `KAGGLE_USERNAME`/`KAGGLE_KEY` also accepted). No `~/.kaggle/kaggle.json`. The script passes the token to the Kaggle client through the process environment only and never logs it.
- Layout: `$DATA_DIR/olist/download/brazilian-ecommerce.zip` and `$DATA_DIR/olist/extracted/*.csv` (download and extract into their own empty dirs; zip members checked against the expected 9 file names before extraction — no zip-slip, no unexpected files).
- `pipelines/src/coreops_pipelines/olist_manifest.json` (committed): for each of the 9 files: name, byte size, SHA-256, expected header, expected data-row count. First run I generate it from the real download, show it to you, and commit it. Every later run verifies against it and fails loudly on any mismatch (a new Kaggle version would show up here, not as weird numbers later).
- `make data-download` → `uv run python -m coreops_pipelines.download`.

---

## 2. Raw load

New uv workspace member `pipelines/` (package `coreops_pipelines`, tests in `pipelines/tests/`), run on the host against `localhost:5433`.

### Tables (one per CSV, names = `raw.olist_<name>`)
Published row counts below are from the dataset's Kaggle page and will be replaced by measured numbers.

| Raw table | ~Rows | Columns and Postgres types |
|---|---|---|
| `olist_orders` | 99k | order_id text, customer_id text, order_status text, order_purchase_timestamp / order_approved_at / order_delivered_carrier_date / order_delivered_customer_date / order_estimated_delivery_date timestamp |
| `olist_order_items` | 113k | order_id text, order_item_id int, product_id text, seller_id text, shipping_limit_date timestamp, price numeric(12,2), freight_value numeric(12,2) |
| `olist_order_payments` | 104k | order_id text, payment_sequential int, payment_type text, payment_installments int, payment_value numeric(12,2) |
| `olist_order_reviews` | 99k | review_id text, order_id text, review_score int, review_comment_title text, review_comment_message text, review_creation_date timestamp, review_answer_timestamp timestamp |
| `olist_customers` | 99k | customer_id text, customer_unique_id text, customer_zip_code_prefix **text**, customer_city text, customer_state text |
| `olist_sellers` | 3k | seller_id text, seller_zip_code_prefix **text**, seller_city text, seller_state text |
| `olist_products` | 33k | product_id text, product_category_name text, product_name_lenght / product_description_lenght / product_photos_qty / product_weight_g / product_length_cm / product_height_cm / product_width_cm int (source typos kept in raw, fixed in staging) |
| `olist_geolocation` | 1.0M | geolocation_zip_code_prefix **text**, geolocation_lat / geolocation_lng double precision, geolocation_city text, geolocation_state text |
| `product_category_name_translation` | 71 | product_category_name text, product_category_name_english text |

- Zip prefixes stay text so leading zeros survive (padded to 5 in staging).
- Timestamps are `timestamp without time zone`: Olist gives no zone (they're Brazil local time). Documented, not guessed.
- Every raw table also gets `_load_id uuid`, `_source_row int` (CSV record number, 1-based, header excluded, because review comments contain embedded newlines), `_source_line int` (file line where the record starts) and `_loaded_at timestamptz`. `raw._load_rejects` stores both positions.
- Raw keeps the source column names (including `price`, `freight_value`, `payment_value`); the `_brl` suffix starts in staging.
- No primary keys in raw: raw is a faithful copy; key problems (e.g. duplicate review ids) are found by dbt tests and handled in staging, not rejected at the door.

### Encoding and bad rows
- Read with Python's `csv` module (handles quoted fields with embedded newlines/quotes, which the review comments have), `utf-8-sig` (strips the BOM if present), strict decoding: invalid UTF-8 fails the whole file rather than being guessed.
- The header must exactly match the manifest, or the load fails.
- Each row is parsed with a per-column parser (int, numeric, timestamp, float, text; empty string → NULL). A row with the wrong field count or a value that won't parse goes to `raw._load_rejects` (load_id, table, source_row, source_line, raw fields, reason). Nothing is dropped silently.
- Invariant asserted per file: `rows_read = rows_loaded + rows_rejected`.
- Bulk insert with psycopg `COPY`.

### Idempotent reruns
- Each table loads in **one transaction**: `TRUNCATE raw.x` → `COPY` → write `raw._load_log` (load_id, table, file sha256, rows read/loaded/rejected, started_at, finished_at, status). A failure rolls back and the previous good data stays.
- Rerunning gives the same result every time (full refresh; ~1.5M rows takes seconds). If the file hash matches the last successful load, the table is skipped unless `--force`.
- Raw DDL is generated from the table specs in `olist.py` (`CREATE TABLE IF NOT EXISTS`, one source of truth for columns and types) and runs at the start of every load.
- `make data-load`.

---

## 3. Business rules used by every model from staging onwards

These rules are in force (approved 2026-11-13). Every model, test and document below uses them.

### Money: GMV in BRL
- **GMV, not revenue.** `gmv_brl` = sum of item `price_brl` over **GMV-eligible orders**, meaning every status except `canceled` and `unavailable`. Freight (`freight_brl`) is reported separately and is never part of GMV. Payments (`payment_value_brl`) are not used for GMV, because they include installment interest and vouchers. 467 canceled or unavailable orders have items, so the exclusion matters.
- **Every money column ends in `_brl`** from staging onwards: `price_brl`, `freight_brl`, `payment_value_brl`, `items_value_brl`, `payments_total_brl`, `gmv_brl`, `aov_brl`. Raw keeps the source names.
- `aov_brl` = `gmv_brl` / count of GMV-eligible orders that have at least one item.

### Time: as-of date and the window flag
- One setting, `COREOPS_AS_OF_DATE=2018-08-19` in `.env` and `.env.example`. dbt reads it with `env_var('COREOPS_AS_OF_DATE')` and **no default**, so a missing value fails the build instead of silently using today. Nothing calls `now()` or `current_date`.
- `window_period` on every order, from the purchase date (macro `window_period()`, used in one place, `int_orders__windowed`):
  - `launch_2016`: purchased before 2017-01-01 (dbt var `core_window_start`)
  - `core`: 2017-01-01 through the as-of date, inclusive
  - `censored_tail_2018`: after the as-of date
- `is_core_window` = `window_period = 'core'`. **GMV and order counts use the core window only**: every "current" or trend figure filters on it. Rows outside it are kept, never deleted, so all-time counts still reconcile to raw.

### Outcome maturity
- `is_outcome_mature` = `is_core_window AND purchase_date <= as_of_date - outcome_maturity_days`.
- `outcome_maturity_days = 49` (dbt var in `dbt_project.yml`, its only source). It is the p99 of purchase-to-delivery days (48.4, rounded up) for delivered core orders in the **reference period**: purchases from 2017-01-01 up to, not including, 2018-05-01 (dbt var `maturity_reference_end`). The reference period ends early enough that slow deliveries had time to arrive, so the estimate isn't biased by censoring. With N = 49, outcomes count core orders purchased through 2018-07-01, which excludes 11,442 core orders (11.69%). `meta_as_of` stores N with its reference period and basis. Reasoning in `dq-notes.md`. (The first version used all core orders and got N = 47; changed at review, 2026-11-13.)
- **Delivery and review metrics count mature orders only:** late rate, delivery days, days vs estimate, review score, review answer lag. GMV and order counts do not use this flag. They use `is_core_window`.
- `is_late` = delivered to the customer on a later calendar date than `order_estimated_delivery_date`. It is NULL when not delivered.

### `marts.meta_as_of` (one row)
`as_of_date`, `core_window_start`, `core_window_end` (= as-of date), `outcome_maturity_days`, `outcome_mature_through` (= as-of date − N), the order count per window period, `core_orders_not_mature`, `rule_approved_on`, `rule_summary`. No `built_at`: it would need `now()`, which nothing may call; dbt's `run_results.json` records build time instead. The API, chatbot and Power BI read these from the database instead of re-deriving them.

---

## 4. dbt (`pipelines/dbt/`)
- dbt-core + dbt-postgres (latest stable, pinned in `pipelines/pyproject.toml`), plus the `dbt_utils` package (pinned in `packages.yml`). If dbt's pins clash with the workspace lock, dbt moves to its own uv project under `pipelines/dbt/`.
- `profiles.yml` committed with `env_var()` only, no secrets. dbt runs as `coreops_dbt`.
- `make dbt-build` → `uv run python -m coreops_pipelines.dbt_run build`. This thin wrapper reads `PipelineSettings` (the one `.env` reader), refuses to run if `COREOPS_AS_OF_DATE` is unset, and passes connection values and the as-of date to dbt through the subprocess environment only, never on the command line or in logs. It is unit-tested.
- A `generate_schema_name` macro so schemas are exactly `staging`, `intermediate`, `marts`.
- Materialisation: staging = views; intermediate = views, except `int_geolocation__by_zip` (a table, since it aggregates 1M rows); marts = tables.
- Seed `category_translation_overrides.csv`: English names for the two categories missing from the translation table (`pc_gamer`, `portateis_cozinha_e_preparadores_de_alimentos`, confirmed from the data).
- Grants: `ALTER DEFAULT PRIVILEGES` (from `make db-roles`), plus an `on-run-end` grant on `marts` to `coreops_app` and `coreops_chatbot_ro` as a backstop.

### Staging (1:1 with sources: rename, cast, trim, lower-case enums, `_brl` money)
| Model | Grain / key | Columns of note | Tests |
|---|---|---|---|
| `stg_olist__orders` | order_id | status, five timestamps, `purchase_date` | unique, not_null; status accepted_values (the 8 found: delivered, shipped, canceled, unavailable, invoiced, processing, created, approved); `customer_id` relationships → customers; purchase timestamp not_null |
| `stg_olist__order_items` | (order_id, order_item_id) | `price_brl`, `freight_brl`, `shipping_limit_at` | unique_combination; FKs → orders, products, sellers; `price_brl > 0`, `freight_brl >= 0` |
| `stg_olist__order_payments` | (order_id, payment_sequential) | `payment_value_brl`, installments | unique_combination; FK → orders; payment_type accepted_values (credit_card, boleto, voucher, debit_card, not_defined); `payment_value_brl >= 0`; installments ≥ 0 |
| `stg_olist__order_reviews` | (review_id, order_id), confirmed: no duplicates on the pair | score, comment title/message, created, answered | unique_combination; score accepted 1–5; FK → orders; answered ≥ created |
| `stg_olist__customers` | customer_id (one per order) | unique id, zip (5 chars), city, state | unique, not_null; state in the 27 UF codes |
| `stg_olist__sellers` | seller_id | zip, city, state | unique, not_null; state in the 27 UF codes |
| `stg_olist__products` | product_id | source typos fixed (`name_length`, `description_length`); null category stays NULL here | unique, not_null |
| `stg_olist__geolocation` | none (many rows per zip) | zip, lat, lng, `is_in_brazil_bbox` | zip not_null, 5 chars |
| `stg_olist__category_translation` | product_category_name | pt, en | unique, not_null |

### Intermediate
| Model | Grain / key | Purpose and tests |
|---|---|---|
| `int_products__categorised` | product_id | `category_en`: translation → override seed → `unknown`; not_null |
| `int_orders__windowed` | order_id | `purchase_date`, `window_period`, `is_core_window`, `is_outcome_mature`, `is_gmv_eligible`; window_period accepted_values; singular test: mature ⇒ core |
| `int_order_items__enriched` | (order_id, order_item_id) | + `category_en`, seller state, customer state, window flags, `is_gmv_eligible` |
| `int_orders__totals` | order_id | item count, `items_value_brl`, `freight_brl`, `payments_total_brl`, seller count; unique |
| `int_orders__delivery` | order_id | days purchase → approved → carrier → customer, days vs estimate, `is_late`, `has_date_anomaly` (customer delivery before carrier pickup, or carrier pickup before purchase; 23 and 166 in raw). Flags, not failures |
| `int_reviews__one_per_order` | order_id | latest `review_answer_timestamp` per order (no ties in the data: checked, 0); unique |
| `int_geolocation__by_zip` | zip_prefix | median lat/lng of in-Brazil points; unique |

### Marts
| Model | Grain / key | Contents and tests |
|---|---|---|
| `fct_orders` | order_id | status, timestamps, customer (id, unique id, state, city), totals in `_brl`, `gmv_brl` (0 when not eligible), review score, `window_period`, `is_core_window`, `is_outcome_mature`, `is_gmv_eligible`; unique/not_null; FK → dim_customers |
| `fct_order_items` | (order_id, order_item_id) | `price_brl`, `freight_brl`, product, `category_en`, seller, window flags, `is_gmv_eligible` |
| `fct_deliveries` | order_id (orders handed to the carrier) | route (seller state → customer state), delivery days, estimate, days vs estimate, `is_late`, `has_date_anomaly`, `is_outcome_mature` |
| `fct_reviews` | order_id (one review per order) | score, comment title/message (Portuguese, kept for Phase 5 triage), created/answered, `answer_lag_days`, `is_late`, `is_outcome_mature` |
| `dim_customers` | customer_unique_id | home state/city (latest order); first/last order (all periods); `core_orders`, `gmv_brl` (core); `recency_days` from the as-of date to the last core order |
| `dim_sellers` | seller_id | location; first/last sale; `core_orders`, `core_items`, `gmv_brl` (core); `mature_delivered_orders`, `late_rate`, `avg_delivery_days`, `avg_review_score` (mature only) |
| `dim_products` | product_id | category (pt + en), size and weight |
| `dim_date` | date | calendar spine from the first purchase date to the last; week (Monday), month; `window_period`, `is_core_window`, `is_after_as_of` |
| `fct_daily_sales` | date | zero-filled days; `orders` (all statuses), `gmv_orders`, `items`, `gmv_brl`, `freight_brl`, `aov_brl`, `window_period`, `is_core_window`; unique date |
| `fct_daily_sales_by_category_state` | (date, category_en, customer_state) | items, `gmv_brl`, `freight_brl`, `is_core_window`. **No order count** (an order with two categories would be counted twice) |
| `meta_as_of` | one row | section 3 |

### Tests
- Structural tests (keys, nulls, FKs, enums) are hard errors.
- Real anomalies (date order, delivered without a date) are **flagged columns, not failing tests**. Any expectation test uses an explicit `error_if` threshold set from the measured data, each one listed in the DQ summary.
- Singular tests:
  - `fct_orders` rows = `stg_olist__orders` rows (= raw), and the window-period counts sum to that total
  - Σ `fct_daily_sales.gmv_brl` = Σ `fct_order_items.price_brl` where GMV-eligible, overall and for the core window
  - Σ `fct_daily_sales_by_category_state.gmv_brl` = Σ `fct_daily_sales.gmv_brl`
  - `meta_as_of` has exactly one row, and its `as_of_date` equals the var
  - `is_outcome_mature` ⇒ `is_core_window` ⇒ purchase date ≤ as-of date
  - `assert_maturity_days_cover_p99`: recomputes p99 purchase-to-delivery days for delivered core orders and fails if `outcome_maturity_days` < ceil(p99). Needs at least 1,000 delivered core orders to be meaningful; with fewer (the CI fixtures) it passes and says so.

---

## 5. `docs/phase-reports/phase-1-data-quality.md`
Generated by `make dq-report` (`coreops_pipelines.dq_report`) from live queries, so every number is reproducible. The hand-written commentary lives in `docs/phase-reports/phase-1/dq-notes.md` and is pasted in unchanged.
1. Source: dataset, licence, zip SHA-256 and how it was obtained, per-file SHA-256s.
2. Load results per table: rows read, loaded, rejected (with reasons), duration.
3. Null rates per column (raw), flagging any column over 1%.
4. Key checks: distinct vs total on natural keys.
5. Known issues found, each with **how it is handled** in staging/intermediate and the model that handles it.
6. Tail evidence (chart and tables), the window flag, the as-of date and the maturity flag (from `marts.meta_as_of`).
7. Row counts per staging / intermediate / mart model, window-period and maturity counts from the marts, and the reconciliation results.
8. `dbt build` summary from `target/run_results.json`: models, tests passed / warned / failed, plus the list of thresholded tests.

---

## 6. Postgres roles
| Role | Can do | Used by |
|---|---|---|
| `coreops` (existing `POSTGRES_USER`) | superuser/owner | only role setup; nothing else |
| `coreops_dbt` | owns `raw`, `staging`, `intermediate`, `marts`; create/drop there | loader and dbt |
| `coreops_app` | `SELECT` on `marts`; read/write on `app` (Phase 2 tables) | API |
| `coreops_chatbot_ro` | `SELECT` on `marts` only; `default_transaction_read_only = on`; `statement_timeout = 10s`; no access to `raw`, `app`, `staging`, `intermediate` | Phase 4 text-to-SQL |

- Grants use `ALTER DEFAULT PRIVILEGES FOR ROLE coreops_dbt IN SCHEMA marts GRANT SELECT ON TABLES TO coreops_app, coreops_chatbot_ro`, plus the dbt `on-run-end` backstop.
- Passwords are in `.env` only. Phase 7 moves them to Key Vault. The roles are created by the idempotent `make db-roles`.
- Grant tests run against a real DB. After commit 9 they also run against a real mart: the chatbot role can `SELECT` `marts.fct_orders`, cannot `INSERT`/`CREATE`, and cannot read `raw`, `staging` or `app`.
- **Test isolation.** Roles are cluster-wide, so role names are settings (real names by default). The DB tests create and use their own roles (`coreops_test_dbt`, `coreops_test_app`, `coreops_test_chatbot_ro`) with fixed test passwords, in a test database recreated each session, and never alter the real roles. `test_real_roles_untouched` runs last and compares the real roles' password verifiers, attributes and settings with the start of the run.
- The API's `DATABASE_URL` stays on the owner role until Phase 2 switches it to `coreops_app`.

---

## 7. CI without the full dataset
- Synthetic fixture CSVs in `pipelines/tests/fixtures/olist/`, built by `make_olist_fixtures.py` (CI checks they match their generator). They cover the edge cases: BOM, multi-line review, bad rows, duplicate review, uncategorised product, missing translation, date anomalies, leading-zero zip, a tail-window order. Commit 7 adds what the window and maturity flags need: one order in each window period, and core orders on both sides of the maturity cut.
- The CI job `Data pipeline (loader, dbt build)` runs roles, a fixture load (three times: load, skip, force), row accounting, then (from commit 9) `dbt deps && dbt build` with `COREOPS_AS_OF_DATE=2018-08-19`, then the mart grant tests.
- What CI cannot prove: real-data row counts, null rates, thresholds and the tail rule. Those come from the local full run, recorded in the DQ summary with the command and date.
- Branch-protection JSON gets the fifth required check, `Data pipeline (loader, dbt build)`, in commit 9.

---

## Commit sequence
Done (checkpoint, approved 2026-11-13):
1. Branch protection JSON + README
2. `pipelines` workspace package, settings, Make targets
3. Download + manifest + checksum verification
4. `make db-roles` + grant tests
5. Raw loader + rejects + load log + fixtures; CI data job (loader part)
6. Real download + load, manifest, tail evidence + DQ draft; fixes for download provenance, load durations and the DQ report's `.env` dependency

This run:
7. As-of date in `.env.example`; dbt project, profiles, `dbt_run` wrapper (+ tests), sources, seed, staging models + tests; fixtures extended for window and maturity edges
8. Intermediate models, including `int_orders__windowed` (window and maturity flags) + tests
9. Marts + `meta_as_of` + reconciliation and maturity tests; dbt step and mart grant tests in CI; fifth check in branch-protection JSON
10. Full DQ report (sections 5 handling, 7 and 8)
11. `docs/architecture.md` status update, `docs/learning/phase-1.md`, `docs/phase-reports/phase-1.md`, PR description updated → **STOP at the end of Phase 1**

## Verification
- `uv run pytest -v` with `TEST_DATABASE_URL` set, and again without `.env` (as CI sees it); counts in the report
- `make data-download && make data-load` twice → identical data, 0 rejects
- `make dbt-build` → models and tests, all passing, output in the report
- `make dq-report` → `phase-1-data-quality.md` regenerated with no hand-edited numbers
- `psql` as `coreops_chatbot_ro`: `SELECT` on a mart works; `INSERT` and `SELECT` on raw fail (output in the report)
- CI green on the PR with all five checks

---

## 8. Decisions (settled)
1. Branch protection: JSON committed; Rohit applies it once GitHub Pro (Student Pack) is active. The repo is private on the free plan, which returns 403.
2. Kaggle API with a manual fallback; both checked against the same manifest.
3. Hand-made synthetic fixtures for CI.
4. GMV as defined in section 3.
5. Loader runs as `coreops_dbt`.
6. Fifth required check added in commit 9.
7. Draft PR opened at the checkpoint (PR #2).
8. Tail rule: window flag, as-of date 2018-08-19, maturity flag with N = 49, the p99 over the uncensored reference period (section 3).
9. Test roles: the DB tests use `coreops_test_*` roles, never the real ones (section 6).
10. Branch protection stays unapplied, and its criterion stays FAIL, until Rohit applies it with GitHub Pro.
11. PR #2 stays a draft; Rohit marks it ready after his own checks.

## Risks
- dbt-core pins may clash with the workspace lock (fallback in section 4).
- `ALTER DEFAULT PRIVILEGES` covers only objects created by `coreops_dbt`; the mart grant tests catch a miss.
- N = 49 rests on a 2017-01 to 2018-04 reference period. Jan–Apr 2018 alone has p99 = 52.0, so N is not a worst case. The p99 test recomputes it on every build.
- Real anomalies need thresholds; each one is listed rather than quietly loosening a test.
