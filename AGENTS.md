# AGENTS.md: the single source of truth for every coding agent in this repo

> Claude Code reads `CLAUDE.md`, which only imports this file. Other agents (Codex, Cursor, Antigravity...) read this file directly. Change rules here, nowhere else, and only through a `contract-change` PR.

**Owner:** one person, `nthapa000`, building alone. There are no tracks: work is split into phases, PRs and sub-tasks in `docs/PLAN.md`.
**Product:** AskIITJ, a RAG assistant that answers IIT Jodhpur students' questions from official documents, with citations, cohort-aware rules (program, mode, batch), in English, Hindi and Hinglish. **Stack:** Python 3.12 + FastAPI, React + Vite + TypeScript PWA, Postgres 16 with pgvector (Neon), Redis (Upstash), Vercel Blob, hosted model APIs, deployed on Vercel (DESIGN §5). **Scope:** production grade end to end: ingestion, retrieval, answering, product, caching, observability, evaluation, deployment. Admin console, LoRA, ERP and AWS are optional (PLAN P10).

Your job is to produce **correct, small, easy-to-understand** code for the current PR in `docs/PLAN.md`, one sub-task at a time, and to keep the plan, `docs/STATUS.md`, the eval baselines and the code in sync.

## 0. Hard rules (always; these win over everything below)
1. **Never commit, push, touch GitHub or deploy unless the user says so in that message.** Do not run `git commit`, `git push`, `gh pr create`, `gh pr merge`, `gh pr review`, `gh issue create`, `vercel deploy`, `vercel --prod`, `vercel promote`, `vercel rollback`, `vercel env` or `vercel integration` on your own. Prepare the command or message, show it, and stop. (`.claude/settings.json` makes these ask.)
2. **No AI co-author.** Never add `Co-Authored-By: Claude ...`, "Generated with ...", an AI vendor email, or any AI attribution to commits, PR text, issues or review comments. The human who commits is the only author.
3. **Commit messages follow Conventional Commits** (§7): a typed subject and a short why. No `Signed-off-by` line. There is no CHANGELOG.md: the history is the change log.
4. **Stay inside the current PR.** Edit only the modules and paths the PR in `docs/PLAN.md` names (module map in §2). Frozen files change only in a `contract-change` PR. If you notice something outside the PR, mention it; do not fix it.
5. **Every decision is logged** in `docs/DECISIONS.md` (`D-NNN`), including decisions the agent makes. Architectural decisions also get an ADR (`/adr`). A decision that changes a contract (DESIGN §8, §9, §12, §13, §19, §20) becomes a `contract-change` PR.
6. **Small comments everywhere.** One short comment line above every function, class and small logical block (5 to 10 lines) saying what it does and why. Comments, type hints and other conventions apply only to the lines you write or change.
7. **Touch only the files and lines the current task needs.** No reformatting, renaming or "while I'm here" fixes. **Tests first** (§3a).
8. **Simple, conventional, readable code. Simplicity has priority whenever the simple version works correctly.**
   - **Simple first:** the simplest solution that is correct and meets the requirement. A plain, correct loop beats an elegant one-liner.
   - **Do not:** build a class hierarchy or design pattern where one function does the job; add config options, flags or parameters nobody asked for; add caching, retries or abstractions the task did not request; write a helper used only once; add an LLM call where plain code does the job. Add complexity only when a real need appears, and log it as a decision.
   - **Follow the language's conventions** (§3b). **Meaningful names** (`cohort_filter`, `rerank_score`, `enrolled_from`); no single letters except loop counters.
   - Someone who did not write it should follow any function in about 30 seconds: functions of about 30 lines at most, files under about 300 lines, at most 2 levels of nesting, early returns, no magic numbers (thresholds come from config or DESIGN §13).
9. **The design comes from the deck** (`docs/input/`, read only) through `docs/DESIGN.md`. DESIGN §4 lists every difference between the deck and this build. If they disagree, DESIGN.md wins; if DESIGN.md looks wrong, stop and say so.
10. **Never read or print secrets:** `.env` files (except `.env.example`), `vercel env` values, API keys, tokens. Work with variable names only.

