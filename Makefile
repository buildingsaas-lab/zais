.PHONY: install api web test lint

install:
	uv sync
	pnpm install

api:
	uv run fastapi dev api/main.py

web:
	pnpm --dir web dev

test:
	uv run pytest
	pnpm --dir web test

lint:
	uv run ruff check .
	uv run ruff format --check .
	pnpm --dir web lint
	pnpm --dir web typecheck
