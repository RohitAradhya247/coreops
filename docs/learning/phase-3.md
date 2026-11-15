# Phase 3, explained: the dashboards

## The short version
Phase 2 put a locked API in front of the marts. Phase 3 gives people a way in that doesn't involve curl: a sign-in page and four dashboards (sales, delivery, customer satisfaction, sellers). The hard parts weren't the charts. They were keeping the API token out of reach of browser JavaScript, making every number on screen honest about where it came from and how many orders it rests on, and making sure a role only ever sees what the API would let it see.

The path of one page view: browser → `server.mjs` (fixes the client address) → `proxy.ts` (security headers, "are you signed in?") → the page asks the API who you are → page guard (403 if your role can't open it) → each chart asks the API for its data, on the server → HTML with the charts' data goes back to the browser.

## The pieces, in the order a request meets them

### 1. The custom server (`server.mjs`, `src/server/client-address.mjs`)
The API limits failed logins per email and per IP address. Once logins come through the web server, the API sees the web server's address for everyone, so 20 typos across all users would lock everyone out. The fix is for the web server to tell the API the browser's address in the `X-Forwarded-For` header, and for the API to believe that header only from the web container's fixed address.

The catch: Next.js 16 copies a browser-sent `X-Forwarded-For` straight through, so a browser could claim any address it liked. So a small Node server sits in front of Next. Before Next sees a request, it deletes every header that can claim a client address (`X-Forwarded-For`, `X-Real-IP`, `Forwarded`, `True-Client-IP` and others), then sets `X-Forwarded-For` to exactly one address it vouches for: the address of whoever opened the TCP connection, or, if that is a trusted proxy (`WEB_TRUSTED_PROXIES`, Azure's ingress in Phase 7), the nearest address in that proxy's chain that isn't itself trusted. The logic lives in its own module with unit tests (forged header, trusted chain, untrusted proxy, IPv6, IPv4-mapped addresses), and an end-to-end test reads the audit log to prove a forged address never reaches the API.

**Local caveat:** through Docker Desktop, every browser on the Mac arrives from the same gateway address, so per-IP limits only mean something once the app runs behind a real ingress (Phase 7).

The server also handles `SIGTERM` and `SIGINT`: stop accepting connections, let in-flight requests finish, exit 0. That's what `docker stop` sends.

### 2. The session cookie (`src/lib/session.ts`, `src/server/session.ts`, `src/app/login/actions.ts`)
Signing in is a **Server Action**: the form posts to code that runs on the Next.js server, which calls the API's login endpoint and puts the token in a cookie. The cookie is:
- **httpOnly**: JavaScript in the page can't read it, so a script injected into the page (XSS) can't steal the token;
- **SameSite=Lax**: another site can link to a dashboard and you arrive signed in, but it can't make your browser POST to CoreOps with your cookie;
- **Secure** with the `__Host-` name prefix in production (sent over HTTPS only, to this host only). Locally it's plain http, so `SESSION_COOKIE_SECURE=false` there, and the production build refuses that unless explicitly allowed for the local test stack.

**CSRF** (a hostile site making your browser do something): the only things that change state are sign-in and sign-out, both Server Actions. Next.js accepts those only as POSTs whose `Origin` matches the site, and the Lax cookie isn't sent on cross-site POSTs anyway. A test replays a real sign-out from a foreign origin and checks it's refused.

**Expiry.** Tokens last 30 minutes with no refresh (a Phase 2 decision). The cookie outlives the token by 12 hours on purpose, so when the token runs out the app can still tell "your session ended" from "you never signed in". `proxy.ts` reads the token's expiry time (without verifying it; that's the API's job) and sends an expired session to `/login?reason=expired&next=<where you were>`. If the API refuses a token for any other reason (tampered, user deactivated, role changed), the page does the same. Sign in again and you land back on the same URL, filters and all. The header also shows "Session ends at 14:32" and warns two minutes before.

### 3. The page guard and 403s (`src/lib/pages.ts`, `src/server/auth.ts`)
One registry lists the four pages with the permission each needs. Three things read it: the navigation (only pages your role can open), the landing page after sign-in, and the guard at the top of each page. The guard asks the API `GET /v1/auth/me` for your permissions (the API re-reads your user, so a role change applies on the next page load) and calls Next's `forbidden()` if you lack the page's permission. That returns a real HTTP 403 with a page that lists what you can open. Support, for example, gets a 403 on Sales overview because support has no `sales:read` in the API.

### 4. The typed client (`src/lib/api/schema.d.ts`, `src/server/api.ts`, `src/server/marts.ts`)
`openapi-typescript` turns the committed OpenAPI spec into TypeScript types, and `openapi-fetch` uses them, so calling an endpoint with a misspelled parameter, or reading a field the API renamed, is a compile error. CI catches drift in a chain: the Python job fails if the API differs from the spec, the web job fails if the generated types differ from the spec, and the type check fails if the web code no longer matches the types. Every failed call becomes one `ApiFailure` with a `kind` (`unauthorized`, `forbidden`, `too_many_rows`, `marts_unavailable`, ...), which the error states read.

### 5. Filters in the URL (`src/lib/filters.ts`)
Dates, customer state, category and so on live in the query string, so a view can be bookmarked or shared. The server parses them, checks each value (a real date inside the core window, one of the 27 states, a known category), and drops anything invalid with a visible "Ignored an invalid filter: state=XX" rather than silently showing something else. The filter bar is a plain GET form, so it works with the keyboard and even without JavaScript.

Not every endpoint takes every filter: the daily sales mart has no state or category, and the delivery and review summaries have no category. Rohit decided not to change the API for this, so each page offers only the filters its endpoints honour, and every chart lists the filters it applied. With a state or category set, the sales page switches to the category/state mart and says that orders and average order value aren't available there.

### 6. Honest numbers (`src/lib/format/numbers.ts`, `src/lib/summaries.ts`)
- **Money is exact.** The API sends `"13312577.43"` as a string. The web app turns strings into integer cents (`BigInt`) to add them and formats from the cents: `BRL 13,312,577.43`. Floats would drift by fractions of a cent over hundreds of rows. Chart axes use a compact `BRL 13.3M`; headline figures, tooltips and tables are always exact.
- **Every rate shows its n.** "7.07% late, n = 83,852 delivered orders". Seller review scores got theirs in a follow-up: the seller mart now counts each seller's reviewed mature orders. Fewer than 30 cases and the bar is hatched and labelled as a small sample. A missing value shows as "No data", never 0.
- **The as-of date and maturity cut-off are on every page** (the data clock), read from the API, never typed in. When a delivery or review range runs past the cut-off, the chart says it was counted only to 1 Jul 2018.
- **The browser computes almost nothing.** Rates, averages and percentiles all come from the API. The web app only adds additive things (GMV, orders, items), picks top-N with an "other" bar, and computes the headline average order value with the API's own formula (total GMV ÷ orders with GMV, rounded to the cent).
- **The 1,000-row cap.** The API refuses unpaged results over 1,000 rows. Only the category × month heatmap would exceed it (1,245 rows), so it asks for one calendar year at a time and joins the answers. Splits always fall on month boundaries, so no month is ever split between two requests.

### 7. Traceability (`src/lib/trace/charts.json`, `docs/dashboards/traceability.md`, `make trace-check`)
Every chart is one entry in a registry: endpoint, fixed parameters, which filter becomes which parameter, the mart and columns, what (if anything) the browser computes, and the equivalent SQL. The chart code reads its endpoint and parameters from that entry, so the code and the docs can't disagree. Three things use it:
- each chart's **Source** panel shows the exact request it made, the mart and the SQL;
- `pnpm trace:docs` generates `docs/dashboards/traceability.md` (CI fails if it's stale);
- `make trace-check` runs each chart's SQL directly on the marts as the read-only role and compares it with the API's answer: 16 charts and 3,922 values on the real data, all matching. For the one figure the browser computes itself, the headline average order value, it runs the page's own function under Node and compares the result to the cent with SQL.

### 8. Security headers (`src/proxy.ts`, `src/lib/security/headers.ts`)
Every response gets a **Content Security Policy** with a fresh random nonce: only scripts carrying that nonce (Next's own) may run, nothing may frame the page, forms may only post to this site, and the page may only connect to itself (possible because the browser never calls the API). One deliberate concession: inline style *attributes* are allowed, because React's `style` props and the chart library's tooltips use them and they can't run code. Plus `nosniff`, `Referrer-Policy: same-origin`, `X-Frame-Options: DENY`, a locked-down `Permissions-Policy`, and `Cache-Control: private, no-store` so nobody caches one user's data.

### 9. Design (`src/lib/theme/tokens.ts`)
All colours live in one token module; the CSS variables and the charts both read it, and a test fails if chart code contains a colour literal. The chart colours were checked with a colour-blindness validator: the first choice for the main series, a deep teal, couldn't be told apart from the raspberry used for "late" under deuteranopia, so the main series became blue. Ochre is reserved for "careful": small samples and clipped ranges. The one memorable thing is provenance: every figure carries its n in the same quiet treatment, and every chart opens to its source.

Accessibility: WCAG AA contrast, a skip link, visible focus, one heading per page, every chart described for screen readers and viewable as a table, nothing carried by colour alone, reduced motion respected, and no horizontal scroll at phone width.

### 10. Tests
- **Component and unit tests (Vitest, 181):** formatting, exact money, filters, the row-cap splitting, the client-address rules, cookie options, the `next` redirect check, the CSP builder, the registry against the OpenAPI spec, and the chart frame, figures and error states.
- **End-to-end tests (Playwright, 22):** sign in as each role, check the nav and that every allowed page renders and every other page is a 403; sessions, cookies, filters, the CSRF and forged-address checks, headers, CSP, axe accessibility, keyboard and phone width. They run in a new, sixth CI check against the production build of the web app with the fixture marts.

## How the pieces connect
The browser only ever talks to the Next.js server. `server.mjs` makes the client address trustworthy, `proxy.ts` adds the headers and checks the session cookie, the page guard asks the API who you are and what you may see, and each chart asks the API for its data with your token. The API still enforces everything (role, window, maturity, row cap, audit log); the web app adds presentation and honesty on top: the n beside every rate, the data clock, exact money, and a Source panel that traces each number to a mart. The registry ties chart code, documentation and the trace check together, so they can't drift apart.

## Points for an interview
1. **"Why not just keep the JWT in localStorage?"** Because any script that runs in the page could read it. Keeping it in an httpOnly cookie and calling the API from the server means browser JavaScript never sees it. The cost is a server hop per request and CSRF to think about, handled by SameSite=Lax plus Next's Origin check on Server Actions, with a test that replays a sign-out from a foreign origin.
2. **"How do you know the numbers on the dashboard are right?"** Every chart is registered with its endpoint, mart and equivalent SQL. A script runs that SQL straight on the marts and compares it with what the API returned for the chart (3,922 values, all equal on the real data, including the browser's own average-order-value arithmetic, to the cent), and every chart shows its exact request on screen. The headline GMV matches the Phase 1 data-quality report to the cent.
3. **"What was the trickiest bug you avoided?"** Forwarding the browser's IP for the login rate limit. Next.js passes a browser-supplied `X-Forwarded-For` straight through, so the naive version would let anyone pick their own address. A tiny custom server strips every address header and sets exactly one, and a test proves a forged one never reaches the audit log.
4. **"How do you keep dashboards honest?"** Exact decimal money, n next to every rate, small samples marked, "No data" instead of 0, the as-of date and maturity cut-off on every page, and filters an endpoint can't apply are not offered rather than silently ignored.