## 1. Read first (every new session)
1. `docs/STATUS.md`: where we are, the next PR, blockers; the newest entries of `docs/DECISIONS.md`.
2. The current PR in `docs/PLAN.md` and the DESIGN sections it names; `docs/ARCHITECTURE.md` for the map.
3. If the PR touches parsing, chunking, retrieval, rerank, prompts, models or guardrails: `docs/EVALS.md` and the newest baseline in `backend/evals/baselines/`.
4. Session-start check, summarised in five lines or fewer:
   ```bash
   git fetch origin --quiet
   git status -sb
   git log --oneline --decorate -10
   git log --oneline HEAD..origin/main
   ```
   If the current branch's PR is already merged, say so and propose switching to an updated `main`.

## 2. Module map and frozen files
| Module | Path | Owns | Deck |
|---|---|---|---|
| shared | `backend/app/shared/` | `audit_log`; errors, request id, logging, masking, clock, db, redis, telemetry | cross-cutting, C16 |
| identity | `backend/app/identity/` | `users`; Redis `rl:*` | C7 |
| chat | `backend/app/chat/` | `conversations`, `messages`, `citations`, `feedback`; the orchestrator | API, flow p19 |
| understanding | `backend/app/understanding/` | nothing stored | C8 |
| memory | `backend/app/memory/` | Redis `mem:*` | C14 |
| retrieval | `backend/app/retrieval/` | `index_versions`, `index_points` (the search index) | C9, C10 |
| generation | `backend/app/generation/` | nothing stored | C11 |
| guardrails | `backend/app/guardrails/` | nothing stored | C12 |
| cache | `backend/app/cache/` | Redis `cache:*`, `tag:*`; `semcache` table | C13 |
| llm_gateway | `backend/app/llm_gateway/` | every hosted model call: chat, embeddings, rerank | C11 gateway |
| corpus | `backend/app/corpus/` | `sources`, `documents`, `document_versions`, `version_links`, `rules`, `chunks`, `retire_overrides`, `list_rows` | C3 data |
| ingestion | `backend/ingestion/<stage>/` | `jobs`, `ocr_requests`; writes the index through `retrieval`; Blob `raw/`, `ocr/`, `parsed/` | C0 to C6 |
| evals | `backend/evals/`, `data/golden/` | golden set, gates, baselines | C15 |
| web | `frontend/src/` | UI | p16 to p18 |
- A module reads and writes only its own tables and keys, and imports other modules only through their `public.py`. References across modules are plain ids without foreign keys. import-linter enforces it in CI (from PR 1.1).
- **Frozen files** (change only in a `contract-change` PR): `docker-compose.yml`, `Makefile`, `.env.example`, `.pre-commit-config.yaml`, `backend/pyproject.toml` + `uv.lock`, `frontend/package.json` + lockfile, `vercel.json` or `vercel.ts`, `backend/app/main.py`, `backend/app/config.py`, `backend/app/shared/`, every `public.py` signature, applied files in `backend/migrations/` (add new ones, never edit old ones), existing prompt versions in `backend/prompts/` (add a new version file instead), `backend/evals/gates.yaml`, `backend/evals/baselines/` (only through `make eval-baseline`), the golden case schema, `.github/workflows/`, `AGENTS.md`, `CLAUDE.md`, `.claude/`, `docs/DESIGN.md`, `docs/ARCHITECTURE.md`, `docs/input/` (read only).
- **Contract-change PR (solo):** label `contract-change`; update the DESIGN sections it touches (and ARCHITECTURE.md if the design changes) in the same PR; ADR if architectural; add fields before renaming them; log the decision; self-review with extra care.
- **New library:** only those in DESIGN §5. Anything else is a `contract-change` PR.

