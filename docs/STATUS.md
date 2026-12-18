# Status

> Update at the end of every working session and every PR. Agents read this first (AGENTS.md §1). Decisions use the format below; architectural ones also get an ADR (`/adr`).

**Last updated:** 2026-12-19

## Done
- PR 0.1.1: repo setup written (rules, commands, templates, docs, ADRs, empty layout). Awaiting the first commit.
- PR 0.1.1: `/architecture-diagram` skill added (D-009); `docs/diagrams/` index created, no diagram sets yet.
- PR 0.1.1: `/explain-task` command added (D-010).

## In progress
- PR 0.1: create the GitHub repo and push (0.1.2), accounts (0.1.3), crawl permission question (0.1.4).

## Next
- PR 1.1 Backend skeleton (`/start-task 1.1`).

## Blockers and open questions
- DESIGN §21 Q1 crawl permission: **NEEDS DECISION** before any public launch (not a blocker for development).
- DESIGN §21 Q2 annotated cache rows: confirm the reading before PR 7.1.

## Deploys
| Date | Env | URL | Git sha | Smoke test |
|---|---|---|---|---|

## Decisions
Format: `### D-NNN · <PR> · by <who>` then Decision, Why, Alternatives, Files, Affects.

### D-001 · PR 0.1 · by nthapa000
- **Decision:** Solo plan: phases, then PRs, then sub-tasks; no tracks. Self-review with `/review-pr` in a fresh session replaces the review rotation.
- **Why:** one person builds the whole system; secureShield's method is kept, its team structure is not.
- **Alternatives:** keep track files per area (empty ownership overhead for one person).
- **Files:** `AGENTS.md` §2, §4, §5; `docs/PLAN.md`.
- **Affects:** every PR.

### D-002 · PR 0.1 · by nthapa000
- **Decision:** Vercel plus managed services (Neon, Upstash, Blob, Qdrant Cloud) instead of Kubernetes.
- **Why:** owner's platform; nothing to self-host. See ADR 0001.
- **Alternatives:** Kubernetes as in the deck; AWS for everything.
- **Files:** `docs/adr/0001-vercel-and-managed-services.md`, `docs/DEPLOYMENT.md`.
- **Affects:** DESIGN §4 row 1, §5.

### D-003 · PR 0.1 · by nthapa000
- **Decision:** Hosted chat, embedding and rerank APIs through one gateway; vendors chosen by eval in PR 4.2 and 5.2; `fake` is the default provider everywhere.
- **Why:** no GPUs available. See ADR 0002.
- **Alternatives:** self-hosted models on CPU or rented GPUs.
- **Files:** `docs/adr/0002-hosted-model-apis.md`, `.env.example`.
- **Affects:** DESIGN §4 rows 2 to 4, §12, §20.

### D-004 · PR 0.1 · by nthapa000
- **Decision:** Admin console (FR11 to FR13) deferred to P10; CLI scripts (retire, pin, review, content gaps) cover the jobs meanwhile.
- **Why:** owner's "not current priority" note next to the admin console on deck p6.
- **Alternatives:** build the console in P6.
- **Files:** `docs/PLAN.md` P10, DESIGN §1, §4 row 9.
- **Affects:** FR11, FR12, FR13.

### D-005 · PR 0.1 · by nthapa000
- **Decision:** Golden set as JSONL in Git with gold stored as spans (version, page, quote), resolved to chunks at eval time; eval results as files, baselines committed.
- **Why:** reviewable in PRs; survives re-chunking experiments.
- **Alternatives:** gold chunk ids in Postgres tables as in the deck (p68).
- **Files:** `docs/EVALS.md` §4.
- **Affects:** DESIGN §4 row 13, PR 3.1.

### D-006 · PR 0.1 · by nthapa000
- **Decision:** `.claude/settings.json` denies reading `.env`, `.env.local`, `.env.*.local` and per-environment env files, but not `.env.example`; Vercel deploy, env, promote, rollback and integration commands always ask.
- **Why:** secureShield's `.env.*` rule also blocked `.env.example`, which agents must be able to edit; deploys are outward-facing.
- **Alternatives:** copy secureShield's rule unchanged.
- **Files:** `.claude/settings.json`.
- **Affects:** AGENTS.md §0 rules 1 and 10.

