# Phase 2, explained: the API and auth

## The short version
Phase 1 built the marts: the tables every number in CoreOps comes from. Phase 2 puts a locked door in front of them. A user logs in, gets a token, and every request after that is checked twice: is this person who they claim to be (authentication), and is their role allowed this data (authorisation). Then the API reads the marts, applies the same window and maturity rules the marts were built with, writes one line in an audit log, and answers.

The path of one request: client → request id → token check → user re-read from the database → permission check → query the marts → audit row → JSON.

## The pieces, in the order a request meets them

### 1. Who the API connects as (`coreops_core/db_roles.py`)
In Phase 1 the API still used the database's owner account, which can do anything. Now it connects as **`coreops_app`**, which can:
- read the marts,
- read the users table and change one column of it, `last_login_at`,
- add rows to the audit log and read them.

That's all. It can't create or drop tables, can't edit or delete audit rows, and can't touch the raw data. A fourth role, **`coreops_migrator`**, owns the `app` schema and changes its structure through migrations. **Why split them:** if someone found a bug that let them run any SQL as the API, the damage stops at what `coreops_app` is allowed to do. `make access-check` proves each of those limits against the real database.

The role definitions moved from the pipelines package to `packages/core`, so `make db-roles` and the API's setup command apply exactly the same grants.

### 2. Migrations and setup (`migrations/`, `setup.py`)
Database tables for the app (users, audit log) are created by **Alembic migrations**: numbered scripts that move the schema from one version to the next, and record which version the database is at. Running them twice is safe.

`coreops_api.setup` does three idempotent steps: roles, migrations, demo users. In docker-compose it runs as a one-shot `setup` container, and the API only starts after it succeeds. It is the only container that ever sees the owner and migrator passwords.

**Placeholder secrets.** `.env.example` ships values like `change-me-app` so a fresh clone can start. The API and the setup command refuse to run if any secret still has its placeholder value, unless `ALLOW_PLACEHOLDER_SECRETS=true`, which only CI sets (its smoke test runs on `.env.example` as it is). The error names the variable and never prints the value. This includes the database owner's password, which has a catch: Postgres only reads `POSTGRES_PASSWORD` when the data volume is first created. Changing it on an existing database therefore takes two steps, a new value in `.env` and an `ALTER ROLE` to match.

### 3. Passwords (`auth/passwords.py`)
Passwords are stored as **argon2id hashes**, a slow, memory-hard function built to make guessing expensive. The hash string carries its own settings, so they can be strengthened later. When someone logs in with an email that doesn't exist, the code still checks the password against a dummy hash, so a wrong email and a wrong password take the same time and give the same message. Otherwise an attacker could time the response to find out which emails are real.

### 4. Tokens (`auth/tokens.py`)
A successful login returns a **JWT**: a small signed JSON document saying "user X, role Y, valid until Z". The server signs it with a secret (HS256), so nobody can change the role inside without breaking the signature. The decoder pins the algorithm, so a token claiming `alg: none` (no signature) is refused, and it requires every claim, including issuer and audience.

Tokens last 30 minutes and there is no refresh token: you log in again. On every request the API also **re-reads the user from the database**. If an admin deactivates someone, or changes their role, their existing token stops working on the next request. That costs one indexed lookup per request and avoids needing a token blocklist.

### 5. Roles and permissions (`auth/permissions.py`, `auth/deps.py`)
Routes don't check roles directly. Each route declares the **permission** it needs, such as `orders:read`, and one map says which role has which permission:
- **exec**: sales, seller metrics and summaries, but no row-level customer data or review text
- **support**: order, delivery, review and customer records, but no revenue
- **analyst**: every mart
- **admin**: everything plus the audit log and user list

A test reads the app's own route table and checks every route against every role. It also fails if a new route has no permission at all, so an unprotected endpoint can't slip in by accident.

### 6. The rules on the data (`marts/scope.py`)
This is the part that matters most for honest numbers. Phase 1 decided:
- GMV and order counts use the **core window** (2017-01-01 to the as-of date).
- Delivery and review metrics use **mature orders only**: orders old enough (49+ days) that their deliveries and reviews have had time to arrive.

The API keeps those rules in one module, and it filters on the flag columns the marts already carry instead of recomputing anything from dates. Two kinds of endpoint treat them differently:
- **Records** (individual orders, deliveries, reviews) default to the safe scope, but a caller may explicitly ask for immature rows. Support needs to see last week's angry review, even though it can't be counted in an average yet. Every row says whether it is mature.
- **Summaries** (late rate, average delivery days, average score) always use mature orders, and no parameter can switch that off. If you ask for a range that runs past the cut, the answer tells you the range it actually counted. If nothing in your range is mature, you get `null` with n = 0, never a misleading 0.

