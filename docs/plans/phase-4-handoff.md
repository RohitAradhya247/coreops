# Phase 4 handoff (for a fresh session)

Written 2026-11-19 at `149996b` on branch `phase-4-chatbot`. Read first: `CLAUDE.md`,
`docs/plans/phase-4.md` (the approved plan, including approval items 5–12), then this file.
Nothing is pushed. No PR exists yet.

## Where things stand

Commits 1–10 of the plan's commit sequence are done, with one exception: the **model runs in
commit 10 haven't happened** (no real Anthropic key in `.env`). Commit 11 hasn't started.

| # | Commit | What it holds |
|---|---|---|
| 1 | `240d51c` | Plan copied to `docs/plans/phase-4.md`; Python deps (`anthropic`, `sqlglot`, `fastembed`, `pgvector`, `markdown-it-py`); chatbot settings in `.env.example` |
| 2 | `dabdaf3` | `coreops_core/chat_access.py` (the catalog: views, columns, scope per column); dbt `models/chat/*` (12 views, schema `chat`) + `tests/assert_chat_views_apply_rules.sql`; three logins `coreops_chat_exec/_support/_analyst` in `db_roles.py`; grants re-applied after every dbt build (`dbt_run.py`); `coreops_chatbot_ro` retired (dropped); `access_check.py` probes generated from the catalog; `pipelines/tests/test_chat_grants.py`, `test_chat_contract.py`; `trace_check.py` now reads marts as `coreops_app` in read-only transactions |
| 3 | `857593d` | `coreops_core/sqlsafe/` (checker, executor, notes); 102 checker cases, DB tests |
| 4 | `4598f1a` | `coreops_core/llm/` (types, Anthropic provider, scripted provider, pricing, `LLMClient`); migration `0002` (`app.llm_calls`, `app.chat_turns`, `rag.documents`, `rag.chunks`); `db_roles` creates the `vector` extension |
| 5 | `d369db6` | Five synthetic docs in `pipelines/docs/`; `coreops_core/rag/` (chunker, embedder, store, retrieval); `make rag-model`, `make rag-index`; `rag/embedding_manifest.json` |
| 6 | `53a26c7` | `services/api/src/coreops_api/chat/` (pipeline, prompts, templates, grounding, results, store, service, scripted); `routes/chat.py`; `/v1/admin/chat-turns`; compose wiring |
| 7 | `2fc8f19` | `pipelines/.../chat_parity.py`, `make chat-parity` (also inside `make trace-check`) |
| 8 | `9b1ba4d` | Web: `/ask`, `/docs/[slug]`, `components/chat/*`, `lib/chat/format.ts`, Assistant nav group |
| 9 | `1db32d3` | `apps/web/e2e/chat.spec.ts`; CI e2e job (scripted model, model cache, rag index, chat parity); CI smoke checks `chat_unconfigured` |
| 10 | `149996b` | `evals/chatbot/` (questions.yaml, expected_snapshot.json, scoring.py, run.py, test_scoring.py), `evals/README.md`, `make eval-chatbot` |

### Last verified results (2026-11-15, before this handoff)
- `uv run pytest -q` with `TEST_DATABASE_URL` → 603 passed, 6 skipped (contract tests skip
  without `COREOPS_CONTRACT_DATABASE_URL`).
- `pnpm test` → 210 passed; `pnpm lint`, `pnpm typecheck`, `pnpm format:check`, `pnpm build` clean.
- `pnpm e2e` → 33 passed, 4 skipped, on the dev stack and on the production web build, both with
  `CHAT_SCRIPTED_LLM=true` on the real marts.
- `make dbt-build` on real data → PASS=182. `make access-check` → 405 probes passed.
  Contract (`-m contract pipelines/tests`) → 4 passed.
- `make trace-check` → 16 charts match; `make chat-parity` → 10 checks, 798 values, none differ.
- `make rag-index` → 87 chunks (glossary 21, refund 17, onboarding 15, shipping 16, playbook 18).
- CI on GitHub: **not run** (nothing pushed).

## What's left