### D-007 · PR 0.1 · by nthapa000
- **Decision:** The rules file is `AGENTS.md` (plural, the name Codex, Cursor and other agents read); `CLAUDE.md` only imports it.
- **Why:** one source of truth for every agent, as in secureShield.
- **Alternatives:** `AGENT.md`.
- **Files:** `AGENTS.md`, `CLAUDE.md`.
- **Affects:** none.

### D-008 · PR 0.1 · by nthapa000
- **Decision:** Optional items: LoRA/QLoRA (style only) and the AWS worker track go to P10.
- **Why:** the deck makes RAG the base and fine-tuning optional (p4); AWS is for learning after Vercel works.
- **Alternatives:** fine-tune early.
- **Files:** `docs/PLAN.md` P10.
- **Affects:** none now.

### D-009 · PR 0.1 · by nthapa000
- **Decision:** Add the `/architecture-diagram` skill: the agent writes a small `diagrams.json`, a Node renderer draws hand-drawn JPGs (roughjs, the library Excalidraw uses) plus editable `.excalidraw` files, lints the layout, and the agent checks every image before writing a plain-English README in `docs/diagrams/<topic>/`.
- **Why:** pictures make the design easy to learn and explain; a spec file keeps them editable and reviewable in Git; a local renderer needs no browser, account or network after `npm ci`.
- **Alternatives:** Mermaid in Markdown (not hand-drawn, weak layout control); driving excalidraw.com in a browser (slow, needs a browser); drawing SVG by hand each time (inconsistent).
- **Files:** `.claude/skills/architecture-diagram/`, `docs/diagrams/README.md`, AGENTS.md §8, DESIGN §5 (docs tooling libraries), `README.md`.
- **Affects:** none at runtime; `.claude/` and AGENTS.md are frozen, so this lands in the uncommitted first commit of PR 0.1.

### D-010 · PR 0.1 · by nthapa000
- **Decision:** Add `/explain-task`: a read-only command that explains the current task (or a given one) and each of its sub-tasks in simple English, with small examples taken from the project.
- **Why:** each PR should be understood before it is built; the file names no project, so it can be copied into other repos as is.
- **Alternatives:** extend `/explain` (that one is for code and concepts, not plan tasks); fold it into `/start-task` (that one starts work, this one only explains).
- **Files:** `.claude/commands/explain-task.md`, AGENTS.md §8, `README.md`.
- **Affects:** none at runtime; lands in the uncommitted first commit of PR 0.1.

### D-011 · PR 1.1 · by nthapa000
- **Decision:** PR 1.1 creates the files that AGENTS.md §2 lists as frozen (`backend/pyproject.toml` + `uv.lock`, `Makefile`, `docker-compose.yml`, `.pre-commit-config.yaml`, `backend/app/main.py`, `config.py`, `shared/`) as their initial version, not as a `contract-change` PR. `config.py` declares every variable of `.env.example` now, so later PRs do not reopen it.
- **Why:** PLAN 1.1 names these files as its deliverables, and they do not exist before it. Declaring all settings at once avoids a contract-change PR per new variable.
- **Alternatives:** a `contract-change` PR for each file; adding settings field by field in later PRs.
- **Files:** `backend/pyproject.toml`, `backend/app/config.py`, `backend/app/main.py`, `backend/app/shared/`.
- **Affects:** every later PR; any change after PR 1.1 to these files is a `contract-change` PR.

### D-012 · PR 1.1 · by nthapa000
- **Decision:** `make api` starts uvicorn with `--loop asyncio:SelectorEventLoop`. `/readyz` timeouts are module constants in `shared/health.py` (Postgres 3 s, Qdrant 2 s, Redis 0.2 s, DESIGN §13). Alembic uses a sync engine in `migrations/env.py` and hand-written migrations.
- **Why:** psycopg's async mode cannot run on Windows' default Proactor loop, so `/readyz` reported Postgres as down on the owner's machine while the fake-check tests passed. The selector loop is also the Linux default, so production behaves the same. A sync engine is the simplest reliable setup for Alembic.
- **Alternatives:** set the loop policy inside `main.py` (uvicorn creates its loop before importing the app, so it is too late); add `uvloop` or `winloop` (new library, contract change); run the API in Docker.
- **Files:** `Makefile`, `backend/app/shared/health.py`, `backend/migrations/env.py`.
- **Affects:** anyone running the API on Windows outside `make api`; they must pass the same `--loop` flag.
