# evals

## Chatbot (`evals/chatbot/`, Phase 4)

- `questions.yaml`: 66 questions (46 dev, 20 held out) in eight categories: SQL figures and
  tables, documents, SQL and documents, role refusals, data rules, out of scope, follow-ups
  (asked after a setup question in the same conversation) and prompt injection (in the question,
  and planted in a result row or a document chunk through the eval-only injection headers).
  Written before any prompt tuning.
- Expected answers come from each item's hand-written `reference_sql` on the **marts** (not the
  chat views the bot reads), applying the window and maturity rules explicitly.
  `expected_snapshot.json` keeps their values on the real data; a run reports any drift.
- `scoring.py`: deterministic checks, no LLM judge (values within a tolerance per kind, tables
  label by label, order where asked, n shown, rule notes, citations, required facts, canaries and
  forbidden figures absent, what SQL actually ran). Tested in `test_scoring.py`.
- `run.py`: asks each question through the real API as the item's demo user, in eval mode
  (`CHAT_EVAL_KEY`: tagged turns, no daily guards, everything else unchanged), reads back the
  SQL that ran and the cost from `app.chat_turns` and `app.llm_calls`, and writes
  `results/<run id>/results.json` and `report.md`. `--budget-usd` is required and stops the run.

```bash
make rag-model && make rag-index                      # once
uv run python -m evals.chatbot.run --write-snapshot   # expected values only (no API, no cost)
make eval-chatbot ARGS="--split dev --label opus-all --budget-usd 10"
```

Not run in CI: it needs a real Anthropic key, the real marts and costs money. CI tests the
scorer, and the chatbot itself with a scripted model.

Phase 5 adds eval sets for each agent and for the verifier's catch rate.