### Finish commit 10: the model runs
1. Rohit adds a real `ANTHROPIC_API_KEY` to `.env` himself (never paste it in chat or a file
   that's committed).
2. Restart the API so it picks up the key (see "Restarting the API" below), and check
   `POST /v1/chat/ask` no longer returns 503 `chat_unconfigured`.
3. Dev-split model comparison (approval item 11), each with its own budget:
   - (a) Opus 5.5 for every step (the defaults)
   - (b) Opus 5.5 with `LLM_MODEL_ROUTER=claude-haiku-5-5`
   - (c) Sonnet 5.5 for every step (`claude-sonnet-5-5` for all three)
   Each config means restarting the API with the model variables changed, then
   `make eval-chatbot ARGS="--split dev --label <a|b|c-name> --budget-usd 10"`.
   Put the three in one table: accuracy, refusal correctness (role_refusal + injection +
   out_of_scope categories), cost per question, p50/p95 latency.
4. Tuning is allowed on the **dev split only**: prompts (`chat/prompts.py`, bump
   `PROMPT_VERSION`), effort levels (`pipeline.py`: router `low`, SQL/answer `medium`), and the
   similarity floor (`rag/store.py`, `MIN_SIMILARITY = 0.55`, still to be checked on dev; see
   the numbers in "RAG" below). Record every change; keep every results folder.
5. Pick the configuration, set it as the default (`.env.example`, `config.py`, compose), then run
   the **held-out split twice** with it: `--split holdout --label final-1` and `final-2`.
6. Commit the results folders and any tuning changes.

### Commit 11
- Real-model screenshots into `docs/phase-reports/phase-4/` (not scripted; if any are scripted,
  label them so). A throwaway Playwright script was used for viewing in the previous session;
  Phase 3's pattern is `e2e/screenshots.spec.ts` with `SCREENSHOT_DIR`.
- `docs/architecture.md`: chat schema and logins, chatbot flow, tables, the retired role, and
  **approval item 12 verbatim in meaning**: the API shows support per-order values for case work;
  the chatbot withholds money from support because it makes aggregation trivial. Also update the
  data-flow and role sections, which still mention `coreops_chatbot_ro`.
- README: chatbot section, `make rag-model` / `rag-index`, eval results, known limitations.
- `docs/learning/phase-4.md` and `docs/phase-reports/phase-4.md` (format in `CLAUDE.md`), then STOP.
  The report must also record approval item 12 and the deviations listed below.
- Push and open a PR only if Rohit says so (Phase 3 used a draft PR).

## Gotchas (each one cost time once)

### Secrets and `.env`
- **Never export the whole `.env`** (CLAUDE.md). Pass single variables:
  `X="$(grep '^X=' .env | cut -d= -f2-)" cmd`. The eval runner reads named variables from
  `.env` itself (`env_value` in `evals/chatbot/run.py`), so it needs no exports.
- `.env` has a block "Added for Phase 4 (generated random values)":
  `COREOPS_CHAT_EXEC_PASSWORD`, `COREOPS_CHAT_SUPPORT_PASSWORD`, `COREOPS_CHAT_ANALYST_PASSWORD`,
  `CHAT_EVAL_KEY` (64 hex chars). `.env` still has a stale `COREOPS_CHATBOT_PASSWORD` and
  `NEXT_PUBLIC_API_URL` line; both are ignored (`extra="ignore"`), harmless.
- `ANTHROPIC_API_KEY` in `.env` is still the placeholder `change-me`. The provider refuses blank
  and every `.env.example` placeholder **even with `ALLOW_PLACEHOLDER_SECRETS=true`**; the API
  then starts with the chatbot off (503 `chat_unconfigured`).
- `CHAT_EVAL_KEY` must be ≥ 32 characters or blank (blank = eval mode impossible). The runner
  sends it as `X-CoreOps-Eval-Key` plus `X-CoreOps-Eval-Run: <run id>`; the API compares in
  constant time. A wrong or missing key with any eval header → 403 `eval_key_invalid`.

### Restarting the API
- Compose reads `.env`, but **shell variables override it** (`--env-file .env` + shell env).
  That's how the scripted mode was turned on without editing `.env`:
  ```bash
  CHAT_SCRIPTED_LLM=true ALLOW_PLACEHOLDER_SECRETS=true \
    docker compose -f infra/docker-compose.yml --env-file .env up -d --wait api
  ```
- Normal (real key, from `.env`):
  ```bash
  docker compose -f infra/docker-compose.yml --env-file .env up -d --wait api
  ```
- A different model for one config, without editing `.env`:
  ```bash
  LLM_MODEL_ROUTER=claude-haiku-5-5 docker compose -f infra/docker-compose.yml --env-file .env up -d --wait api
  ```
  Compose only recreates the container when its config changed; to be sure, add
  `--force-recreate api`. The chat service and models are built once at startup
  (`chat/service.py`), so a model change needs a restart; `--reload` only watches source files.
- The API container mounts the embedding model read-only from `EMBEDDING_CACHE_DIR`
  (`~/dev/coreops-data/models`) at `/models`, with `HF_HUB_OFFLINE=1`. If the folder is empty
  (fresh machine), docs questions fail when the embedder loads: run `make rag-model` first.
- The last session left the stack in **normal mode** (not scripted), started with
  `docker compose -f infra/docker-compose.yml --env-file .env up -d --build --wait`
  (dev web server). Check with `docker compose -f infra/docker-compose.yml --env-file .env ps`.
- `CHAT_SCRIPTED_LLM=true` is refused at startup unless `ALLOW_PLACEHOLDER_SECRETS=true`.
  With a real key, unset `CHAT_SCRIPTED_LLM` or the API will answer from the script.

### Eval commands
```bash
make rag-model                                   # once: download + verify the embedding model
make rag-index                                   # once (and after editing pipelines/docs/*.md)
uv run python -m evals.chatbot.run --write-snapshot   # recompute expected values (no API, free)
make eval-chatbot ARGS="--split dev --label opus-all --budget-usd 10"
make eval-chatbot ARGS="--split holdout --label final-1 --budget-usd 10"
make eval-chatbot ARGS="--split all --only sql-07 docs-01 --label probe --budget-usd 1"
```
- `--budget-usd` is required; the run stops once the summed `chat_turns.total_cost_usd` reaches
  it. Results go to `evals/chatbot/results/<UTC timestamp>-<label>/` (`results.json`,
  `report.md`) and a folder is never overwritten. Commit every real run, failures included.
- The runner needs the stack up, the real marts built, migrations applied, the rag index built,
  and `DATABASE_URL` (the host-side app URL in `.env`) for reference SQL and reading turns back.
- `snapshot_drift` in the report lists items whose reference results differ from
  `expected_snapshot.json`. After the data changes on purpose, rewrite the snapshot and commit it.
- Rough cost estimate (not measured with a real model yet): USD 0.05–0.10 per question on Opus
  5.5, so about USD 3–5 for the 46 dev items (follow-up items ask two questions) and 1–2 per
  held-out run. Total for the plan's runs: about USD 10–18.
- Scoring is deterministic (`scoring.py`). Tolerances: counts exact, money ±0.01, rates
  ±0.0005 (or ×100 as a percentage), numbers ±0.011. Table keys that look like ISO dates match
  any cell starting with the same `YYYY-MM`.
- The dry run against the scripted model passed 3 of 6 items, as expected (scripted answers don't
  state figures). Its folder was deleted; scripted runs say nothing about accuracy.

### Data and database
- **Scripted rows in the real DB.** `app.llm_calls` has 124 rows with `provider = 'scripted'`
  (and matching `app.chat_turns` rows) from the previous session's manual and e2e checks against
  the real stack. Their `cost_usd` (about USD 0.86 in all) is **made up**: the scripted provider
  invents token counts from text length and prices them at Opus rates. They're append-only (the
  trigger refuses UPDATE/DELETE even for the owner), so they stay. Consequences:
  - They count toward the daily budget guard on the day they were written (UTC), not later.
  - Phase 5's cost page must filter `provider = 'scripted'` (and should show `eval_run` separately).
  - The Phase 4 report should mention them.
