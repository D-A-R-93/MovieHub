SHELL := /usr/bin/env bash
COMPOSE := docker compose --profile tools

.PHONY: dev down logs ps migrate check test test-e2e verify build-prod

## Bootstrap .env (if missing), build, start, and wait for the stack.
dev:
	./scripts/dev.sh

## Stop and remove containers (named data volumes are kept).
down:
	docker compose --profile tools down

## Follow logs from all services.
logs:
	docker compose logs -f --tail=100

## Show container and health state.
ps:
	docker compose ps --all

## Run Alembic migrations once (tool profile; no migrations exist in Phase 1).
migrate:
	$(COMPOSE) run --rm --build migrate

## Formatting, lint, and type checks in the development containers.
check:
	$(COMPOSE) run --rm --no-deps --build backend sh -c 'ruff format --check . && ruff check . && mypy app'
	$(COMPOSE) run --rm --no-deps --build frontend sh -c 'pnpm lint && pnpm typecheck'

## Backend unit + integration tests and frontend unit tests. Requires the stack to be running.
test:
	$(COMPOSE) run --rm --no-deps --build backend pytest
	$(COMPOSE) run --rm --no-deps --build frontend pnpm test

## Playwright smoke tests through Nginx in the dedicated e2e tool container.
test-e2e:
	$(COMPOSE) run --rm --build e2e

## Verify services and HTTP endpoints of the running stack.
verify:
	./scripts/verify.sh

## Build production targets for the backend and frontend images.
build-prod:
	docker build --target prod -t moviehub-backend:prod ./backend
	docker build --target prod -t moviehub-frontend:prod ./frontend
