# Thin wrappers around the real commands, so there is one obvious way to do each thing.

COMPOSE := docker compose -f infra/docker-compose.yml --env-file .env
WEB     := pnpm --dir apps/web

.PHONY: help up down logs ps test test-py test-web lint fmt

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
	uv run mypy services packages
	$(WEB) lint
	$(WEB) format:check
	$(WEB) typecheck

fmt: ## Auto-format everything
	uv run ruff format .
	uv run ruff check --fix .
	$(WEB) format
