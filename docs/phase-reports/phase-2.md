# Phase 2 report: Backend API and auth

## What was built
The marts now sit behind an authenticated read API, built to the approved plan (`docs/plans/phase-2.md`):
- **Auth.** `POST /v1/auth/login` (OAuth2 password form) returns a 30-minute HS256 JWT; there is no refresh token. Passwords are argon2id hashes. Every request re-reads the user, so deactivating a user or changing their role takes effect at once. `GET /v1/auth/me`.
- **Roles.** One permission map: exec sees sales, seller metrics and summaries; support sees order, delivery, review and customer records but no revenue; analyst sees every mart; admin also sees the audit log and users. Every route declares `require(Permission.X)`.
- **Database roles.** The API now connects as `coreops_app`: SELECT on marts, read users and stamp `last_login_at`, INSERT/SELECT on the audit log, no DDL, 15 s timeout. A new `coreops_migrator` owns the `app` schema and runs the Alembic migrations. The role logic moved to `coreops_core.db_roles`, one definition for `make db-roles` and the API's setup.
- **Endpoints.** 18 data and admin routes covering all 11 marts, plus delivery and review summaries. Every response carries a `scope` read from `marts.meta_as_of`.
- **Window and maturity rules.** Records default to the core window, and delivery and review records to mature orders. Summaries always count mature orders only, clip ranges at the maturity cut, and return `null` with n = 0 rather than 0. Strict query models make a mistyped filter a 422.
- **Audit log.** One `app.audit_log` row per request (not health, docs or preflights), written before the response leaves. If the write fails, the client gets 503 and no data. Append-only: the API role lacks UPDATE/DELETE, a different role owns the table, and triggers refuse UPDATE, DELETE and TRUNCATE even for that owner.
- **Login rate limit.** 5 failures per email or 20 per IP in 15 minutes gives 429 with `Retry-After`, counted from the audit log.
- **Placeholder secrets.** The API, `setup` and `make db-roles` refuse `.env.example` placeholder values, including the owner's `POSTGRES_PASSWORD`, unless `ALLOW_PLACEHOLDER_SECRETS=true` (CI only).
- **Row cap on unpaged results.** The sales endpoints and the delivery and review summaries return at most 1,000 rows. Above that they answer 422 `too_many_rows` and ask for a narrower filter (measured limits below).
- **Compose and docs.** A one-shot `setup` service (roles → migrations → demo users) runs before the API. The OpenAPI spec is committed at `docs/api/openapi.json`, with a CI drift check.

## Files added or changed
Compared with `main` (79 files, +11,756 / −337):
- **API package** `services/api/src/coreops_api/`:
  - `config.py`, `main.py`, `db.py` (read-only connection dependency), `errors.py`, `request_context.py` (request id, audit, security headers)
  - `auth/`: `passwords.py`, `tokens.py`, `roles.py`, `permissions.py`, `users.py`, `deps.py`, `rate_limit.py`
  - `marts/`: `tables.py`, `scope.py`, `params.py`, `query.py`, `schemas.py`
  - `routes/`: `auth.py`, `meta.py`, `orders.py`, `deliveries.py`, `reviews.py`, `customers_sellers.py`, `catalog.py`, `sales.py`, `admin.py`, `common.py`
  - `app_tables.py`, `migrate.py`, `migrations/` (`env.py`, `script.py.mako`, `versions/0001_users_and_audit_log.py`), `setup.py`, `openapi_export.py`
- **API tests** `services/api/tests/`: `conftest.py`, `mart_fixture.py` (synthetic), `test_row_cap.py`, `test_config.py`, `test_health.py`, `test_tokens.py`, `test_permissions.py`, `test_auth.py`, `test_rate_limit.py`, `test_audit.py`, `test_http.py`, `test_app_schema.py`, `test_setup.py`, `test_role_matrix.py`, `test_scope_rules.py`, `test_mart_endpoints.py`, `test_admin.py`, `test_contract.py`
- **Core** `packages/core/`: `db_roles.py`, `secrets.py`, `testing.py`, `tests/test_secrets.py`, `pyproject.toml` (psycopg)
- **Pipelines**: `roles.py` (now a thin caller), `config.py` (migrator role, `allow_placeholder_secrets`), `access_check.py` (+ `coreops_app` probes); tests `conftest.py`, `test_roles.py`, `test_access_check.py`
- **Repo root**: `conftest.py` (shared DB fixtures and the real-roles check), `pyproject.toml` (`contract` marker), `uv.lock`, `Makefile` (`db-migrate`, `seed-users`, `api-setup`, `openapi`, `contract-test`), `.env.example`, `.gitleaksignore`
- **Infra and CI**: `infra/docker-compose.yml` (`setup` service, API on `coreops_app`), `.github/workflows/ci.yml`
- **Docs**: `docs/plans/phase-2.md`, `docs/api/openapi.json`, `docs/architecture.md`, `docs/learning/phase-2.md`, this report, `README.md`

