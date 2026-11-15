# Phase 3 report: Dashboards

## What was built
Four dashboards and a sign-in page on top of the Phase 2 API, built to the approved plan (`docs/plans/phase-3.md`, including the four changes made at approval and the custom-server decision of 2026-11-15):
- **The browser never holds the API token.** Sign-in and sign-out are Server Actions; the JWT lives in an httpOnly, `SameSite=Lax` cookie (`__Host-` prefixed and Secure in production). Pages render on the Next.js server, which calls the API; the browser makes no API calls at all, so the CSP has `connect-src 'self'`.
- **A custom web server (`server.mjs`).** Next 16 passes a browser-sent `X-Forwarded-For` straight through, so before Next sees a request the server deletes every client-address header and sets `X-Forwarded-For` to exactly one address it vouches for. The API trusts that header only from the web container's fixed address. Clean `SIGTERM`/`SIGINT` shutdown; production runs the standalone build the way `next start` does.
- **Sessions.** 30-minute tokens, no refresh. An expired or API-refused token sends the user to `/login?reason=expired&next=…` with "Your session ended after 30 minutes", and signing in returns them to the same URL with its filters. The header shows the end time and warns two minutes before.
- **Roles.** One page registry drives the nav, the landing page and the page guard. A role without a page's permission gets a real HTTP 403 (`forbidden()`) listing the pages it can open. Exec, analyst and admin see all four dashboards; support sees Delivery and Satisfaction.
- **Pages.** Sales overview (5 sections), Delivery performance (5), Customer satisfaction (4), Seller performance (2): 16 chart sections, 18 registry entries (two are the sales variants used with a state or category filter).
- **Data rules on screen.** The data clock (as-of date, maturity cut-off, core window) on every page; n beside every rate; samples under 30 hatched and labelled; "No data" instead of 0; a note when a range is clipped at the maturity cut-off. Money stays exact (decimal strings, summed as integer cents): `BRL 13,312,577.43`, with compact `BRL 13.3M` on axes only. The category × month heatmap asks a year at a time to stay under the 1,000-row cap.
- **Filters in the URL**, validated on the server; invalid values are named and ignored. Each page offers only the filters its endpoints honour (decision 1).
- **Traceability.** A chart registry (`charts.json`) with each chart's endpoint, parameters, mart and equivalent SQL. Chart code reads it; `docs/dashboards/traceability.md` is generated from it; each chart's Source panel shows the exact request; `make trace-check` runs the SQL and compares it with the API.
- **Security headers** with a per-request nonce CSP, set in `proxy.ts`.
- **Design.** Token module as the only colour source (validated for colour-blind separation), Source Sans 3 self-hosted from an npm package, responsive to 360 px, keyboard and screen-reader friendly.
- **Tests and CI.** 188 Vitest tests, 22 Playwright tests, and a new sixth CI check, `Web end-to-end (Playwright)`.
- **Screenshot review fixes (2026-11-15):** partial periods drawn hollow and named on every time series; value and n beside every bar; small samples ranked after the rest; the Orders headline reconciled with the AOV n; markers on every line point. Residual censoring measured (see below).
- **Review follow-ups (2026-11-15, after your answers):** `dim_sellers` gained `mature_reviews`, so every seller review score shows its n; the headline AOV is now in `make trace-check`, compared to the cent with SQL for the default view and for 2017, with the rounding rule in the traceability doc; two CLAUDE.md additions (never export the whole `.env`; a Phase 7 decision on the web container's loopback).

## Files added or changed
Compared with `main` (the first 11 commits: 117 files, +11,907 / −437; the follow-ups add the files listed last):
- **Web server and session:** `apps/web/server.mjs`, `src/server/client-address.mjs` (+ test), `src/proxy.ts`, `src/server/{api,auth,session,data,marts,log}.ts` (+ `api.test.ts`), `src/lib/session.ts` (+ test), `src/lib/pages.ts` (+ test), `src/lib/security/headers.ts` (+ test)
- **Typed client:** `src/lib/api/schema.d.ts` (generated), `src/lib/api/{failure,types}.ts` (+ test)
- **Pages:** `src/app/login/{page,login-form,actions}.tsx|ts` (+ test), `src/app/(app)/{layout,forbidden,actions}.tsx|ts`, `src/app/(app)/{sales,delivery,satisfaction,sellers}/` (page, chart sections; `sales-data.ts` + test), `src/app/page.tsx` (now redirects), `src/app/layout.tsx`, `src/app/globals.css`
- **Shared pieces:** `src/lib/{filters,dashboard,row-cap,summaries}.ts`, `src/lib/format/{numbers,dates}.ts`, `src/lib/theme/tokens.ts`, `src/lib/trace/{charts.json,registry.ts}` (all with tests); `src/components/charts/*` (ECharts wrapper, bar, column, line, heatmap, scatter, colour-literal test); `src/components/dashboard/*` (chart frame, data table, figures, states, filter bar; test); `src/components/shell/*`, `src/components/page/page-header.tsx`
- **Removed:** the Phase 0 browser health badge (`src/components/api-status.tsx`, `src/lib/api.ts` and their tests)
- **Tests and tooling:** `apps/web/e2e/{support,roles,session,quality,screenshots}.spec.ts|ts`, `playwright.config.ts`, `scripts/trace-docs.mjs`, `test/server-only.ts`, `vitest.config.ts`, `tsconfig.json` (target ES2022), `package.json`, `pnpm-lock.yaml`, `next.config.ts`, `Dockerfile`, `.gitignore`, `.prettierignore`
- **Pipelines:** `pipelines/src/coreops_pipelines/trace_check.py`, `pipelines/tests/test_trace_check.py`
- **Infra and CI:** `infra/docker-compose.yml` (web env, fixed web address, API `TRUSTED_PROXIES`), `infra/docker-compose.e2e.yml`, `.github/workflows/ci.yml`, `infra/github/branch-protection.json`, `infra/github/README.md`, `Makefile` (`trace-check`), `.env.example`
- **Follow-ups:** `pipelines/dbt/models/marts/dim_sellers.sql` and `_marts.yml` (`mature_reviews` and four tests); `services/api/src/coreops_api/marts/{tables,schemas}.py`, `services/api/tests/{mart_fixture,test_mart_endpoints}.py`; `docs/api/openapi.json` and `apps/web/src/lib/api/schema.d.ts` (regenerated); `apps/web/src/app/(app)/sellers/sellers-charts.tsx`; `apps/web/src/lib/format/numbers.ts` (`headlineAov`), `apps/web/scripts/headline-aov.mjs`, `apps/web/scripts/trace-docs.mjs`, `charts.json`, `trace_check.py` and its tests; `.github/workflows/ci.yml` (Node in the Python job); `Makefile` (`contract-test` passes only its two variables); `CLAUDE.md`
- **Docs:** `docs/plans/phase-3.md`, `docs/dashboards/traceability.md` (generated), `docs/phase-reports/phase-3/` (11 screenshots), `docs/learning/phase-3.md`, `docs/architecture.md`, `README.md`, `CLAUDE.md` (Phase 7 open decision on `WEB_TRUSTED_PROXIES`), this report

## Screenshot review fixes
1. **The last month of the monthly outcome charts is kept and marked partial, not left out.** Late rate by month and average score by month draw Jul 2018 as a hollow ochre point and say "Partial month, drawn hollow: Jul 2018 covers 1 Jul 2018 only (n = 156 delivered orders)" (161 reviews on the score chart). The Sales trend now uses the same rule: Aug 2018, which ends on 19 Aug, is hollow and named. One function (`lib/periods.ts`) decides what is partial for every time series, from the counted range the API reports.
   **Residual censoring**, measured on the real marts (mature orders with no delivery date and not cancelled or unavailable at export, by purchase month):

   | Month | Mature orders | Delivered | Cancelled or unavailable | Undelivered, not cancelled | Share |
   |---|---|---|---|---|---|
   | Apr 2018 | 6,939 | 6,798 | 20 | 121 | 1.74% |
   | May 2018 | 6,873 | 6,749 | 40 | 84 | 1.22% |
   | Jun 2018 | 6,167 | 6,096 | 22 | 49 | 0.79% |
   | Jul 2018 (1 Jul only) | 161 | 156 | 0 | 5 | 3.11% |

   For comparison, the months long settled (Jan 2017 to Mar 2018) run from 1.04% to 4.63% (Jan 2017 highest, Feb 2018 lowest). The last three full mature months are inside that range and falling, so the share isn't material and none of them is marked. Jul 2018 is already marked as partial. The rule used for "material": above the range of the long-settled months.
2. **Every bar shows its value and n** ("0.00% (n = 8)"), so a 0% on a small sample is visible as one: Pará, Piauí, Rondônia and Sergipe on the seller-state chart.
3. **Ranked bar charts put small samples after the rest**, still sorted and hatched, with groups that have no value last (customer state, seller state, review score by state).
4. **The Orders headline says what it counts**: "All orders placed, including 1,160 cancelled, unavailable or without items; 96,731 have GMV (the AOV's n)". On the real core window, 97,891 orders = 96,731 with GMV + 1,155 cancelled or unavailable + 5 eligible orders with no items (counted in SQL; the page shows the combined 1,160, since the sales endpoints don't split it).
5. **Line charts show a marker on every point** (4 px instead of 8 px when there are more than 60 points). The screenshot test now runs with reduced motion, so screenshots no longer catch the line mid-animation, as the first Sales screenshot of this round did.

## How to run it
```bash
make up                                     # db, setup, api, web (dev server through server.mjs)
open http://localhost:3001                  # sign in as <role>@coreops.example with DEMO_*_PASSWORD
cd apps/web && pnpm test                    # component and unit tests
cd apps/web && pnpm e2e                     # end-to-end, against the running stack
make trace-check                            # every chart's SQL vs the API (needs built marts)
# The web app as the production build (what CI's e2e job tests):
docker compose -f infra/docker-compose.yml -f infra/docker-compose.e2e.yml --env-file .env up -d --build --wait
# Report screenshots (real marts):
cd apps/web && SCREENSHOT_DIR=../../docs/phase-reports/phase-3 pnpm e2e:screenshots
make contract-test                          # API declarations vs the real marts
```

## Tests
All run on 2026-11-15.
- `pnpm test` (Vitest) → **Test Files 17 passed (17), Tests 188 passed (188)** after the screenshot review fixes (181 before them; new tests for partial periods, ranking, the orders note).
- `pnpm e2e` (Playwright, Chromium) → **22 passed, 4 skipped** (the 4 are the screenshot tests, which run only with `SCREENSHOT_DIR`). Run three ways:
  - against the dev stack on the real marts: 22 passed;
  - against the production web build (`docker-compose.e2e.yml`) on the real marts: 22 passed, re-run after the last code change: 22 passed;
  - as CI will, on a throwaway compose project with `.env.example` and the fixture marts (load, `dbt build` → PASS=151): 22 passed; `pnpm e2e:screenshots` → 4 passed;
  - after the follow-ups, against the production build on the real marts: 22 passed, and the screenshots were retaken (`05` now shows each review score's n);
  - after the screenshot review fixes, against the production build on the real marts: 22 passed; screenshots retaken (4 passed).
- `make trace-check` on the **real marts**, after the follow-ups and again after the screenshot review fixes → `trace_check_done charts=16 failed=[]`, **3,922 values compared** (3,370 before; plus `mature_reviews` on 550 seller rows and the two headline AOVs). Headline AOV, page code vs SQL, to the cent: whole core window **137.62** = 137.62; 2017 **137.66** = 137.66. On the fixture marts (before the follow-ups) → 16 matched, but the two seller checks compare 0 values there (no fixture seller has 30 mature deliveries).
- `make contract-test` on the real marts after the API change → **2 passed** (declared columns, including `mature_reviews`, match `information_schema`; every endpoint answers 200 as `coreops_app`).
- `dbt build` on the real data after the model change → **PASS=155** (151 before; 4 new `dim_sellers` tests).
- `uv run pytest -q` with only `TEST_DATABASE_URL` set → **321 passed, 2 skipped** (Phase 2's 313 + 8 trace-check tests). Before the follow-ups: 319 passed, 2 skipped, also with `.env` moved aside. (A first run with all of `.env` exported into the shell gave 2 failures in `test_download.py`, because the exported Kaggle token changes what those tests see. That is how the run was invoked, not a code change, and it is why CLAUDE.md now says never to export the whole `.env`.)
- `uv run ruff check .` → passed; `ruff format --check .` → clean; `uv run mypy services packages pipelines conftest.py` → `Success: no issues found in 94 source files`.
- `pnpm lint`, `pnpm format:check`, `pnpm typecheck` → clean; `pnpm build` → 6 dynamic routes + proxy; `pnpm trace:docs --check` → up to date; `pnpm gen:api && git diff --exit-code src/lib/api/schema.d.ts` → no diff.
- **CI on GitHub:** see the next section.

## Acceptance criteria
- **[PASS]** Pages for sales overview, delivery performance, customer satisfaction and seller performance. Evidence: e2e `roles.spec.ts` opens every allowed page for each role, checks the title, the data clock, more than one chart section and no failed chart; screenshots `02`–`05`.
- **[PASS]** Date, state and category filters that work across charts, scoped by decision 1. Every chart on a page reads the same parsed filters and lists them ("Filters applied: …"). Date and customer state apply on Sales, Delivery and Satisfaction; seller state on Delivery and Sellers; category on Sales only, because no other endpoint takes it. Evidence:
  - e2e: choosing São Paulo updates the URL; a reload restores it; the delivery headline lists "Customer state: São Paulo (SP)"; the nav carries the filter to Satisfaction; an invalid `state=XX` is ignored and named;
  - screenshot `08` (Sales filtered by SP and health_beauty): every section applies both, and orders and AOV say why they aren't available.
- **[PASS]** Every number on screen traceable to a mart query, with the query documented per chart. Evidence: `docs/dashboards/traceability.md` (generated from the registry, CI drift check) gives endpoint, parameters, mart, columns, web-side computation and SQL for all 18 entries; each chart's Source panel shows the exact request; `make trace-check` matched 16 of 16 checked charts on the real marts (3,922 values, including the headline AOV to the cent for two views). The two filtered sales variants aren't checked automatically (their SQL needs a filter value); they read the same mart as the checked `sales-by-category` and `sales-by-state` charts.
- **[PASS]** Screenshots saved in `docs/phase-reports/phase-3/`. Eleven, from the production build on the real marts: sign-in, the four dashboards (exec), support's 403 on Sales, the expired-session message, Sales filtered, Sales and Delivery at 390 px, and an empty state.
- **[PASS]** The browser never sees the token (plan 1). Evidence: e2e checks the cookie is `httpOnly`, `SameSite=Lax`, `path=/`; `document.cookie` doesn't contain it; and no browser request goes to the API.
- **[PASS]** CSRF (plan 1). Evidence: e2e captures a real sign-out Server Action, replays it with `Origin: https://evil.example`, and gets ≥ 400 with the session still valid.
- **[PASS]** Session expiry (plan 1). Evidence: e2e with an expired token → `/login?reason=expired&next=%2Fdelivery%3Fstate%3DSP`, the message, sign-in, back on `/delivery?state=SP`; a token with a bad signature → the same, cookie cleared. Not tested by waiting 30 real minutes (see below).
- **[PASS]** A forged `X-Forwarded-For` never reaches the API (approval change 1). Evidence: unit tests (no header, forged, trusted chain, untrusted proxy, IPv6, IPv4-mapped, every listed header stripped, exactly one address set); e2e signs in with `X-Forwarded-For: 6.6.6.6`, `X-Real-IP: 7.7.7.7` and `Forwarded: for=8.8.8.8`, then reads the audit row as admin: the address is none of those and not the web container's. Live audit log during development: every row shows `192.168.65.1` (the Docker Desktop gateway).
- **[PASS]** Roles, navigation and 403 (plan 3). Evidence: e2e for each of the 4 roles: exact nav list, landing page, HTTP 200 on allowed pages, HTTP 403 with the "You can't open …" page and links on the others; screenshot `06`.
- **[PASS]** Real data matches the Phase 2 figures. Sales headline GMV **BRL 13,312,577.43**; Delivery **7.07%** late and **13.2 days** (n = 83,852 delivered orders); data clock 19 Aug 2018, mature through 1 Jul 2018, 49-day maturity (screenshots `02`, `03`).
- **[PASS]** Row cap handled (plan 5). Evidence: the heatmap on real data shows "Requested in 2 parts …"; unit tests for year chunks, month-boundary halving and the three-level limit; a component test for the 422 `too_many_rows` state with narrower-range links.
- **[PASS]** Security headers and CSP (plan 10). Evidence: e2e checks the CSP (nonce, `strict-dynamic`, `frame-ancestors 'none'`, `object-src 'none'`), `nosniff`, `Referrer-Policy`, `X-Frame-Options`, COOP, `Permissions-Policy`, `no-store`, no `x-powered-by`, on all pages; no CSP violations in the console on any page with the production build.
- **[PASS]** Accessibility and responsiveness (plan 8). Evidence: axe (WCAG 2.0/2.1/2.2 A and AA tags) reports no serious or critical issues on the four dashboards and sign-in; keyboard test (skip link focuses `<main>`, Tab reaches every filter, Enter applies them); no horizontal scroll at 390 px on all four pages; colour palette passes the dataviz validator (worst colour-blind ΔE 13.0).
- **[PASS]** The custom server shuts down cleanly. Evidence: `docker compose stop web` → `web_server_stopping signal=SIGTERM`, `web_server_stopped`, exit code 0, in 0.2 s.
- **[PASS]** Every seller review score shows its n (review follow-up 2). Evidence: `dim_sellers.mature_reviews` with 4 dbt tests (PASS=155), API field and contract test (2 passed), regenerated spec and types, trace-check comparing it on 550 seller rows; screenshot `05` (e.g. 4.10, n = 990 reviews).
- **[PASS]** Headline AOV checked to the cent against SQL (review follow-up 3). Evidence above; the rule is in `docs/dashboards/traceability.md`.
- **[PASS]** All six CI checks pass on GitHub. Evidence: the CI section below (PR #4, `4ee898c`).
- **[FAIL]** Branch protection applied to `main`. Carried over: still waiting on GitHub Pro. The JSON now lists six checks.

## Shortcuts, stubs or anything faked
- **No faked results.** Every real-data figure above came from the running stack on the Kaggle-loaded marts. CI-mode runs used the labelled synthetic fixtures.
- **Local caveat, per-IP login limit.** Through Docker Desktop every browser on the host arrives from the same gateway address (`192.168.65.1`), so per-IP limits only mean something from Phase 7, behind Azure's ingress with `WEB_TRUSTED_PROXIES` set.
- **Loopback is always trusted** by the address module (not in your list of conditions). After a Server Action redirect, Next renders the target page by calling its own server over `127.0.0.1`, carrying the `X-Forwarded-For` already set; without trusting loopback those audit rows showed `127.0.0.1`. Only processes inside the web container can connect on loopback, so CLAUDE.md now has a Phase 7 open decision: nothing else may share that container's loopback. Covered by tests.
- **Headline AOV is computed in the browser** (kept there, as you decided): there is no "whole range" grain, so the page divides the summed GMV by the summed GMV orders in integer cents, rounded half away from zero (the rule of Postgres `round(numeric, 2)`). The plan said every average comes from the API; this is the one exception. The arithmetic is one function (`headlineAov`), which `make trace-check` runs under Node on the API's rows and compares to the cent with SQL for two views. This makes trace-check need Node; the Python CI job now sets it up, and the Node-dependent unit test skips where Node isn't installed.
- **Insecure-cookie refusal works differently from the plan.** The plan said production would refuse `SESSION_COOKIE_SECURE=false` "when the site URL is https". There is no site-URL setting, so production refuses it unless `ALLOW_INSECURE_SESSION_COOKIE=true`, which only the local e2e override sets.
- **Dev-only CSP relaxation.** `next dev` injects `<style>` tags without a nonce, so in development `style-src-elem` allows inline styles. Production uses the nonce (no violations in the e2e run).
- **Next.js dev indicator turned off** (`devIndicators: false`): it covered the sign-out button in screenshots.
- **Font** comes from the `@fontsource-variable/source-sans-3` npm package through `next/font/local` rather than `next/font/google`, so builds still download nothing (the Phase 0 rule).
- **Smaller than planned:** the worst-routes view is a bar chart with a table toggle, not a sortable table; delivery by state charts the late rate only (days are in its table; no dual-axis chart); seller GMV sorts descending only.
- **Seller review n can exceed delivered orders** (e.g. 268 reviews, 264 delivered): a mature order can be reviewed without being delivered. Both counts come from the mart as defined; nothing is adjusted.
- **Session expiry tested with crafted tokens**, not by waiting 30 minutes. The "Session ends at …" warning and redirect are client timers that no automated test exercises.
- **Types are compile-time only**: no runtime validation of API responses.
- **Audit volume:** a Sales page view writes about 9 audit rows (`/auth/me`, meta, the category list, 5 charts with the heatmap's 2 parts). Fine at this scale.
- **Categories for the filter** cost one extra API call per Sales page view.
- **Safari** wasn't tested; E2E runs Chromium only.
- **Branch name.** Work is on `phase-3-dashboards`, cut from `main` at `03fccda` after `git fetch` and `git pull`.
- No `TODO(stub)` added in Phase 3.

## CI on GitHub
All six checks passed on draft PR #4 at `4ee898c` (run [43683059383](https://github.com/RohitAradhya247/coreops/actions/runs/43683059383)):

| Check | Result | Time |
|---|---|---|
| Secret scan (gitleaks) | pass | 7 s |
| Python (ruff, mypy, pytest) | pass: 321 passed, 2 skipped | 1 m 9 s |
| Data pipeline (loader, dbt build) | pass | 53 s |
| Web (eslint, prettier, tsc, vitest, build) | pass | 1 m 15 s |
| docker-compose smoke test | pass | 1 m 19 s |
| Web end-to-end (Playwright) | pass: dbt PASS=155 on the fixtures, Playwright 22 passed and 4 skipped, trace-check 16 charts with none failed, screenshots 4 passed | 3 m 31 s |

Later commits (this section, then the screenshot review fixes) trigger new runs that this table doesn't cover.

## Open questions for Rohit
None. Answered on 2026-11-15: push and open a draft PR; add a mature review count to `dim_sellers`; keep the headline AOV in the browser but check it in trace-check; add the loopback decision for Phase 7; never export the whole `.env`.

## Suggested next step
Review the draft PR. After merge, Phase 4 (chatbot) can reuse the session, the typed client and the chart registry's SQL as worked examples for text-to-SQL.