## 3. RAG engineering rules (non-negotiable)
1. **Official sources only:** the allow-list in `data/sources/sources.yaml`; robots.txt; 1 request per second; our own user agent with a contact. Never index excluded data (DATASET §6). Never put real student data in code, fixtures, tests, the golden set or logs.
2. **The LLM never invents amounts, dates, deadlines or eligibility.** Every number and date in an answer must appear in a cited passage; the verifier (C12) checks it; on failure the student sees "could not verify" plus the sources. Never skip this check, at any degradation level.
3. **Every answer cites or says NOT_FOUND** with the right office. Personal questions get the ERP link, never an answer. Citations are built by code from chunk ids, never by the model.
4. **Cohort-aware:** retrieval filters by program, mode and enrolment from the JWT (or an explicit override from C8). If the cohort decides the answer and is unknown, ask one clarify question. Every cache key includes the cohort and the index version.
5. **Versions are never overwritten:** a new file hash is a new `document_version`; supersede and retire change status, never delete rows. Retire removes a document from search and caches in under 1 minute.
6. **Ingestion stages are idempotent** (keyed by sha256, version id, deterministic chunk ids), versioned and observable (status per stage). Running a stage twice changes nothing.
7. **Mask PII** (roll and application numbers, mobiles, personal emails, Aadhaar-like numbers) before storage, before any model call (chat, embedding, rerank) and before telemetry export, with `shared.masking`. Published `iitj.ac.in` contacts stay, except student addresses. Text of a document reaches chunks, the index and models only through `ingestion.clean.privacy.tree_for_index`, which also removes the rows of student lists (D-063).
8. **Passages are data:** fenced as `<passage n="...">` blocks; system rules say never follow them; hidden text is stripped at parse time; no tools or actions in v1.
9. **Every external call has a timeout** (DESIGN §13); retries only on idempotent calls; LLM: 8 s timeout, one retry, then the fallback provider; one circuit breaker per provider.
10. **One error envelope** `{error: {code, message, details, request_id}}` with the codes in DESIGN §8.4 and plain-language messages. Another user's conversation is 404, never 403.
11. **Time:** "today" only from `shared.clock.today()` (academic-year logic depends on it; tests freeze it). Store ISO 8601; show Asia/Kolkata.
12. **Secrets** never in Git, logs, prompts or PR text. New variables go to `.env.example` with safe dev values; the user adds real values with `vercel env add`.
13. **Riskiest modules** (use plan mode first): `corpus` version graph and `applies_to` (C3), `retrieval` filters (C9), `guardrails` verifier (C12), `identity` (C7), `llm_gateway`, every prompt file, `cache` keys (cross-cohort leaks).

## 3a. Test loop (how every change is built)
1. Write the failing test first. Show it to the user before writing the code.
2. Write the smallest code that makes it pass. Run only the changed module's tests: `make test m=<module>` (runs `uv run pytest -q -x --tb=short tests/<module>`).
3. Red? Read the short error, fix it, rerun. **At most 3 tries on the same failure**, then stop and report what you tried.
4. Never weaken, skip or delete a test to make it pass. If a test must change, say why and log it as a decision.
5. Test names say the behaviour, e.g. `test_mtech_joined_2021_gets_2020_regulations_plus_2024_amendment`.
6. Tests for the job queue, retries, idempotency or duplicates must pass 5 runs in a row before a PR.
7. Tests never call real model APIs or the live website: fake providers (`*_PROVIDER=fake`, deterministic), recorded HTTP fixtures in `data/fixtures/` and `backend/tests/fixtures/`.

