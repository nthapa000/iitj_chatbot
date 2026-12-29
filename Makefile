# Everyday commands (AGENTS.md section 6). Run from Git Bash on Windows.
# Usage: make test / make test m=shared

.PHONY: up down logs api web web-build test lint fmt migrate worker sources crawl parse-report reindex retire pin search trace replay review gaps prewarm load spend metrics alerts slo golden-check label eval eval-baseline

# Start local Postgres and Redis and wait until they are healthy.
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

# Install frontend packages when the lockfile changes (npm ci = exact lockfile versions).
frontend/node_modules: frontend/package-lock.json
	cd frontend && npm ci
	touch frontend/node_modules

# Run the web app with hot reload on http://localhost:5173 (proxies /v1 to the API).
web: frontend/node_modules
	cd frontend && npm run dev

# Build the frontend for production (type check, then bundle).
web-build: frontend/node_modules
	cd frontend && npm run build

# Run all tests, or one module: make test m=shared.
test:
	cd backend && uv run pytest -q -x --tb=short tests/$(m)

# Lint: ruff, format check and import-linter (backend); eslint and prettier (web app).
lint: frontend/node_modules
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run lint-imports
	cd frontend && npm run lint

# Format Python code with ruff.
fmt:
	cd backend && uv run ruff check --fix . && uv run ruff format .

# Apply database migrations with Alembic.
migrate:
	cd backend && uv run alembic upgrade head

# Run the ingestion worker locally; it stops cleanly on Ctrl+C or SIGTERM.
worker:
	cd backend && uv run python -m ingestion.jobs.worker

# Check data/sources/*.yaml and copy the sources into the database (safe to run twice).
sources:
	cd backend && PYTHONPATH=. uv run python scripts/load_sources.py

# Queue a crawl plan: make crawl plan=notices (or pages, full). `make worker` runs the jobs.
crawl:
	cd backend && PYTHONPATH=. uv run python scripts/crawl.py --plan $(plan)

# Parse quality per method and reason, plus the worst documents: make parse-report
parse-report:
	cd backend && PYTHONPATH=. uv run python scripts/parse_report.py

# Build a new search index and make it live: make reindex; go back: make reindex rollback=1
reindex:
	cd backend && PYTHONPATH=. uv run python scripts/reindex.py $(if $(rollback),--rollback)

# Kill switch and pin: make retire doc=<id> reason="..." / make pin doc=<id> reason="..."
retire pin:
	cd backend && PYTHONPATH=. uv run python scripts/override.py $@ --doc "$(doc)" --reason "$(reason)"

# Best passages for a question, by meaning and by keywords: make search q="..."
search:
	cd backend && PYTHONPATH=. uv run python scripts/search.py "$(q)"

# How one question is searched: make trace q="..." cohort=MTech,regular,202507
trace:
	cd backend && PYTHONPATH=. uv run python scripts/trace.py "$(q)" --cohort "$(cohort)"

# Check the golden set; db=1 also looks every quote up in the corpus.
# Show a logged answer and what the same question finds now.
replay:
	cd backend && PYTHONPATH=. uv run python scripts/replay.py $(id)

# The answers students turned down, one by one.
review:
	cd backend && PYTHONPATH=. uv run python scripts/review.py

# What went unanswered, week by week.
gaps:
	cd backend && PYTHONPATH=. uv run python scripts/gaps.py --weeks $(or $(weeks),4)

# Answers to the season's questions, kept before a deadline: cohorts="MTech,regular,202507 ..."
prewarm:
	cd backend && PYTHONPATH=. uv run python scripts/prewarm.py $(foreach c,$(cohorts),--cohort $(c)) $(if $(hindi),--lang en --lang hi) $(if $(paid),--paid)

# The dashboards as tables: traffic, statuses, stage times, cache, tokens and levels.
metrics:
	cd backend && PYTHONPATH=. uv run python scripts/metrics.py --days $(or $(days),7)

# Which alerts are firing now; `make alerts send=1` also sends them to the webhook.
alerts:
	cd backend && PYTHONPATH=. uv run python scripts/alerts.py $(if $(send),--send)

# Availability of the live site from the probe's runs on GitHub (needs `gh auth login`).
slo:
	gh run list --workflow probe.yml --limit 3000 --json conclusion,createdAt | (cd backend && PYTHONPATH=. uv run python scripts/slo.py)

# What answers cost this week, and what today is heading for.
spend:
	cd backend && PYTHONPATH=. uv run python scripts/spend.py

# Students asking at once, against a running API with fake models (docs/evidence/load-test.md).
load:
	cd backend && uv run --group load locust -f load/locustfile.py --headless -u $(or $(users),50) -r 10 -t $(or $(time),60s) --host $(or $(host),http://127.0.0.1:8000)

golden-check:
	cd backend && PYTHONPATH=. uv run python scripts/golden_check.py $(if $(db),--db)

# Check golden drafts (c=<category>), or add a case from a search (q="...").
label:
	cd backend && PYTHONPATH=. uv run python scripts/label.py $(if $(c),--category $(c)) $(if $(q),--q "$(q)")

# Score retrieval on the golden set: make eval s=retrieval split=dev
# (search=dense or sparse, filters=off, drafts=1). s=answer or adversarial scores whole answers;
# paid=1 lets them call hosted models.
eval:
	cd backend && PYTHONPATH=. uv run python scripts/eval.py --suite $(or $(s),retrieval) --split $(or $(split),dev) --search $(or $(search),hybrid) $(if $(drafts),--drafts) $(if $(filter off,$(filters)),--no-filters) $(if $(paid),--paid)

# Keep a run of the verified cases as the baseline (commit it on its own, with a why).
eval-baseline:
	cd backend && PYTHONPATH=. uv run python scripts/eval.py --suite $(or $(s),retrieval) --search $(or $(search),hybrid) --baseline $(if $(paid),--paid)
