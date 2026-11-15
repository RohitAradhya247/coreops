> Copied on 2026-11-15 from the working plan file, in its final form: the decisions settled before approval, the four changes made at approval and the custom-server decision (2026-11-15) are in the body. `docs/phase-reports/phase-3.md` says what was built.

# Phase 3 plan: Dashboards

## Context
Phase 2 is merged (`03fccda`). The API serves every mart behind a 30-minute HS256 JWT (no refresh token), four roles, an append-only audit log, a 1,000-row cap on unpaged results (422 `too_many_rows`), and a committed OpenAPI spec (`docs/api/openapi.json`, CI drift check). The web app is still the Phase 0 scaffold: Next.js 16.4.6 (App Router, `cacheComponents: true`), Tailwind 4, shadcn (base-nova), one page whose browser JavaScript calls `/health` directly via `NEXT_PUBLIC_API_URL`.

Phase 3 builds the four dashboards and login. The browser never holds the API token: a Next.js server layer keeps it in an httpOnly cookie and makes every API call server-side. Every number on screen carries its n and its source, and can be traced to a mart query.

Note: this repo's Next.js 16 differs from older versions (`apps/web/AGENTS.md`). Middleware is now `proxy.ts` (Node runtime by default); the docs in `node_modules/next/dist/docs/` are read before each piece is written.

What exists and gets reused:
- `apps/web/src/lib/api.ts` (`fetchApiHealth` with an injectable `fetch`): the pattern for the new client; it moves server-side.
- `apps/web/src/components/ui/{button,card}.tsx`, `src/lib/utils.ts` (`cn`), `globals.css` tokens.
- Vitest + Testing Library setup (`vitest.config.ts`, `vitest.setup.ts`).
- API: `ErrorResponse {error: {code, message, details, request_id}}`, `Scope` on every listing, `MetaAsOf`, `MeResponse.permissions`, `TRUSTED_PROXIES` + `client_ip()` in `services/api/src/coreops_api/request_context.py`.
- CI: the `pipeline` job's fixture load and `dbt build` steps, and the `compose-smoke` job's stack start.

Branch: `phase-3-dashboards` from `main`.

## Decisions settled with Rohit (2026-11-14)
1. **Filters**: no API change. Each page shows only the filters its endpoints honour; each chart says which filters it applied.
2. **E2E tests** run as a new, sixth CI check; `infra/github/branch-protection.json` gets it.
3. **Money** shows as `BRL 13,312,577.43`, matching the reports.
4. **Light theme only** in Phase 3; dark mode can come in Phase 7.
5. At approval: browser-supplied `X-Forwarded-For` is never forwarded (section 1); compact money on chart axes only (section 5); chart colours only from the token module (section 8); branch cut from a freshly pulled `main`.
6. 2026-11-15: Next 16 can't give a trustworthy client address, so a small custom server (`server.mjs`) strips every client-address header and sets `X-Forwarded-For` to exactly one address (section 1).

---

## 1. Auth in the browser

### Shape
- The browser talks only to the Next.js server. Pages are Server Components that call the API with the token read from the cookie; charts are Client Components that receive plain data as props. No route handler proxies the API for the browser, and nothing returns the token to the client.
- Server-only modules (`import "server-only"`): `src/server/session.ts` (cookie read/write), `src/server/api.ts` (typed client with the token attached), `src/server/auth.ts` (`getSession()`, `requirePermission()`).
- The API base URL becomes server-only `API_INTERNAL_URL` (`http://api:8000` in compose). `NEXT_PUBLIC_API_URL` and the browser `/health` badge are removed, so the CSP can say `connect-src 'self'`.

### Login and logout
- `/login` is a form posting to a **Server Action** (`login`). It calls `POST /v1/auth/login`, sets the cookie, and redirects to `next` (or the first page the role can open).
- `next` is accepted only if it is a known app path starting with a single `/` (no `//`, no scheme), so login can't become an open redirect.
- Messages: 401 → "Email or password is incorrect."; 429 → "Too many failed sign-ins. Try again in N minutes." (from `Retry-After`); 503/network → "CoreOps can't reach the data service. Try again shortly."
- **Logout** is a Server Action (form button in the header): deletes the cookie, redirects to `/login?reason=signed_out`. The API has no logout or revocation (tokens are stateless), so a token copied before logout stays valid until its `exp`; the httpOnly cookie is what keeps it from being copied.