- `coreops_chatbot_ro` was dropped from the real cluster by `make db-roles` (approval item 8).
  `REAL_ROLE_NAMES` still includes the name; the real-roles test only checks that tests don't
  change real roles.
- dbt drops and recreates the chat views on every build, which drops their column grants.
  `coreops_pipelines.dbt_run` re-grants after `build`/`run`. **A plain `dbt build` not run
  through `make dbt-build` leaves the chat logins with no access** (fails closed: every chat
  query is refused). Fix: `make dbt-build` or `make db-roles`.
- The `vector` extension isn't trusted, so the owner creates it (`db_roles.apply`). On Azure
  (Phase 7) it must be on the extension allow-list.
- `temp_file_limit` from the plan was **not** set on the chat logins: it's superuser-only, which
  would break on Azure. Recorded as a deviation for the report.
- `app.chat_turns` rows from the scripted runs include "total gmv? · answered" entries made while
  the scripted model had a bug (it read the history's question). They show in the support user's
  "Your recent questions" list. Harmless; real runs are tagged with `eval_run`.

### API and pipeline behaviour worth knowing
- Role → scope: exec→exec, support→support, analyst and admin→analyst (`chat/service.py`).
- A query touching a view or column outside the scope is refused as **out of role without a
  repair attempt** (`ROLE_CODES` in `pipeline.py`); other checker rejections get one repair.
- Grounding: numbers 0–10 are always allowed (known gap, for "top 5"); everything else must come
  from the result, rule notes, cited chunks or the question. Two failures → the summary is
  withheld and only the table shown. A docs-only answer needs a citation or it becomes
  "I couldn't find support…".
- Relative dates ("last 7 days") are interpreted against the as-of date, not refused. The plan
  listed "last week" under out-of-window; this interpretation is a deviation to record.
- Eval-only injection headers (`X-CoreOps-Eval-Inject-Chunk`, `-Row`) work only with a valid eval
  key; injected chunks are marked `eval_injected` in `chat_turns.chunks`.
- `ChatAnswer` fields are all required in the OpenAPI schema (so the generated TS types aren't
  optional). After any API model change: `make openapi`, then `cd apps/web && pnpm gen:api`.

### Web
- The "New conversation" button is `name="intent" value="new-conversation"`. **Never name a form
  control `reset`**: it shadows `form.reset()`, which React calls after a Server Action, and the
  page crashes ("fiber.reset is not a function").
- The Ask page sits in its own nav group "Assistant", not "Dashboards", so the Phase 3 role tests
  (which read the "Dashboards" nav) are unchanged and sign-in still lands on a dashboard.
- A hydration warning about `caret-color: transparent` on the textarea appears only in
  Playwright screenshot runs (Playwright injects it to hide the caret). Not app code.
- The chat API call has its own 90 s timeout (`CHAT_TIMEOUT_MS`); other calls stay at 20 s.
- e2e expects `CHAT_SCRIPTED_LLM=true` on the API. With a real key, `chat.spec.ts` will fail its
  "Test mode" assertion (and spend money). Run e2e against a scripted API.

### Pricing (unverified)
- `packages/core/src/coreops_core/llm/pricing.py` (USD per MTok): Opus 5.5 4/20 (cache read
  0.20), Sonnet 5.5 2/10 (0.10), Haiku 5.5 0.10/0.50 (0.01); cache writes at 1.25× input.
  Copied from the Claude API skill's model table (cached 2026-11-03). **Not checked against
  Anthropic's live pricing page.** Check before quoting costs in the report, and update
  `PRICES_CHECKED_ON` if anything changes. The Haiku cache-read price (0.01) was derived as 0.1×
  input, not read from a table.

### Model API notes (Opus 5.5 and the Python SDK 2.8)
- Thinking can't be disabled on Opus 5.5; depth is `output_config.effort` (default `medium`).
- Forced `tool_choice` returns 400 on Opus 5.5 / Sonnet 5.5, so structured output uses
  `output_config.format` (JSON schema) for the router and SQL writer.
- Citations can't be combined with `output_config.format`, so the answer step is plain text
  with document blocks (`citations: {enabled: true}`).
- No `temperature`/`top_p`/`top_k` (rejected on the current API version). No server-side refusal
  fallback (approval item 5); `stop_reason == "refusal"` shows a fixed message.
- System prompts are cached per scope; whether the prefix is long enough to cache on Opus 5.5
  hasn't been measured. Check `cache_read_input_tokens` in `app.llm_calls` after the first runs.

### Tests
- DB tests need `TEST_DATABASE_URL` (owner on the compose Postgres):
  ```bash
  TEST_DATABASE_URL="postgresql+psycopg://$(grep '^POSTGRES_USER=' .env | cut -d= -f2-):$(grep '^POSTGRES_PASSWORD=' .env | cut -d= -f2-)@localhost:5433/$(grep '^POSTGRES_DB=' .env | cut -d= -f2-)" uv run pytest -q
  ```
- Contract tests: `make contract-test` (now covers `pipelines/tests` too).
- The access check takes about 30 s: each chat login's `pg_sleep(11)` probe waits for the 10 s
  timeout.
- Pipeline tests use `HashEmbedder` (word hashing) with a 0.05 similarity floor; real bge
  similarities are far higher. Don't tune `MIN_SIMILARITY` from test numbers.

## Deviations from the plan, for the report
1. Documents are ~750–900 words each (plan: 1,500–3,000).
2. The embedding model is Qdrant's quantized ONNX export of bge-small-en-v1.5
   (`Qdrant/bge-small-en-v1.5-onnx-Q`, revision `aa8f8b06…`), not the original weights. fastembed
   doesn't pin a revision; the committed manifest catches a change.
3. `temp_file_limit` not set (superuser-only).
4. Relative dates resolve against the as-of date instead of being refused.
5. trace-check runs as `coreops_app` in read-only transactions (its old role was retired).
6. Grounding always allows 0–10.
7. Prices unverified (above).

## RAG numbers seen so far (real bge model, real index)
Top similarity on sample questions: on-topic 0.65–0.82, off-topic (weather, World Cup) 0.45–0.50.
`MIN_SIMILARITY = 0.55` sits between them; confirm on the dev split's docs and out-of-scope items.

## Open items for Rohit
- The key, and a go-ahead for about USD 10–18 of eval runs.
- Whether to push and open a draft PR after commit 11.