Every response includes a `scope` block (as-of date, N, which window, which maturity), read from `marts.meta_as_of`. The real-data check reproduces Phase 1's numbers exactly through the API: core GMV of BRL 13,312,577.43, and a mature late rate of 7.07% (not the 6.85% you'd get by including immature orders).

### 7. The audit log (`request_context.py`, migration `0001`)
Every request, except health checks and docs, gets one row in `app.audit_log`: who, which role, which route (as a template like `/v1/orders/{order_id}`, not the raw URL), the query parameters, the status code, the time taken, the client IP. Passwords, tokens and request bodies are never stored.

The row is written before the response leaves. **If writing it fails, the client gets a 503 and none of the data.** The rule is: no data leaves without a record of who took it.

It stays append-only three ways: the API role has no UPDATE or DELETE permission, the table belongs to a different role, and a database trigger refuses UPDATE, DELETE and TRUNCATE even for that owner.

### 8. Login rate limiting (`auth/rate_limit.py`)
After 5 failed logins for one email within 15 minutes, or 20 from one IP address, login returns 429 with a `Retry-After` header, even when the password is right. The limiter counts failed-login rows **in the audit log**, so it needs no extra storage and works across several API copies.

**The trade-off (accepted at plan approval).** Anyone who knows your email can lock you out for 15 minutes by typing wrong passwords on purpose. That's the price of making password guessing on one account slow. The lockout ends on its own, and attempts made while locked don't extend it. The per-IP limit softens it, because one machine can't spray failures across many accounts. It does not stop a distributed attacker using many IPs. Later options are a CAPTCHA after a few failures, or an admin unlock button.

### 9. A row cap instead of paging, for chart data
List endpoints (orders, reviews, ...) are paged. Sales series and summaries are not: they feed charts, and a chart drawn from page 1 of 2 shows wrong totals without anyone noticing. So these endpoints return everything, up to **1,000 rows**. Above that they answer 422 `too_many_rows`, saying how many rows the query would return and asking for a narrower filter. On the real data only one query goes over: sales by category × month for the whole window (1,245 rows). One year of it (715 rows) is fine.

### 10. Errors, validation, CORS
- Every error has the same shape: `{"error": {"code", "message", "request_id"}}`. The request id is also in the logs, so a user's error report can be traced. Stack traces never reach the client.
- Query parameters are validated strictly: a misspelt filter (`windw=all`) is a 422 error. **Why:** a silently ignored filter returns the wrong numbers, and nobody notices.
- CORS allows only the exact web origin, with no cookies.

### 11. The contract test and the OpenAPI spec
The API describes the mart tables column by column in code. If someone changes a dbt model, that description could silently drift. So CI, right after building the marts with dbt, runs a **contract test**: it compares every declared column and type with what Postgres actually has, then calls every endpoint as the real `coreops_app` role. Locally it passed against the full Olist data.

FastAPI generates an OpenAPI spec from the code. It is committed at `docs/api/openapi.json`, and CI fails if it's out of date. Phase 3 will generate TypeScript types from it for the web app.

## How the pieces connect
- dbt builds `marts` (Phase 1) → the API reads them as `coreops_app`, with the rules from `meta_as_of`.
- `setup` creates roles → runs migrations as `coreops_migrator` → seeds demo users. The API waits for it.
- Login writes audit rows → the rate limiter reads them back.
- The permission map → the role-matrix test → the OpenAPI spec → Phase 3's typed client.
- The same `scope` rules will apply in Phase 4: the chatbot's SQL tool reads the marts directly, so it will need its own guard against averaging immature orders.

## Points for an interview
1. **Least privilege, proven.** The API's database user can read marts and append audit rows, nothing else. It can't change its own audit trail, because a different role owns the table and a trigger blocks edits. `make access-check` shows each refusal against the real database.
2. **Revocation without a blocklist.** Tokens are short-lived, and the API re-reads the user on every request, so deactivating a user or changing their role takes effect on their next click.
3. **Records versus metrics.** Recent orders are real and support needs them, but averaging them biases late rates downward (6.85% vs 7.07% on this data). The API lets you see immature rows if you ask, but every summary is locked to mature orders and tells you exactly what range it counted.
4. **Fail closed, and test the guarantees.** If the audit write fails, no data is returned. A test walks the route table so no endpoint can ship without a permission, and a contract test catches drift between the code and dbt's tables.