## How to run it
```bash
# .env needs real values for every change-me in .env.example (POSTGRES_PASSWORD too;
# on an existing volume, change it with ALTER ROLE as well, since the env var only applies to a new volume)
make up                        # db, setup (roles, migrations, demo users), api, web
# or, from the host:
make db-roles && make db-migrate && make seed-users
make access-check              # chatbot and API role limits on the built marts
make contract-test             # API vs the real marts, as coreops_app
make openapi                   # regenerate docs/api/openapi.json
```
Tests (DB tests need a running Postgres):
```bash
TEST_DATABASE_URL="postgresql+psycopg://coreops:<POSTGRES_PASSWORD>@localhost:5433/coreops" uv run pytest -q
```

## Tests
All run on 2026-11-13.
- `uv run pytest -q` with `TEST_DATABASE_URL` set → **313 passed, 2 skipped**. The 2 skipped are the contract tests, which need built marts. The same suite with `.env` moved aside (as CI sees it) → **313 passed, 2 skipped**. Both runs used the rotated owner password.
  - `services/api`: 231 passed. Role matrix 93 (72 route×role cases, 19 no-token cases, route classification, access_denied audit), mart endpoints 23, app schema and privileges 18, scope rules 15, auth 15, tokens 11, setup 10, audit 9, row cap 7, rate limit 7, config 7, HTTP and CORS 6, permissions 4, admin 3, health 3
  - `pipelines`: 75 passed; `packages/core`: 6 passed; `services/agents`: 1 passed
- `make contract-test` against the **real Olist marts** → `2 passed`: declared columns and types match `information_schema` exactly, and every endpoint plus 19 grouping/grain variants answers 200 as `coreops_app` (`category_month` narrowed to 2018, since unfiltered it is over the row cap). Re-run after the owner password rotation: still `2 passed`.
- `make access-check` (real marts) → `access_check_passed`, 16 of 16 probes as expected: 7 for the chatbot role, 9 for `coreops_app`. Re-run after the rotation: the same.
- `uv run ruff check .` → `All checks passed!`. `uv run ruff format --check .` → `110 files already formatted`. `uv run mypy services packages pipelines conftest.py` → `Success: no issues found in 92 source files`.
- `pnpm test` (web, unchanged) → `Tests 7 passed (7)`.
- **CI on PR #3: all five checks passed on `d248e0e`**, before the follow-up commits; the result for the final commit is on the PR. The data pipeline job's contract step showed `2 passed, 221 deselected` (not skipped). The same job ran migrate, seed twice (second run `unchanged` for all four users) and `access_check_passed` with 16 probes.

## Acceptance criteria
- **[PASS]** Login, JWT and role-based access on every route except `/health` and login. Evidence:
  - `test_every_route_is_classified_and_protected_as_expected` reads the app's route table and checks it against the expected map. The only routes without a permission are `/health`, `/health/db` and `/v1/auth/login`; `/v1/auth/me` needs a token and no permission.
  - `test_every_protected_route_needs_a_token`: 19 routes, all 401 without a token.
- **[PASS]** Read endpoints for each mart, with pagination and filters. Evidence:
  - All 11 marts have endpoints (table in `docs/plans/phase-2.md`, section 3).
  - `test_paging_reports_the_total_and_is_stable`, `test_filters`, `test_sorting_and_nulls_last`, and 14 invalid-parameter cases → 422 (`test_invalid_parameters_are_422`).
  - The contract test calls every endpoint on the real marts.
- **[PASS]** Audit log table recording who called what and when. Evidence:
  - Real-data run: 9 calls gave 9 rows with the right event, role, route and status. A 403 shows as `access_denied` and the no-token call as `auth_failed`.
  - `UPDATE app.audit_log` as `coreops_app` → `ERROR: permission denied for table audit_log`.
  - Tests:
    - `test_audit_log_is_append_only_even_for_its_owner` (trigger)
    - `test_no_token_or_password_is_ever_stored`
    - `test_failed_audit_write_returns_503_and_no_data`
    - `test_database_refusing_the_audit_insert_returns_503`
