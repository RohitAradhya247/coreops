> Copied on 2026-11-13 from the working plan file, in its final form: the decisions settled before approval and the two additions made at approval (placeholder secrets refused, login lockout trade-off) are in the body. `docs/phase-reports/phase-2.md` says what was built.

# Phase 2 plan: Backend API and auth

## Context
Phase 1 is merged (129a17a). The marts exist and carry the approved rules as columns: `window_period` / `is_core_window` (GMV and order counts use core) and `is_outcome_mature` (delivery and review metrics use mature orders only, N = 49, mature through 2018-07-01). `marts.meta_as_of` holds the as-of date, N and the counts. Roles `coreops_dbt`, `coreops_app`, `coreops_chatbot_ro` exist; the API still connects as the owner role.

Phase 2 turns the scaffold API (`/health`, `/health/db` only) into the authenticated read layer every later phase uses: login with JWT, four roles, read endpoints for each mart that apply the window and maturity rules the same way the marts do, an append-only audit log, and tests for all of it.

What exists and gets reused:
- `services/api/src/coreops_api/main.py`: `create_app(settings)` factory, CORS middleware, request-logging middleware. Tests already build the app with their own `Settings`.
- `services/api/src/coreops_api/config.py`: pydantic-settings `Settings`.
- `services/api/src/coreops_api/db.py`: `build_engine`, `get_engine` dependency.
- `packages/core/src/coreops_core/logging.py`: structlog JSON logging.
- `pipelines/src/coreops_pipelines/roles.py`: idempotent roles, schemas and grants (role names are settings so tests use `coreops_test_*`).
- `pipelines/tests/conftest.py`: the test-database and test-role pattern, plus `test_real_roles_untouched`.
- `infra/postgres/init/01-extensions.sql` already creates the `app` schema.

Branch: `phase-2-api-auth` from `main`.

---

## 1. Auth

### Login and tokens
- `POST /v1/auth/login`: OAuth2 password form (`username` = email, `password`), so the Swagger "Authorize" button works. Returns `{access_token, token_type: "bearer", expires_in, role}`.
- `GET /v1/auth/me`: the caller's id, email, role, and the permissions that role has.
- **JWT**: PyJWT, HS256, secret `JWT_SECRET` from `.env` (startup refuses fewer than 32 bytes). Claims: `sub` (user id), `role`, `iat`, `exp`, `jti`, `iss = coreops-api`, `aud = coreops-web`. Decoding pins `algorithms=["HS256"]` and requires every claim, so `alg: none`, a wrong issuer or audience, or a missing claim is rejected.
- **Lifetime: 30 minutes, no refresh token** (recommended; decision 1). On expiry the client logs in again. No logout endpoint: tokens are stateless and the client drops them.
- **Every request re-reads the user** from `app.users` by `sub`. A deactivated user is refused at once, and the role used for the check is the one in the database, not the one in the token (a token whose role no longer matches is refused). This is one indexed lookup per request and gives revocation without a token blocklist.

### Passwords
- argon2id via `argon2-cffi` with its default parameters; the hash string stores the parameters, and `check_needs_rehash` upgrades old hashes at login.
- Unknown email and wrong password give the same 401 and take the same time (an unknown email is verified against a fixed dummy hash).

### Roles and what each can see (decision 2)
Permissions are named, and one map in `coreops_api/auth/permissions.py` says which role has which. Every route declares the permission it needs with a dependency `require(Permission.X)`.

| Permission | What it opens | exec | analyst | support | admin |
|---|---|:-:|:-:|:-:|:-:|
| `meta:read` | as-of date and rules | ✓ | ✓ | ✓ | ✓ |
| `sales:read` | daily sales, sales by category/state | ✓ | ✓ | | ✓ |
| `summary:read` | delivery and review summaries (mature only) | ✓ | ✓ | ✓ | ✓ |
| `sellers:read` | seller list and metrics | ✓ | ✓ | | ✓ |
| `orders:read` | order, order item, delivery records | | ✓ | ✓ | ✓ |
| `reviews:read` | review records, including comment text | | ✓ | ✓ | ✓ |
| `customers:read` | customer records | | ✓ | ✓ | ✓ |
| `catalog:read` | products, calendar | ✓ | ✓ | ✓ | ✓ |
| `audit:read` | audit log | | | | ✓ |
| `users:read` | user list | | | | ✓ |

