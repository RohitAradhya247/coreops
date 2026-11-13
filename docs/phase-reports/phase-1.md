# Phase 1 report: Data platform

## What was built
The Olist dataset now goes from Kaggle to tested marts with these commands:
- **Download.** `make data-download` fetches the zip and checks it against a committed manifest: size, SHA-256, header and row count for all 9 files.
- **Load.** `make data-load` loads the CSVs into `raw`, one transaction per table. Bad rows go to a rejects table and every run is written to a load log. Unchanged files are skipped.
- **Roles.** `make db-roles` creates three Postgres roles.
- **Build.** `make dbt-build` builds 9 staging views, 7 intermediate models and 11 marts with 151 tests.
- **Report.** `make dq-report` writes the data quality summary from live queries and dbt's artifacts.

The approved tail rule is implemented as columns, so no order is deleted:
- **As-of date:** `COREOPS_AS_OF_DATE=2018-08-19`.
- **Window flag:** `window_period` is `launch_2016`, `core` or `censored_tail_2018` on every order.
- **Maturity flag:** `is_outcome_mature` marks core orders purchased at least N = 49 days before the as-of date. N is the p99 of purchase-to-delivery days for delivered core orders purchased before 2018-05-01, a reference period chosen so the estimate isn't biased by censoring.
- **What uses which:** GMV and order counts use `core`; delivery and review metrics use mature orders only.
- **One source for consumers:** all of these values sit in `marts.meta_as_of`.

## Files added or changed
Compared with `main` (including the 9 fixture CSVs):
- **Pipelines package** `pipelines/src/coreops_pipelines/`:
  - `config.py`: settings, the only `.env` reader
  - `download.py`, `manifest.py`, `olist_manifest.json`: download and checksums
  - `olist.py`, `csvread.py`, `load.py`: raw table specs, CSV reading, loader
  - `roles.py`: roles, schemas, grants
  - `dbt_run.py`: dbt wrapper
  - `access_check.py`: chatbot role probes
  - `dq_report.py`, `dq_models.py`: DQ report
- **Tests** `pipelines/tests/`: `conftest.py` (test database and `coreops_test_*` roles), `test_config.py`, `test_csvread.py`, `test_download.py`, `test_load.py`, `test_roles.py`, `test_real_roles.py`, `test_dq_report.py`, `test_dbt_run.py`, `test_access_check.py`, plus `fixtures/make_olist_fixtures.py` and `fixtures/olist/*.csv` (synthetic)
- **dbt project** `pipelines/dbt/`:
  - `dbt_project.yml`, `profiles.yml`, `packages.yml`, `package-lock.yml`
  - `macros/`: `as_of_date`, `window_period`, `generate_schema_name`, `grant_marts_select`
  - `seeds/category_translation_overrides.csv`
  - `models/staging/` (9 models + YAML), `models/intermediate/` (7 models + YAML with 3 unit tests), `models/marts/` (11 models + YAML)
  - `tests/`: 6 singular tests
- **Docs**:
  - `docs/phase-reports/phase-1-data-quality.md`, `docs/phase-reports/phase-1/dq-notes.md`, `docs/phase-reports/phase-1/orders-per-week.png`
  - `docs/architecture.md` (status updated), `docs/learning/phase-1.md`, this report
  - `docs/plans/phase-0.md` and `docs/plans/phase-1.md` (the plans, copied into the repo)
  - `README.md`, `pipelines/README.md`
- **Infra and config**:
  - `infra/github/branch-protection.json` (5 required checks) and `infra/github/README.md`
  - `infra/docker-compose.yml` (`shm_size`), `.github/workflows/ci.yml` (data pipeline job)
  - `Makefile`, `.env.example`, `.gitignore`, `pyproject.toml`, `pipelines/pyproject.toml`, `uv.lock`
- **Moved from the API to core:** structured logging, from `services/api/src/coreops_api/logging.py` to `packages/core/src/coreops_core/logging.py`, so the pipelines can use it; `services/api` (`main.py`, `Dockerfile`) and `packages/core/pyproject.toml` updated.

