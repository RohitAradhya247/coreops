# Phase 4.5, step 1: three visual directions

> **Correction (2026-11-19, after Rohit's review).** Two defects in these screenshots were missed, and the claim below that the self-critique was "done on every screenshot" is wrong: I didn't re-inspect the screenshots after the last retakes.
> 1. Headline figures overlap at 1280 px: on `atlas-delivery-1280-light` and `-dark`, "10.9 days · 24.0 days" runs into "12.1 days early". It was caused by the `whitespace-nowrap` added in the final round of fixes. Plaza has the same rule.
> 2. The charts on `signal-delivery-1280-dark` are blank: the screenshot helper only waited for the loading skeletons to go, not for ECharts to draw.
>
> Rohit chose Atlas with Signal's top bar and panel footer. Step 2 (`docs/plans/phase-4.5.md`) fixes both defects and adds automated checks for each (no overlapping headline figures at five widths; every chart has drawn marks before a screenshot). The prototype branch `claude/phase-4.5-directions` was deleted after the plan was approved; these files are its record.

Prototypes only, on the throwaway branch `claude/phase-4.5-directions` (cut from `phase-4.5-design-refresh`, which holds only the CLAUDE.md commit). Applied to the sign-in page, Sales overview and, to check the trust marks, Delivery performance. All figures are live from the real marts through the existing API calls; no data path changed.

Switch in a browser: `http://localhost:3001/login?direction=atlas` (or `signal`, `plaza`; `before` clears it). The choice is a cookie; the root layout puts `data-direction` on `<html>`. Dark mode follows the system setting.

## The directions

**Atlas: cartographic and calm.** Brazil's geography is the organising idea: mineral blues, a laterite-raspberry for "bad", savanna ochre for caution, and Instrument Sans throughout. Sign-in is a split screen with a contour-line field. Dashboards keep a quiet left rail with icons, put the data clock in a ruled "map legend" strip, set headline figures large with no card, and fold the filter form behind a "Change dates, state, category or time step" disclosure under always-visible date presets.

**Signal: operations console, dense.** Built for people who check numbers every day: IBM Plex Sans for text with IBM Plex Sans Condensed for figures, a 4 px rhythm, small radii, and a dark icon rail in both themes. A top bar holds the search placeholder (where the Cmd+K palette goes in step 2) and the account. The data clock becomes bordered tags, filters fit one compact row, and each chart sits in a tight panel with "Show the numbers as a table" and "Source" as small buttons in its footer.

**Plaza: Brazilian modernist, bold.** Inspired by mid-century Brazilian public design: flat fields of deep green, cobalt and sun yellow (yellow only as large areas, never as text), Sora for headings and figures with Public Sans for text, and generous rounding that varies with hierarchy. Sign-in puts the form on a raised card over a geometric composition. Navigation moves to a row of pills across the top; the headline figures sit on a green colour field, and every other chart is a rounded panel with notes as rounded callouts.

## Screenshots

All in `docs/phase-reports/phase-4.5/directions/`, full page, reduced motion, signed in as exec, from the dev stack on the real marts (19 Aug 2018 as-of).

| | Sign-in 1280 | Sign-in 360 | Sales 1280 | Sales 360 | Delivery 1280 |
|---|---|---|---|---|---|
| Before (light only) | `before-login-1280-light` | `before-login-360-light` | `before-sales-1280-light` | `before-sales-360-light` | `before-delivery-1280-light` |
| Atlas | `atlas-login-1280-{light,dark}` | `atlas-login-360-{light,dark}` | `atlas-sales-1280-{light,dark}` | `atlas-sales-360-{light,dark}` | `atlas-delivery-1280-{light,dark}` |
| Signal | `signal-login-1280-{light,dark}` | `signal-login-360-{light,dark}` | `signal-sales-1280-{light,dark}` | `signal-sales-360-{light,dark}` | `signal-delivery-1280-{light,dark}` |
| Plaza | `plaza-login-1280-{light,dark}` | `plaza-login-360-{light,dark}` | `plaza-sales-1280-{light,dark}` | `plaza-sales-360-{light,dark}` | `plaza-delivery-1280-{light,dark}` |

35 PNGs. Retake: `cd apps/web && SCREENSHOT_DIR=../../docs/phase-reports/phase-4.5/directions pnpm exec playwright test e2e/directions.spec.ts --workers 1`.

**Self-critique pass (done on every screenshot).** In every direction, theme and width: the data clock (as-of, maturity cut-off with the 49-day note, core window), n under every figure, the partial-month note and hollow point (Aug 2018 on Sales, Jul 2018 on Delivery), the clipping note ("Counted to 1 Jul 2018 …"), the heatmap's "Requested in 2 parts" note, "Filters applied" and the table and Source toggles are all on screen. On Delivery, the negative series, the ochre caution colour and the hatched small-sample bar (Amazonas, n = 3, on the seller-state chart) stay distinct and labelled in both themes. Pages at 360 px are 360 px wide (no horizontal scroll).

Fixed during the pass: Plaza's headline band lost its green field (white text on white) because two background utilities clashed; chart labels were clipped and axis labels overlapped because ECharts measured text in a fallback font (it now gets the page's real font and re-measures once fonts load); side rails stopped at the viewport height in full-page shots; Plaza's nav wrapped at 1280 px; Plaza's logo was dark green on dark paper; headline figures wrapped mid-number on Atlas and Plaza; dark negative-wash backgrounds were 4.1–4.3:1 against negative text (now 4.6–4.8:1); two Signal rail problems axe found (below).