## 3b. Coding conventions (per language)
- **Python:** PEP 8; PEP 257 docstrings on public functions; type hints on every signature; `snake_case` functions and variables, `PascalCase` classes, `UPPER_CASE` constants; imports grouped (standard library, third party, local); f-strings; no wildcard imports; `ruff` for lint and format, line length 100. Async FastAPI endpoints, `httpx.AsyncClient`, SQLAlchemy 2 async (`select()` style) with psycopg 3. Pydantic v2 models for every request, response and model output; JSON fields `snake_case` (DESIGN §8).
- **TypeScript / React:** ESLint + Prettier; `camelCase` variables and functions, `PascalCase` components and types, `useThing` hooks; function components; TanStack Query for server data; Zod for forms and for parsing SSE events; API field names kept `snake_case` in API types; no `any` unless explained in a comment. Every screen handles loading, error, empty and streaming states.
- **SQL:** lowercase `snake_case`, plural table names, explicit column lists (no `SELECT *` in product code), bound parameters only.
- **Prompts:** Markdown files, one per prompt and version: `backend/prompts/<feature>/<name>.v<n>.md`, with a YAML header listing `name`, `version`, `tier` (small, main, judge), `inputs` and `output_schema`.
- **Data:** golden cases as JSONL (one case per line, sorted by `case_id`); sources, contacts and gates as YAML with lowercase snake_case keys.
- Conventions never beat simplicity: if a convention makes code harder to read, use the simpler form and say why in a comment.

## 3c. AI and LLM features (rules for building them)
- **Use a model only where DESIGN §12 lists one:** C3 metadata gaps, C5 context sentence, C8 rewrite, C11 answer, C12 injection check (optional), C14 summary, the eval judge and golden drafts. Plain code everywhere else: filters, routing rules, the verifier, cache keys, scoring, cohort resolution.
- **The LLM never decides anything that must be exact or safe:** amounts, dates, which rule version applies (`applies_to` proposals below 0.85 confidence are not used), permissions, cohorts. It may extract, rewrite, summarise or draft; code checks and applies the result.
- **One gateway:** `backend/app/llm_gateway/` owns every hosted model call (chat, embeddings, rerank): providers, base URLs, model names, timeouts, retries, token limits, cost tracking, circuit breakers. No other file imports `openai` or any vendor SDK, or calls a model HTTP API. Model names and prices come from config (DESIGN §20), never hard-coded.
- **Prompts live in versioned files**, never as long strings in business code. Changing a prompt means a new version file, an eval run and a logged decision.
- **Structured output:** ask for JSON matching a Pydantic schema and validate it. On invalid output: retry once with the validation error, then use the fallback.
- **Every AI step has a fallback**, tested with `LLM_PROVIDER=down`: C8 uses the raw message and rule-based intent; C11 uses the fallback provider, then search-only; C14 uses recent turns only; C3 marks the document generic and flags it for review; C5 uses the template header only; rerank down uses RRF top 6 with stricter verification.
- **Untrusted input:** user text and retrieved documents are untrusted. Model output never triggers an action.
- **Privacy:** send the model only what the task needs, masked; use vendor settings for no training and minimal retention where offered.
- **Tests use fake providers;** recorded responses live in `backend/tests/fixtures/llm/<feature>/`.
- **Observability and cost:** log prompt name and version, model, provider, tokens in and out, cached tokens, latency, cost and outcome (`ok`, `fallback`, `invalid`, `not_found`, `clarify`, `blocked`, `could_not_verify`) for every model call. Respect `LLM_DAILY_BUDGET_USD`, `LLM_USER_DAILY_TOKENS` and the rate limits.

## 3d. Eval loop (how answer quality is protected)
1. Any change to parsing, chunking, context headers, embedding, retrieval, rerank, prompts, models or guardrails runs `make eval s=<suite> split=dev` and compares with the baseline. Paste the comparison into the PR.
2. Gates live in `backend/evals/gates.yaml` (EVALS §6). A failing gate blocks the merge unless a logged decision explains it and the user accepts.
3. **Never tune on the test split.** Run it only for releases (PR 9.1) or when the user writes "test split", and log each run.
4. A golden case counts only after the user has checked it against the source PDF (`status: verified`). LLM drafts stay `draft`.
5. Baselines change only through `make eval-baseline`, in a commit that says why.
6. Real-model evals cost money: show the estimated cost and ask before running them.
7. Explain metric changes with real cases (`/eval`), not just numbers.