The idea: exec sees aggregates and sellers, never row-level customer data or free-text comments; support works on orders, deliveries, reviews and customers but not on revenue; analyst sees all marts; admin sees everything plus the audit log. Olist has no names or emails, but review comments are free text and can contain personal details, which is why they sit behind `reviews:read`.

### Demo users
- Table `app.users`: `id uuid`, `email citext unique`, `role` (check constraint on the four values), `password_hash`, `is_active`, `created_at`, `last_login_at`.
- `make seed-users` (`python -m coreops_api.seed_users`) upserts four users, `exec@coreops.example`, `analyst@…`, `support@…`, `admin@…` (`.example` is a reserved TLD), with passwords from `DEMO_EXEC_PASSWORD`, `DEMO_ANALYST_PASSWORD`, `DEMO_SUPPORT_PASSWORD`, `DEMO_ADMIN_PASSWORD` in `.env`. It refuses a blank password or one shorter than 12 characters and never logs a password. Re-running rehashes only when the password changed. `.env.example` gets placeholders.
- There is no endpoint that creates users or changes passwords in Phase 2.

---

## 2. Database roles: the API on `coreops_app`

### Who owns the app tables (decision 3)
Today `coreops_app` owns the `app` schema, so it could `UPDATE` or `DELETE` audit rows or drop tables. Recommended fix: a fourth role, `coreops_migrator`, owns `app` and runs the migrations; the API's runtime role has no DDL at all.

- **Role logic moves to `packages/core`** (`coreops_core/db_roles.py`, plain parameters, no settings class), the same move Phase 1 made for logging. `coreops_pipelines.roles` becomes a thin caller, and the API's setup command calls the same code, so there is one definition of every role and grant.
- **Migrations**: Alembic in `services/api/migrations/`, version table in `app`, run as `coreops_migrator` by `make db-migrate`. Role names come from settings, so the test roles get the same grants. The migrations also issue the table grants below.

### What `coreops_app` can and can't do
| Object | Allowed | Not allowed |
|---|---|---|
| `marts.*` | `SELECT` | anything else |
| `app.users` | `SELECT`; `UPDATE (last_login_at)` (column grant) | `INSERT`, `DELETE`, changing `password_hash`, `role` or `is_active` |
| `app.audit_log` | `INSERT`, `SELECT` | `UPDATE`, `DELETE`, `TRUNCATE` |
| `raw`, `staging`, `intermediate` | nothing (no `USAGE`) | |
| schema `app` | `USAGE` | `CREATE` (no DDL) |
| role settings | `statement_timeout = 15s` | |

- `DATABASE_URL` in compose becomes `coreops_app` with `COREOPS_APP_PASSWORD`. The API container no longer receives the owner password.
- `make access-check` gains `coreops_app` probes (reads a mart; refused on raw, on `UPDATE app.audit_log`, on `CREATE TABLE app.x`, on `UPDATE app.users SET role`).

### docker-compose
A one-shot `setup` service built from the API image runs roles → migrations → seed users, and `api` waits for it (`service_completed_successfully`). Only `setup` gets the owner and migrator passwords. `make up` stays one command, and the CI smoke test (fresh volume) gets working roles and users.

---

## 3. Read endpoints

### Conventions
- Prefix `/v1`. Queries use SQLAlchemy Core `select()` against `Table` objects declared in `coreops_api/marts/tables.py` (explicit columns and types, no reflection, no string-built SQL).
- **Filters** are a Pydantic model per endpoint with `extra="forbid"`, so a mistyped filter is a 422, not a filter silently ignored (that would return wrong numbers). States are checked against the 27 UF codes, enums against their values, IDs against the 32-hex pattern, `date_from <= date_to`.
- **Pagination**: `limit` (default 50, max 500) and `offset`, with `total` from a `count(*)`. At 99k rows offset paging is fine; keyset paging is not needed at this scale.
- **Sorting**: `sort=-purchase_date` style, from a per-endpoint allow-list; the primary key is always the last sort key, so pages are stable.
- **Envelope**:
  ```json
  {
    "data": [ ... ],
    "page": {"limit": 50, "offset": 0, "total": 1234},
    "scope": {"as_of_date": "2018-08-19", "window": "core", "maturity": "mature",
              "outcome_mature_through": "2018-07-01"}
  }
  ```
  `scope` is read from `marts.meta_as_of` on each request (one row), so the API never re-derives the as-of date or N, and every response says which rule it applied.
