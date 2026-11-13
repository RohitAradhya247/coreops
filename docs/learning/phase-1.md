# Phase 1, explained: the data platform

## The short version
Phase 1 turns nine CSV files from Kaggle into a small, tested data warehouse inside Postgres. Everything later (dashboards, chatbot, agents, Power BI) reads from its final layer, the **marts**. So this phase decides what every number in CoreOps means.

The path is: download → check → load into `raw` → dbt builds `staging` → `intermediate` → `marts` → a report proves the numbers add up.

## The pieces, in the order data flows

### 1. Download with a fingerprint (`download.py`, `manifest.py`)
The script fetches the Olist zip with the Kaggle CLI. The token lives only in the subprocess environment, never in logs. A zip is untrusted input, so before extracting anything the script checks that it holds exactly the nine expected file names, and it writes each one by name rather than with `extractall`, which blocks path tricks.

It then compares every file with `olist_manifest.json`, which is committed to git and records each file's size, SHA-256, header and row count. **Why:** if Kaggle ever ships a different version, you find out here as a loud failure, not weeks later as odd numbers on a dashboard.

### 2. Load into `raw` (`load.py`)
Each CSV becomes one `raw.olist_*` table with the source's own column names. Each table loads in a single transaction: empty it, bulk-copy the rows in, write a line to `raw._load_log`. If anything fails, the transaction rolls back and yesterday's good data stays.

A row that doesn't parse (wrong number of fields, "abc" where a price should be) goes to `raw._load_rejects` with the reason. The invariant `rows read = rows loaded + rows rejected` is enforced, so nothing disappears silently. On the real data, 0 rows were rejected.

**Idempotent** means running it twice gives the same result. An unchanged file is skipped (its hash matches the last load); `--force` reloads it, and a fingerprint of every column proved the data comes out identical.

### 3. Roles (`roles.py`)
There are three database users, each allowed only what it needs:
- **`coreops_dbt`** builds the warehouse.
- **`coreops_app`** is for the API, from Phase 2.
- **`coreops_chatbot_ro`** can only read the marts, in read-only sessions with a 10-second query limit. It's the user the Phase 4 text-to-SQL chatbot will use, so even a bad LLM-written query can't change or delete data. `make access-check` proves this against the real tables.

Postgres roles belong to the whole server, not to one database. So the tests create their own (`coreops_test_dbt`, `coreops_test_app`, `coreops_test_chatbot_ro`) and never touch the real ones. A final test proves it by comparing the real roles' password hashes before and after the run. The first version reused the real names and reset their passwords when run without `.env`; giving the tests their own roles fixed the cause.

### 4. dbt: three layers (`pipelines/dbt`)
dbt is a tool where each model is a SQL `select`, and dbt works out the order to build them in and runs tests on the results.
- **Staging** (views) cleans one raw table at a time: better names, correct types, a `_brl` suffix on money columns so the currency is never ambiguous, and fixes for source typos like `lenght`.
- **Intermediate** holds the business logic for each order: the date flags, delivery timings, English category names, and the pick of one review per order.
- **Marts** (tables) are what people query: `fct_orders`, `fct_deliveries`, `dim_sellers`, `fct_daily_sales` and the rest.

`dbt_run.py` is a thin wrapper. It reads `.env` (the one place settings come from), refuses to start without the as-of date, and passes the password to dbt through the environment only.

### 5. The business rules (the heart of the phase)
The data was collected up to roughly August–October 2018, but the last few weeks are misleading. An order only shows up once it has been resolved and reviewed, so slow orders from the final weeks are simply missing. That's **right-censoring**. Evidence: the longest delivery time among orders bought each week shrinks from 79 days to 3.6 days at the end. Customers didn't suddenly get faster deliveries; the slow ones just aren't in the file yet.