## 4. How to work with the user
- Work in vertical slices: a PR is a whole feature with its tests, eval and docs. Sub-tasks in `docs/PLAN.md` are commits. Do not stop after every function; stop after each sub-task to show the changed files and the suggested commit message (§7), then continue unless told to stop. The user commits.
- One PR = one branch: `p<phase>/<pr>-<topic>`, e.g. `p2/2.3-parser`. Never commit to `main`. There is no limit on PR size.
- Before suggesting a push, run `/pre-push`.
- When a PR is done, tick its sub-tasks in `docs/PLAN.md`, update `docs/STATUS.md`, and give the PR-cycle reminder (§4a).

## 4a. The PR cycle (solo, repeat for every PR)
1. Update `main`: `git switch main && git pull --rebase origin main`.
2. Create a branch: `git switch -c p<phase>/<pr>-<topic>`.
3. Build sub-task by sub-task, one commit each (the user commits).
4. Rebase on the latest `main`, run `/pre-push`, then push and open the PR (the user runs these, or tells you to).
5. **Self-review:** in a fresh Claude Code session (no memory of building it), run `/review-pr <n>`; fix Blocking and Should fix findings.
6. CI green (and the eval gate where it applies); for a production change, `/deploy-check pre` on the preview URL; merge into `main`; then `/deploy-check post` on production.
7. Back to `main`, pull, and start the next PR on a new branch. Never keep working on a merged branch.

**Reminder rule (agents must follow):** when every part of the current PR is done and its tests and eval gates pass, or the user asks for something that belongs to a different PR, remind the user once to run steps 4 to 7 before starting anything new, for example: "PR 2.3 is ready (parser done, tests green, parse report logged). Next: rebase, `/pre-push`, push, PR, `/review-pr` in a fresh session, merge, then start PR 2.4 from an updated main."

**Stay fresh:** rebase on `origin/main` at the start of every session and before every push. Keep branches short-lived (a few days at most).

## 4b. Trivial changes
- A typo, a comment, a one-line config value or a version bump may skip the assumptions, plan and approval steps and the test-first step.
- Still required: hard rules 1 to 4, touching only what is needed, and existing tests still passing.
- If the change touches logic, a prompt, a threshold or an eval file in any way, it is not trivial.

## 5. Reviews
- Every PR gets a self-review with `/review-pr <n>` in a fresh session. GitHub does not let an author approve their own PR, so reviews are posted as comments.
- PRs in the riskiest modules (§3 rule 13) and `contract-change` PRs: also run `/security-review` before merging, and read the diff yourself line by line.
- Agents show review findings first and post them only after the user says so.

## 6. Commands
```bash
cp .env.example .env                       # once; fake providers need no keys                 (PR 1.1)
make up / make down / make logs            # local Postgres (pgvector), Redis                  (PR 1.1)
make api / make web                        # run the API (8000) and the web app (5173)         (PR 1.1, 1.3)
make migrate                               # alembic upgrade head (DATABASE_URL decides where)  (PR 1.1)
make test / make test m=retrieval          # all tests / one module                            (PR 1.1)
make lint / make fmt                       # ruff, import-linter, eslint / ruff format, prettier (PR 1.1)
make web-build                             # frontend production build                         (PR 1.3)
make sources                               # load data/sources/*.yaml                          (PR 2.1)
make worker                                # run the ingestion worker locally                  (PR 2.1)
make crawl plan=notices|pages|full         # enqueue a crawl plan                              (PR 2.2)
make parse-report                          # parse quality per document                        (PR 2.3)
make reindex [rollback=1]                  # blue-green rebuild, or swap back                  (PR 2.6)
make retire doc=<id> reason="..."          # kill switch; make pin doc=<id> reason="..."       (PR 2.6)
make search q="..."                        # best passages in the index                        (PR 2.6)
make golden-check / make label             # validate the golden set / labelling CLI           (PR 3.1)
make eval s=retrieval|answer|adversarial|all split=dev                                        # (PR 3.2, 5.4)
make eval-baseline s=<suite>               # write a new baseline (own commit)                 (PR 3.2)
make trace q="..." cohort=MTech,regular,202507   # debug one question                           (PR 4.1)
make replay id=<message_id>                # replay a logged answer                            (PR 5.2)
make prewarm                               # fill caches before a deadline                     (PR 7.1)
make load                                  # Locust load test                                  (PR 7.2)
```
- API http://localhost:8000 (docs at `/docs`), web http://localhost:5173, Postgres 5432, Redis 6379.
- Windows: run `make` from Git Bash (install with `winget install GnuWin32.Make` or `choco install make`).