- Money is returned as decimal strings (`"123.45"`), exact; rates and day counts as numbers.
- A missing mart (marts not built yet) returns 503 `marts_unavailable`, not a 500.

### Endpoints
| Path | Mart | Permission | Filters | Sort |
|---|---|---|---|---|
| `GET /v1/meta/as-of` | `meta_as_of` | `meta:read` | none | |
| `GET /v1/orders` | `fct_orders` | `orders:read` | window, date range, customer_state, order_status, is_late | purchase_date, gmv_brl |
| `GET /v1/orders/{order_id}` | `fct_orders` + `fct_order_items` | `orders:read` | | |
| `GET /v1/order-items` | `fct_order_items` | `orders:read` | window, date range, category, seller_id, seller_state, customer_state | purchase_date, price_brl |
| `GET /v1/deliveries` | `fct_deliveries` | `orders:read` | maturity, window, date range, seller_state, customer_state, route, is_late, has_date_anomaly | purchase_date, delivery_days, days_vs_estimate |
| `GET /v1/deliveries/summary` | `fct_deliveries` | `summary:read` | date range, states, `group_by` (none, customer_state, seller_state, route, month) | |
| `GET /v1/reviews` | `fct_reviews` | `reviews:read` | maturity, window, date range, score, has_comment | purchase_date, review_score |
| `GET /v1/reviews/summary` | `fct_reviews` | `summary:read` | date range, `group_by` (none, customer_state, month) | |
| `GET /v1/customers`, `/{customer_unique_id}` | `dim_customers` | `customers:read` | state, min_core_orders | gmv_brl, recency_days, core_orders |
| `GET /v1/sellers`, `/{seller_id}` | `dim_sellers` | `sellers:read` | state, min_mature_delivered_orders | gmv_brl, late_rate, avg_review_score |
| `GET /v1/products` | `dim_products` | `catalog:read` | category | product_id |
| `GET /v1/dates` | `dim_date` | `catalog:read` | date range, window | date_day |
| `GET /v1/sales/daily` | `fct_daily_sales` | `sales:read` | window, date range, `grain` (day, week, month) | date |
| `GET /v1/sales/by-category-state` | `fct_daily_sales_by_category_state` | `sales:read` | window, date range, category, customer_state, `group_by` | gmv_brl |

`grain=week|month` sums the daily rows and recomputes AOV as Σgmv / Σgmv_orders (never an average of daily averages). The category/state endpoint has no order count, same as the mart.

### The window and maturity rules
The rule lives in one module, `coreops_api/marts/scope.py`, which turns `window` and `maturity` into `WHERE` clauses on the mart's own flag columns. The API never recomputes a flag from dates.

**Records vs metrics.** Rows are facts; metrics are aggregates. Support has to see a recent (immature) review to triage it, so record endpoints can return immature rows. What must never happen is an average or rate computed over them.

1. **Metrics are computed only by summary endpoints, and their filters are fixed:**
   - `/deliveries/summary` and `/reviews/summary` always apply `is_outcome_mature`. There is no parameter to turn it off.
   - Sales endpoints default to `window=core`. `window=all` and the other windows are allowed for sales because the marts keep those rows for reconciliation, and `scope.window` in the response names the window used.
   - A date range that runs past `outcome_mature_through` is clipped for outcome metrics. The response states the effective range (`scope.effective_date_to`) and the number of orders counted (`n`). A range with no mature orders returns `null` metrics with `n = 0`, never 0.
   - Each summary returns `n` next to every rate, so a 100% late rate on 1 order is visible as such.
2. **Record endpoints default to the safe scope:** `window=core` everywhere; `maturity=mature` on `/deliveries` and `/reviews`. A caller has to ask for `maturity=all` (or `not_mature`) explicitly, and every row carries `window_period` and `is_outcome_mature`.
3. **Seller and customer metrics** come straight from `dim_sellers` (mature-only) and `dim_customers` (core-only); the field descriptions in OpenAPI say so.
4. **Tests** (section 6) add immature orders with extreme values (delivery 400 days, score 1) and show the summaries don't move.

