# Everyday commands (AGENTS.md section 6). Run from Git Bash on Windows.
# Usage: make test / make test m=shared

.PHONY: up down logs api test lint fmt migrate

# Start local Postgres, Qdrant and Redis and wait until they are healthy.
up:
	docker compose up -d --wait

# Stop the local stack (data volumes are kept).
down:
	docker compose down

# Follow the logs of the local stack.
logs:
	docker compose logs -f

# Run the API with auto-reload on http://localhost:8000.
# The selector loop is needed on Windows: psycopg async cannot use the default Proactor loop.
api:
	cd backend && uv run uvicorn app.main:app --reload --port 8000 --loop asyncio:SelectorEventLoop

# Run all tests, or one module: make test m=shared.
test:
	cd backend && uv run pytest -q -x --tb=short tests/$(m)

# Lint: ruff and import-linter (they arrive in PR 1.1.5).
lint:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run lint-imports

# Format Python code with ruff.
fmt:
	cd backend && uv run ruff check --fix . && uv run ruff format .

# Apply database migrations (Alembic arrives in PR 1.1.4).
migrate:
	cd backend && uv run alembic upgrade head