## How to run it
```bash
cp .env.example .env              # set passwords; put KAGGLE_API_TOKEN in .env
make db-up
make db-roles
make data-download                # verifies against pipelines/src/coreops_pipelines/olist_manifest.json
make data-load
make dbt-deps
make dbt-build
make access-check
make dq-report
```
Tests (the DB tests need a running Postgres):
```bash
TEST_DATABASE_URL="postgresql+psycopg://coreops:<POSTGRES_PASSWORD>@localhost:5433/coreops" uv run pytest -q
```

## Tests
All run on 2026-11-13 against the real dataset unless noted.
- `uv run pytest -q` with `TEST_DATABASE_URL` set → **74 passed**. The same suite with `.env` moved aside (as CI sees it) → **74 passed**. `make access-check` still passed straight afterwards with no `make db-roles`, so the real roles were untouched.
- `make dbt-build` (real data) → `Done. PASS=151 WARN=0 ERROR=0 SKIP=0 TOTAL=151`. That is 27 models, 1 seed, 119 data tests, 3 unit tests and 1 on-run-end grant.
- `make dbt-build` on the synthetic fixtures → `PASS=151 ... ERROR=0`. This ran locally against `coreops_pipelines_test` and in CI.
- `uv run ruff check .` → `All checks passed!`. `uv run ruff format --check .` → `54 files already formatted`. `uv run mypy services packages pipelines` → `Success: no issues found in 36 source files`.
- `pnpm test` (web, unchanged this phase) → `Tests 7 passed (7)`.
- CI on `5579b52` (commit 9) and on `1eb6546` (commit 11): all five checks passed. The data job's dbt steps ran on both: dbt deps, dbt build, meta_as_of counts, chatbot access. The review fixes (N = 49, test roles, plans, this update) are pushed with this report; their CI result is in the PR.

## Acceptance criteria
- **[PASS]** Load script pulls all Olist tables into a `raw` schema. Evidence: `make data-download` → `olist_files_verified` (9 files, zip SHA-256 `967e41e0…deca784`, obtained via the Kaggle API). A forced load → 9 tables loaded, 1,550,922 rows, `raw._load_rejects` = 0.
- **[PASS]** The raw load is idempotent. Evidence from the final run:
  - forced load: 9 tables loaded
  - plain rerun: 9 `table_unchanged_skipped`
  - forced reload: 9 tables loaded
  - an md5 of every data column (load-metadata columns excluded) is identical before and after for all 9 tables
- **[PASS]** dbt models for staging, intermediate and marts covering orders, deliveries, customers, sellers, reviews and daily sales. Evidence: `fct_orders` 99,441, `fct_deliveries` 97,658, `dim_customers` 96,096, `dim_sellers` 3,095, `fct_reviews` 98,673, `fct_daily_sales` 774 rows (DQ report section 7).
- **[PASS]** dbt tests on keys, nulls and accepted values, all passing. Evidence: `PASS=151 WARN=0 ERROR=0`. No test has a tolerance; DQ report section 8 lists tolerant tests from `manifest.json` and finds none.
- **[PASS]** Reconciliation. All 8 checks in DQ section 7 show PASS:
  - raw orders = `fct_orders` (99,441)
  - core GMV is BRL 13,312,577.43 in items, in daily sales and in the category/state table
  - the window counts add up to the total, and core = mature + not mature
- **[PASS]** Data quality summary written to `docs/phase-reports/phase-1-data-quality.md`: row counts, null rates, rejected rows, key checks, 16 issues with their handling, rows per model and the dbt summary. All numbers are generated by `make dq-report`.
- **[PASS]** One configured as-of date that every current metric uses. Evidence:
  - `COREOPS_AS_OF_DATE=2018-08-19` is the only source.
  - dbt reads it with no default, and `dbt_run` refuses to run without it (`test_missing_as_of_date_refuses_to_run`).
  - No model calls `now()` or `current_date`; `grep -rn "now()\|current_date" pipelines/dbt/models` finds nothing.
  - `meta_as_of.as_of_date` = 2018-08-19, checked by `assert_meta_as_of_matches_config`.
- **[PASS]** An explicit, evidence-based rule for the Sep–Oct 2018 tail. Evidence:
  - DQ report section 6 and `dq-notes.md`: daily tail volumes, reviews ending 2018-08-31, maximum delivery lag shrinking from 79.0 to 3.6 days.
  - The rule is implemented in `int_orders__windowed`.
  - The boundaries are pinned by the unit test `window_and_maturity_boundaries`. Breaking `<=` to `<` in the macro made it fail; restored, it passes.
