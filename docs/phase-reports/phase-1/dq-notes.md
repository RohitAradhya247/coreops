## Analyst notes (hand-written): tail rule, as-of date and outcome maturity

> **Status: APPROVED by Rohit on 2026-11-13.** The window flag and as-of date below are
> unchanged from the proposal. The maturity flag was added at approval time (it answers the
> proposal's open question 2). N was then changed from 47 to 49, computed over an
> uncensored reference period (Rule 2). Figures come from section 6 and from the evidence queries at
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

**N = 49 days.** It is the p99 of purchase-to-delivery time (48.4 days, rounded up) for
delivered core orders in a **reference period**: purchases from 2017-01-01 up to, but not
including, **2018-05-01**.

| Sample (delivered, `order_delivered_customer_date` present) | Orders | p50 | p90 | p95 | p99 | p99.9 | max |
|---|---|---|---|---|---|---|---|
| **Core purchased before 2018-05-01 (reference period, basis for N)** | **70,851** | 11.3 | 24.9 | 31.7 | **48.4** | 93.0 | 209.6 |
| All core (first proposal's basis) | 95,033 | 10.3 | 23.1 | 29.3 | 46.1 | 83.5 | 209.6 |
| Purchased 2018-01 to 2018-04 | 27,425 | 12.1 | 28.0 | 35.2 | 52.0 | 84.8 | 208.4 |

Days, purchase timestamp to customer delivery timestamp.

Reasoning:
- **Why a reference period.** A delivery-time percentile only counts orders that have
  already been delivered. Near the end of the data, slow orders haven't arrived yet, so they
  are missing from the sample and p99 comes out too low. The first proposal used all core
  orders and got 46.1 (N = 47). Approved change (Rohit, 2026-11-13): compute p99 only over
  orders whose slow deliveries had time to arrive.
- **Why 2018-05-01.** Data collection effectively ends 2018-08-31 (the last review), which
  is 122 days after 2018-05-01. Any order in the reference period therefore had at least
  122 days to be delivered. Only 41 of its 70,851 delivered orders (0.058%) took longer than
  122 days, so the most the sample can be missing is a sliver far beyond the p99 cut, and
  p99 doesn't depend on it.
  Starting at 2017-01-01 (the core start) keeps the 2016 soft launch out.
- **Why p99.** For an order purchased N days before the as-of date, 99 out of 100 orders
  like it would already have delivered. The metric is close to final, and only the slowest
  1% can still change it.
- **Reviews add almost nothing on top.** The p99 from delivery to review creation is 3.6
  days, and the p99 from purchase to review answer is 45.1 days, which is under N.
- **Seasonality note.** Orders from Jan–Apr 2018 alone have p99 = 52.0, so recent
  deliveries were slower than the 2017 average. N = 49 is a whole-reference-period figure,
  not a worst case. The dbt test `assert_maturity_days_cover_p99` recomputes p99 over the
  reference period on every build and fails if N falls below it.

Effect on core orders:

| N | Basis | Mature through (purchase date) | Core orders excluded | % of core | Core orders mature |
|---|---|---|---|---|---|
| 32 | p95, all core | 2018-07-18 | 8,472 | 8.65% | 89,419 |
| 47 | p99, all core (first proposal) | 2018-07-03 | 11,031 | 11.27% | 86,860 |
| **49** | **p99, reference period (in force)** | **2018-07-01** | **11,442** | **11.69%** | **86,449** |

N and its reference period are stored in `marts.meta_as_of` (`outcome_maturity_days`,
`maturity_reference_start`, `maturity_reference_end_exclusive`, `maturity_basis`) next to
the as-of date. The dbt vars `outcome_maturity_days` and `maturity_reference_end` (in
`pipelines/dbt/dbt_project.yml`) are their only source, so the API, chatbot and Power BI
read the same values. Dashboards label delivery and review KPIs "orders purchased through
2018-07-01".

### Evidence queries (ad hoc)

Daily orders 2018-08-13..09-03, max timestamp per column, the review share, delivery lag by
purchase week, the period sizes and the N percentiles above were run with `psql` against
`raw`. The period sizes, N's exclusion count and the p99 check are reproduced from the marts
in section 7 and by dbt tests.
