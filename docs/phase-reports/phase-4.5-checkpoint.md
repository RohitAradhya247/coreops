# Phase 4.5 checkpoint: design system, shell, Overview, Sales

Written 2026-11-19 at the checkpoint in `docs/plans/phase-4.5.md`. Branch `phase-4.5-design-refresh`, not pushed. Delivery, Satisfaction, Sellers, Ask, docs, 403 and the error, empty and session states are **not restyled yet**. They pick up the new tokens and panels through shared components, but nobody has reviewed them. That's the next step after your review.

## What was built
- **Design system** (`apps/web/src/lib/theme/tokens.ts`): light and dark Atlas colours, type scale, radius, elevation and motion, emitted as one nonce'd `<style>`. The theme follows the system; a System/Light/Dark toggle sets a `co_theme` cookie, so the server renders the right theme with no flash. Instrument Sans 5.3.0 (OFL 1.1) replaces Source Sans 3.
- **Heatmap and map ramps** now clear 2:1 at their faintest step: 2.12:1 light and 2.43:1 dark; the late-rate ramp 2.22:1 and 2.07:1. Phase 3's ramp was 1.10:1.
- **Charts follow a theme change without a reload** (`useChartTheme()`). `EChart` draws after the font has loaded and sets `data-chart-ready` only when ECharts reports "finished".
- **App shell:** a labelled left rail (Home, Dashboards, Assistant) and a top bar with the Cmd+K search, the theme toggle and the account.
- **Cmd+K palette:** lists only the pages the role can open, plus "Ask CoreOps: <your text>". The question is handed to the Ask box through `sessionStorage` (never the URL), and nothing is sent until you press Ask.
- **Overview** (`/overview`): every role lands here.
  - Sales roles see GMV, orders and AOV, plus late rate and review score. Support sees late rate, delivery time, score and review count.
  - Each card shows both 90-day periods with their n, the change with sign, arrow and words, a sparkline with hollow partial months, and the standard panel footer.
  - A state map (GMV or late rate) with the ranked bars beside it and the note "Shaded by state; area doesn't reflect order volume."
- **Sales:** a GMV state map beside the ranked state bars, with the same note.
- **Panels:** all panels are restyled, each with a footer holding "Filters applied", "Show the numbers as a table" and Source.
  - Headline figures sit on an auto-fit grid with fluid sizes; no `nowrap`.
  - The data clock is a legend strip.
  - Filters sit in a disclosure that opens by itself when a filter isn't at its default or was ignored.
  - Sign-in is the contour split screen.
- **Brazil shapes:** Natural Earth 1:10m admin-1 v5.1.1 (public domain), 27 UF outlines, 65 KB, in `src/lib/geo/` with a README and a rebuild script.
- **Registry and trace-check:**
  - 9 new `charts.json` entries.
  - `trace_check.py` resolves the Overview's two periods from `marts.meta_as_of` and checks each period separately.
  - `traceability.md` regenerated.
- **Automated guards for Step 1's defects:**
  - **Charts:** `chartsSettled()` now fails, naming the chart, if any chart isn't finished or has no drawn marks.
  - **Layout:** `layout.spec.ts` fails if any two headline figures intersect, a value overflows its box, or the page scrolls sideways. It runs at 1440, 1280, 1024, 768 and 360 px in both themes, and also checks every panel's footer and the data clock.
  - **Screenshots:** `refresh-screenshots.spec.ts` refuses to run against a dev server (it checks the production CSP and that no Next dev overlay is present). It also waits for the page heading and a panel before capturing.

## Evidence (all on 2026-11-19)
- **Unit tests:** `pnpm test` → 24 files, **315 passed**. That includes 68 token tests (every text pair ≥ 4.5:1 and every control ≥ 3:1 in both themes, ramp ends ≥ 2:1), the theme hook, the palette (8), Overview arithmetic (10) and the shapes file (4).
- **Shapes test:** exactly 27 features, the same codes as the app's 27 UF codes, DF included. An e2e check confirms the Sales map's table lists 27 states.
- **Static checks:** `pnpm typecheck`, `eslint src e2e scripts`, `pnpm format:check` and `pnpm trace:docs --check` are all clean. ruff, `ruff format --check` and mypy (137 files) are clean.
- **Python tests:** `uv run pytest -q` without a test database → 296 passed, 337 skipped. The database-backed API tests didn't run, because `.env` has no `TEST_DATABASE_URL`. The 3 new trace-check tests ran and passed.
- **trace-check:** `make trace-check` on the real marts → `trace_check_done charts=28 failed=[]`.
  - Both Overview periods match: GMV, orders and gmv_orders summed; late rate, delivery days and score from the API.
  - The period AOVs match to the cent.
  - The three sparkline series and both maps match.