- **[PASS]** Tests cover auth failures and role restrictions. Evidence:
  - Auth failures: missing or malformed header, garbage token, wrong signature, `alg: none`, wrong audience or issuer, unknown role claim, missing claim, tampered payload, expired token, deactivated user, role changed after issue, wrong password vs unknown email (same answer).
  - Role restrictions: 72 route×role cases.
- **[PASS]** The window and maturity rules hold the same way the marts apply them (plan). Evidence:
  - Fixture: o4 is immature, with 400 delivery days and score 1. The delivery summary stays at 3 orders, late rate 1/3 and 15.0 days; the review summary stays at an average of 3.33.
  - `test_maturity_cannot_be_switched_off_on_summaries`: `maturity=all` → 422.
  - Clipping: `test_a_range_past_the_cut_is_clipped_and_says_so`. Null, not zero: `test_an_all_immature_range_gives_null_not_zero`.
  - Real data through the API as analyst:
    - core GMV over `/v1/sales/daily` = **BRL 13,312,577.43** (matches the DQ report)
    - `/v1/deliveries/summary` late rate **7.0720%**, average **13.16 days** (the DQ mature figures, not 6.85% / 12.63)
    - `/v1/meta/as-of` = 2018-08-19, N = 49, mature through 2018-07-01
- **[PASS]** Login rate limiting (plan). Evidence:
  - the 6th attempt → 429 even with the right password
  - other emails unaffected; unknown emails limited the same way
  - the lockout ends after the window (backdated rows)
  - `Retry-After` ≤ 61 s near the window's end
  - refused attempts don't extend the lockout; the per-IP limit spans emails
- **[PASS]** Placeholder secrets refused unless `ALLOW_PLACEHOLDER_SECRETS=true` (added at approval, extended to `POSTGRES_PASSWORD` at review). Evidence:
  - startup: `test_startup_refuses_placeholder_secrets` (JWT secret, DB URL password) and `test_startup_allows_placeholders_with_the_ci_flag`
  - owner and role passwords: `test_placeholder_owner_password_is_refused` and `..._allowed_with_the_ci_flag` (setup), `test_placeholder_role_password_is_refused`, `test_make_db_roles_refuses_a_placeholder_owner_password` and `..._allows_placeholders_with_the_ci_flag`
  - the local owner password was rotated: a new random value in `.env`, `ALTER ROLE coreops` to match, the new password connects and the old one is refused. Then `make up` came up healthy (setup exit 0, demo users `unchanged`), and `make access-check` and `make contract-test` passed.
  - seeding: `test_placeholder_demo_password_is_refused` and `..._allowed_with_the_ci_flag`
  - `test_placeholders_match_env_example`
  - the CI smoke test runs on `.env.example` with the flag
- **[PASS]** `coreops_app` privileges as planned. Evidence: 11 refused statements in `test_app_schema.py`; `make access-check` app probes 9 of 9.
- **[PASS]** Compose from one command with the API as `coreops_app`. Evidence:
  - `docker compose ... up -d --build --wait` → exit 0
  - `setup` exited 0 after creating `coreops_migrator`, upgrading to `0001` and creating 4 users
  - api and web healthy
  - each demo role logged in (200)
- **[PASS]** Unpaged results stay at or under 1,000 rows (added at review). Measured on the real marts, unfiltered (filters only shrink a result):

  | Endpoint | Parameter | core | launch_2016 | censored_tail_2018 | all |
  |---|---|---|---|---|---|
  | `/v1/sales/daily` | grain=day | 596 | 119 | 59 | 774 |
  | `/v1/sales/daily` | grain=week | 86 | 18 | 9 | 112 |
  | `/v1/sales/daily` | grain=month | 20 | 4 | 3 | 26 |
  | `/v1/sales/by-category-state` | group_by=category | 74 | 32 | 58 | 74 |
  | `/v1/sales/by-category-state` | group_by=customer_state | 27 | 21 | 19 | 27 |
  | `/v1/sales/by-category-state` | group_by=month | 20 | 3 | 2 | 24 |
  | `/v1/sales/by-category-state` | group_by=category_month | **1,245** | 35 | 59 | **1,282** |
  | `/v1/sales/by-category-state` | group_by=state_month | 533 | 24 | 20 | 558 |

  - `category_month` is the only one over 1,000. It gets a cap rather than paging, because page 1 of a chart's data would give wrong totals without anyone noticing.
  - Real data: unfiltered `category_month` → 422 `This query returns 1,245 rows; the limit is 1,000. Narrow it with date_from/date_to, a category or a state.` From 2018-01-01 → 200, 530 rows; 2017 → 200, 715 rows.
  - The same cap applies to the summaries. Their largest grouping on the real data is `/v1/deliveries/summary?group_by=route` at 401 rows; the others are 19–27.
  - Tests (`test_row_cap.py`): exactly at the cap → 200; one over → 422 naming the row count; a narrower filter gets through; each capped endpoint refuses above the cap.