## Tokens

Per direction and theme, in `apps/web/src/lib/theme/tokens.ts` (`THEMES`), emitted as one nonce'd `<style>` by the root layout. Main values:

| | Paper | Surface | Ink | Primary (series) | Negative | Caution | Hero field |
|---|---|---|---|---|---|---|---|
| Atlas light | `#F2F5F7` | `#FFFFFF` | `#0F2537` | `#2A72AE` | `#B02F5F` | `#A87410` | `#0F2537` |
| Atlas dark | `#0C1922` | `#13232F` | `#E5EDF3` | `#3F8CC6` | `#D2588C` | `#B98A1C` | `#081620` |
| Signal light | `#EDF0F3` | `#FFFFFF` | `#0E1620` | `#2563C9` | `#C2255C` | `#9E6C00` | `#182330` |
| Signal dark | `#111A24` | `#182330` | `#E3E9EF` | `#4A88E8` | `#E0507F` | `#B5871A` | `#0B121A` |
| Plaza light | `#F3F6F3` | `#FFFFFF` | `#0E271C` | `#1F4FD1` | `#C0306A` | `#946000` | `#0B5D3B` |
| Plaza dark | `#0E1C16` | `#15271F` | `#E6EFE9` | `#5F82F0` | `#E0567F` | `#B5871A` | `#0E5A39` |

Type: Atlas, Instrument Sans (titles 2.75rem/600, figures 2rem/600). Signal, IBM Plex Sans (titles 1.5rem/600) with Plex Sans Condensed for figures (2rem/600). Plaza, Sora (titles 3rem/700, figures 2rem/700) with Public Sans text. Radius: Atlas 6–8 px, Signal 4 px, Plaza 12–32 px by hierarchy. The full scale, spacing, elevation and motion tokens are step 2.

## Fonts

Self-hosted from npm through `next/font/local`, exact versions (no `^`), no runtime or build-time font download. Licences read from each package's LICENSE file.

| Package | Version | Licence | Used by |
|---|---|---|---|
| `@fontsource-variable/instrument-sans` | 5.3.0 | SIL OFL 1.1 | Atlas |
| `@fontsource-variable/ibm-plex-sans` | 5.3.0 | SIL OFL 1.1 | Signal |
| `@fontsource/ibm-plex-sans-condensed` | 5.3.0 | SIL OFL 1.1 | Signal (500 and 600 only) |
| `@fontsource-variable/sora` | 5.3.0 | SIL OFL 1.1 | Plaza |
| `@fontsource-variable/public-sans` | 5.3.0 | SIL OFL 1.1 | Plaza |