- **e2e on the production build** (`docker-compose.e2e.yml`, real marts), one worker → **45 passed, 12 skipped**.
  - The 12 skipped are the screenshot specs and the 6 chat tests that send a question to the model. I excluded those because this stack uses the real model; see Shortcuts.
  - Covered: `layout.spec` (overlap and trust marks, five widths, both themes, all five dashboards), `shell.spec` (palette and theme), axe and CSP in both themes with the palette open, roles, session, and keyboard.
- **Proof the new guards catch the old defects:**
  - Forcing `white-space: nowrap` on Delivery's headline values fails `layout.spec` with "Median and 90th percentile value overflows its box".
  - Emptying one chart's SVG fails `chartsSettled()` with "charts with no drawn marks: sales-gmv-trend".
- **Screenshots:** 13 from the production build, all viewed, in `docs/phase-reports/phase-4.5/checkpoint/`: sign-in, Overview and Sales at 1280 and 360 in light and dark, plus support's Overview. Four were viewed on the first take (Overview 1280 dark, Sales 1280 light, sign-in 1280 dark and 360 light). Since then only screen-reader text and the bar n labels changed.
- **Found and fixed during this checkpoint:**
  - The first support Overview screenshot was blank. It was captured before the page painted, and `chartsSettled()` passes on a page with no charts, so the screenshot spec now waits for the heading and a panel.
  - The late-rate map's bars lacked "(n = …)".
  - The map descriptions said "darker is more", which is wrong in dark mode.
  - Two accessibility and focus problems axe found in the shell.

## Test changes (as planned)
- `roles.spec.ts`: the landing page is `/overview` for every role.
- `quality.spec.ts`: the keyboard test now Tabs to the filter disclosure and opens it. The axe and CSP loops now cover `/overview`, both themes and the open palette.
- `session.spec.ts`: opens the filters before choosing a state.
- `support.ts`: `chartsSettled()` waits for drawn marks; there's a new `openFilters()` helper.

## Shortcuts, stubs or anything faked
- **The API can't keep up with parallel test browsers.**
  - At CI's two workers on the production build, 5 e2e tests failed with 500 and 503 errors, and the API logged 30 `audit_write_failed` TimeoutErrors.
  - Cause: SQLAlchemy's default pool (5 connections plus 10 overflow, 30 s wait) has to serve every request plus its audit row. One Overview view makes about 11 requests.
  - With one worker everything passes. A single user isn't affected in local tests.
  - I haven't changed the API. See question 1.
- **Real-model chat calls.** My first full e2e run on the dev stack sent the chat tests' questions to the real model (`CHAT_SCRIPTED_LLM=false` there). That was a few calls and a small cost; I didn't measure it. Since then I've excluded those tests locally. The API refuses the scripted model unless placeholder secrets are allowed, and I didn't override that guard.
- **mapshaper:**
  - It's licensed MPL-2.0, not MIT as the plan first said; corrected.
  - It pulls native build dependencies, which a frozen install refuses. So it's no longer a dev dependency: the rebuild script runs `mapshaper@0.8.5` through `pnpm dlx`, and the output is byte-identical.
- **The palette has one trigger** that adapts by width (two would both answer Cmd+K).
- **Sales headline at 1280:** "Items sold" now wraps to a second row (three columns fit at 14 rem). That's intentional, since the grid never squeezes figures.
- **Charts repaint on a theme change but don't animate**; motion is minimal and off under reduced motion.
- The dev stack is currently running the production build. To get the dev server back: `make up`.
- No `TODO(stub)` left: the Step 1 Cmd+K placeholder is gone.