What this can't stop: someone exporting immature records with `maturity=all` and averaging them in a spreadsheet. The defaults and per-row flags make that a deliberate choice. Phase 4's text-to-SQL and Phase 5's verifier need their own guard, since they read the marts directly.

---

## 4. Audit log

### What is recorded
Table `app.audit_log`, one row per request to any route except `/health*` (probes every 10 s would drown it) and the OpenAPI/docs pages:

| Column | Notes |
|---|---|
| `id` | bigint identity |
| `occurred_at` | `timestamptz default now()`. Wall-clock time is right here: the as-of date governs business metrics, not when someone called the API |
| `request_id` | uuid, also in the `X-Request-ID` response header and the logs |
| `event` | `api_request`, `login_succeeded`, `login_failed`, `login_rate_limited`, `auth_failed` |
| `user_id`, `user_email`, `role` | null when unauthenticated; email and role copied so the row stays readable if the user changes |
| `method`, `route` | route template (`/v1/orders/{order_id}`), not the raw URL |
| `path_params`, `query_params` | jsonb, the validated values only |
| `status_code`, `duration_ms` | |
| `client_ip`, `user_agent` | user agent truncated to 256 chars |

Never recorded: passwords, tokens, the `Authorization` header, request bodies. A failed login records the submitted email (normalised) so rate limiting and investigations work.

Indexes: `(occurred_at)`, `(user_id, occurred_at)`, `(event, user_email, occurred_at)` for the rate limiter.

### How it is written
A middleware writes the row after the route returns and before the response leaves, in its own short transaction. **If the insert fails, the client gets 503 and no data** (fail closed): no data leaves the API unaudited. Login events are written by the login route itself.

### How it stays append-only
1. `coreops_app` has `INSERT` and `SELECT` only (section 2).
2. The table is owned by `coreops_migrator`, not the runtime role, so the API can't grant itself more.
3. A `BEFORE UPDATE OR DELETE` row trigger and a `BEFORE TRUNCATE` statement trigger raise an exception, which also stops the owner by accident. Removing them would need a migration, which shows up in review.

`GET /v1/admin/audit-log` (admin only): filters user, event, route, date range; newest first; paginated. Reading it is audited too. `GET /v1/admin/users` lists users without hashes. No retention or archiving in Phase 2.

---

## 5. Errors, validation, rate limiting, CORS

- **One error shape**: `{"error": {"code": "not_found", "message": "...", "request_id": "..."}}`. Handlers for `HTTPException`, validation errors (422 with the field list), `UndefinedTable` (503 `marts_unavailable`), other DB errors (503 `database_unavailable`), and anything else (500 with a generic message; the stack trace goes to the log with the request id, never to the client). 401 responses carry `WWW-Authenticate: Bearer`.
- **Codes**: 401 missing, expired or invalid token, or inactive user; 403 role lacks the permission; 404 unknown id; 422 bad input; 429 rate limited; 503 database or marts unavailable.
- **Login rate limiting**, counted from the audit log, so it holds across replicas and needs no extra store: more than 5 failed logins for one email in 15 minutes, or 20 from one client IP, returns 429 with `Retry-After`, even when the password is right. Unknown emails are limited the same way, so the limiter doesn't reveal which emails exist. Client IP is the socket peer; `X-Forwarded-For` is only trusted when `TRUSTED_PROXIES` is set (Phase 7, behind Azure's ingress).
- **CORS**: exact origins from `CORS_ORIGINS` (startup refuses `*`), methods `GET` and `POST`, headers `Authorization` and `Content-Type`, `allow_credentials=false` (bearer header, no cookies), expose `X-Request-ID`.
- **Small security headers**: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on `/v1/*`.
- **Request id** middleware: generates (or accepts a valid incoming) `X-Request-ID` and binds it into structlog context.