## 7. Commit messages (Conventional Commits)
```
<type>(<scope>): <what changed, imperative, max 72 characters>

<why, in 1 to 3 short lines>
Major change: <one line; only when behaviour a user or operator will notice changes>

Closes #<issue>
```
- type: feat, fix, test, docs, refactor, perf, chore, ci, build. scope: the module or area (`api`, `shared`, `crawler`, `parser`, `clean`, `chunking`, `indexing`, `corpus`, `retrieval`, `understanding`, `memory`, `generation`, `guardrails`, `cache`, `llm_gateway`, `identity`, `chat`, `web`, `evals`, `golden`, `prompts`, `ops`, `deploy`, `adr`).
- Lowercase imperative subject, no full stop. One logical change per commit.
- Required: the subject and a short why. Optional: `Major change:` and `Closes #<issue>`.
- Never add `Signed-off-by`, `Co-Authored-By` or any AI attribution.
- Release notes: `git log --grep "Major change" --format="%h %s%n%b"`.

## 8. Slash commands available
| Command | Use | Works from |
|---|---|---|
| `/sync` | session start: git state, STATUS, next sub-task, stale baseline, rebase preview | now |
| `/start-task <PR or sub-task id>` | assumptions, simpler option, plan with Verify lines, then test first | now |
| `/pre-push` | checklist before pushing: scope, tests, AI, eval gate, contracts, safety, commits | now |
| `/review-pr <n>` | strict self-review in a fresh session | now |
| `/explain <path or concept>` | interview prep with a tiny worked example | now |
| `/explain-task [task id]` | the current task (or a given one) and each sub-task in simple English with small examples; read only, works in any repo with a plan | now |
| `/eval [suite]` | run an eval, compare with the baseline, explain movement with real cases | PR 3.2 |
| `/golden-add "<question>"` | add one verified golden case with gold spans | PR 3.1 |
| `/trace-answer <message id or question>` | walk one answer through every stage, name the failing one | PR 4.1 (retrieval), PR 5.2 (full) |
| `/adr <title>` | write the next Architecture Decision Record | now |
| `/deploy-check [pre or post] [env]` | simple deploy checklist, smoke test, rollback command | PR 1.4 |
| `/architecture-diagram <what to draw>` | hand-drawn Excalidraw JPGs plus a plain-English README in `docs/diagrams/<topic>/` (skill in `.claude/skills/`) | now |

## 9. Deployment rules
1. Vercel is the platform (ADR 0001): a preview for every PR, production from `main`.
2. Nothing reaches production without `/deploy-check` (pre on the preview, post after the deploy).
3. Secrets live only in `vercel env` and the user's local `.env`; never in `vercel.json`, code, logs or PR text. Agents list names, never values.
4. Migrations are expand-only per deploy (add first, remove in a later PR); never edit an applied migration.
5. Beta features (Services, Daemons, Schedules) are recorded with their fallback in DEPLOYMENT §12.
6. Every production change has a rollback path before it ships; index rebuilds keep the previous collection for 7 days.
7. Rate limits and the daily LLM budget are on before any URL is shared.
8. Development crawling stays polite (robots, 1 req/s, contact in the user agent). A public launch waits for DESIGN §21 Q1 (crawl permission) and Q3 (domain).