### Cookie
| Setting | Value | Why |
|---|---|---|
| Name | `__Host-coreops_session` (prod); `coreops_session` when `SESSION_COOKIE_SECURE=false` | `__Host-` forces Secure, Path=/ and no Domain |
| Value | the API's JWT as issued | The API verifies it on every call; the web needs no JWT secret |
| `HttpOnly` | yes | Browser JS never sees it |
| `Secure` | yes, unless `SESSION_COOKIE_SECURE=false` (local http only; startup refuses `false` when `NODE_ENV=production` and the site URL is https) | |
| `SameSite` | `Lax` | Shared links still arrive signed in; cross-site POSTs carry no cookie |
| `Path` | `/` | |
| `Max-Age` | token `expires_in` + 12 h | The expired token stays readable so the app can say "your session ended" rather than show a bare sign-in page; it is useless to the API after `exp` |

### CSRF
- The only state-changing requests are the `login` and `logout` Server Actions. Next.js accepts Server Actions only as POST and compares `Origin` with `Host`, rejecting mismatches; `SameSite=Lax` stops the cookie riding on cross-site POSTs. `serverActions.allowedOrigins` stays empty (Phase 7 adds the Azure host if the ingress rewrites `Host`).
- Data pages are GET-only and change nothing.
- An E2E test posts the logout action with a foreign `Origin` and expects it refused.

### Session expiry (30 minutes) and what the user sees
- `proxy.ts` (optimistic check only, as the Next docs advise): no cookie on an app page → redirect to `/login?next=<path+query>`. Cookie present but its `exp` claim (decoded, not verified) is past → clear it and redirect to `/login?reason=expired&next=<path+query>`.
- The authoritative check is the API: any 401 during a render (expired, tampered, deactivated user, role changed) → the server clears the cookie and redirects the same way.
- The login page for `reason=expired` says: "Your session ended after 30 minutes. Sign in again to return to the same view." Because `next` carries the full query string, the user lands back on the same filters.
- In the header, a small client component receives only `expiresAt` (not the token) and shows "Session ends at 14:32". Two minutes before, it announces a polite warning (`aria-live`); at expiry it navigates to `/login?reason=expired&next=…`. No refresh token, as approved in Phase 2.

### Who the user is
- `getSession()` calls `GET /v1/auth/me` once per request (React `cache()`), giving role and permissions from the database, so a role change takes effect on the next page load. One extra audited API call per page view.

