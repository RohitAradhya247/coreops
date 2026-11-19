# Phase 4.5 plan, step 2: full design refresh (Atlas, with Signal's top bar and panel footer)

## Context
Approved by Rohit on 2026-11-19, with four additions now folded in: the map shapes test, the note on every map, the checkpoint after Sales, and saving this file as the first commit. Step 1 (three prototype directions) is recorded in `docs/phase-reports/phase-4.5/directions.md`.

Step 1 compared three prototype directions on a throwaway branch. Rohit picked **Atlas** (mineral palette, Instrument Sans, contour sign-in, legend-strip data clock, ochre left-rule notes, collapsible filters) plus two things from **Signal**: the top bar holding Cmd+K and the account, and the chart panel footer as the one home for "Filters applied", "Show the numbers as a table" and Source, in a light panel treatment that suits Atlas. Navigation stays Atlas's labelled left rail.

Step 2 builds this for real across every page, adds a working Cmd+K palette, a role-based Overview landing page with sparklines and period-over-period change, and a Brazil state map, while keeping every Phase 3 trust feature visible.

Step 1 left five defects that this plan must fix and guard against:
1. Headline numerals overflow and overlap at 1280 px (Atlas Delivery: "10.9 days · 24.0 days" runs into "12.1 days early"). My last-round `whitespace-nowrap` caused it, and I didn't re-inspect after the final retake.
2. Every heatmap ramp's light end is 1.1–1.2:1 against its surface, under the 2:1 floor, including today's production ramp.
3. Charts pick colours once at load and don't follow a theme change.
4. Screenshots came from the dev server, and the CSP check ran there (dev CSP allows inline styles, so the new nonce'd `<style>` was never tested).
5. Signal's dark Delivery screenshots have blank charts: `chartsSettled()` only waits for skeletons to go, not for ECharts to draw. Combined with (1), the manual self-critique wasn't enough, so both become automated checks.

## Branches and housekeeping
- Work on `phase-4.5-design-refresh` (already holds the CLAUDE.md Phase 4.5 commit), cut from `main` at `62c506d`.
- Before deleting the throwaway branch, copy `docs/phase-reports/phase-4.5/directions.md` and its 35 screenshots onto the phase branch as the Step 1 record, with a correction note naming defects 1 and 5 and the false "checked every screenshot" claim. Then `git branch -D claude/phase-4.5-directions` (local only, never pushed).
- The phase branch starts from `main`'s code, not the prototype: I port the pieces worth keeping (token emitter, CSS-variable chart colours, contour artwork, legend-strip clock, ochre notes) by hand. The `?direction=` switch, the `co_direction` cookie, `server/direction.ts` and the per-direction variants are not carried over.
- Fonts: keep only `@fontsource-variable/instrument-sans@5.3.0` (OFL 1.1). Source Sans 3 is removed once nothing uses it.
- Small commits per section below; PR only when you say.

## Order of work and checkpoint
1. First commit: this plan saved as `docs/plans/phase-4.5.md` (`docs/plans/phase-4.md` untouched), plus the Step 1 record copy.
2. Design system (section 1), app shell with Cmd+K and theme toggle (section 2), Overview (section 3, with its map from section 4), and the Sales restyle (section 5 applied to Sales, including its map), with the automated checks from section 6 those pages need.
3. **Checkpoint, then STOP:** production-build screenshots of sign-in, Overview and Sales at 1280 and 360 in light and dark; run the layout (no overlap at 1440/1280/1024/768/360) and chart-render checks; view every screenshot; report results. Wait for Rohit's review before restyling anything else.
4. After approval: Delivery (with its map), Satisfaction, Sellers, Ask, docs, 403, empty, error and session states; the remaining checks; report and screenshots (section 7).

## 1. Design system (`apps/web/src/lib/theme/`)
- **`tokens.ts` stays the one source.** One `LIGHT` and one `DARK` token set (Atlas values from Step 1, re-validated), keyed by role, not hue: paper, surface, sunken, ink ×3, rule, control, primary, primaryStrong, onPrimary, negative, caution, cautionText, washes ×3, hero ×3, contour accents ×2, sequential ramp, and a new diverging pair only if the Overview's change marks need one (no: change marks use text + arrow + sign, see section 3).
- **Non-colour tokens** in the same module, emitted as CSS variables and mapped in `globals.css` `@theme`:
  - type scale (Instrument Sans, 1.2 ratio from 16 px): 12, 13, 14, 16, 18, 20, 24, 28, 34, 40 px, each with line-height and tracking; figures use `tabular-nums`;
  - spacing on a 4 px base; radius: 4 (controls), 8 (panels), 12 (dialogs), full (pills);
  - elevation: e0 flat, e1 panel (1 px rule, no shadow), e2 popover/palette (shadow in light, lighter surface + rule in dark);
  - motion: 120 / 200 / 320 ms, one standard easing; everything off under `prefers-reduced-motion` (the existing global rule stays, and JS motion checks the same media query).
- **Themes:** default follows the system; a toggle (System / Light / Dark) in the top bar sets a `co_theme` cookie, so the server renders `data-theme` on `<html>` with no flash. CSS: `:root` light, `:root[data-theme=dark]` dark, and `@media (prefers-color-scheme: dark) { :root:not([data-theme=light]) }` dark. Emitted as one nonce'd `<style>` from the root layout (the Step 1 mechanism), CSP unchanged.
- **Heatmap ramp fix (defect 2):** start the ramp at a step that clears 2:1 against the panel surface in each theme, keep 7 monotone steps with ΔL ≥ 0.06, and draw cells with no value as hatched "No data" rather than the lightest colour.
- **Automated colour checks:** a new `tokens.test.ts` computes WCAG contrast for every text/control pair (4.5:1 text, 3:1 controls and focus ring) and the ramp's light end (≥ 2:1) in both themes, so a token edit that breaks contrast fails CI. The dataviz `validate_palette.js` run (series/negative/caution `--pairs all`, ramps `--ordinal`, both themes) is recorded in the report; the existing colour-literal test stays.
- **Charts follow the theme (defect 3):** a `useChartTheme()` hook in `components/charts/` returns the current token values and a version number; it re-reads on `matchMedia('(prefers-color-scheme: dark)')` change and on a `MutationObserver` for `data-theme`. Each chart's option `useMemo` depends on it, so a theme change re-renders every chart. `CHART_COLORS` becomes a function of the theme, not a module constant. A component test flips `data-theme` and asserts the option's series colour changes; an e2e test toggles the theme and checks a chart's SVG fill changes without a reload.

## 2. App shell
- **Left rail** (Atlas): labelled links with icons from the page registry (`lib/pages.ts`), Overview first, Ask under "Assistant"; phone: hidden behind the menu button.
- **Top bar** (Signal's, Atlas styling): Cmd+K trigger ("Search pages or ask CoreOps", shows ⌘K or Ctrl K by platform), theme toggle, account (email, role, session timer with its 2-minute warning, sign out). Phone: brand, search icon, menu button.
- **Cmd+K palette** (`components/shell/command-palette.tsx`, client): opens on ⌘K / Ctrl+K and from the trigger; a modal dialog (`@base-ui/react` Dialog, already a dependency, for focus trap and Esc) with a combobox input and a listbox following the WAI-ARIA combobox pattern (arrow keys, Enter, Home/End, `aria-activedescendant`). Items: the pages this role can open (from `pagesFor(permissions)`, carrying filters with the existing `hrefWithFilters`), and "Ask CoreOps: <typed text>" when the role can open Ask. Asking prefills the Ask box via `sessionStorage` (not the URL, so questions don't land in logs or history) and focuses it; it never sends on its own, since a question costs money. Unit tests for filtering and ordering; e2e for keyboard open, search, navigate, ask hand-off, and that support never sees Sales.
- **Footer** keeps the Olist CC BY-NC-SA credit; adds the map shapes' source and licence on pages with the map.

## 3. Overview landing page (`/overview`, new registry page)
- A new `PAGES` entry (`kind: "home"`, permission `summary:read`, which every role has) placed first, so `landingPath` (`lib/pages.ts:91`) sends every role to `/overview`. It sits in its own "Home" nav group, so the "Dashboards" nav still holds exactly the four dashboards `roles.spec.ts` expects. Cards are shown only where the role has the permission:
  - exec, analyst, admin (`sales:read` + `summary:read`): GMV, orders, average order value, late delivery rate, average review score;
  - support (`summary:read` only): late delivery rate, average delivery time, average review score, reviews.
- **Periods (your choice: 90 vs the 90 before):** sales cards use the 90 days ending on the as-of date vs the 90 days before; delivery and review cards use the 90 days ending on the maturity cut-off vs the 90 before, so neither period counts immature orders. The ranges are computed from `/v1/meta/as-of` and printed on each card; the API's `scope.effective_date_*` is shown if it clipped anything.
- **Where each number comes from:**
  - GMV, orders: `/v1/sales/daily?grain=day` per period, summed in the browser (additive);
  - AOV: per period from the same rows with the existing `headlineAov` integer-cents rule (the one documented browser exception, already in trace-check);
  - late rate, average delivery days: `/v1/deliveries/summary?group_by=none` once per period, n = `delivered_orders`;
  - average score, reviews: `/v1/reviews/summary?group_by=none` once per period, n = `reviews`.
  The browser never averages or re-derives a rate; it only subtracts the two API figures. Additive changes are shown as %, rates as percentage points, averages in their unit (days, points of score).
- **Each card** shows the current value, the previous value, the change with sign, arrow and the word "higher"/"lower" (and "better"/"worse" where the direction is unambiguous: late rate, delivery days, score), both n, small-sample marks under 30, never colour alone.
- **Sparklines:** monthly over the core window from `/v1/sales/daily?grain=month`, `/v1/deliveries/summary?group_by=month` and `/v1/reviews/summary?group_by=month`; partial months hollow (`lib/periods.ts`); an accessible description and a table toggle in the card footer.
- **Registry and trace-check:** each card and sparkline is a `charts.json` entry. `check` gains an optional `periods` list (`current`, `previous`), resolved by `trace_check.py` from `marts.meta_as_of` the same way the page resolves them, and each period is compared with the existing `sum`/`rows` kinds; the AOV cards reuse `aov_views`. `scripts/trace-docs.mjs` learns the Overview page title and the period rule; `traceability.md` is regenerated.

## 4. Brazil map
- **Shapes:** the 27 federative units from Natural Earth's admin-1 states and provinces (public domain), filtered to Brazil, simplified (target under 150 KB) and committed as `apps/web/src/lib/geo/brazil-states.json` with a `README` stating source, version, licence and the exact commands. A script (`scripts/build-brazil-shapes.mjs`) reproduces it from the downloaded source. The browser loads it from the bundle: no external requests, CSP unchanged. Downloading the source file was approved with this plan (see Decided with Rohit).
- **Chart:** ECharts `MapChart` + `GeoComponent` registered locally; one map component with a measure switch (GMV, late rate) as two links that keep the URL filters. GMV uses the sequential ramp; late rate uses a negative-hue sequential ramp (both validated). States under 30 delivered orders are hatched and labelled; states with no value are "No data". Hover and focusable-table fallback: the data table toggle lists every state with value and n.
- **Shapes test** (Vitest, `lib/geo/brazil-states.test.ts`): the committed file has exactly 27 features; their codes equal the 27 UF codes the marts and `lib/filters.ts` `STATES` use (including DF); and every state code in the data (`STATES`, checked against a real API response in e2e) has a shape. Any mismatch fails.
- **Every map shows the note** "Shaded by state; area doesn't reflect order volume." in its ochre-rule notes, and the ranked bar charts stay next to each map.
- **Where:** on Overview (a GMV/late-rate switch for sales roles, late rate only for support) and above the state bar charts on Sales (GMV) and Delivery (late rate). Data: `/v1/sales/by-category-state?group_by=customer_state` and `/v1/deliveries/summary?group_by=customer_state`, the same params as the bar charts; each map is a registry entry with a `rows` check keyed by state.

## 5. Restyle every page and component
- **Chart panel** (`components/dashboard/chart-frame.tsx`): surface background, 1 px rule, 8 px radius, no shadow; title, optional subtitle, ochre left-rule notes, the chart, then a **footer** with "Filters applied" on the left and "Show the numbers as a table" and "Source" as small bordered buttons on the right; an open panel expands full width under the footer. Same footer on headline panels, the map and Overview cards.
- **Headline figures (defect 1):** `StatRow` becomes a grid of `repeat(auto-fit, minmax(min(100%, 14rem), 1fr))`; numerals use `clamp()` sizes and are allowed to wrap only at chosen points (a two-value stat such as "10.9 days · 24.0 days" renders as two labelled lines, median and 90th percentile); no `nowrap`. Same component on Sales, Delivery, Satisfaction, Overview.
- **Data clock:** the legend strip on every page, wrapping to stacked rows on phones.
- **Filter bar:** date presets always visible; the form in a disclosure that is **open by default whenever any filter differs from the default or a filter was ignored**, with the summary listing the current filters. The keyboard e2e opens it first, keeping its intent (Tab reaches every filter, Enter applies).
- **Tables, states, skeletons, 403, empty, error, ignored-filter notices, session-expired, docs pages, Ask CoreOps** (chat panel, answer card with SQL, n and citations, suggestions, recent questions): restyled with the same tokens; no content removed.
- **Sign-in:** Atlas contour split screen; notices and errors unchanged in wording.
- **Motion:** one page-load reveal of the headline row and theme cross-fade on toggle (both off under reduced motion); no per-card hover animations.

## 6. Automated checks (defects 4 and 5, and the trust rules)
- **Charts render before screenshots:** `EChart` sets `data-chart-ready="true"` on ECharts' `finished` event after the last `setOption`; `chartsSettled()` in `e2e/support.ts` waits until every chart figure is ready and its SVG contains drawn marks (paths/rects with a non-transparent fill beyond axes and grid), and fails with the chart id if not. Root-cause the Step 1 blank charts (likely the font-load re-apply racing the capture) and fix it.
- **No overlap:** an e2e `layout.spec.ts` visits Overview, Sales, Delivery, Satisfaction and Sellers at 1440, 1280, 1024, 768 and 360 px, in both themes, and asserts that no two `[data-stat]` boxes intersect, every stat value fits its box (`scrollWidth <= clientWidth`), and the page has no horizontal scroll.
- **Trust marks present:** the same spec asserts on every chart panel: a "Filters applied" footer, a Source button, a table toggle where the chart has a table, and the data clock on every page.
- **Production only:** screenshots and the CSP/axe checks run against the production build (`infra/docker-compose.e2e.yml`); the screenshot spec refuses to run if the page has Next's dev overlay (`nextjs-portal`) or `NODE_ENV` isn't production, so no dev badge can slip in. CSP: no violations in either theme, with the palette open, on every page.
- **Accessibility:** axe (WCAG 2.0/2.1/2.2 A and AA) on every page in both themes and with the palette open; keyboard tests for the palette, theme toggle, filter disclosure and rail; 360 px checks.
- **Existing suites:** all Vitest, Playwright, pytest, `make trace-check`, `make contract-test`, lint, format and type checks pass. Labels, headings, roles and data attributes the tests use are kept (h1 titles, "About this data", `[data-chart]`, `[data-failure]`, `[data-answer]`, "Filters applied", "Show the numbers as a table", "Source", "SQL that ran", "Sources", "Open menu", "Sign out", "Skip to content", the "Dashboards" and "Assistant" nav names). Planned test changes, each named in the report:
  - `roles.spec.ts`: the landing path becomes `/overview` for every role;
  - `quality.spec.ts`: the keyboard test opens the filter disclosure when it is closed and gets a higher Tab budget (the top bar adds the search, theme and sign-out stops); the axe and CSP loops add `/overview`, `/ask`, a doc page, both themes and the open palette;
  - `screenshots.spec.ts`: new shot list and the production-build guard.

## 7. Report and screenshots
- `docs/phase-reports/phase-4.5.md` in the CLAUDE.md format, `docs/learning/phase-4.5.md`, README and `docs/architecture.md` updates (theme, palette, map data licence).
- Before and after, both from production builds on the real marts: before from `main`, after from the branch, for sign-in, Overview (after only), the four dashboards, Ask, a doc page, 403, empty, error and session-expired states, at 1280 and 360, after in light and dark, into `docs/phase-reports/phase-4.5/`. I view every one before writing the report, and the automated checks above must pass on the run that produced them.

## Decided with Rohit (2026-11-19)
- Map shapes: Natural Earth admin-1 (public domain), simplified with `mapshaper@0.8.5`, run on demand with `pnpm dlx` rather than as a dev dependency (it pulls native build dependencies; its licence is MPL-2.0, not MIT as first written here; never shipped). Approving this plan approves downloading `ne_10m_admin_1_states_provinces.zip` (roughly 15 MB) from naturalearthdata.com once, into a scratch folder outside the repo; only the simplified Brazil file is committed.
- Overview periods: 90 days vs the 90 days before.

## Verification
- `pnpm test`, `pnpm lint`, `pnpm typecheck`, `pnpm format:check`, `pnpm build`, `pnpm trace:docs --check`; `uv run pytest -q`, ruff, mypy.
- Production stack: `docker compose -f infra/docker-compose.yml -f infra/docker-compose.e2e.yml --env-file .env up -d --build --wait`, then `pnpm e2e` (all specs including the new layout, palette, theme and render checks), then the screenshot spec.
- `make trace-check` on the real marts covering Overview cards, sparklines and both maps; `make contract-test`.
- dataviz validator output and `tokens.test.ts` results in the report.
- CI: all six checks green on the PR before asking for review.