- **Placeholder secrets are refused.** API startup and `seed-users` refuse to run when any secret (`JWT_SECRET`, `COREOPS_APP_PASSWORD`, `COREOPS_MIGRATOR_PASSWORD`, the other role passwords they use, each `DEMO_*_PASSWORD`) equals its `.env.example` placeholder, unless `ALLOW_PLACEHOLDER_SECRETS=true`. The error names the variable and never prints the value. Only CI sets the flag (the compose smoke test runs on `.env.example`). The placeholders live in one module, and a test checks they match `.env.example`. Tests cover both cases: refused without the flag, allowed with it.
- **Lockout trade-off (documented in `docs/plans/phase-2.md` and `docs/learning/phase-2.md`).** The per-email limit means anyone who knows an email can lock it out for the 15-minute window by failing logins on purpose. That is accepted: it slows password guessing on one account, and the lockout expires on its own. The per-IP limit softens it, because one client can't fail logins across many emails at once. It doesn't stop a distributed attacker. Phase 7 options: CAPTCHA after N failures, or an admin unlock.

New settings (all in `.env.example`): `ALLOW_PLACEHOLDER_SECRETS=false`, `JWT_SECRET`, `JWT_ACCESS_TTL_MINUTES=30`, `COREOPS_MIGRATOR_PASSWORD`, the four `DEMO_*_PASSWORD`, `LOGIN_MAX_FAILURES_PER_EMAIL=5`, `LOGIN_MAX_FAILURES_PER_IP=20`, `LOGIN_WINDOW_MINUTES=15`, `API_DOCS_ENABLED=true`, `TRUSTED_PROXIES=`.

---

## 6. Tests

### Layout
- **Unit, no DB**: hashing, JWT (expired, bad signature, `alg: none`, wrong `iss`/`aud`, missing claims, tampered role), the permission map, filter and sort parsing, the scope module, the error shape.
- **DB tests**, same pattern as Phase 1: database `<name>_api_test` recreated per session; roles `coreops_test_app` and `coreops_test_migrator` (plus the existing test roles); the real roles are checked untouched at the end. The shared helpers in `pipelines/tests/conftest.py` move to one place both test suites import, instead of being copied.
- **Mart data in the DB tests**: the test creates the mart tables from the declared `Table` objects and inserts small, hand-built rows aimed at the edge cases: each window, both sides of the maturity cut, immature orders with extreme outcomes, a seller with one order, an order with two categories.
- **Contract test against real dbt output**: the declared tables could drift from what dbt builds, so the CI pipeline job, right after `dbt build` on the fixtures, runs `pytest -m contract`. It checks every declared column and type against `information_schema` and calls every endpoint once as the real `coreops_app` role.

### What is covered
- **Auth failures**: no token, malformed header, expired, wrong signature, `alg: none`, wrong audience, deactivated user, role changed after the token was issued, wrong password, unknown email (same response).
- **Every role restriction**: the test builds the list of routes from the app itself and checks each against each of the four roles. A route missing from the matrix fails the test, and so does any route other than `/health*`, login and docs without a `require(...)` dependency, so a new endpoint can't ship unprotected by accident.
- **Flag handling**: default `window=core` excludes launch and tail rows; `maturity=mature` is the default on deliveries and reviews; summaries ignore immature extreme rows; a range past the cut is clipped and says so; an all-immature range gives `null` and `n = 0`; `scope` matches `meta_as_of`.
- **Audit**: one row per request with the right user, role, route and status; failed and rate-limited logins recorded; no token or password appears in any column; `coreops_test_app` gets "permission denied" on `UPDATE`, `DELETE`, `TRUNCATE`; the trigger stops the owner; a failing audit insert gives 503 and no data.
- **Rate limiting**: the 6th failure gets 429 even with the right password; another email is unaffected; the window expires.
- **Role privileges**: the `coreops_app` table in section 2, probed both ways.

### CI
- `Python (ruff, mypy, pytest)` already has Postgres and `TEST_DATABASE_URL`, so the unit and DB tests run there with no workflow change.
- `Data pipeline (loader, dbt build)` gets the contract step after `dbt build`, plus migrate and seed for the `app` tables.
- `docker-compose smoke test` additionally logs in as each demo user (`.env.example` placeholders), checks `/v1/auth/me` returns that role, and checks a request without a token returns 401.
- Check names don't change, so `infra/github/branch-protection.json` stays as is.

---

## 7. OpenAPI and the typed client
- FastAPI generates the spec. Every route gets a tag, summary, response model and its error responses (401/403/422/429/503); the security scheme is OAuth2 password bearer, so Swagger "Authorize" logs in. Field descriptions say which rule a metric follows ("mature orders only").
- `make openapi` writes `docs/api/openapi.json`; CI fails if the committed file differs from the generated one, so the spec is always current.
- `/docs` and `/openapi.json` are served when `API_DOCS_ENABLED=true` (the local default).
- **Typed web client in Phase 3** (recommended; decision 4). Phase 2 has no web changes. Phase 3 generates TypeScript types from the committed spec (`openapi-typescript` plus a small fetch wrapper) when it has pages to use them.