Instead of deleting rows, every order gets flags:
- **`window_period`:** `launch_2016` (a thin soft-launch period), `core` (2017-01-01 to the as-of date) or `censored_tail_2018`.
- **The as-of date, 2018-08-19,** is "today" for every current metric. It's one setting, read with no default, so the build fails rather than quietly using the real current date.
- **`is_outcome_mature`:** for delivery and review metrics you also have to wait for outcomes to happen. An order bought last week hasn't been delivered yet. So those metrics only count core orders purchased at least **N = 49 days** before the as-of date. N is the 99th percentile of delivery time (48.4 days, rounded up): 99 out of 100 such orders would already have arrived. It's measured only on orders bought before 2018-05-01. Measuring on all orders would include recent ones whose slow deliveries haven't happened yet, which drags the percentile down (that version gave 47). Orders from before May had at least 122 days to arrive, and only 0.058% of them took longer.
- **GMV** (gross merchandise value) is the sum of item prices for orders that weren't canceled or unavailable. Freight is kept separate, and payments aren't used because they include instalment interest.

All of this is stored in one row, `marts.meta_as_of`, so the API, the chatbot and Power BI all read the same as-of date and N instead of re-deriving them.

### 6. Tests that prove it
- **Structural tests** check that keys are unique, required fields aren't empty, foreign keys point at real rows, and status values come from a known list.
- **Reconciliation tests** check that numbers add up across models. For example, GMV is the same summed from items, from orders, from daily sales and from the category-by-state table.
- **Unit tests** feed hand-made rows into a model and check the output, such as an order bought exactly on 2018-07-03 (mature) versus 2018-07-04 (not mature). To check they really bite, I deliberately broke the rule and confirmed the test failed.
- **Real oddities aren't failures.** For example, 23 orders are "delivered before the carrier picked them up". Those are flagged as columns (`has_date_anomaly`) rather than failing the build, because they're true facts about messy data.

### 7. CI without the real data
The real dataset can't go in git: its licence and size rule that out. So CI uses about 24 **synthetic** orders written to hit every edge case: a byte-order mark, a review with a newline inside, a bad row, orders exactly on each date boundary. CI runs the same loader and the same dbt build on them.

### 8. The data quality report (`dq_report.py`, `dq_models.py`)
The report is generated from live queries, so it can't drift from the data. It covers file checksums, load results, null rates, key checks, each data issue and how it's handled, the tail evidence chart, the rules in force, reconciliations, rows per model and dbt's own test summary.

## How the pieces connect
```
Kaggle zip --(manifest check)--> CSVs --(load, as coreops_dbt)--> raw
raw --(dbt, COREOPS_AS_OF_DATE)--> staging --> intermediate --> marts + meta_as_of
marts --> (Phase 2 API, Phase 3 dashboards, Phase 4 chatbot as coreops_chatbot_ro, Phase 6 Power BI)
```

## Points for an interview
1. **"Flag, don't trim."** I found the 2018 tail was right-censored. The proof is that maximum delivery lag shrinks to near zero in the last weeks. Instead of deleting data, I added a window flag and an outcome-maturity flag. Totals still reconcile to the source, and each metric uses the right subset: GMV uses the core window, while delivery and review metrics wait N = 49 days for outcomes to land. That's the p99 of delivery time, measured on an older reference period so censoring can't bias it. Without that, late rate would look 0.2 points better than it is.
2. **One "today".** Every current metric uses one as-of date, stored in the database next to N. Nothing calls `now()`. Results are reproducible, and every consumer agrees on the same date.
3. **Trust is built in layers.** Checksums catch a changed source. The loader can't silently drop rows (read = loaded + rejected). dbt tests catch broken keys. Reconciliations prove totals agree across models. Unit tests pin the exact date boundaries, and I checked they fail when the rule is broken.
4. **Least privilege for an LLM.** The chatbot's database user can only read marts, in read-only sessions with a query timeout. A wrong or malicious generated query can't change data or see raw tables, and that's verified against the real tables.