- **[PASS]** Maturity flag, added at approval:
  - N = 49 is derived from p99 = 48.4 over 70,851 delivered core orders purchased 2017-01-01 to before 2018-05-01 (the reference period). Only 41 of them (0.058%) took longer than the 122 days between the end of the reference period and the end of the data, so the sample isn't missing anything that matters to p99.
  - Outcomes count purchases through 2018-07-01, which excludes 11,442 core orders (11.69%). N, the reference period and the basis are stored in `meta_as_of`.
  - `assert_maturity_days_cover_p99` recomputes p99 over the reference period; it fails with `--vars '{outcome_maturity_days: 48}'` and passes at 49.
  - The boundary unit test now pins 2018-07-01 as mature and 2018-07-02 as not. Shifting the cut by one day in the macro made it fail; restored, it passes.
  - Effect in section 7: late rate is 6.85% on all core orders and 7.07% on mature ones; average delivery is 12.63 days and 13.16 days.
- **[PASS]** Postgres roles. Evidence: `make access-check` against the real marts → 7 of 7 probes as expected. The chatbot role reads `marts.fct_orders` (99,441 rows); INSERT and CREATE are refused ("read-only transaction"); `raw`, `staging` and `intermediate` give "permission denied". The privilege-level tests are in `test_roles.py`.
- **[PASS]** The tests never touch the real roles. They run as `coreops_test_dbt`, `coreops_test_app` and `coreops_test_chatbot_ro` in a test database recreated each session. Evidence:
  - `test_real_roles_untouched` runs last and compares the real roles' password verifiers, attributes and settings with the start of the run: it passed.
  - A separate before/after hash check outside pytest showed the same.
  - Pointing the tests at `coreops_dbt` on purpose made it fail with "real roles changed during the test run: ['coreops_dbt']". The real role was then restored with `make db-roles`.
- **[PASS]** CI runs the data pipeline on fixtures. Evidence: the data job on `5579b52` succeeded, including `dbt build` and the check `meta_as_of = 24,1,19,4,15,4`.
- **[FAIL]** Branch protection applied to `main`. The JSON now lists all five required checks, but it can't be applied: the private repo on the free plan returns 403. Known since the plan; waiting on GitHub Pro.

## Shortcuts, stubs or anything faked
- No faked data or results. The fixtures under `pipelines/tests/fixtures/olist/` are synthetic and labelled as such; every real-data number comes from the Kaggle download.
- **N's reference period is fixed, not rolling.** N comes from purchases 2017-01 to 2018-04. Jan–Apr 2018 alone has p99 = 52.0, so recent deliveries were slower than the reference average; N = 49 is not a worst case. The p99 test recomputes it on every build but won't notice a later slowdown outside the reference period.
- **Delivery route uses the first seller.** `fct_deliveries` takes the route from the order's first item's seller. Orders with several sellers (`seller_count > 1`) get one route.
- **Geolocation isn't joined to any mart yet.** `int_geolocation__by_zip` is built, but customers and sellers carry state and city only; 157 customer zip prefixes have no point.
- **The p99 test can't fire on the fixtures.** It returns nothing when there are fewer than 1,000 delivered reference-period orders, so it is only a real check on the full data.
- **No `built_at` in `meta_as_of`.** It would need `now()`; dbt's `run_results.json` records build time instead.
- **Infra change outside the plan.** `shm_size: 512mb` on the db container. Docker's 64 MB default made a 4-thread dbt build fail with "could not resize shared memory segment".
- **Fixed in review: the test-role hazard.** Earlier, running the DB tests without `.env` reset the real roles' passwords, which happened twice during the phase and was restored with `make db-roles` each time. Fixed at the cause with separate test roles; the README warning is removed.
- No `TODO(stub)` added in Phase 1.

## Open questions for Rohit
None. Settled at review on 2026-11-13:
- N = 49 from the uncensored reference period.
- The tests get their own roles.
- Branch protection stays FAIL until you apply it with GitHub Pro.
- You'll mark PR #2 ready yourself after your own checks.

## Suggested next step
After your checks, mark PR #2 ready and merge it. Then Phase 2 (API and auth) can read `marts` as `coreops_app`, with `meta_as_of` as the API's source for the as-of date and N.