- **[PASS]** OpenAPI spec committed and checked. Evidence: `docs/api/openapi.json` (22 paths, OAuth2 password bearer); `openapi_export --check` passes locally and in CI.
- **[FAIL]** Branch protection applied to `main`. Carried over from Phase 1: still waiting on GitHub Pro. No check names changed, so the JSON is unchanged.

## Shortcuts, stubs or anything faked
- **No faked results.** `services/api/tests/mart_fixture.py` is a synthetic, hand-built set of 8 orders, labelled as such. Every real-data number above came from the API on the Kaggle-loaded marts.
- **Commits merged.** Plan commits 4 and 5 landed as one: login's rate limit reads the audit rows the middleware writes. Plan commits 6–8 also landed as one, because they share the fixture and router list. Extra commits: the gitleaks fix below, and two review follow-ups (the row cap, and the owner-password check).
- **Rehash on login dropped.** The plan said `check_needs_rehash` would upgrade old hashes at login. `coreops_app` can't write `password_hash`, by design, so `make seed-users` rehashes instead.
- **One extra audit event.** A 403 is recorded as `access_denied`; the plan listed five events and folded 403 into the others.
- **Query parameters are stored as sent, not "validated values only".** They are bounded to 30 keys and 200 characters each. Rejected (422) requests are recorded too. Credentials never travel in the query string.
- **Unknown paths (404) are audited without the user.** Routing fails before the token is read, so the row has no user.
- **Unpaged endpoints are capped, not paged.** Sales and summaries return all rows up to 1,000, or a 422 above that. A Phase 3 chart of every category by month has to ask for a year (or less) at a time.
- **The test databases need a real owner password too.** The API test fixture applies roles through the same checked path, so `TEST_DATABASE_URL` with the `change-me` owner password now fails with a clear `PlaceholderSecretError`. CI's `ci` password is fine.
- **Setup entry point.** `python -m coreops_api.setup seed-users` rather than the plan's `coreops_api.seed_users`. The same code, under one command with `roles`, `migrate` and `all`.
- **gitleaks false positive.** The full-history scan flagged the made-up `TEST_JWT_SECRET` in the API test conftest. `.gitleaksignore` lists that single fingerprint, and the line carries `gitleaks:allow`.
- **Your local `.env` was changed.** I generated random values for `JWT_SECRET` (it was the placeholder), `COREOPS_MIGRATOR_PASSWORD`, the four `DEMO_*_PASSWORD` and, at review, `POSTGRES_PASSWORD` (with a matching `ALTER ROLE coreops`). I also pointed `DATABASE_URL` at `coreops_app` on localhost. No value was printed. The real database now has the `coreops_migrator` role, migration `0001` and the four demo users.
- **Function length.** The migration's `upgrade()` is 70 lines of plain DDL statements; everything else is under 50.
- **Not load tested.** Fail-closed auditing adds one INSERT per request, and the rate limit adds two indexed queries per login.
- No `TODO(stub)` added in Phase 2.

## Open questions for Rohit
None. Settled at review on 2026-11-13:
- `POSTGRES_PASSWORD` is refused as a placeholder too, and the local one was rotated.
- Unpaged results over 1,000 rows get a 422 (`category_month` was the only one over).
- Rohit marks PR #3 ready after his own checks.

## Suggested next step
After review, merge PR #3. Then Phase 3 (dashboards): generate TypeScript types from `docs/api/openapi.json`, and settle where the browser keeps the token. The plan's suggestion is a Next.js server route with an httpOnly cookie, which needs no API change.
