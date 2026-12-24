.PHONY: install infra infra-down migrate migration api worker web api-types test lint

COMPOSE = docker compose -f infra/docker-compose.yml --env-file infra/.env

install:
	uv sync
	pnpm install

# Postgres + pgvector (:5434), Redis (:6379), RustFS S3 (:9000, console :9001), SearXNG (:8888).
infra:
	@test -f infra/.env || cp infra/.env.example infra/.env
	$(COMPOSE) up -d --wait postgres redis rustfs searxng
	$(COMPOSE) run --rm create-bucket

infra-down:
	$(COMPOSE) down

migrate:
	uv run alembic -c pyproject.toml upgrade head

# Usage: make migration m="add sources table"
migration:
	uv run alembic -c pyproject.toml revision --autogenerate -m "$(m)"

api:
	uv run fastapi dev api/main.py

# Runs queued jobs (topic analysis, renders). Start one per machine, next to `make api`.
worker:
	uv run python -m workers.worker

web:
	pnpm --dir web dev

# Regenerate web/lib/openapi.json and web/lib/api-types.ts from the API.
api-types:
	uv run python -m api.openapi
	pnpm --dir web gen:api

test:
	uv run pytest
	pnpm --dir web test

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy
	pnpm --dir web lint
	pnpm --dir web typecheck