### Login rate limit through the web server
- Every login now reaches the API from the web container, so the API's per-IP limit (20 failures / 15 min) would count all users as one IP. Fix without an API change: compose gives `web` a fixed address on a named network, the API's `TRUSTED_PROXIES` is set to it, and the login action sends the client address in `X-Forwarded-For`.
- **Never forward a browser-supplied `X-Forwarded-For`.** The web server sends only an address it observed itself (the socket peer) or one taken from a proxy it trusts (a `WEB_TRUSTED_PROXIES` list, empty locally; Phase 7 sets Azure's ingress).
- **Why a custom server (settled with Rohit, 2026-11-15).** Next 16 can't give app code a trustworthy address: `base-server.js` sets `x-forwarded-for` from the socket only when the request has none (`??=`), so a browser-sent header passes through unchanged, and `NextRequest` no longer has `ip`. So a small custom server rewrites the request before Next sees it:
  - `apps/web/server.mjs` stays small: it creates the Next request handler (`next({ dev })`), an HTTP server, and calls the address module on each request.
  - `apps/web/src/server/client-address.mjs` (plain ESM, so `server.mjs` can import it without a build step) holds the logic and has its own unit tests:
    - The socket peer is normalised: IPv4-mapped IPv6 (`::ffff:203.0.113.5`) becomes IPv4; zone ids and brackets are removed.
    - If the peer isn't in `WEB_TRUSTED_PROXIES`, the client is the peer and any incoming chain is ignored.
    - If the peer is trusted, walk `X-Forwarded-For` from the right and take the first address that isn't trusted; an unparseable hop stops the walk and the last trusted hop is used.
  - Every client-address header is deleted before Next sees the request: `X-Forwarded-For`, `X-Real-IP`, `Forwarded`, `True-Client-IP`, `CF-Connecting-IP`, `X-Client-IP`, `X-Cluster-Client-IP`, `Fastly-Client-IP`, `X-Original-Forwarded-For`, `X-Forwarded`, `Forwarded-For`. Then `X-Forwarded-For` is set to exactly one address, so nothing downstream can read a forged value from any header.
  - `SIGTERM` and `SIGINT` close the server (stop accepting, let in-flight requests finish, 10 s cap), then exit 0, so `docker stop` is clean.
  - Production behaviour matches `next start`: same `hostname`/`port` env (`HOSTNAME`, `PORT`), the standalone output's settings (the standalone `server.js` is replaced by ours, which loads `.next/required-server-files.json` config the same way), and `NODE_ENV=production`. The dev compose target runs `node server.mjs` with `dev: true`.
  - Unit tests: no `X-Forwarded-For`; a forged one; a trusted proxy chain; an untrusted proxy; IPv6; IPv4-mapped; every stripped header gone; exactly one address set.
- **Phase 7 (added to CLAUDE.md open decisions):** `WEB_TRUSTED_PROXIES` must be set to Azure's ingress, and the web app must only be reachable through that ingress.
- **Local caveat (recorded in the report):** through Docker Desktop all browsers on the host arrive from the Docker gateway, so they share one address; per-IP limits only mean something from Phase 7.
- Tests: the audit row records the address the web server forwarded, not the web container's; a forged `X-Forwarded-For` sent by the browser is not passed to the API (unit tests on the address module and an E2E check against the audit log).

## 2. Typed client from the OpenAPI spec
- `openapi-typescript` generates `apps/web/src/lib/api/schema.d.ts` from `../../docs/api/openapi.json` (`pnpm gen:api`). The generated file is committed, so the web Docker build (context `apps/web`) doesn't need the spec.
- `openapi-fetch` (same author, ~6 kB, no runtime codegen) wraps it: paths, query parameters and response bodies are typed, so a renamed field or parameter is a compile error.
- `src/server/api.ts` adds the base URL, the bearer header from the cookie, `cache: "no-store"`, a 20 s timeout (the API's statement timeout is 15 s), forwards `X-Request-ID` into logs, and maps errors to one `ApiFailure` type (`unauthorized`, `forbidden`, `too_many_rows`, `validation`, `marts_unavailable`, `unavailable`, `unknown`), keeping `request_id`.
- **How CI catches drift**, as a chain: the Python job already fails if the API differs from `openapi.json`; the web job now runs `pnpm gen:api && git diff --exit-code src/lib/api/schema.d.ts` (spec changed, types not regenerated), then `pnpm typecheck` (web code no longer matches the types). A Vitest test also checks every endpoint in the chart registry (section 6) exists in the spec.
- Types are compile-time only; no runtime schema validation. The API is ours and contract-tested; noted as a trade-off.

## 3. Pages, roles and 403

| Page | Path | Endpoints | Permission | exec | analyst | support | admin |
|---|---|---|---|:-:|:-:|:-:|:-:|
| Sign in | `/login` | `/v1/auth/login` | none | ✓ | ✓ | ✓ | ✓ |
| Sales overview | `/sales` | `/v1/sales/daily`, `/v1/sales/by-category-state` | `sales:read` | ✓ | ✓ | | ✓ |
| Delivery performance | `/delivery` | `/v1/deliveries/summary` | `summary:read` | ✓ | ✓ | ✓ | ✓ |
| Customer satisfaction | `/satisfaction` | `/v1/reviews/summary` | `summary:read` | ✓ | ✓ | ✓ | ✓ |
| Seller performance | `/sellers` | `/v1/sellers` | `sellers:read` | ✓ | ✓ | | ✓ |

All pages also call `/v1/meta/as-of` (`meta:read`, every role) and `/v1/auth/me`.

- **One page registry** (`src/lib/pages.ts`): path, title, required permission. Navigation, the post-login landing page and the page guard all read it, so they can't disagree.
- **Navigation** lists only pages whose permission is in `me.permissions`. `/` redirects to the first one.
- **403**: each page calls `requirePermission(p)` before any Suspense boundary. Missing permission → `forbidden()` (Next's `authInterrupts`, experimental flag), which returns a real HTTP 403 and renders `forbidden.tsx`: "Your role (support) can't open Sales overview. You can open: Delivery performance, Customer satisfaction." with links. If the API itself answers 403 inside a chart (permissions drifted), that chart shows the same message rather than failing the page.
- **`cacheComponents` and `partialPrefetching` are turned off.** Every page is per-user and dynamic, the CSP nonce needs dynamic rendering, and `forbidden()` only returns 403 when it runs before streaming starts. Static shells buy nothing here.

### Charts per page
Each page: header with title and the data clock (section 5), filter bar, a row of headline figures, then charts. Every chart can switch to a data table.

- **Sales overview**: GMV, orders, AOV, items (headline); GMV over time (grain day/week/month); GMV by category (top 15 + "other"); GMV by customer state; category × month heatmap for the top 10 categories. With a state or category filter set, the time series and headline figures come from `/v1/sales/by-category-state?group_by=month` instead, and orders and AOV show "Not available with a state or category filter: the category/state mart has no order count."
- **Delivery performance**: late rate, average / median / p90 delivery days, days vs estimate (headline, each with n); late rate by month; late rate and average days by customer state; by seller state; worst routes table (`group_by=route`, only routes with n ≥ 30, sortable).
- **Customer satisfaction**: average score, share of 1–2 stars, share of 5 stars, answer lag (headline, with n); score distribution (`score_counts`); average score by month; by customer state.
- **Seller performance**: sellers table (sort by GMV, late rate or review score; seller-state filter; minimum mature delivered orders, default 30; 50 per page, paged in the URL); late rate vs review score scatter for the top 500 sellers by GMV meeting the minimum, sized by GMV. The page says that seller metrics cover the whole core window (from `dim_sellers`), so the date filter doesn't apply.

## 4. Filters in the URL
- One typed filter model per page, parsed on the server from `searchParams` (`src/lib/filters.ts`), serialised back the same way. Unknown keys are dropped; an invalid value (bad date, `from > to`, unknown state or category) falls back to the default and the filter bar shows "Ignored an invalid filter: state=XX".

| Page | URL keys | Applies to |
|---|---|---|
| Sales | `from`, `to`, `state` (customer), `category`, `grain` | every chart |
| Delivery | `from`, `to`, `state` (customer), `seller_state` | every chart |
| Satisfaction | `from`, `to`, `state` (customer) | every chart |
| Sellers | `seller_state`, `min_orders`, `sort`, `page` | table and scatter |

- **Dates** are order purchase dates, bounded to the core window from `/v1/meta/as-of` and defaulting to all of it. Presets: whole core window, 2017, 2018 to date, last 90 days to the as-of date, plus two native date inputs. The dashboards always use `window=core`; the launch and tail windows stay in the API for reconciliation and aren't offered here.
- **State** is labelled "Customer state" or "Seller state", never just "State". Options are the 27 UF codes with names. **Category** options come from `/v1/sales/by-category-state?group_by=category` (English names; sales page only).
- The filter bar is a plain `<form method="get">`, so it works with the keyboard and without JavaScript; a small client enhancement submits on change. One parsed filter object feeds every chart on the page, and each chart's footer lists "Filters applied: …".
- Nav links carry over the filters the target page accepts (`from`, `to`, customer `state`), so moving from Sales to Delivery keeps the period.

## 5. Data rules on screen
- **Data clock** on every page, from `/v1/meta/as-of`: "Data as of 19 Aug 2018. Delivery and review figures count orders placed up to 1 Jul 2018 (49-day maturity)." Wording is final at build; the figures are never hard-coded.
- **Clipping**: when a delivery or review response's `scope.effective_date_to` is earlier than the requested `to`, the chart says "Counted to 1 Jul 2018: later orders haven't had time to be delivered and reviewed."
- **Every rate shows its n**: headline figures read "7.07% late · n = 88,xxx delivered orders"; tooltips and table rows carry n; groups with n < 30 are drawn hatched and labelled "small sample" (threshold is one constant, documented). `null` from the API shows as "No data (n = 0)", never 0.
- **Money**: decimal strings are never parsed into floats for display. `src/lib/format/money.ts` converts `"123.45"` to integer cents (`BigInt`) for exact sums (headline totals add monthly rows), and formats as `BRL 13,312,577.43`. Headline figures, tooltips and tables are exact; chart axes use a compact form (`BRL 13.3M`). Charts use `Number()` only for geometry; labels and tooltips use the exact strings. AOV comes from the API (Σgmv ÷ Σgmv_orders), never averaged in the browser.
- **Row cap**: the only grouping over 1,000 rows on the real data is `category_month` (1,245). The heatmap requests one calendar year per call (2017: 715 rows, 2018: 530) and joins them; month-keyed rows never overlap across years, so joining is exact. For any other month-keyed grouping that returns `too_many_rows`, the chart splits the range in halves and retries (at most three levels). Groupings without a month key aren't split; they show the narrowing message in section 7.
- **What the web computes**: only sums of additive fields (GMV, items, freight, orders), top-N selection and "other" buckets. Every rate, average and percentile comes from the API. The traceability doc lists each computation.

## 6. Traceability
- **Chart registry** `apps/web/src/lib/trace/charts.json`: one entry per chart with id, page, title, endpoint, how filters map to query parameters, fixed parameters, mart and columns, the web-side computation (if any), and the equivalent SQL against the mart.
- Charts read their endpoint and fixed parameters from the registry, so the code and the doc can't diverge.
- **On screen**: each chart has a "Source" disclosure showing the endpoint with the exact query string it called (no token), the mart, the SQL, and the response's `scope`.
- **In the repo**: `pnpm trace:docs` renders `docs/dashboards/traceability.md` from the registry; CI fails if it is stale.
- **Proof**: `make trace-check` (Python, `pipelines` package) runs each entry's SQL on the marts as the read-only role with the default filters and compares the numbers with the API's answer for the same chart. Run on the real marts for the report and on the fixture marts in the E2E job.

## 7. Error, loading and empty states
- **Loading**: each chart sits in its own Suspense boundary with a skeleton the same size as the chart (`aria-busy`, no layout shift), so one slow query doesn't hold the page.
- **Errors** (per chart, via `ApiFailure`):

| Case | What the user sees |
|---|---|
| 401 | Redirect to `/login?reason=expired&next=…` |
| 403 | "Your role can't see this chart." |
| 422 `too_many_rows` | "This view has more rows than one chart can show (API: 1,245 rows, limit 1,000)." with buttons for each half of the current date range, plus a single-year link |
| 422 other | "The filters couldn't be applied." with a "Reset filters" link |
| 503 `marts_unavailable` | "The data hasn't been loaded yet. Load the data (make data-load, then make dbt-build) and reload." |
| 503 / timeout / network | "CoreOps can't reach the data service." with Retry; the `request_id` is shown for support |

- `error.tsx` per page segment catches anything unexpected without losing the header and navigation. `not-found.tsx` and `forbidden.tsx` share the layout.
- **Empty**: n = 0 or no rows → "No orders match these filters." with the active filters listed and a link that removes the narrowest one.

## 8. Visual design
Following the frontend-design skill: subject, audience and job first, then tokens, then a review against the brief before building, and a screenshot critique pass at the end. Chart colours, marks and legends follow the `dataviz` skill, and its palette validator checks contrast and colour-blind separation.

- **Subject**: operations dashboards for a Brazilian marketplace. **Audience**: executives skimming headline figures, analysts checking how a figure was made, support leads watching delays. **Job**: read a figure and trust it.
- **The one memorable thing**: provenance. Every figure carries its n in the same quiet treatment, and every chart opens to its source. Everything else stays restrained.
- **Draft tokens** (to be reviewed against the brief before code):
  - Paper `#F6F7F5`, ink `#17262B`, secondary text `#56656A`, primary series (deep teal) `#0E6B63`, late/negative (raspberry) `#9E2F55`, immature or clipped (ochre) `#B7791F`, used only for clipping and small-sample marks.
  - Type: Source Sans 3 self-hosted via `next/font` (no runtime font requests), tabular figures for every number, one family with a clear scale.
  - Layout: left navigation on desktop; on phones a top bar with a menu button. Content left-aligned with a readable maximum width. Headline figures in a row that wraps; charts in two columns that collapse to one below 768 px. Sections separated by space, not a grid of identical cards.
- **Responsive** down to 360 px wide: no horizontal page scroll; wide tables scroll inside their own region with a visible scroll hint; charts resize with `ResizeObserver`.
- **Accessibility**: WCAG 2.2 AA contrast for text and chart marks; meaning never carried by colour alone (patterns for small samples, direct labels); skip link; visible focus rings; landmarks and one `h1` per page; native form controls; every chart has an ECharts `aria` description and a data-table toggle; `prefers-reduced-motion` turns chart animation off.
- **Charts**: Apache ECharts via a small wrapper (`echarts/core`, tree-shaken, SVG renderer), no extra wrapper library.
- **Chart colours come from the design tokens in one module** (`src/lib/theme/tokens.ts`, which also feeds the CSS variables). No hex values in chart code; a lint-style Vitest test fails on any hex literal under `src/components/charts/`.

## 9. Tests
### Component and unit (Vitest + Testing Library)
- Formatting: BRL from strings, `BigInt` sums, rates with n, null shown as "No data (n = 0)", dates.
- Filters: parse/serialise round trip, invalid values, defaults from meta, carry-over between pages.
- Row cap: year chunking for `category_month`, the halving rule, the stop after three levels.
- Errors: each `ApiFailure` maps to the right state; 401 redirects with `next`.
- `next` validation (open-redirect cases), cookie options for both `SESSION_COOKIE_SECURE` values, the expired-`exp` check in the proxy.
- Navigation and page guard from permissions for each role.
- Components: headline figure (n, null, small sample), chart wrapper (table toggle, aria), filter bar, error and empty states.
- CSP builder (section 10) and the chart registry against the OpenAPI spec.

### End-to-end (Playwright, Chromium)
- Runs against the compose stack with `web` built from the production target (a compose override, `infra/docker-compose.e2e.yml`), so the real CSP and headers are tested, and the fixture marts loaded and built with dbt.
- **Per role** (exec, analyst, support, admin): log in; the nav shows exactly the expected pages; each allowed page renders its charts; each disallowed page returns 403 with the forbidden message; log out ends the session.
- **Also**: wrong password message; tampered cookie → expired message → sign in → back on the same filters; cookie flags (`HttpOnly`, `SameSite`) checked via the context's cookies and `document.cookie` shown empty; a filter change updates the URL, and reloading the URL restores it; logout action refused with a foreign `Origin`; security headers present; no CSP violations in the console on any page; axe-core finds no serious or critical issues; keyboard-only path through skip link, nav and filters.
- **Screenshots**: `pnpm e2e:screenshots` runs locally against the **real** marts and writes to `docs/phase-reports/phase-3/` (login, each page at desktop, sales and delivery at 390 px, a 403 page, the expired-session message, an empty state). CI uploads its fixture-data screenshots as a workflow artifact, not committed.

### CI
- **New sixth check `Web end-to-end (Playwright)`**: start the stack with the e2e override, load fixtures and run `dbt build` into it, run Playwright and `make trace-check`, upload the report and screenshots. `infra/github/branch-protection.json` and `infra/github/README.md` gain the check (applying it still waits on GitHub Pro).
- The `Web` job adds the generated-types and traceability-doc drift checks.
- `compose-smoke` keeps its job; its web step now checks `/login` returns 200 and `/sales` without a cookie redirects to `/login`.

## 10. Security headers
Set in `proxy.ts` per request (the CSP needs a fresh nonce), with static headers also in `next.config.ts` `headers()` for assets.

| Header | Value |
|---|---|
| `Content-Security-Policy` | `default-src 'self'; script-src 'self' 'nonce-…' 'strict-dynamic'; style-src-elem 'self' 'nonce-…'; style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'`. Dev only: `'unsafe-eval'` and the HMR websocket in `connect-src`. Prod over HTTPS (Phase 7): `upgrade-insecure-requests`. |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `same-origin` (filters in URLs stay on this site) |
| `X-Frame-Options` | `DENY` (older browsers; CSP `frame-ancestors` is the real control) |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=(), payment=(), usb=()` |
| `Cross-Origin-Opener-Policy` | `same-origin` |
| `Cross-Origin-Resource-Policy` | `same-origin` |
| `Cache-Control` | `private, no-store` on signed-in pages |
| `Strict-Transport-Security` | Phase 7 only, when served over HTTPS |

`poweredByHeader: false`. `style-src-attr 'unsafe-inline'` is a deliberate concession: React `style` props and ECharts tooltips set inline style attributes. Inline `<style>` and all scripts still need the nonce. Phase 6's Power BI embed will need a `frame-src` entry.

## 11. Risks and things to know
- **`forbidden()` is experimental** in Next 16. If it misbehaves, the fallback is rendering the same 403 page with `notFound`-style handling and setting the status in the proxy; noted in the report either way.
- **Custom server.** Replaces `next start` and the standalone `server.js`; Next supports this, but it is one more piece to keep in step with Next upgrades. Its tests cover the address rules and the E2E job runs the production build through it.
- **Per-IP limits locally**: all host browsers share the Docker gateway address (section 1).
- **`Secure` cookies on `http://localhost`**: Chrome and Firefox accept them, Safari historically hasn't. Local dev sets `SESSION_COOKIE_SECURE=false`; production can't.
- **No token revocation**: logout clears the cookie, but a token stolen before then works until it expires (at most 30 minutes). Same as Phase 2.
- **Audit volume**: each page view writes about 6–8 audit rows (`/auth/me`, meta, one per chart). Fine at this scale.
- **Filters**: state and category don't apply everywhere (decision 1); the UI says so per chart rather than hiding it.
- **CI time**: the new E2E job adds roughly 5–8 minutes, in parallel with the others.
- **Fixture marts are tiny** (24 orders), so CI's E2E proves behaviour, not realistic charts; the committed screenshots come from the real marts.
- **New dependencies**: `openapi-typescript`, `openapi-fetch`, `echarts`, `@playwright/test`, `@axe-core/playwright`, `server-only`. Each pinned exactly.

## Commit sequence (branch `phase-3-dashboards`)
0. Before building: `git fetch`, check out `main`, pull, confirm the PR #3 merge commit (`03fccda`) is on it, cut `phase-3-dashboards` from there.
1. Copy this plan to `docs/plans/phase-3.md`; dependencies; `next.config.ts` (cacheComponents off, authInterrupts, poweredByHeader); env settings (`API_INTERNAL_URL`, `SESSION_COOKIE_SECURE`) in `.env.example` and compose
2. Generated types, `src/server/api.ts`, `ApiFailure`; CI generated-types drift check; tests
3. Custom server and client-address module (tests); session cookie, login/logout actions, `proxy.ts` (auth redirect, CSP and headers), `getSession`, page registry, guard and `forbidden.tsx`; compose fixed web address and `TRUSTED_PROXIES`; tests
4. Design tokens, fonts, app shell (nav, header, data clock, session timer), login page
5. Formatting, filters, chart wrapper, headline figure, error/empty/loading states, chart registry and `pnpm trace:docs`; tests
6. Sales overview (including year-chunked heatmap)
7. Delivery performance and customer satisfaction
8. Seller performance
9. Playwright setup, compose e2e override, E2E specs, CI sixth check, branch-protection JSON; `make trace-check`
10. Real-data run: screenshots, trace-check, design critique pass; `docs/dashboards/traceability.md`, `docs/architecture.md`, README, `docs/learning/phase-3.md`, `docs/phase-reports/phase-3.md` → **STOP**

## Verification
- `pnpm lint`, `pnpm format:check`, `pnpm typecheck`, `pnpm test`, `pnpm build`; `uv run pytest -q` still green (no API change).
- `make up` from a fresh volume: log in as each role in a browser; check the cookie is httpOnly and `document.cookie` doesn't show it; the network tab shows no request to the API from the browser.
- On the real marts, headline figures match the Phase 2 report: core GMV **BRL 13,312,577.43** on Sales with default filters; late rate **7.07%** and average **13.16 days** on Delivery; as-of 2018-08-19, mature through 2018-07-01 in the data clock.
- `make trace-check` on the real marts: every chart's SQL matches the API.
- `pnpm e2e` locally and the sixth CI check green; screenshots in `docs/phase-reports/phase-3/`.
- Phone width (390 px) screenshots show no horizontal scroll; axe reports no serious or critical issues; no CSP violations.
- CI on the PR: all six checks pass.