## After the checkpoint review (2026-12-01)
**1. Connection pool: found two causes, fixed structurally** (commit `9eb1b31`).
- **How it was found:** a new test (`services/api/tests/test_pool.py`) sends Overview's 11 API calls from 4 sessions at once: 44 concurrent requests on a pool of 2, then on the default 15. On the old code it failed with the same 500/503s and `audit_write_failed` TimeoutErrors seen in e2e.
- **Cause 1: a connection held while waiting for another.** The `ReadConn` yield dependency kept its connection checked out until after the response, while the audit middleware waited for a second connection. A small FastAPI probe showed the order: route query, audit write starts, then the dependency's connection is returned. Moving the dependency's exit before the response (`scope="function"`) fixed the order. The 2-connection test still hung, though, for its full 60 s even with a 30 s pool timeout.
- **Cause 2: thread starvation.** FastAPI ran the dependency's setup and teardown in separate thread-pool calls, and the pool has 40 threads. Once every thread was blocked waiting for a pooled connection, no thread was free to return one. Raising the thread limit in a probe made the 2-connection case pass in 0.57 s, which confirmed it.
- **Fix:** the 19 routes now open and close their connection themselves with `with read_only(engine) as conn:`, so a connection is always returned by the thread that holds it, before the response and before the audit write. `current_user`, the audit write and the chat code already worked that way. The OpenAPI spec is unchanged.
- **Configurable pool:** `DB_POOL_SIZE` (5), `DB_MAX_OVERFLOW` (10), `DB_POOL_TIMEOUT_SECONDS` (10), `DB_CHAT_IN_FLIGHT` (5) and `DB_CONNECTION_HEADROOM` (10), in `.env.example` and compose.
- **Startup budget check** (`connection_budget.py`): the app's connections (pool + overflow + chat in flight) must fit the app role's limit, if it has one. That plus the configured chat roles' limits plus headroom must fit `max_connections` minus Postgres's reserved slots, or the API refuses to start. On the real database it logged `connection_budget_ok app=20 total=45 available=97` (max_connections 100, 3 reserved; `coreops_app` has no role limit; the three chat roles allow 5 each).
- **Results:**
  - `test_pool.py`: 2 passed in 0.71 s (pool of 2, and the default pool). `test_connection_budget.py`: 4 passed.
  - Full Python suite with the test database: **633 passed, 6 skipped**. `make contract-test`: 6 passed.
  - New e2e `load.spec.ts` (six sessions, all roles, open Overview at once, no failed chart).
  - Production e2e at **CI's two workers: 46 passed, 0 failed, 0 `audit_write_failed` in the API log** (it was 5 failed and 30 timeouts before). At three workers: 46 passed, 0 timeouts. CI stays at two workers.
- **Phase 7 decision added to CLAUDE.md:** Overview's 11 requests per view, whether a single `/v1/overview` summary endpoint would be better, and sizing the pool per replica (the startup check counts one process).

**2. The accidental real-model calls**, from `app.llm_calls` joined to `app.chat_turns`:
- They are the 16 calls from 2026-11-19 20:42:57 to 20:43:47 UTC. That's when my full dev-stack e2e run sent `chat.spec.ts`'s seven questions to the real model.
- The questions match the test file exactly: "What is the late rate by state?", "What was the total GMV?", the prompt-injection one, "What does the refund policy say?", "How many orders are in each status?" (twice) and "And the late rate?".
- Totals: **16 calls (7 router, 4 SQL, 5 answer), 2,616 input and 2,878 output tokens, USD 0.097706.** No model call has been recorded since.
- Not mine, for completeness:
  - 17:45 UTC: 10 calls, USD 0.024540. They match `chat-screenshots.spec.ts`, Phase 4's real-model screenshots, committed at 17:50 UTC.
  - 18:21 UTC: 3 support questions, 6 calls, USD 0.034766. These were Rohit's own manual browser checks after Phase 4 (confirmed by Rohit, 2026-12-01).
  - The 17:08 to 17:42 runs tagged `eval_run` are the Phase 4 eval runs.

**3. mapshaper:**
- The script now names the exact release once (`mapshaper@0.8.5`) and checks the rebuilt file against the committed file's SHA-256 (`d1bd238e…`), failing if they differ. That matters because `pnpm dlx` resolves mapshaper's own dependencies afresh. The README states the version, both hashes and the command.
- **Full rebuild, 2026-12-01** (approved by Rohit): downloaded `ne_10m_admin_1_states_provinces.zip` once more (SHA-256 `efc59726…2b05`, version 5.1.1, the same as the README states) and ran `node scripts/build-brazil-shapes.mjs <shp>`. The output's SHA-256 was `d1bd238e…8c9a`, identical to the committed file, and git showed no change. The downloaded source was deleted afterwards.

## Open questions for Rohit
1. ~~API connection pool~~: answered and fixed, see above.
2. ~~Shapes source~~: done, the rebuild reproduced the committed file exactly.
3. **Review of the checkpoint screenshots**, especially:
   - the Overview card layout (three sales cards, then two outcome cards for sales roles, four for support);
   - the map with bars beside it;
   - the collapsed filter disclosure.

## Suggested next step
After your review: decide question 1, then restyle Delivery (with its map), Satisfaction, Sellers, Ask, docs, 403 and the states, then write the final report with before and after screenshots.
