# AskIITJ

A RAG assistant that answers IIT Jodhpur students' questions from official documents: short answers in English, Hindi or Hinglish, with citations to the exact document, page and date, fitted to the student's program, mode and batch. When the documents do not answer, it says so and names the right office.

> Unofficial student project. Always check the linked official document.

**Status:** built and deployed, **not ready to launch**: production has no documents and no real model yet, and answer quality is not measured. See `docs/evidence/launch-readiness.md`.

## How it works
Crawl and parse official pages and PDFs into a versioned, cohort-tagged index. For each question: rewrite it, run hybrid search (dense + sparse) filtered by the student's cohort, rerank to 6 passages, and let an LLM write a short answer that must cite them. Code verifies every citation, number and date before the answer is marked verified. Map: `docs/ARCHITECTURE.md`.

## Stack
Python 3.12 + FastAPI · React + Vite + TypeScript PWA · Postgres with pgvector (Neon) · Redis (Upstash) · Vercel Blob · hosted chat, embedding and rerank APIs (fake ones until keys exist) · Vercel (Services, Schedules) · OpenTelemetry + Langfuse.

## Run locally
You need Git Bash, Docker Desktop, `make` and [uv](https://docs.astral.sh/uv/) (it installs Python 3.12 for you).
```bash
cp .env.example .env      # fake model providers by default, no keys needed
make up                   # Postgres, Redis (waits until healthy)
make migrate && make api  # API on http://localhost:8000 (docs at /docs)
make test                 # all tests; one module: make test m=shared
make lint                 # ruff, formatting check, import rules
make down                 # stop the stack (data is kept)
```
Check it works: `curl localhost:8000/healthz` (alive) and `curl localhost:8000/readyz` (Postgres and Redis reachable).
On Windows, in your `.env` use `127.0.0.1` instead of `localhost` in `DATABASE_URL` and `REDIS_URL`: `localhost` tries IPv6 first and each connection waits 2 s (Redis then fails its 0.2 s readiness check).
Once, to run the checks on every commit: `cd backend && uv run pre-commit install`.
Web app: `make web` (http://localhost:5173). Weekly: `make review` and `make gaps`.

## Docs
| File | What |
|---|---|
| `docs/input/` | the system design deck (annotated and original), read only |
| `docs/DESIGN.md` | design source of truth: requirements, deck vs build, contracts, data model, AI features, parameters |
| `docs/ARCHITECTURE.md` | one-page map of components and deployment |
| `docs/PLAN.md` | build plan: phases, PRs, sub-tasks |
| `docs/STATUS.md` | progress |
| `docs/DECISIONS.md` | decision log |
| `docs/EVALS.md` | evaluation handbook: metrics with worked examples, golden set, gates |
| `docs/DATASET.md` | sources, inventory, raw quirks, processed records, exclusions |
| `docs/DEPLOYMENT.md` | Vercel deployment for beginners, checklists, rollback |
| `docs/OPERATIONS.md` | monitoring, alerts, SLOs, runbooks |
| `docs/adr/` | architecture decision records |
| `docs/evidence/` | measurements, drills and the launch checklist |
| `docs/diagrams/` | hand-drawn architecture pictures with plain-English explainers (`/architecture-diagram`) |

## How we work
Rules for people and coding agents: `AGENTS.md` (Claude Code reads it through `CLAUDE.md`). Slash commands: `/sync`, `/start-task`, `/pre-push`, `/review-pr`, `/explain`, `/explain-task`, `/eval`, `/golden-add`, `/trace-answer`, `/adr`, `/deploy-check`, `/architecture-diagram`.
