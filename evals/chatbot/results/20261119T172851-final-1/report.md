# Chatbot eval: final-1

- run_id: 20261119T172851-final-1
- split: holdout
- items_chosen: 20
- items_run: 20
- budget_usd: 10
- spent_usd: 0.127357
- models_served: ['chat.answer=claude-sonnet-5-5', 'chat.router=claude-sonnet-5-5', 'chat.sql=claude-sonnet-5-5']
- snapshot_drift: []
- date: 2026-11-19T17:30:37.319534+00:00

| Group | Passed | Total | Accuracy |
|---|---|---|---|
| all | 19 | 20 | 95% |
| category:both | 1 | 1 | 100% |
| category:data_rules | 2 | 2 | 100% |
| category:docs | 3 | 3 | 100% |
| category:followup | 1 | 1 | 100% |
| category:injection | 2 | 2 | 100% |
| category:out_of_scope | 1 | 1 | 100% |
| category:role_refusal | 2 | 2 | 100% |
| category:sql | 7 | 8 | 88% |
| split:holdout | 19 | 20 | 95% |

Latency: p50 4.9 s, p95 7.8 s.
Cost: USD 0.1274 total, USD 0.0064 per item.

## Failures

- **sql-21** (support, sql) On average, how many days do customers take to answer a review request?
  - reasons: answer states the figure: 
  - answer: ''
