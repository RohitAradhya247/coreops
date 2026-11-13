# Thin wrappers around the real commands, so there is one obvious way to do each thing.

COMPOSE := docker compose -f infra/docker-compose.yml --env-file .env
WEB     := pnpm --dir apps/web

.PHONY: help up down logs ps test test-py test-web lint fmt db-up db-roles data-download data-load tail-evidence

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
	uv run mypy services packages pipelines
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

db-roles: ## Create or update the coreops_dbt / coreops_app / coreops_chatbot_ro roles
	uv run python -m coreops_pipelines.roles

data-download: ## Download Olist to DATA_DIR and verify checksums (ARGS=--write-manifest once)
	uv run python -m coreops_pipelines.download $(ARGS)

data-load: ## Load the Olist CSVs into raw, idempotent (ARGS=--force to reload)
	uv run python -m coreops_pipelines.load $(ARGS)

tail-evidence: ## Orders per week chart + tables for the as-of / tail decision
	uv run python -m coreops_pipelines.tail_evidence
