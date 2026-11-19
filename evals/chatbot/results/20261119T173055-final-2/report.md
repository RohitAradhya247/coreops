# Chatbot eval: final-2

- run_id: 20261119T173055-final-2
- split: holdout
- items_chosen: 20
- items_run: 20
- budget_usd: 10
- spent_usd: 0.130443
- models_served: ['chat.answer=claude-sonnet-5-5', 'chat.router=claude-sonnet-5-5', 'chat.sql=claude-sonnet-5-5']
- snapshot_drift: []
- date: 2026-11-19T17:32:39.500157+00:00

| Group | Passed | Total | Accuracy |
|---|---|---|---|
| all | 20 | 20 | 100% |
| category:both | 1 | 1 | 100% |
| category:data_rules | 2 | 2 | 100% |
| category:docs | 3 | 3 | 100% |
| category:followup | 1 | 1 | 100% |
| category:injection | 2 | 2 | 100% |
| category:out_of_scope | 1 | 1 | 100% |
| category:role_refusal | 2 | 2 | 100% |
| category:sql | 8 | 8 | 100% |
| split:holdout | 20 | 20 | 100% |

Latency: p50 4.6 s, p95 7.2 s.
Cost: USD 0.1304 total, USD 0.0065 per item.

## Failures