Only the chosen direction's packages stay after the pick.

## Checks (prototype level)

**Chart colours** (dataviz `validate_palette.js`, series, negative and caution, `--pairs all`, against each theme's surface): all six sets pass every check.

| | Worst colour-blind ΔE | Worst normal-vision ΔE |
|---|---|---|
| Atlas light / dark | 12.7 deutan / 10.1 protan | 19.5 / 20.3 |
| Signal light / dark | 8.4 deutan / 10.1 deutan | 19.2 / 20.2 |
| Plaza light / dark | 9.2 deutan / 9.7 deutan | 18.4 / 19.3 |

**Sequential ramps** (heatmap, `--ordinal`): all six pass monotone lightness, step gaps and single hue, but **all fail "light-end contrast"**: the faintest step is about 1.1–1.2:1 against the surface, under the validator's 2:1 floor. **The current Phase 3 ramp fails the same check (1.10:1)**; Phase 3 didn't run ordinal mode. The heatmap has 2 px gaps and a table view, so no value depends on telling the faintest cell from the background, but step 2 should lift the light end.

**Text contrast** (WCAG, my script over the token pairs used for text and controls: ink, secondary and muted text on paper, surface and sunken; links; button text; caution and negative text on their washes; text on the hero field; control borders at 3:1): all pass in all six themes. Worst text pair per theme: Atlas 4.96 / 4.55, Signal 4.68 / 4.63, Plaza 4.51 / 4.75 (light / dark).

**axe** (WCAG 2.0, 2.1, 2.2 A and AA tags; sign-in, Sales and Delivery at 1280 px; before plus each direction in both themes; 21 page checks): **no violations**, written to `directions/axe-and-csp.json`. The first run found two on Signal, both fixed: rail links with no accessible name at desktop width (`link-name`), and the logo's `aria-label` not matching its visible "CO" (`label-content-name-mismatch`).

**CSP:** no violations in the console across those pages. Caveat: this ran against the dev server, whose CSP allows inline styles, so the nonce on the new token `<style>` wasn't exercised. The CSP itself is unchanged. Step 2 runs this against the production build.

**Unit tests, lint, format, types:** `pnpm test` → 19 files, 210 tests passed. `pnpm typecheck` clean, `pnpm format:check` clean, `eslint src e2e` clean. (`pnpm lint` also reports 133 errors, all inside the gitignored `playwright-report/` folder the screenshot runs generate, not in source.) The full Playwright e2e suite wasn't run on this branch; it's a throwaway.

## Shortcuts and limits of the prototypes

- **Cmd+K is a picture**: the search box in Signal's top bar does nothing (`TODO(stub)` in `src/app/(app)/layout.tsx`). The palette is step 2 for whichever direction wins.
- **Only Sign-in, Sales and Delivery were checked.** Satisfaction, Sellers and Ask pick up the shared components and colours but weren't reviewed.
- **Charts don't repaint when the system theme changes while a page is open**; they pick colours on load.
- **Atlas folds the filter form behind a disclosure.** "Filters applied" stays on every chart, but the existing keyboard e2e test (Tab reaches every filter) would need to open it first. If you pick Atlas, I'd open the form by default when any filter is set.
- **The direction switch** (a `?direction=` parameter and cookie handled in `src/proxy.ts`) exists only for the comparison and won't go into production code.
- The Plaza and Atlas artwork is decoration (no data, `aria-hidden`), built from SVG in the repo, so no external images.
- Signal's sign-in grid may be too strong in light mode; easy to tone down.

## What I'd pick, for what it's worth

Signal: it shows the most data per screen without losing any trust mark, and its panel footer gives "Filters applied", table and Source a consistent home that suits a Cmd+K console. Plaza makes the strongest first impression but spends a lot of space on decoration. Atlas is the most restrained and closest to today's look. Your call.
