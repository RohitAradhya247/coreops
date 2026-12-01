# Phase 4.5, explained: the design refresh

## What was built, in plain words
CoreOps already worked: correct numbers, trust notes on every chart, role-based access. It looked plain, though. This phase made it look like a finished product without hiding any of the trust features.

It happened in two steps:
1. **Prototypes.** Three quick, throwaway visual directions on two pages, for you to pick from.
2. **The full refresh,** in the chosen direction:
   - a design system;
   - a new frame around every page, with a Cmd+K search;
   - a new landing page (Overview);
   - maps of Brazil;
   - a restyle of every page.

Along the way the extra load from the new Overview page exposed a real bug in the API, which was fixed.

## Why each piece exists
- **Prototypes before the full build.** Picking a look from three real screens, on real data, in both themes and at phone width, is faster and cheaper than restyling everything and then changing course. The prototypes lived on a branch that was deleted afterwards; only the write-up and screenshots were kept.
- **One token file** (`apps/web/src/lib/theme/tokens.ts`) holds every colour, the type sizes, radius, shadows and motion timings, for light and dark. Nothing else writes a colour. That's what lets the whole app switch theme, and lets a test check every text colour against its background for WCAG contrast.
- **Charts follow the theme.** ECharts draws into an SVG with real colour values, so CSS can't restyle it after the fact. A small hook, `useChartTheme`, watches the system setting and the toggle, and redraws every chart when either changes.
- **The Overview page compares two 90-day periods.** It shows what changed, which is what an executive or support lead looks at first. One rule keeps it honest: a rate (like the late-delivery rate) is never averaged in the browser. The API computes it for each period, and the browser only subtracts the two. The only things the browser adds up are sums, like GMV and order counts.
- **The Cmd+K palette** lets you jump to a page or start a question. A question goes to the Ask box through the browser's session storage, not the URL, so it doesn't end up in server logs or history. It is never sent automatically, because each question costs money.
- **The maps** sit beside ranked bars of the same values, because a big state isn't necessarily a big market. The GMV map uses five classes at the quintiles: São Paulo's GMV is so large that on a straight scale every other state looked the same.
- **The automated guards.** In the prototypes, two problems slipped past a manual look at the screenshots: figures overlapping, and charts photographed before they had drawn. Both are now tests that fail:
  - one checks that headline figures never overlap at five screen widths in both themes;
  - one checks that every chart has finished drawing before a screenshot.

  The screenshots themselves come from the production build only.

## The connection bug, and why it was interesting
With a few browsers loading Overview at once, the API started failing: audit-log writes timed out. Raising the pool size would have hidden the problem. Finding the cause took a test that sends 44 requests at once through a pool of only 2 connections. It showed two problems on top of each other:

1. **A connection held while waiting for another.** Each request kept its data connection checked out until after the response, while the audit write (which needs its own connection) waited. Under load, every connection was held by a request that was waiting for one more.
2. **A connection returned by a different thread.** FastAPI opened that connection in one worker thread and returned it in another. Once all 40 threads were busy waiting for a connection, no thread was free to return one. That's a deadlock.

The fix is structural: each route opens and closes its own connection, so the thread that holds a connection always gives it back.

The pool size is now a setting. At startup the API checks that the pool fits the database's connection limit, and refuses to start if it doesn't.

## How the pieces connect
- The token file feeds two things:
  - the CSS variables, so every component is styled through them;
  - the chart hook, so charts get the same values directly.
- **Overview** reuses everything Phase 3 built:
  - the same typed API calls;
  - the same chart registry entries (with their Source panels);
  - the same trace-check, which now also checks both of the Overview's periods against SQL.
- **The maps** are ordinary registry charts: the outline file is just geometry, and the numbers come from the same API rows as the bars beside them.

## Points for an interview
1. **"Restyle, never hide."** The trust features (data clock, n, small-sample marks, maturity notes, Source panels) are checked by tests on every page, at five widths, in both themes. A redesign can't quietly drop them.
2. **Rates are never re-derived in the browser.** For period-over-period change, the API returns each period's rate and the browser only subtracts. Averaging daily rates, or dividing sums from different places, gives wrong numbers that look right.
3. **Finding a cause instead of turning a knob.** The pool timeout looked like "make the pool bigger". A 44-request test on a 2-connection pool showed a hold-and-wait pattern plus thread starvation, and the fix removed the pattern instead of raising a limit.
4. **Turning a missed review into a test.** Two visual defects got past a manual review, so each became an automated check. I proved each check works by putting its defect back on purpose and watching the test fail.
