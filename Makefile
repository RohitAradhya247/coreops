# Thin wrappers around the real commands, so there is one obvious way to do each thing.

COMPOSE := docker compose -f infra/docker-compose.yml --env-file .env
WEB     := pnpm --dir apps/web

.PHONY: eval-chatbot chat-parity rag-model rag-index help up down logs ps test test-py test-web lint fmt db-up db-roles data-download data-load dq-report dbt-deps dbt-build dbt access-check db-migrate seed-users api-setup openapi contract-test trace-check

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

up: ## Start Postgres + API + web (one command)
	$(COMPOSE) up --build

down: ## Stop the stack (keeps the database volume)
	$(COMPOSE) down

logs: ## Follow logs from all services
	$(COMPOSE) logs -f

ps: ## Show service status and health
	$(COMPOSE) ps

test: test-py test-web ## Run all tests

test-py: ## Python tests
	uv run pytest

test-web: ## Web tests
	$(WEB) test

lint: ## Lint and type-check everything
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy services packages pipelines evals conftest.py
	$(WEB) lint
	$(WEB) format:check
	$(WEB) typecheck

fmt: ## Auto-format everything
	uv run ruff format .
	uv run ruff check --fix .
	$(WEB) format

# --- Data pipelines (Phase 1). Run on the host against Postgres on DB_HOST_PORT. ---

db-up: ## Start only Postgres, in the background
	$(COMPOSE) up -d --wait db

db-roles: ## Create or update the roles (dbt, app, migrator, three chat logins); retire coreops_chatbot_ro
	uv run python -m coreops_pipelines.roles

data-download: ## Download Olist to DATA_DIR and verify checksums (ARGS=--write-manifest once)
	uv run python -m coreops_pipelines.download $(ARGS)

data-load: ## Load the Olist CSVs into raw, idempotent (ARGS=--force to reload)
	uv run python -m coreops_pipelines.load $(ARGS)

dbt-deps: ## Install dbt packages (dbt_utils) into pipelines/dbt/dbt_packages
	uv run python -m coreops_pipelines.dbt_run deps

dbt-build: ## Build and test every dbt model with the as-of date from .env
	uv run python -m coreops_pipelines.dbt_run build

dbt: ## Any dbt command, e.g. make dbt ARGS="test --select staging"
	uv run python -m coreops_pipelines.dbt_run $(ARGS)

dq-report: ## Write docs/phase-reports/phase-1-data-quality.md from the raw schema
	uv run python -m coreops_pipelines.dq_report

access-check: ## Prove what each chat login and the API role can and cannot do (after dbt-build)
	uv run python -m coreops_pipelines.access_check

rag-model: ## Download the embedding model once and check it against the committed manifest
	uv run python -m coreops_pipelines.rag_index model

rag-index: ## Chunk, embed and store pipelines/docs in rag.* as the migrator (ARGS=--force)
	uv run python -m coreops_pipelines.rag_index index $(ARGS)

# --- API database setup (Phase 2). Run on the host against Postgres on DB_HOST_PORT. ---

db-migrate: ## Apply the app-schema migrations (users, audit log) as coreops_migrator
	uv run python -m coreops_api.setup migrate

seed-users: ## Create or update the four demo users from DEMO_*_PASSWORD in .env
	uv run python -m coreops_api.setup seed-users

api-setup: ## Roles, migrations and demo users in one go (what the compose setup service runs)
	uv run python -m coreops_api.setup all

openapi: ## Write the OpenAPI spec to docs/api/openapi.json (CI fails if it is stale)
	uv run python -m coreops_api.openapi_export

trace-check: ## Run each dashboard chart's documented SQL and compare it with the API (stack up)
	uv run python -m coreops_pipelines.trace_check
	uv run python -m coreops_pipelines.chat_parity

chat-parity: ## Chat views (as each chat login) vs the API: the same numbers under the same rules
	uv run python -m coreops_pipelines.chat_parity

contract-test: ## Check the API against the real marts as coreops_app (after dbt-build, api-setup)
	@# Only the two variables the test needs, never the whole .env (see CLAUDE.md).
	COREOPS_CONTRACT_DATABASE_URL="$$(grep '^DATABASE_URL=' .env | cut -d= -f2-)" \
	DEMO_ADMIN_PASSWORD="$$(grep '^DEMO_ADMIN_PASSWORD=' .env | cut -d= -f2-)" \
	uv run pytest -m contract services/api/tests pipelines/tests -v

eval-chatbot: ## Chatbot eval on the running stack (needs a real key). ARGS="--split dev --label x --budget-usd 10"
	uv run python -m evals.chatbot.run $(ARGS)
