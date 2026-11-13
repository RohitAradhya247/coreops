## Analyst notes (hand-written): proposed tail rule and as-of date

> **Status: PROPOSAL, awaiting Rohit's approval.** Nothing below is applied yet:
> `COREOPS_AS_OF_DATE` is still unset and no model filters on these periods.
> The figures quoted here come from the tables in section 6 and from the ad-hoc
> queries listed at the end of these notes, run on the raw schema on 2026-11-13.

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

### Proposed rule: flag, don't trim

Keep every order in staging and the marts (totals still reconcile to the 99,441 raw orders)
and add a `period` flag on orders:

| period | Purchase dates | Orders | Share |
|---|---|---|---|
| `launch_2016` | before 2017-01-01 | 329 | 0.33% |
| `core` | 2017-01-01 to 2018-08-19 | 97,891 | 98.44% |
| `censored_tail_2018` | 2018-08-20 onward | 1,221 | 1.23% |

- **As-of date: `COREOPS_AS_OF_DATE=2018-08-19`**, a Sunday, so the last week is a complete
  Monday-to-Sunday week. The week of 2018-08-13 (1,875 orders) is the last normal-volume
  week; the week of 2018-08-20 drops to 1,071.
- Volume metrics, trend charts, the daily sales mart's "current" views and the demand
  forecast use `core` only.
- Counts of all orders, customer and seller lists, and review text use all periods.

### Caveat the rule does not fully fix

Censoring starts before the volume drop. Weeks w/c 08-06 and 08-13 already lose their
slowest deliveries (the max lag falls from about 60–80 days to 44 and 29.5). The 95th
percentile purchase-to-delivery time for Jan–Jul 2018 delivered orders is 31.1 days
(median 10.1). Delivery-performance metrics such as on-time rate and average delivery time
will look slightly better than reality for orders purchased in roughly the last 31 days
before the as-of date. Proposed: show delivery KPIs on orders purchased up to
**2018-07-19** (the as-of date minus 31 days) and label that on the dashboard. This is
open question 2 in the PR.

### Evidence queries (ad hoc, not part of the generator)

Daily orders 2018-08-13..09-03, max timestamp per column, the review share, delivery lag by
purchase week and the period sizes above were run with `psql` against `raw`. They become
dbt tests and analyses once the rule is approved.