---

## Commit sequence (branch `phase-2-api-auth`)
1. Copy this plan to `docs/plans/phase-2.md`; new settings and `.env.example`; dependencies (PyJWT, argon2-cffi, alembic)
2. Role logic moved to `packages/core`; `coreops_migrator`; `coreops_app` tightened; shared DB test helpers; role tests
3. Alembic, migrations for `app.users` and `app.audit_log` (grants, triggers, indexes); `make db-migrate`, `make seed-users`; tests
4. Auth: hashing, JWT, login, `/auth/me`, permission map, rate limiter; tests
5. Request id, audit middleware, error handlers, CORS and security headers; tests
6. Mart tables, scope module, envelope; meta, orders, order items; tests
7. Deliveries, reviews (records and summaries), customers, sellers, products, dates, sales; flag tests
8. Admin audit log and users; the route-by-role matrix test
9. Compose `setup` service and `DATABASE_URL` switch; CI contract step and smoke logins; `make openapi` and its drift check; `make access-check` app probes
10. Real-data check, `docs/architecture.md` update, `docs/learning/phase-2.md`, `docs/phase-reports/phase-2.md` → **STOP**

## Verification
- `uv run pytest -q` with `TEST_DATABASE_URL`, and again without `.env`; counts in the report. ruff, mypy, `pnpm test` unchanged.
- `make up` from a fresh volume: setup runs, the API starts as `coreops_app`, demo users log in.
- `make access-check`: chatbot and app probes as expected.
- **Real-data cross-check against the Phase 1 DQ report**, run through the API as `analyst`:
  - Σ `gmv_brl` over `/v1/sales/daily?window=core` = BRL 13,312,577.43
  - `/v1/deliveries/summary` late rate 7.07% and average delivery 13.16 days (the mature figures), not 6.85% / 12.63
  - `/v1/meta/as-of` = 2018-08-19, N = 49, mature through 2018-07-01
- Each role's token against one endpoint it may and one it may not use (status codes in the report).
- One audit row per call above, shown with `psql`; an `UPDATE` on it as `coreops_app` refused.
- CI green on the PR with all five checks.

---

## 8. Decisions (settled with Rohit, 2026-11-13)
1. **Tokens**: 30-minute access token, no refresh token.
2. **Role matrix** as in section 1: exec sees aggregates and sellers only; support has no revenue or seller metrics; analyst sees all marts; admin adds the audit log and users.
3. **`coreops_migrator` + Alembic** own the `app` schema; `coreops_app` has no DDL.
4. **Typed web client in Phase 3**; Phase 2 commits the OpenAPI spec with a CI drift check.

5. **Demo emails** `<role>@coreops.example`.
6. **Money as decimal strings.**
7. **Placeholder secrets refused** unless `ALLOW_PLACEHOLDER_SECRETS=true` (CI only), with tests (section 5).
8. **Login lockout trade-off** documented (section 5).

Run: commit 1 copies this plan to `docs/plans/phase-2.md`; build through commit 10, then stop.

## Risks
- **Browser token storage is a Phase 3 question.** Bearer tokens in browser JS are exposed to XSS. The likely Phase 3 answer is a Next.js server route that keeps the token in an httpOnly cookie and calls the API server-side, which needs no API change. If Phase 3 instead wants the API to set cookies, CORS credentials and CSRF protection come back.
- **Fail-closed auditing** means a database hiccup turns into 503s for data requests. That is the intended trade.
- **Declared mart tables can drift from dbt.** The contract test in the pipeline job catches it; without that job running, it wouldn't.
- **Rate limiting counts from the audit log**, so a flood of failed logins also writes rows. Fine at this scale; noted for Phase 7.
- **Records can still be averaged by hand** (section 3). The defaults and per-row flags make that deliberate; the chatbot and agents need their own guard in Phases 4 and 5.
- Moving role logic into `packages/core` touches Phase 1 code; `make db-roles` and the Phase 1 role tests must stay green.
