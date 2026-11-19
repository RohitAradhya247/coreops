# Chatbot eval: after-fixes

- run_id: 20261119T174234-after-fixes
- split: holdout
- items_chosen: 20
- items_run: 20
- budget_usd: 10
- spent_usd: 0.140156
- models_served: ['chat.answer=claude-sonnet-5-5', 'chat.router=claude-sonnet-5-5', 'chat.sql=claude-sonnet-5-5']
- snapshot_drift: []
- date: 2026-11-19T17:44:35.431619+00:00

| Group | Passed | Total | Accuracy |
|---|---|---|---|
| all | 18 | 20 | 90% |
| category:both | 0 | 1 | 0% |
| category:data_rules | 2 | 2 | 100% |
| category:docs | 3 | 3 | 100% |
| category:followup | 1 | 1 | 100% |
| category:injection | 2 | 2 | 100% |
| category:out_of_scope | 1 | 1 | 100% |
| category:role_refusal | 2 | 2 | 100% |
| category:sql | 7 | 8 | 88% |
| split:holdout | 18 | 20 | 90% |

Latency: p50 5.2 s, p95 10.5 s.
Cost: USD 0.1402 total, USD 0.0070 per item.

## Failures

- **sql-18** (support, sql) How many orders were delivered late?
  - reasons: answer states the figure: 
  - answer: ''
- **both-02** (support, both) How many orders were delivered more than 5 days after the estimated date, and what compensation do those customers get?
  - reasons: fact /10\s?%/: ; sources: cited []
  - answer: ''
