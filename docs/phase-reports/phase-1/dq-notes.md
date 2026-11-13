## Analyst notes (hand-written): tail rule, as-of date and outcome maturity

> **Status: APPROVED by Rohit on 2026-11-13.** The window flag and as-of date below are
> unchanged from the proposal. The maturity flag was added at approval time (it answers the
> proposal's open question 2). Figures come from section 6 and from the evidence queries at
> the end of these notes, run on the raw schema on 2026-11-13. Section 7 has the same
> figures recomputed from the marts.

### What the data shows

1. **The 2018 tail is censored data, not a real collapse in demand.** Daily orders hold at
   roughly 200–320 through 2018-08-21, then fall to 187, 144, 99, 69, 73, 67, 44, 14, 4, 1
   (Aug 22–31). Sep 2018 has 16 orders and Oct 2018 has 4. None of those 20 were delivered,
   19 are canceled or unavailable, and only 1 of the 20 has any order items.
2. **The mechanism is right-censoring of slow orders.** The snapshot's other timestamps stop
   at about the same point: the latest review was created on 2018-08-31 and the latest
   approval is 2018-09-03. 98,673 of the 99,441 orders (99.2%) have a review, so an order
   mostly appears only once it has been resolved and reviewed. Among delivered orders, the
   **maximum** purchase-to-delivery time falls steadily by purchase week: 79.0 days
   (w/c 2018-06-25), 63.6 (07-30), 44.1 (08-06), 29.5 (08-13), 20.5 (08-20), 3.6 (08-27).
   Orders that were slow to deliver are missing from the last weeks; fast ones remain.
   That is why the last weeks look healthier (average 2.2–5.5 days) as well as smaller.
3. **The 2016 start is a soft launch.** There are 329 orders before 2017, almost all in
   one burst in early October 2016, with no orders in November and one in December.
   It is not a usable baseline for trends or seasonality.

### Rule 1: the window flag (flag, don't trim)

Every order is kept in staging and the marts, so totals still reconcile to the 99,441 raw
orders. Each order gets a `window_period`:

| window_period | Purchase dates | Orders | Share |
|---|---|---|---|
| `launch_2016` | before 2017-01-01 | 329 | 0.33% |
| `core` | 2017-01-01 to 2018-08-19 | 97,891 | 98.44% |
| `censored_tail_2018` | 2018-08-20 onward | 1,221 | 1.23% |

- **As-of date: `COREOPS_AS_OF_DATE=2018-08-19`**, a Sunday, so the last week is a complete
  Monday-to-Sunday week. The week of 2018-08-13 (1,875 orders) is the last normal-volume
  week; the week of 2018-08-20 drops to 1,071.
- **GMV and order counts use `core` only.** Trend charts, `fct_daily_sales` "current"
  views and the demand forecast filter on `is_core_window`.
- Customer and seller lists, review text and all-time row counts use every period.

### Rule 2: the outcome maturity flag, `is_outcome_mature`

Censoring starts before the volume drop. Weeks w/c 08-06 and 08-13 already lose their
slowest deliveries. So delivery and review metrics (late rate, delivery days, review
score, review answer lag) only count **core orders purchased at least N days before the
as-of date**:

`is_outcome_mature = is_core_window AND purchase_date <= as_of_date - N`

**N = 47 days.** It is the p99 of purchase-to-delivery time for delivered core orders,
rounded up to a whole day:

| Sample (delivered, `order_delivered_customer_date` present) | Orders | p50 | p90 | p95 | p99 | p99.9 | max |
|---|---|---|---|---|---|---|---|
| All core (default basis for N) | 95,033 | 10.3 | 23.1 | 29.3 | **46.1** | 83.5 | 209.6 |
| Core purchased before 2018-05-01 (censoring check) | 70,851 | 11.3 | 24.9 | 31.7 | 48.4 | 93.0 | 209.6 |
| Purchased 2018-01 to 2018-04 | 27,425 | 12.1 | 28.0 | 35.2 | 52.0 | 84.8 | 208.4 |

Days, purchase timestamp to customer delivery timestamp.

Reasoning:
- p99 means that, for an order purchased N days before the as-of date, 99 out of 100
  orders like it would already have delivered. The metric is close to final, and only the
  slowest 1% can still change it.
- Reviews add almost nothing on top. The p99 from delivery to review creation is 3.6 days,
  and the p99 from purchase to review answer is 45.1 days, which is under N.
- Going from p95 (N = 32) to p99 (N = 47) excludes another 2,559 core orders (8,472 →
  11,031). That's an acceptable cost for a delivery-performance number that doesn't
  flatter the last month.
- **Known bias, kept visible:** the default sample includes recent orders that are
  themselves censored, so it understates p99 slightly. On uncensored orders (before
  2018-05-01) p99 is 48.4, so N would be 49. The difference is 411 orders (0.4% of core).
  Rohit set the default as p99 of delivered core orders, so N = 47. A dbt test
  (`assert_maturity_days_cover_p99`) recomputes p99 from the marts and fails if N falls
  below it.

Effect on core orders:

| N | Mature through (purchase date) | Core orders excluded | % of core | Core orders mature |
|---|---|---|---|---|
| 32 (p95) | 2018-07-18 | 8,472 | 8.65% | 89,419 |
| **47 (p99, in force)** | **2018-07-03** | **11,031** | **11.27%** | **86,860** |
| 49 (uncensored p99) | 2018-07-01 | 11,442 | 11.69% | 86,449 |

N is stored in `marts.meta_as_of` next to the as-of date. The dbt var
`outcome_maturity_days` (in `pipelines/dbt/dbt_project.yml`) is its only source, so the
API, chatbot and Power BI read the same value. Dashboards label delivery and review KPIs
"orders purchased through 2018-07-03".

### Evidence queries (ad hoc)

Daily orders 2018-08-13..09-03, max timestamp per column, the review share, delivery lag by
purchase week, the period sizes and the N percentiles above were run with `psql` against
`raw`. The period sizes, N's exclusion count and the p99 check are reproduced from the marts
in section 7 and by dbt tests.
