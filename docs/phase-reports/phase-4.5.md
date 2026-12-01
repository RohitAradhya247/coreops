# Phase 4.5 report: Design refresh

## What was built
A full visual refresh in the direction Rohit picked from three prototypes (Atlas, with Signal's top bar and panel footer). Every Phase 3 trust feature is still on screen.

- **Design system** (`apps/web/src/lib/theme/tokens.ts`): light and dark colours, type scale, radius, elevation and motion in one module, emitted as one nonce'd `<style>`.
  - The theme follows the system; a System/Light/Dark toggle sets a cookie, so the first paint is right.
  - Charts follow a theme change without a reload (`useChartTheme`).
  - Ramps clear 2:1 at their low end. The dark ramps end at a bright, saturated blue and raspberry, not near-white.
- **App shell:** a labelled left rail, and a top bar with a working Cmd+K palette, the theme toggle and the account. The palette offers only the pages the role can open, plus "Ask CoreOps: <text>", which fills the Ask box and never sends on its own.
- **Overview** (`/overview`), where every role now lands:
  - Each card shows the last 90 days against the 90 before, both periods' n, the change in sign, arrow and words, and a monthly sparkline with a "Trend line:" note beside it.
  - Rates come from the API for each period; the browser only sums additive fields.
- **Brazil state maps:** GMV on Overview and Sales, in five quintile classes with the edges in the legend; late rate on Overview and Delivery, on a linear scale. Each map sits beside the ranked bars of the same rows in one panel, with the note "Shaded by state; area doesn't reflect order volume." The 27 outlines come from Natural Earth and ship in the bundle.
- **Every page restyled:** sign-in (contour split screen), Overview, the four dashboards, Ask CoreOps, the document pages, 403, and the empty, error, loading and session states.
  - Panels have a footer holding "Filters applied", the table and Source.
  - The data clock is a legend strip.
  - Filters sit in a disclosure that opens by itself when any filter isn't at its default.
  - Headline figures: four in one row from 1024 px, two by two below.
- **Automated guards for Step 1's defects:**
  - `chartsSettled()` waits until every chart has finished drawing and has drawn marks.
  - `layout.spec.ts` fails on overlapping or overflowing headline figures at 1440, 1280, 1024, 768 and 360 px in both themes, and on a missing footer or data clock.
  - The screenshot spec refuses a dev server.
- **API connection fix** (found at the checkpoint): a mart request held its read connection while the audit write waited for a second one. The connection was also returned from a different worker thread, which deadlocked once every thread was waiting for a connection. Routes now open and close their own connection. Pool sizes are configurable, and a startup check fits them to Postgres's limits.
- **Registry and trace-check:**
  - 10 new chart entries.
  - `trace_check.py` checks the Overview's two periods separately, resolving them from `marts.meta_as_of` the same way the page does.
- **README** rewritten as the public front page, in the agreed order.

Step 1 (the three directions) is recorded in `docs/phase-reports/phase-4.5/directions.md`, and the checkpoint in `docs/phase-reports/phase-4.5-checkpoint.md`.

## Files added or changed
Against `main` (`62c506d`): 195 files, +5,515 / −971, in 19 commits on `phase-4.5-design-refresh`. Representative files:
- **Design system:** `apps/web/src/lib/theme/tokens.ts` (+ `tokens.test.ts`), `src/app/globals.css`, `src/app/layout.tsx`, `src/components/charts/use-chart-theme.ts` (+ test)
- **Shell:** `src/components/shell/{app-shell,app-nav,command-palette,theme-toggle}.tsx`, `src/app/(app)/layout.tsx`, `src/lib/palette.ts` (+ test), `src/lib/pages.ts` (+ test)
- **Overview:** `src/app/(app)/overview/{page,overview-cards}.tsx`, `src/components/dashboard/kpi-card.tsx`, `src/components/charts/sparkline.tsx`, `src/lib/overview.ts` (+ test)
- **Maps:**
  - `src/components/charts/{state-map,map-with-bars}.tsx`, `src/lib/classes.ts` (+ test);
  - `src/lib/geo/{brazil-states.json,README.md,brazil-states.test.ts}`, `scripts/build-brazil-shapes.mjs`.
- **Restyle:** `src/components/dashboard/{chart-frame,stat,filter-bar,states,data-table}.tsx`, `src/components/shell/data-clock.tsx`, `src/components/page/page-header.tsx`, `src/components/brand/contour-art.tsx`, `src/app/login/*`, `src/components/chat/*`, the page files under `src/app/(app)/`
- **Charts:** `src/components/charts/{echart,bar-chart,line-chart,heatmap-chart,scatter-chart}.tsx`
- **Registry and docs:** `src/lib/trace/charts.json`, `scripts/trace-docs.mjs`, `docs/dashboards/traceability.md`
- **e2e:** `e2e/{layout,shell,load,refresh-screenshots}.spec.ts` (new); `e2e/{support,quality,roles,session}.ts|spec.ts` (updated)
- **API:**
  - `services/api/src/coreops_api/{db,config,main,connection_budget}.py` and the 8 route modules;
  - `services/api/tests/{test_pool,test_connection_budget}.py`.
- **Pipelines:** `pipelines/src/coreops_pipelines/trace_check.py`, `pipelines/tests/test_trace_check.py`
- **Config:** `.env.example`, `infra/docker-compose.yml`, `apps/web/package.json` and `pnpm-lock.yaml` (Instrument Sans 5.3.0 replaces Source Sans 3), `.prettierignore`
- **Docs:** `README.md`, `docs/architecture.md`, `CLAUDE.md` (the Phase 4.5 entry; a Phase 7 decision on Overview's requests and pool sizing), `docs/plans/phase-4.5.md`, `docs/phase-reports/phase-4.5{.md,-checkpoint.md}`, `docs/phase-reports/phase-4.5/{directions.md,directions/,checkpoint/,before/,after/}`, `docs/learning/phase-4.5.md`

## How to run it
```bash
make up                                    # dev stack; open http://localhost:3001
docker compose -f infra/docker-compose.yml -f infra/docker-compose.e2e.yml --env-file .env up -d --build --wait
                                           # the production build (what the screenshots and e2e used)
cd apps/web && pnpm test                   # unit and component tests
cd apps/web && pnpm e2e                    # end to end against the running stack
cd apps/web && SHOTS=final SCREENSHOT_DIR=../../docs/phase-reports/phase-4.5/after pnpm exec playwright test e2e/refresh-screenshots.spec.ts --workers 1
make trace-check                           # chart SQL against the API, Overview periods included
uv run pytest -q                           # add TEST_DATABASE_URL for the database tests
node apps/web/scripts/build-brazil-shapes.mjs <ne_10m_admin_1_states_provinces.shp>   # rebuild the map shapes
```

## Tests
All run on 2026-12-01, against the production build on the real marts unless noted.
- `pnpm test` (Vitest) → **25 files, 324 passed**. Before this phase: 210. The new tests cover:
  - tokens: every text and control contrast pair in both themes, ramp low ends ≥ 2:1, dark ramp tops saturated and not near-white;
  - the theme hook, the palette (8), Overview arithmetic (10), quintile classes (5) and the shapes file (4).
- `uv run pytest -q` with `TEST_DATABASE_URL` → **633 passed, 6 skipped**. That includes `test_pool.py` (Overview's 11 calls from 4 sessions at once, on a pool of 2 and on the default 15) and `test_connection_budget.py` (4).
- `pnpm exec playwright test --workers 2` (CI's setting) → **46 passed, 14 skipped, 0 failed**. The API logged 0 `audit_write_failed` errors during the run.
  - The 14 skipped are the screenshot specs (8, run separately) and 6 chat tests that send questions to the model; this local stack uses the real model, and CI runs those with its scripted model.
  - Covered: `layout.spec` (5 pages × 5 widths × 2 themes, plus the map panel), `shell.spec` (palette, theme toggle, charts repainting without a reload), `load.spec` (6 sessions open Overview at once), `quality.spec` (axe and CSP in both themes on Overview, the four dashboards, Ask, a document page, the open palette and sign-in; keyboard; 390 px), roles, session and chat navigation.
- `make trace-check` → `trace_check_done charts=29 failed=[]`, **4,345 values compared**. That includes both Overview periods, both period AOVs to the cent, the three sparkline series and all four maps. Chat parity: 10 checks, 798 values, none failed.
- `make contract-test` → 6 passed. `pnpm typecheck`, `eslint src e2e scripts`, `pnpm format:check` and `pnpm trace:docs --check` are clean. ruff, `ruff format --check` and mypy (78 API files) are clean. The OpenAPI spec is unchanged.
- **Palette checks** (dataviz `validate_palette.js`): series, negative and caution (`--pairs all`, against each theme's surface) pass all checks. Worst colour-blind ΔE is 12.7 in light (deutan) and 10.1 in dark (protan); worst normal-vision ΔE is 19.5 and 20.3. All four ramps pass `--ordinal`, with low ends at 2.12:1 (light sequential), 2.22:1 (light late rate), 2.27:1 (dark sequential) and 2.07:1 (dark late rate).
- **Guards proved to catch the old defects:**
  - Forcing `white-space: nowrap` on Delivery's headline fails `layout.spec` ("value overflows its box").
  - Emptying a chart's SVG fails `chartsSettled()` ("charts with no drawn marks: sales-gmv-trend").
- **Shapes rebuild:** the full rebuild from a fresh Natural Earth download (SHA-256 matching the README) reproduced the committed file byte for byte. The download was deleted afterwards.

**CI on PR #6, first run (2026-12-01):** `Web end-to-end (Playwright)` failed and the other five checks passed.
- **What failed:** one test, twice (first run and retry), the dark-theme axe check, on one `color-contrast` violation on `/overview`.
- **Cause, a real app bug:** with CI's fixture data an Overview card got worse ("−0.33 points, lower (worse)"). That text used the chart's negative colour, 4.21:1 on the dark panel, under 4.5:1. The real marts have no "worse" headline change, so it never showed locally. The token tests checked that colour only on its tint and as a chart mark.
- **Fix:** a `negativeText` token (dark `#E06C99`, 5.17:1 on the panel), used for "worse" and error text. Four new token tests check it on surface, paper, sunken and its wash, in both themes; with the old colour they fail.
- **Reproduced and confirmed under CI's conditions:** a throwaway clone with CI's `.env` (placeholders allowed, scripted chatbot), its own compose project and the fixture marts (dbt PASS=182).
  - Before the fix: the same failure, 4.21:1 on the same text.
  - After: `CI=true pnpm e2e` gave 52 passed and 0 failed (the six scripted chat tests included). trace-check gave 29 checks with none failed; chat parity 10 with none failed. The screenshot step passed 4.
- **No test was changed for this.**

## Acceptance criteria
- **[PASS]** Three directions prototyped on sign-in and Sales (real data, desktop and phone, light and dark) on a throwaway branch; Rohit picked one. Evidence: `docs/phase-reports/phase-4.5/directions.md` and its 35 screenshots, with a correction note for the two defects missed then.
- **[PASS]** Design system: colour tokens (light and dark), type scale, spacing, radius, elevation and motion; chart colours validated for contrast and colour blindness in both themes. Evidence: `tokens.ts`, `tokens.test.ts` (in the 324), and the validator results above.
- **[PASS]** App shell with navigation, top bar and a Cmd+K palette for pages and Ask CoreOps. Evidence: `shell.spec.ts` covers Ctrl+K and Enter, arrow keys and Esc, the question hand-off (filled in, not sent, not in the URL) and support never seeing Sales; `palette.test.ts`.
- **[PASS]** Overview per role with sparklines and change against the previous period; rate changes from the API's figures for both periods, the browser summing only additive fields. Evidence: `lib/overview.ts` (+ tests); trace-check `overview-*-periods[...]` for both periods; screenshots `after/overview-*` and `checkpoint/overview-support-1280-light.png`.
- **[PASS]** A Brazil map by state for GMV and late rate, shapes embedded locally with source and licence stated, no external requests. Evidence:
  - `src/lib/geo/README.md` (Natural Earth 5.1.1, public domain, with hashes);
  - `brazil-states.test.ts` (27 features, codes equal to the 27 UF codes);
  - CSP unchanged, with no violations in `quality.spec`;
  - maps in `after/overview-*`, `after/sales-*` and `after/delivery-*`.
- **[PASS]** Restyled KPI cards, charts, tables, filter bar, Ask CoreOps and sign-in, with motion that respects `prefers-reduced-motion`. Evidence: the 40 screenshots in `after/`. Motion is limited to the disclosure chevron, skeleton pulse and chart drawing, all off under reduced motion (global CSS rule; charts check the media query).
- **[PASS]** Every trust feature stays visible: data clock, n, small-sample marks, clipping and maturity notes, "Filters applied", Source. Evidence:
  - `layout.spec` asserts the data clock on every page, and "Filters applied" and Source on every panel, at 5 widths in both themes;
  - screenshots show the hatched small samples (`after/delivery-1280-*`), partial months, clip notes and the heatmap's parts note.
- **[PASS]** No hard-coded numbers; every new chart in the registry and covered by `make trace-check`. Evidence: 10 new `charts.json` entries; trace-check 29 checks, none failed.
- **[PASS]** WCAG 2.2 AA in both themes, axe clean, keyboard navigation, usable at 360 px. Evidence:
  - axe (WCAG 2.0, 2.1 and 2.2 A and AA tags) reports no serious or critical issue on every page in both themes and with the palette open;
  - the token contrast tests;
  - keyboard tests (skip link, filter disclosure, palette, rail);
  - no horizontal scroll at 360 px in `layout.spec`.
  - Limit: the axe gate fails on serious and critical findings only, as in Phase 3.
- **[PASS]** CSP unchanged: no external fonts, scripts or images. Evidence: `src/lib/security/headers.ts` is unchanged; `quality.spec` checks the CSP on the production build and sees no violations in either theme; the font is self-hosted and the shapes are bundled.
- **[PASS]** All existing tests and e2e pass. Evidence: the Tests section. The planned test changes are listed below.
- **[PASS]** Before and after screenshots in `docs/phase-reports/phase-4.5/`. Evidence:
  - `before/` (11, `main`'s production build, the Phase 3 set);
  - `after/` (40, this branch's production build: 8 pages at 1280 and 360 in both themes, plus filtered, empty, 403 and session-expired in both themes);
  - all viewed.

**Test changes:**
- `roles.spec`: the landing page is `/overview`.
- `quality.spec`: Tabs to the filter disclosure and opens it; the loops cover Overview, Ask, a document page, both themes and the palette.
- `session.spec`: opens the filters first.
- `support.ts`: `chartsSettled` waits for drawn marks; new `openFilters`.

## Shortcuts, stubs or anything faked
- **No chart-error screenshot.** Nothing on the real marts makes a chart fail without faking a failure. The error states are covered by component tests (`dashboard.test.tsx`), and the after set has the empty, 403 and session-expired states.
- **The "before" set has no Overview, Ask or document page,** because `main`'s screenshot spec doesn't take them (Overview didn't exist before this phase).
- **Chat tests that ask the model ran only in CI's scripted mode,** not locally. The local stack uses the real model, and the API refuses scripted mode with real secrets.
  - My one accidental local run cost USD 0.097706 (16 calls, 7 questions, 2026-11-19 20:42 to 20:43 UTC).
  - The 18:21 UTC calls that day were Rohit's own manual checks.
  - Details in the checkpoint report.
- **Dark ramps have six steps, light ramps seven.** A bright, saturated top leaves room for only six steps 0.06 apart in lightness.
- **Late-rate map on a linear scale,** as you allowed, since it spreads well; only the GMV maps use quintiles.
- **The startup budget check counts one API process.** Scaling to several replicas needs the pool sized per replica (CLAUDE.md, Phase 7 decisions).
- **mapshaper runs on demand** via `pnpm dlx mapshaper@0.8.5` (MPL-2.0, build-time only), not as a dev dependency, because it pulls native build dependencies. The script checks the output's hash.
- **Satisfaction's two-column row** leaves white space under "Reviews by score", because the grid stretches both panels to the taller one's height.
- **Two planned motions weren't built:** the page-load reveal of the headline row and the cross-fade on a theme change (plan, section 5). Motion is limited to the disclosure chevron, the loading pulse and chart drawing.
- **Changes to API code in a design phase:** the connection fix (approved by Rohit on 2026-12-01).
- Branch protection on `main` is still not applied (carried over from Phase 1: private repo on the free plan). That changes when the repo becomes public.
- No `TODO(stub)` added.

## Open questions for Rohit
1. Merge: the phase branch is pushed with a PR open. Once CI is green it's ready for your review and merge; the deadline is Thursday midday.
2. After the repo goes public, should branch protection (`infra/github/branch-protection.json`, six required checks) be applied? Public repos on the free plan allow it.

## Suggested next step
Review and merge the PR, then plan Phase 5 (agents and verifier).
