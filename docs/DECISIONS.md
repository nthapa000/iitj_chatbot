# Decisions

> Every decision and every deviation from `docs/PLAN.md`, newest last (AGENTS.md §0 rule 5). Architectural ones also get an ADR (`docs/adr/`).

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

### D-013 · PR 1.1 · by nthapa000
- **Decision:** import-linter has one `forbidden` contract per module: all other modules and `ingestion` may import `app.<module>` only through `app.<module>.public` (`ignored_imports` names the public door, `allow_indirect_imports = true`). `app.main` and `app.config` are the composition root and are not restricted. Every module folder got an empty `__init__.py` so the contracts can load. Masking uses one roll number rule (letter, 2-digit year, 2 to 4 letters, 3 to 4 digits) taken from the owner's examples `m25csa019`, `b26cm1010`, `p26cs0007`; `mask()` masks every email unless it is passed in `allowed_emails` (the office allow-list arrives with `contacts.yaml` in PR 2.1).
- **Why:** import-linter has no built-in "only through public.py" rule; per-module forbidden contracts with one allowed door express it directly and were checked to fail on an illegal import. Safer to over-mask until the allow-list exists.
- **Alternatives:** one custom AST test instead of import-linter (PLAN names import-linter); `layers` or `independence` contracts (forbid the legal public imports too).
- **Files:** `backend/pyproject.toml`, `backend/app/*/__init__.py`, `backend/app/shared/public.py`, `backend/app/shared/masking.py`.
- **Affects:** every later PR: a new module needs its own contract if it is not already listed; other roll number shapes (for example year first) are added as extra patterns with a test.

### D-014 · PR 1.1 · by nthapa000
- **Decision:** Fixes from the PR review. (1) `docker-compose.yml` binds Postgres, Qdrant and Redis to `127.0.0.1` only. (2) `Settings` refuses to build when `app_env` is not `dev` and `jwt_secret` or `schedule_secret` is still the public `dev-only-change-me`; `create_app()` builds `Settings()` first so the app stops at start-up. (3) Default store URLs in `config.py` use `127.0.0.1`, not `localhost`. (4) Stale Makefile comments fixed; a comment explains that other 4xx codes (for example 405) become `VALIDATION_ERROR`. The older test `test_settings_read_environment_and_keep_dev_defaults` now sets `LLM_MODEL` instead of `APP_ENV=test` (same purpose; `test` counts as non-dev and the new guard rejects default secrets there).
- **Why:** campus Wi-Fi must not reach a Postgres with a default login or an open Redis; a forgotten `vercel env add` must not sign tokens with a public string; `config.py` is frozen after this PR, so the guard is cheapest now. Loopback binding removes the IPv6 listener Docker Desktop opens on `0.0.0.0`, so on Windows `localhost` (which resolves to `::1` first) waits 2 s per connection and failed the 0.2 s Redis check; `127.0.0.1` answers in 15 ms. Docker Desktop ignores `[::1]:` port bindings, so that was not an option.
- **Alternatives:** keep `0.0.0.0` (open to the network); raise the Redis timeout above DESIGN §13 (hides a real delay); a separate `contract-change` PR for `.env.example` (judged not worth it for three values).
- **`.env.example`:** `DATABASE_URL`, `QDRANT_URL` and `REDIS_URL` now use `127.0.0.1` instead of `localhost` (values only, no variable added or renamed, so no DESIGN §20 contract changes). `.env.example` is a frozen file; the owner chose to include this three-line change in PR 1.1 instead of opening a separate `contract-change` PR. A local `.env` made before this change must be edited by hand (README says how).
- **Deferred (from the review):** DB `connect_timeout` at the first real query (PR 2.1); cached `get_settings()` when a second caller appears; uvicorn access and error logs without request id (`--log-config`); `Retry-After` on 429 (rate-limit PR); Alembic offline mode and engine dispose (first real migration); lower bounds in `pyproject.toml` skipped, `uv.lock` pins versions.
- **Accepted as is:** commits `ae0083e` and `a69eec1` carry more than their subjects say (1.1.1 and 1.1.4 have no commit of their own). The owner chose not to rewrite history.
- **Files:** `.env.example`, `docker-compose.yml`, `backend/app/config.py`, `backend/app/main.py`, `backend/app/shared/errors.py`, `Makefile`, `README.md`, `backend/tests/shared/test_config.py`, `backend/tests/shared/test_health.py`.
- **Affects:** local `.env` files on Windows; production must set real `JWT_SECRET` and `SCHEDULE_SECRET`.

### D-015 · PR 1.1 · by nthapa000
- **Decision:** Second review round. (1) The dev-secret guard also runs when `VERCEL_ENV` is `production` or `preview` (new setting `vercel_env`, set by Vercel itself), so a deploy that forgets `APP_ENV` cannot sign tokens with `dev-only-change-me`; `vercel dev` (`development`) is still allowed the dev secrets. (2) Credential-like settings are `SecretStr`: `database_url`, `redis_url`, `qdrant_api_key`, `blob_read_write_token`, `llm_api_key`, `llm_fallback_api_key`, `embed_api_key`, `rerank_api_key`, `google_client_secret`, `jwt_secret`, `schedule_secret`, `langfuse_secret_key`, `otel_exporter_otlp_headers`; the value is read with `.get_secret_value()` only where used (`db.py`, `redis.py`, `health.py`, `migrations/env.py`). (3) `hide_input_in_errors=True`, because a real run showed pydantic echoing a real `JWT_SECRET` into the start-up error when the other secret was still the default.
- **Why:** AGENTS §3 rule 12 (secrets never in logs or tracebacks); `config.py` is frozen after this PR, so this is the cheapest moment. The database and Redis URLs carry passwords in production (Neon, Upstash), so they are treated as secrets too, which goes slightly beyond the review.
- **Alternatives:** make `APP_ENV` required (breaks every local run and test); keep plain `str` and rely on never printing settings.
- **Consequence for deploys:** Vercel **preview** deployments now also need real `JWT_SECRET` and `SCHEDULE_SECRET` (`vercel env add` for the Preview environment) or the app will not start.
- **Third review round:** migrations read only `DATABASE_URL` through a small `DatabaseSettings` class, so a deploy step that runs `alembic upgrade head` needs no app secrets (the guard still applies to the app). A `tests/shared/conftest.py` fixture turns the `.env` file off for every shared test, so no test depends on the developer's machine (patching `ENV_FILE` would not work: the path is fixed when the class is defined).
- **Review rule agreed:** fix a finding only if it breaks a real deploy, leaks a secret, makes tests depend on a machine, or would later need a `contract-change` PR; everything else goes to a deferred line here.
- **Not changed:** DESIGN §20 has no `localhost` default, so no DESIGN text needed updating for the `.env.example` change (checked). The PR gets the `contract-change` label for the `.env.example` exception (owner does this on GitHub).
- **Files:** `backend/app/config.py`, `backend/app/shared/db.py`, `backend/app/shared/redis.py`, `backend/app/shared/health.py`, `backend/migrations/env.py`, `backend/tests/shared/test_config.py`, `backend/tests/shared/conftest.py`.
- **Affects:** every later PR that reads a secret: use `.get_secret_value()`.

### D-016 · contract-change · by nthapa000
- **Decision:** `/review-pr` (`.claude/commands/review-pr.md`) now: reads STATUS Decisions first and does not re-raise logged decisions or deferrals, nor work a later PR in PLAN covers; on a re-review checks the earlier findings and the new commits only; verifies each finding in code or by running it before reporting; keeps three groups apart: **Blocking / Should fix** (only if it breaks a real deploy or behaviour, leaks a secret or personal data, contradicts a DESIGN contract or AGENTS §3 rule, makes a test fail or depend on the machine, or would later need a `contract-change` PR; at most 5 per round), and **Nit** (everything else, one line each, listed last, never blocks a merge). Comments and commit style are reported only as Nit; AI attribution or sign-off lines in commits stay Should fix.
- **Why:** PR 1.1 needed three review rounds, and later rounds checked code added by the earlier fixes. The owner wants nits kept but separated from findings that block a merge, without repeating the instruction in every fresh session.
- **Alternatives:** drop Nit entirely (owner wants nit-picks kept); tell each review session by hand (does not scale).
- **Files:** `.claude/commands/review-pr.md`, `docs/STATUS.md`.
- **Affects:** every later `/review-pr`. `.claude/` is frozen, so this is a `contract-change` PR (label it).

### D-017 · PR 1.2 · by nthapa000
- **Decision:** (1) `pyyaml` is a runtime dependency and is added to the DESIGN §5 allowed-library list (prompt headers now; `sources.yaml` and `gates.yaml` later); `respx` is a dev dependency. (2) Registering a router in the frozen `backend/app/main.py` is allowed as one `include_router` line in the PR that creates the route; it does not need a `contract-change` PR. PR 1.2 adds the `chat` router this way.
- **Why:** PLAN 1.2.2 needs YAML headers and the data files in DESIGN §3b are YAML, so the library list was incomplete; without rule (2) every route PR would need a contract-change PR for one line.
- **Alternatives:** hand-written header parser; a contract-change PR that makes `main.py` discover routers by itself.
- **Files:** `docs/DESIGN.md` §5, `backend/pyproject.toml`, `backend/app/main.py`.
- **Affects:** every later PR that adds a route.

### D-018 · PR 1.2 · by nthapa000
- **Decision:** Gateway design for `llm_gateway`. The OpenAI-compatible provider calls `/chat/completions` with `httpx` directly (no vendor SDK); one retry on timeouts, connection errors, HTTP 429 and 5xx, none on other 4xx, no pause between tries; temperature 0. Every text sent to a provider (chat, embeddings, rerank) is masked inside the gateway (single choke point for G6). One JSON log line per model call (prompt name and version, provider, model, tokens in and out, cached tokens, cost, latency, outcome), never the message text or key. `parse()` retries once with the validation error and then returns `outcome="invalid"` instead of raising; a dead provider still raises `UPSTREAM_UNAVAILABLE`. Embeddings and rerank exist for `fake` and `down` only; real adapters come in PR 4.2. Fallback provider, circuit breaker and budgets stay in PR 5.2.4. The stub `POST /v1/chat` sends `meta`, `token`, `final` (no `sources`), is never `verified`, has no citations, limits `message` to 1000 characters (our choice), and uses the versioned prompt `backend/prompts/chat/stub.v1.md`. A provider failure before the first token is a normal 503 error response; after that it is an `error` event.
- **Why:** AGENTS §3c (one gateway, masking, cost log, structured output with one retry); PLAN 1.2 scope; DESIGN §8.2 and §8.4.
- **Alternatives:** the `openai` SDK (extra dependency, hides retries); masking only in callers (easy to forget); including the fallback and breaker now (PLAN puts them in 5.2.4).
- **Files:** `backend/app/llm_gateway/`, `backend/app/chat/`, `backend/prompts/chat/stub.v1.md`, `backend/tests/llm_gateway/`, `backend/tests/chat/`, `backend/tests/conftest.py` (the `.env` guard and the gateway-cache reset moved there so every test folder gets them).
- **Affects:** PR 1.3 (the web app consumes this stream), PR 4.2 (embed and rerank adapters), PR 5.2 (real answers replace the stub, the stub prompt can go).

### D-019 · PR 1.3 · by nthapa000
- **Decision:** First versions of the frozen `frontend/package.json` and lockfile (npm; React 19, react-router, Vite, TypeScript, ESLint, Prettier, vitest, vite-plugin-pwa), and `Makefile` additions: `web`, `web-build`, a `frontend/node_modules` rule that runs `npm ci` when the lockfile changes, and `npm run lint` inside `make lint`. In development the Vite server proxies `/v1` to `http://127.0.0.1:8000`, so the browser sees one origin and `main.py` needs no CORS change. Libraries are installed only when a sub-task uses them (TanStack Query, Zod, i18next later). No Testing Library (not in DESIGN §5): tests are vitest on pure logic. `npm audit` shows 4 moderate issues, all build-time (`glob` and `minimatch` via `workbox-build`, used by `vite-plugin-pwa`); production dependencies have 0, so they are accepted and not force-fixed.
- **Why:** PLAN 1.3.1; same pattern as D-011 and D-017 (first versions of frozen files are created by the PR that needs them).
- **Alternatives:** CORS in the API (touches frozen `main.py`); pnpm or yarn (more tools to install); a hand-written service worker instead of `vite-plugin-pwa`.
- **Files:** `frontend/` (config, `src/app/`, `public/icon.svg`), `Makefile`.
- **Affects:** PR 1.4 (CI runs `make lint` and `make web-build`; Vercel serves `frontend/dist`).

- **Note (PR 1.3.2):** `zod` added to `frontend/package.json` (DESIGN §5 lists it). On Windows, a bare `npx vitest run` from a Git Bash `/c/...` path can fail with "failed to find the current suite"; use `npm test` (or `make`), which works.
- **Review of PR #4 (1.3):** fixed two Should-fix items: the client now accepts the `sources` event and ignores unknown event names; a stream that ends without `final` or `error` fails with `BAD_STREAM` instead of leaving the chat stuck. **Deferred nits:** `hi-Latn` is never sent as `lang` (until Hinglish detection); the "not verified" note shows for every non-verified status (revisit when `not_found` and `clarify` are real, PR 5.2); pin the Node version when CI is added (PR 1.4); the SSE parser ignores `:` comments and `id:`/`retry:` fields (fine for this API); the diagrams commit rode along in this PR.

### D-020 · PR 1.4 · by nthapa000
- **Decision:** First versions of two frozen files. `.github/workflows/ci.yml`: four parallel jobs (`lint`, `backend-tests`, `frontend`, `secrets`) on every PR and push to `main`, using the same `make` targets as local work, fake providers, no secrets and no Docker; Node pinned by `frontend/.nvmrc` (24). `vercel.json`: Vercel Services with `web` (root `frontend`, Vite, SPA catch-all to `/index.html`) and `api` (root `backend`, entrypoint `app.main:app`); top-level rewrites send `/v1/*`, `/healthz` and `/readyz` to `api` and everything else to `web`, so the browser uses one origin and needs no CORS (`VITE_API_URL` stays empty).
- **Why:** PLAN 1.4.1 and 1.4.2; DEPLOYMENT §3 and §12 (Services is beta; fallback is two projects with CORS).
- **Alternatives:** one sequential CI job (hides which part failed); two Vercel projects with CORS (kept as the fallback).
- **Files:** `.github/workflows/ci.yml`, `frontend/.nvmrc`, `vercel.json`.
- **Fix after the first CI run:** the `secrets` job failed with 403 "Resource not accessible by integration" (gitleaks-action lists the PR's commits); added `pull-requests: read` to the workflow permissions (still read only).
- **Open check:** `vercel dev` could not run on this Windows machine: the CLI fails with `EPERM ... symlink` while installing builders (symlinks need Windows Developer Mode or an admin shell). The CLI did detect both services (`web` Vite, `api` FastAPI). The routing was verified on the preview deploy (1.4.4): `/` serves the web app, `/healthz` and `/readyz` reach the api (`/readyz` 200 with Postgres and Redis ok after D-024), an unknown `/v1/...` path returns the error envelope.

### D-021 · PR 1.4 · by nthapa000
- **Decision:** Qdrant is not set up for the first deploy. Qdrant Cloud's free tier needs a payment card and the owner will not add one. A new setting `QDRANT_REQUIRED` (default `true`) lets `/readyz` skip the Qdrant check; on Vercel it is set to `false` until retrieval exists. Touches frozen files `config.py`, `shared/health.py` and `.env.example` (one variable added, no rename; same pattern as D-011).
- **Why:** nothing uses Qdrant before PR 4.2, and a required check would make `/readyz` return 503 on every deploy, failing `/deploy-check`.
- **Alternatives:** Postgres with pgvector on Neon or another free hosted vector store (needs a DESIGN §5, §9 contract change and an ADR; to be decided before PR 4.2); a free host running the Qdrant image (sleeps, may lose data).
- **Files:** `backend/app/config.py`, `backend/app/shared/health.py`, `.env.example`, `backend/tests/shared/test_readiness.py`.
- **Affects:** PR 4.2 must decide the vector store first, then set `QDRANT_REQUIRED=true` (or remove the flag).
- **Open:** after PR 1.4, estimate the index size, write an ADR (pgvector on Neon vs a hosted vector store) and, if pgvector wins, open a `contract-change` PR (DESIGN §5, §9). Risk to check first: the index (DESIGN §3, about 1 GB) against Neon's free storage.

### D-024 · PR 1.4 · by nthapa000
- **Decision:** `/readyz` uses its own timeouts: 10 s for Postgres, Qdrant and Redis (was Postgres 3 s, Qdrant 2 s, Redis 200 ms). The DESIGN §13 values stay as the request-path timeouts for later PRs. Touches frozen `shared/health.py`; DESIGN §13 is not changed.
- **Why:** the preview `/readyz` returned 503 with `TimeoutError` for Postgres and Redis (logs from D-023). A local probe with the same URLs showed both stores work but a first connection took 0.75 s (Redis) and 2.75 s (Postgres), above the old limits; from Vercel's US region it is slower.
- **Alternatives:** move the Vercel function region next to Neon and Upstash (kept as a follow-up if requests are slow); loosen the §13 values themselves (they are for chat calls, tuned in PR 7.2).
- **Files:** `backend/app/shared/health.py`, `backend/tests/shared/test_readiness.py`.

### D-023 · PR 1.4 · by nthapa000
- **Decision:** `/readyz` logs a warning for each failing check with the check name and the error class name only (`TimeoutError`, `OperationalError`, ...), never the message. Touches frozen `shared/health.py`.
- **Why:** the first preview `/readyz` returned 503 with Postgres and Redis down and no way to tell a wrong URL from a timeout; the response hides the error text on purpose (it can hold a password).
- **Alternatives:** return the error text in the response (leaks secrets); guess and re-enter the variables.
- **Files:** `backend/app/shared/health.py`, `backend/tests/shared/test_readiness.py`.

### D-022 · PR 1.4 · by nthapa000
- **Decision:** No new Makefile target for remote migrations. `make migrate` already uses `DATABASE_URL` from the environment, so the remote run is `read -rs DATABASE_URL; export DATABASE_URL; make migrate; unset DATABASE_URL` in Git Bash with the Neon unpooled URL (documented in DEPLOYMENT §6). Sub-task 1.4.4 therefore has no code change.
- **Why:** simplest thing that works (AGENTS §0.8); avoids changing the frozen `Makefile`; the hidden prompt keeps the password out of history, files and chat.
- **Alternatives:** a `migrate-remote` target that reads the URL (more code, same effect); running migrations from CI (needs a secret in GitHub; later).
- **Files:** `docs/DEPLOYMENT.md`.

### D-025 · PR 2.1 · by nthapa000
- **Decision:** Corpus and ingestion tests use a real Postgres: a separate database `askiitj_test` on the local container (`make up`; override with `TEST_DATABASE_URL`). `tests/conftest.py` creates it if missing, resets the schema and runs `alembic upgrade head` once per run; a missing Postgres fails with "run `make up`", never a skip. Every other module's tests still need no stores. CI gets a Postgres service for the `backend-tests` job (2.1.2).
- **Why:** `FOR UPDATE SKIP LOCKED` and migrations cannot be faked (AGENTS §3a); PLAN 2.1.1 and 2.1.2 verify them against a real database.
- **Alternatives:** skip these tests when Postgres is down (hides failures, breaks §3a rule 4); an in-memory SQLite (no `SKIP LOCKED`, different SQL).
- **Table choices (migration `0002`):** foreign keys inside the corpus module (`documents.source_id`, `document_versions.doc_id`, `chunks.version_id`, both ends of `version_links`); `unique (doc_id, sha256)` on `document_versions` so the same file is one version (G3, G4); `retire_overrides` gets an identity key `override_id` because DESIGN lists none; check constraints for the enumerated values of DESIGN §7. The SQLAlchemy `Table` objects planned for `app/corpus/tables.py` are added only when code needs them (first use: `sources` in 2.1.5), so later PRs do not inherit unused definitions.
- **Files:** `backend/migrations/versions/0002_corpus_tables.py`, `backend/tests/conftest.py`, `backend/tests/corpus/test_corpus_tables.py`.
- **Fix after the first CI run (PR 2.1):** the Windows-only loop hook returned `None` on Linux and pytest-asyncio refused it, so every async test failed at collection in CI. The hook now always returns the selector loop (the default on Linux); `tests/test_loop_factories.py` guards it.

### D-026 · PR 2.1 · by nthapa000
- **Decision:** Job queue rules (migration `0003`, `ingestion/jobs/queue.py`). `jobs.status` uses all five DESIGN values: `ready`, `running`, `done`, `failed` (= a failed attempt waiting for its retry), `dead`. One pending job per `(stage, coalesce(version_id, url))`: a partial unique index over `ready`, `running` and `failed` makes `enqueue` idempotent (G4), while `done` and `dead` jobs never block a new one. `claim` is one `UPDATE ... WHERE job_id = (select ... FOR UPDATE SKIP LOCKED limit 1)`. `fail` retries after `30 s * 2^(attempts - 1)` and marks the job `dead` after 3 attempts (`MAX_ATTEMPTS`, `BACKOFF_BASE_SECONDS` in the module). All times use the database `now()`. Re-claiming a job left `running` by a crashed worker is not built yet (PR 2.6, when the worker runs in production).
- **Why:** PLAN 2.1.2, DESIGN §9.1 and G4. Verified by 16 tests including 3 workers over 50 jobs, each done exactly once, 5 runs in a row.
- **Alternatives:** a `dedup_key` column (one more column, same effect); advisory locks (more code than `SKIP LOCKED`).
- **Frozen file:** `.github/workflows/ci.yml` gets a Postgres 16 service for `backend-tests` (same user, password and port as the local container, so the tests' default URL works).
- **Files:** `backend/migrations/versions/0003_jobs.py`, `backend/ingestion/jobs/tables.py`, `backend/ingestion/jobs/queue.py`, `backend/tests/ingestion/`, `backend/tests/conftest.py` (Windows loop hook `pytest_asyncio_loop_factories`), `.github/workflows/ci.yml`.

### D-027 · PR 2.1 · by nthapa000
- **Decision:** The owner decided that no written permission from the institute's web team is needed to crawl the public `iitj.ac.in` pages (closes PLAN 0.1.4 and DESIGN §21 Q1 as far as this build goes). The polite-crawl rules stay as they are because they are engineering rules and not a permission: allow-list only, robots.txt respected, 1 request per second, our own user agent with a contact (AGENTS §3 rule 1).
- **Why:** owner's call, 2026-12-19, in the PR 2.1 session.
- **Follow-up (not done here, frozen files):** DESIGN §4 row 12 and §21 Q1, and AGENTS §9 rule 8 ("a public launch waits for Q1 and Q3") still describe the permission as open. They change only in a `contract-change` PR; until then Q3 (domain) is the remaining launch wait.
- **Files:** `docs/STATUS.md`, `docs/PLAN.md` (0.1.4 ticked).

### D-028 · PR 2.1 · by nthapa000
- **Decision:** `ingestion/objectstore.py` has only `LocalObjectStore` (folder from `BLOB_LOCAL_DIR`) with `put`, `get` and `exists`. The Vercel Blob store is built in PR 2.6, when the worker first runs in production and a Blob token exists to test against (no Python SDK is on the allowed list, so it will use `httpx`; a `Protocol` is added then, when there are two stores). Keys follow DESIGN §9.4, `raw/{sha256}.{ext}`, not the shorter `raw/{sha256}` in PLAN 2.1.3. A key must match `raw/<64 hex>.<ext>` and the extension `[a-z0-9]{1,8}`, so no path can leave the folder. A file already stored is never rewritten; new files are written to a temporary name and renamed.
- **Why:** owner's choice (local now, Blob in 2.6); G3 (raw files immutable) and G4 (same bytes, same key).
- **Alternatives:** write both stores now (the Blob one could only be tested with mocks); a `Protocol` with one implementation (extra code for nothing yet).
- **Files:** `backend/ingestion/objectstore.py`, `backend/tests/ingestion/test_objectstore.py`.

### D-029 · PR 2.1 · by nthapa000
- **Decision:** Worker loop (`ingestion/jobs/worker.py`). `run_worker(engine, handlers, stop)` claims a job, runs the handler of its stage, then marks it done or failed; a stage with no handler fails the job ("no handler for stage ...") and the worker keeps going. `HANDLERS` is empty until PR 2.2 to 2.6 add the stages. The error text stored on a failed job is masked (`shared.masking`) and cut to 500 characters. A heartbeat task touches `updated_at` every 30 s while a job runs. Stopping: SIGINT and SIGTERM set a flag; the job in hand is finished, no new job is claimed. `main()` builds its own engine from `DatabaseSettings` because `shared.public` does not export the engine (a frozen signature). New frozen-file change: `Makefile` gets `make worker`. `ingestion/public.py` exports `enqueue` and `run_worker` (DESIGN §6).
- **Why:** PLAN 2.1.4 and DESIGN §9.1; masking before storage is AGENTS §3 rule 7.
- **Checked by hand (Windows):** the real `main()` exits cleanly within about a second when SIGINT is raised inside the process. A SIGTERM sent from outside cannot be tested on Windows (`kill` and `os.kill` end the process at once); the code path is the same signal handler and runs on Linux in the Daemon (PR 2.6), where it should be checked once.
- **Alternatives:** `loop.add_signal_handler` (not available on Windows); exporting `get_engine` from `shared.public` (contract change for no gain yet).
- **Files:** `backend/ingestion/jobs/worker.py`, `backend/ingestion/public.py`, `backend/tests/ingestion/test_worker.py`, `Makefile`.

### D-030 · PR 2.1 · by nthapa000
- **Decision:** `data/sources/` holds three YAML files, checked by `app/corpus/sources.py` (Pydantic models, unknown keys refused): `sources.yaml` (5 sources: academics, academics-notices, students, executive-education, repository), `contacts.yaml` (3 offices) and `exclusions.yaml` (3 URL and 4 title patterns). The announcements list is its own source (`crawl_plan: notices`, authority 2) because one source has one crawl plan. `make sources` validates all three files, then upserts `sources`: a reload updates what the file owns and keeps `robots_ok` and `last_crawl_at` (the crawler's state); two runs against the local database gave identical rows. New frozen-file change: `Makefile` gets `make sources`.
- **Where the values came from:** read once on 2026-12-19 from the official site, politely (about 14 requests at 1 per second, user agent `AskIITJ-bot`, no contact address sent because `CRAWLER_CONTACT` is empty). `robots.txt` does not exist (the site answers with an error page). All seeds returned 200. Office emails were taken from each office's own `/contact` page and are marked `verified: false` until the owner compares them. Phone numbers are not stored. DATASET's department subdomains (`cse.`, `ee.`, `mme.`) do not resolve and the NIRF copy address was not checked, so neither is listed.
- **Finding for PR 2.2:** `curl` in Git Bash cannot verify the site's TLS certificate (probably a missing intermediate certificate); Windows' own stack can. The crawler must decide how to handle this without turning verification off (for example by shipping the intermediate certificate).
- **Why:** PLAN 2.1.5 and DATASET sections 1, 2 and 6; the owner asked not to enter data by hand.
- **Alternatives:** one `sources.yaml` entry per office with both plans (the table allows one `crawl_plan`); guessing department URLs (not allowed).
- **Files:** `data/sources/*.yaml`, `backend/app/corpus/tables.py`, `sources.py`, `public.py`, `backend/scripts/load_sources.py`, `backend/tests/corpus/`, `Makefile`.

- **Review of PR #7 (2.1):** fixed three Should-fix items, tests first. (1) A seed in `sources.yaml` must be a path under `base_url`: a scheme, host, leading `//` or `..` is refused (a full URL would have left the allow-list when PR 2.2 joins seeds with the base). (2) `upsert_sources` now disables, but never deletes, sources that are no longer in the file; an empty sources file is refused so it cannot disable everything by accident. (3) The test fixtures refuse any `TEST_DATABASE_URL` whose database name does not end in `_test`, since they drop and truncate tables (checked by a unit test that calls the guard directly; never by pointing the suite at a real database). **Deferred nits:** the object store's temporary file name is fixed per key, so two writers of the same bytes could collide on rename (use a unique name when the crawler runs more than one worker); the worker's `handler(job)` has no timeout (add with the first real handler in PR 2.2); a database error in `claim` or `fail` ends the worker (retry with a short sleep, PR 2.6); the `enqueue` comment says "already pending" but dedup also covers `running` and `failed`; the office emails in `contacts.yaml` still need the owner's comparison.

### D-031 · PR 2.2 · by nthapa000
- **Decision:** TLS for the crawler. `iitj.ac.in` does not send its intermediate certificate (Sectigo Public Server Authentication CA OV R36, valid to 2036), so Python and curl fail with "unable to get local issuer certificate" while Windows fetches it by itself. The crawler keeps verification **on** and adds that one public intermediate (downloaded from the CA's own address in the site certificate) to the standard `certifi` roots: `data/certs/sectigo-ov-r36-intermediate.crt`, loaded by `ingestion/crawler/client.py`. Checked on 2026-12-19: `GET /robots.txt` with this context returns 200.
- **Why:** simplest option that needs no new library (`truststore` would be a `contract-change`) and never turns checking off. The file has a `.crt` extension because `*.pem` is git-ignored (to keep keys out).
- **Alternatives:** `verify=False` (never); the `truststore` package (new library); fetching the intermediate at run time from the AIA URL (extra unauthenticated request on every start).
- **Watch:** when the site renews with a different issuer, refresh the file (the fetcher then fails loudly with a TLS error, not silently). The crawler runs in the worker, not in the Vercel API function, so the file is not needed in the API bundle.
- **Files:** `backend/ingestion/crawler/client.py`, `data/certs/`, `backend/tests/ingestion/crawl/test_client.py`.

### D-032 · PR 2.2 · by nthapa000
- **Decision:** Polite fetcher (`ingestion/crawler/fetcher.py`, `robots.py`). Allow-list via `corpus.public.check_allowed_url` (one export added to `app/corpus/public.py`, additive, no signature changed). robots.txt is read once per host through the same rate limit; an HTML body or an empty one (the site's error page with status 200) means "no rules"; a 4xx means no rules; a persistent 5xx fails the fetch. One request per second per host (`CRAWLER_RATE_PER_SEC`), retry on 429, 500, 502, 503 and 504 up to 3 times (honours a numeric `Retry-After`, else 2 s, 4 s, 8 s), then `FetchFailedError`. Allowed content types: HTML, PDF, DOCX, XLSX; the size limit (`CRAWLER_MAX_FILE_MB`) is checked from `Content-Length` and again while streaming. 304 and 404 are returned to the caller, not raised. The 20 s request timeout is a named constant (DESIGN §13 sets no crawler value).
- **Why:** DATASET §11 and AGENTS §3 rules 1 and 9.
- **Files:** `backend/ingestion/crawler/`, `backend/app/corpus/public.py`, `backend/tests/ingestion/crawl/`.

### D-033 · PR 2.2 · by nthapa000
- **Decision:** Change detection (`ingestion/crawler/change.py`, `url_info.py`; `app/corpus/versions.py`). `crawl_url` does: lookup of the URL's last state, conditional GET (`If-None-Match`, `If-Modified-Since`), 304 stops; 404 is reported (retire logic is 2.2.3); 200 is stored as `raw/{sha256}.{ext}`, then `record_fetch` inserts the document (once) and the version (`on conflict (doc_id, sha256)`); only a truly new version queues a `parse` job, so running twice changes nothing (G4). Ids are deterministic: `doc_id = "doc_" + sha256(url)[:16]`, `version_id = doc_id + "-" + sha256[:12]`.
- **No schema change:** the etag and Last-Modified are kept in `document_versions.stage_status -> 'crawl'` (the column exists for per-stage data), so no migration and no `contract-change` PR. The corpus module owns the SQL; `ingestion` reaches it through `corpus.public` (new exports `FetchedFile`, `get_crawl_state`, `record_fetch`, additive).
- **Placeholders the later stages refine:** the crawler does not know the document type or title. HTML gets `doc_type = office_page`, files get `notice`; the title is the URL slug (underscores to spaces). The metadata stage (PLAN 2.5) sets the real type, title, dates and `applies_to`. A gallery URL gives `published` = first day of its upload month (a stand-in for the real date, which parsing finds).
- **Open for 2.5:** a new version does not yet mark the older one `superseded`; DESIGN F1 says "if the graph says so", which is the metadata stage's job.
- **Why:** PLAN 2.2.2, DESIGN F1, G3, G4.
- **Files:** `backend/ingestion/crawler/change.py`, `url_info.py`, `backend/app/corpus/versions.py`, `public.py`, `backend/tests/ingestion/crawl/test_change.py`, `test_url_info.py`, `backend/tests/corpus/test_versions.py`.

### D-034 · PR 2.2 · by nthapa000
- **Decision:** Frontier (`ingestion/crawler/frontier.py`, `links.py`, `pages.py`). `crawl_source` walks one source breadth first from its seeds (`base_url` + seed), never past `max_urls` (default 200) or `max_depth` (default 2, so a crawl cannot wander the whole site), and returns a `CrawlReport` (counts per outcome, failures, retired URLs). A refused or failing URL is counted and reported; the crawl goes on. Links come from anchor tags only (standard library `html.parser`, so no new library; DESIGN §5 lists selectolax or beautifulsoup4 but the simple parser is enough). A link is followed only if it is https, on the allow-list, not an asset file (css, js, images, media, archives, fonts, xml) and not matched by `exclusions.yaml` URL patterns. Links are read from the stored raw file, so a 304 page still leads to its children. Title patterns of `exclusions.yaml` are not applied here (the page title is unknown before parsing); the cleaner applies them in PR 2.4.
- **Sitemap:** the site has a real `https://iitj.ac.in/sitemap.xml` (500 URLs, all offices, English and Hindi). With `use_sitemap=True` the URLs under the source base URL (compared in lower case) join the seeds. The plan runner (2.2.4) turns it on only for the `full` plan, so the `pages` and `notices` sources that share one base URL do not fetch the same pages twice. The fetcher now also accepts `text/xml` and `application/xml`; `crawl_url` still refuses to store them.
- **Bad pages:** a page with the login marker is not stored (`skipped_login`). The site answers unknown paths (and `/robots.txt`) with status 200 and a page titled `Error...` (fixture `data/fixtures/iitj/error_page.html`); that counts as 404 (soft 404).
- **Retire after 404 twice:** `corpus.record_not_found` counts 404s in `stage_status.crawl.not_found` on the newest version; the second one in a row sets every version of that document to `retired` (status only, rows stay, G3). A fetch with 200 resets the count (the crawl state is rewritten). Known small gaps: a 304 does not reset the count, and a retired document whose page comes back with the same bytes stays retired (a changed page makes a new current version); the kill-switch work in PR 2.6 decides whether to revive.
- **Fixtures:** `data/fixtures/iitj/` (README inside): the real error page, and hand-written excerpts of the Academic Regulations links and of the sitemap. Recorded on 2026-12-19, 3 requests at 1 per second, user agent `AskIITJ-bot`.
- **Why:** PLAN 2.2.3, DATASET §11, AGENTS §3 rule 1.
- **Files:** `backend/ingestion/crawler/frontier.py`, `links.py`, `pages.py`, `change.py`, `fetcher.py`, `backend/app/corpus/versions.py`, `public.py`, `data/fixtures/iitj/`, tests in `backend/tests/ingestion/crawl/` and `backend/tests/corpus/test_retire_on_404.py`.

### D-035 · PR 2.2 · by nthapa000
- **Decision:** Crawl plans and the schedule route. `enqueue_plan(engine, plan)` (`ingestion/crawler/plans.py`) queues one `crawl` job per enabled source (`notices` and `pages` take the sources with that `crawl_plan`; `full` takes all). The job url is `"<plan>:<source_id>"` (the `jobs` table has only `version_id` and `url`), so the same source in two plans is two jobs, and a plan called twice while its jobs are pending adds nothing. Sources are read from the `sources` table (`corpus.enabled_sources`, new export), not from the YAML, so the API function needs only the database. `POST /internal/schedules/{plan}` (`ingestion/scheduler/routes.py`, exported as `ingestion.public.schedule_router`, one `include_router` line in `main.py` per D-017) answers 202 `{plan, enqueued}`; a wrong or missing `Authorization: Bearer <SCHEDULE_SECRET>` is 401 `UNAUTHENTICATED` in the error envelope (constant-time compare); an unknown plan is 422.
- **Vercel Schedules:** `vercel.json` gets three static `path` schedules (frozen file, logged here): `crawl-notices` every 15 minutes, `crawl-pages` daily at 01:00 UTC (06:30 IST), `crawl-full` Sundays 02:00 UTC, plus a rewrite `/internal/(.*)` to the api service. A path target is the only kind that reaches a FastAPI route (the private function target needs a JavaScript or TypeScript handler). Vercel sends `Authorization: Bearer <CRON_SECRET>`, so **the owner adds `CRON_SECRET` in Vercel (Production only is enough; schedules are inactive in Preview) with the same value as `SCHEDULE_SECRET`**. Until then the route answers 401 and nothing is queued. The worker that runs the jobs arrives with PR 2.6, so on production the jobs just wait; run `make worker` locally if you want them done.
- **Worker:** `run_worker` now stops a handler after `HANDLER_TIMEOUT_SECONDS` (1800; parameter `handler_timeout_seconds`), so a stuck job fails and is retried (closes the deferred PR 2.1 nit). `main()` registers the `crawl` handler (`HANDLERS` removed; it was empty and unused). `make crawl plan=notices|pages|full` (Makefile, frozen file, logged here) queues a plan locally; `scripts/crawl.py --source <id> --max-urls <n>` crawls one source right now and prints the report (used for the first real crawl, 2.2.5). A finished source sets `sources.last_crawl_at` and `robots_ok` (`corpus.mark_crawled`, new export).
- **User agent:** `AskIITJ-bot`, plus ` (+<CRAWLER_CONTACT>)` when that variable is set. It is empty now; the owner decides before 2.2.5.
- **Why:** PLAN 2.2.4, DESIGN §8.1, DEPLOYMENT §7 and §12.
- **Files:** `backend/ingestion/crawler/plans.py`, `handler.py`, `backend/ingestion/scheduler/routes.py`, `backend/ingestion/jobs/worker.py`, `backend/ingestion/public.py`, `backend/app/main.py`, `backend/app/corpus/sources.py`, `public.py`, `backend/scripts/crawl.py`, `Makefile`, `vercel.json`, tests `test_plans.py`, `test_crawl_handler.py`, `test_schedule_route.py`, `test_worker_timeout.py`, `test_source_rows.py`.

### D-036 · PR 2.2 · by nthapa000
- **Decision:** The login marker alone no longer means "login redirect". The first real crawl showed that **every normal page** of iitj.ac.in carries `###147852369$$$_RedirectToLoginPage_%%%963258741!!!` in two hidden spans, so the 2.2.3 rule skipped all three seed pages. `page_problem` now reports `login` only when the marker is present and, with tags and the marker removed, at most 200 characters of text remain (`LOGIN_PAGE_MAX_TEXT_CHARS`). Test first: a normal page with the hidden spans is stored. The assumption was mine (from the PLAN wording); no real redirect page has been seen yet, so the threshold is a guess to revisit if one shows up in the crawl report.
- **Owner decision, 2026-12-19:** crawl all public information, however long it takes, politely (no contact address in the user agent, `CRAWLER_CONTACT` stays empty). This replaces the PLAN 2.2.5 limit of about 50 URLs. Run with `scripts/crawl.py --source <id> --max-urls 20000 --max-depth 5 --sitemap` for each source: one request per second, robots.txt and exclusions respected.
- **Files:** `backend/ingestion/crawler/pages.py`, `handler.py`, `backend/scripts/crawl.py`, `backend/tests/ingestion/crawl/test_links.py`.

### D-037 · PR 2.2 · by nthapa000
- **Decision:** Decide OCR and table parsing at the start of PR 2.3, from evidence, not now. Images on web pages are not captioned or OCR'd for now. The PLAN stays as written (PyMuPDF text, tables with headers, Tesseract `hin+eng`, quality under 0.8 goes to `needs_review`); a hosted table-aware parsing API is the escalation for documents that fail the checks below (PLAN 2.3.3 already allows "a heavier layout parser only for cases the report proves need it").
- **Why (first crawl, 2026-12-19, about 3,400 URLs):** of 160 stored PDFs, 152 have a text layer and 7 look image-only (a rough byte test: fonts absent, image present). The scans are real student documents: OAA circulars 51 and 52 (attendance policy, 08 July 2024, page rotated 90 degrees, circular number overwritten by hand), CGPA conversion, PMRF grant guidelines, compassionate appointment order, a bank quotation notice, PhD in Digital Humanities admission. Web images: about 3,860 distinct, 20 are boilerplate, 273 look like content; of 8 sampled, none held student-facing information (portraits, logo, a news collage). Tables matter more than scans: fee and calendar PDFs have text layers, and a plain extractor flattens their rows.
- **Signals to build in PR 2.3 (idea, not built) to decide when a PDF needs the hosted parser:**
  1. no text layer: characters per page near zero, so OCR;
  2. OCR word confidence average under 0.8;
  3. garbled text: legacy Hindi font pairs, replacement characters, many non-words;
  4. table sanity: ragged column counts, many empty cells, no header row, number columns with non-numbers;
  5. confusing layout: several columns or overlapping text boxes;
  6. two readers disagree (text layer versus OCR) on the set of numbers, dates and amounts on a page. This is the strongest signal.
  Routing: all pass, keep local; warnings, keep but mark low confidence and list for review; hard failure, candidate for the hosted parser (failing pages only, once per sha256, under a daily page budget, past it the file waits in `needs_review`). Thresholds are guesses until `make parse-report` shows which warnings predict wrong numbers.
- **How to choose:** compare 3 options on about 10 PDFs (the 7 scans, a few table PDFs, one Hindi) by the numbers they get right: layout-aware open-source parser, hosted parsing API, vision model (last resort: cost, invented digits). Write an ADR and a `contract-change` PR if a new library or hosted call is chosen.
- **Alternatives:** OCR everything with a vision model now (cost, invented digits, §3c); caption all web images (low value, not citable).
- **Owner direction, 2026-12-19 (to confirm in PR 2.3 with the comparison and an ADR):** first crawl so far has 186 PDFs, 6,099 pages, 96% with a text layer; a full crawl may reach 1,000 to 2,000 PDFs, where a paid API could cost hundreds of dollars. So:
  1. **Bulk, once:** run a good open-source layout OCR model on the college GPU servers (two free A30 24 GB cards on cn01) over every stored PDF. Candidates: MinerU (open source; preferred, so bulk and updates come from the same model family), Chandra OCR 2, PaddleOCR-VL, Qwen3-VL-8B. Docling with RapidOCR (CPU) is the lightweight baseline.
  2. **Updates:** new or changed PDFs found by the 15-minute crawls go to the hosted MinerU API (2,000 high-priority pages per account per day on its docs page; 600 pages and 200 MB per file; Devanagari pack; `is_ocr=true` for scans).
  3. **Conditions:** sign-up needs no card (the owner checks); MinerU terms on retention and training are read first; only public documents ever go to it, never user questions or personal data; the call has a timeout, a daily page budget and one place in code that owns it (llm_gateway or an ingestion client with the same guarantees); if the API is down or over quota, the file waits in `needs_review` for the next GPU batch; numbers are cross-checked against the PyMuPDF text layer where one exists; raw parser output is stored by sha256, model and version so re-chunking never re-runs OCR.
  4. **Still open:** check the MinerU and model licences; confirm with the cluster admin that a personal project may use the GPUs.
- **MinerU API test, 2026-12-19 (owner: "this is what we want"):** one call on the scanned bank notice (`IITJ/R&D/2026-27/60`, 2 pages, JBIG2 image, no text layer; PyMuPDF `find_tables()` found 0 tables with both strategies). Flow: `POST /api/v4/file-urls/batch` (model `vlm`, `is_ocr`, `enable_table`), `PUT` the stored bytes to the pre-signed URL, poll `GET /api/v4/extract-results/batch/{id}` (waiting-file, pending, running, done in about 20 s), download the zip (`full.md`, `content_list.json` with type, text, bbox and page per block, `layout.json`, table images). Service version `pipeline3.4.5/vlm3.4.5`.
  - **Right:** the handwritten notice number "60", Rs. 25.00 Crores, 30 October 2026, "Up to 03:00 PM on 10th November 2026", the R&D office address, 12 November 2026, all five terms word for word; the 6-row key-value table as HTML rows; page 2's form table with merged header cells (`rowspan`, `colspan`) and four amount bands.
  - **Wrong or missing:** the letterhead (Hindi header, office line, phone and email) is dropped as a page header; the signature became "Jan 29/10/26"; superscripts are uneven ("30thOctober" run together, `12 $^{th}$` on page 2).
  - **Account facts (from the MinerU API page):** no application form; a token is created directly on the API Management page and lasts 90 days; quota shown as 5,000 files a day. Uploading our stored bytes avoids MinerU fetching iitj.ac.in (missing intermediate certificate, D-031) and keeps the stage keyed by sha256. The token lives in the owner's `.env.local` as `MINERU_API_TOKEN`; agents never read it.
- **Owner direction, later the same day (supersedes the scans-only split above):** after the bulk run, **every** new or changed PDF (text layer or scanned) and Office file goes to the MinerU API, because the quota (5,000 files a day) is far above the expected trickle. The bulk GPU run covers every stored PDF, so old and new documents come from the same kind of layout model. PyMuPDF stays only as the free number cross-check and the fallback when the API is down. **HTML (owner, same day):** HTML pages keep our own parser (PLAN 2.3.1), because they carry real text and tables, MinerU allows only 100 HTML files a day, HTML changes often, and bulk HTML is parsed the same way.
- **PyMuPDF's role, agreed the same day:** every PDF goes through both. MinerU (or the GPU model) is the reader whose tree is indexed; PyMuPDF is the free helper: page count and split, text layer yes or no, hidden text, and the numbers for the cross-check. The cross-check compares the **set** of normalised numbers and dates, not layout, so a table PyMuPDF flattens but MinerU reads correctly is not flagged. An OCR number missing from the text layer flags the file; a text-layer number missing from the OCR result flags it only in the page body (MinerU drops letterheads and page numbers). A number in the wrong table row is not caught here; table sanity checks, the hand-checked comparison and golden table questions cover that. When the API fails, a text-layer PDF gets a temporary PyMuPDF tree marked lower quality (agent recommendation, PLAN 2.3.3); a scan waits for the GPU batch.
- **Plan updated:** PLAN PR 2.3 now has the OCR comparison and ADR (2.3.4), the import of layout-OCR output (2.3.5), the bulk GPU run (2.3.6), the MinerU API client with fallback (2.3.7) and the number cross-check (2.3.8); PR 2.6.7 drops Tesseract from the worker image unless the ADR keeps it.
- **Files:** `docs/PLAN.md` (PR 2.3, 2.6.7). Analysis scripts and the MinerU output live outside the repo.

### D-038 · PR 2.2 · by nthapa000
- **Decision (owner discussion, 2026-12-19; built later through `contract-change` PRs):**
  1. **Exclusions by topic, not by the word "tender":** equipment, works and vendor tenders and recruitment stay excluded. Student-service tenders (mess, canteen, hostel, transport) and institute finance notices are kept as low-authority `notice`, because students ask about them (for example "how much fund was available for deposit": Rs. 25 crore in the bank notice; "who got the non-veg mess tender and at what price").
  2. **Expiry:** notices with a closing or valid-until date get that date, so an expired deadline is never presented as open (the bank notice closed on 10 Nov 2026). Needs a DESIGN §9 field.
  3. **Contacts:** official office contacts (office emails, office landlines) are public on purpose and are kept; personal mobiles, personal emails, student identifiers and Aadhaar-like numbers are still masked. Changes the wording of AGENTS §3 rule 7 and DESIGN §17.
  4. **List lookup by exact number** (new PR 6.5): anyone, guests and outside applicants included, can check their own roll or application number on a published list. Only identifier, status, list and page are stored (no names); matching is done in code, exact only (no partial, prefix, range, fuzzy or name search, no listing); a fixed answer with the official link; "not found on this list", never "rejected"; strict lookup limits; identifiers masked in logs. Until then the bot indexes the list notice and links to it.
- **Why:** the owner pointed out that public official information (finance notices, mess tenders, shortlists) is what students and applicants ask about, and that a login-only check would shut out outside applicants. The old rules (DATASET §6 title patterns, "mask phones") were blunter than needed.
- **Alternatives:** keep the blanket title exclusions (hides answerable questions); index named lists for free search (lets anyone browse other people's results); a logged-in self-check only (excludes outside applicants).
- **Files:** `docs/PLAN.md` (2.4.3, 2.4.6, new PR 6.5, phase table, dependency graph).

### D-039 · PR 2.2 · by nthapa000
- **Decision (agent finding, 2026-12-20; the choice itself is left to PR 2.4):** the first crawl stores Hindi (`/hi/`) pages and query-string variants alongside the English pages. The crawler keeps collecting everything (D-036); PR 2.4 decides what is indexed. No crawler code changed.
- **Evidence (while `executive-education` was running, 15,048 documents stored):**
  - `/hi/` documents 3,591, `/en/` documents 4,380; the rest are other paths (`/People`, `/m`, `/pageimages`).
  - Hindi pages are real translations: 8 samples averaged 64% Devanagari letters (16% to 86%). They are not English text under a Hindi address.
  - Of the newest 600 URLs, 451 carry a query string: `?dsl=2&dslID=<id>` (one item opened inside a news or research-highlights list), `?ep=fw`, `?lg=hi`.
  - `students` (14 hours) mostly followed English links; `executive-education` was the first run to follow the language switch at scale. The crawl is finite: roughly two copies of the site, one per language.
- **To decide in PR 2.4 (clean and dedup):**
  1. Keep `/hi/` pages and link each to its English page through `translation_of` and `lang` (both already in `document_versions`), or drop them and answer Hindi questions from the English page. Indexing both doubles retrieval cost and can return the same fact twice.
  2. Merge URLs that differ only in case, a trailing slash, `?lg=`, `?ep=` or `?dsl=` when the cleaned text is the same; keep `?dslID=` items only if their text is not already on the item's own page.
  3. Earlier numbers still apply: case and slash variants were about 5% of requests (243 groups, 182 with different bytes), and 162 URLs repeated bytes stored under another URL.
- **Why:** the language copies and URL variants explain most of the growth past the earlier estimates, and they decide index size and whether a question returns the same fact twice.
- **Alternatives:** block `/hi/` and query strings in the crawler now (loses the Hindi pages and risks hiding real news items, and needs a change to the allow-list); keep everything unfiltered (duplicate answers). Not chosen: the crawl is cheap and PR 2.4 can filter with the full evidence in hand.
- **Files:** none yet; scripts and numbers live in the session scratchpad. Folded into `docs/evidence/first-crawl.md` (PLAN 2.2.5) when the crawl ends.
- **Later sample (2026-12-21, 16,008 documents):** of the newest 2,000, 68% were `/hi/` pages and only about 10% were plain English pages without a query string. About 6% were library catalogue pages (`libraryopac.iitj.ac.in/cgi-bin/koha/`: book records, search pages and `opac-addbybiblionumber.pl`, an "add to list" action page that only shows "Log in to your account"). Also seen: `People?dept=` and `?lg=` variants. Decided for PR 2.4: exclude the catalogue host and action links from the index; keep `library.iitj.ac.in` (database list and e-resources).

### D-040 · PR 2.2 · by nthapa000
- **Decision (owner request, 2026-12-21):** the library book catalogue is **not** part of the search index. A separate script (PLAN PR 10.5, optional) will collect the whole catalogue once into a table (title, author, subject, shelf number, record link) and the bot will answer "does the library have this book?" by exact title or author in code, with the live record link and no claim about availability. Until then the bot links the live catalogue (`libraryopac.iitj.ac.in`) and answers e-resource questions from `library.iitj.ac.in`.
- **Why:** the first crawl holds 641 of 32,000 or more records (about 2%), so a "not found" would often be wrong; loan status changes daily; 32,000 near-identical pages would swamp real answers in the index. This is the same exact-match idea as the list lookup (D-038, PR 6.5).
- **Alternatives:** index the catalogue pages as normal chunks (floods search, wrong "not found"); link the live catalogue only (honest but no answer in chat; kept as the interim behaviour); keep crawling the catalogue inside the main crawl (slow, still goes into the index).
- **Open for 10.5.1:** I have not read a full record by hand, so what a record shows (shelf number, loan status) and the best way to list every record are not yet known. The script is not written in PR 2.2.
- **Files:** `docs/PLAN.md` (P10 table, new PR 10.5).

### D-041 · PR 2.2 · by nthapa000
- **Decision (agent finding, 2026-12-21; the fixes are proposed and wait for the owner's go-ahead):** the first crawl is **not complete**, and it stores a new version of many pages on every visit. Two follow-ups for PR 2.2: (1) fetch only the URLs that were linked but never fetched, from a list, with no re-walk of the site; (2) stop counting a page as a new version when only its page markup changed and its cleaned text is the same. No crawler code changed yet.
- **Evidence, link closure (2026-12-21):** I read every link in 28,461 stored pages. 16,366 allowed URLs were linked but never fetched.
  - `libraryopac` 10,177 (excluded from the index by D-040 and D-039), `gallery.iitj.ac.in` 2,490 (host never crawled), `www.iitj.ac.in` 2,190 (the same pages as stored plain-host pages).
  - **1,509 real candidates remain:** 672 plain URLs (about 279 PDFs, 258 pages, the rest Word, PowerPoint and PHP files), 232 Hindi pages, 630 query-string URLs.
  - The plain ones are mostly `/PageImages/...` files (about 245), `ir.iitj.ac.in` items and downloads (about 90), faculty pages `home.iitj.ac.in/~name` (about 110), `intranet.iitj.ac.in/correspondences` and `old.iitj.ac.in/techscape`. A few addresses look like internal tools (`ad.iitj.ac.in:8443/ldap/`, `supportdt.iitj.ac.in:8081`) and should be excluded.
  - The `students` run ended with an empty frontier at 15,454 URLs, under the 20,000 cap. It also reported 316 failed, 57 refused and 125 not found. The depth limit of 5 is my main suspect for the gaps; I have not checked individual URLs.
  - The check sees only links inside stored pages. A page nothing links to, or a link inside a PDF, would not show up.
- **Evidence, version churn:** 16,009 documents but 33,504 versions; 10,724 documents have more than one version. In one 60-minute window 2,031 versions were saved and 2,030 were new versions of pages already stored. A page whose bytes change on each visit (tokens, dates, menu markers) gets a new version and a new raw file every time. The earlier statement that the crawls were "finding new pages" was wrong: that was churn, not coverage.
- **Gap fill done (2026-12-21, owner approved the scope and the rate):** I fetched the plain, English, non-duplicate URLs from the missing list once each (depth 0, no link following) through the normal crawler. Skipped by choice: library catalogue and gallery hosts, `www.` duplicates, query-string URLs (630), Hindi pages (D-039), `ir.iitj.ac.in` items, faculty `home.iitj.ac.in/~name` pages, `techscape`, internal-tool ports, `erp` and `moodle` logins.
  - **Rate exception:** the run used 2 requests a second (`CRAWLER_RATE_PER_SEC=2`, environment variable for this run only, no file edited). AGENTS §3 and D-036 say 1 request a second; the owner chose 2 for this one 368-URL run. No 429 or 5xx storm was seen.
  - **Round 1 (368 URLs on hosts that answer):** 183 new versions saved (145 PDFs, 22 HTML pages; PDFs on disk went from 2,359 to 2,505); 33 not found; 39 refused (reason not checked); 113 failed, of which 106 redirect (302) to `/Home/Error404` (dead links on the site's side), 3 need a trailing slash (301), 1 is 403 and 3 are 500.
  - **Round 2 (42 URLs on `cse`, `intranet`, `cclabs`, `ftp`, `rnd`, `supportcc`, owner on the college VPN):** 0 saved: 18 refused, 12 not found, 12 failed (`cse` redirects, `intranet` answers 403 so it needs a login, `ftp` fails TLS with "dh key too small", `rnd` fails certificate verification). `intranet` is not public and stays excluded.
  - **Still unreachable even on the VPN:** `alpha`, `oa`, `aide`, `github`, `home1`, `librdv`, `scholar` (about 40 URLs). Not retried further.
  - **Re-scan of the new pages for more missing links:** 12 new unseen links, mostly old-site flipbook pages (`old.iitj.ac.in/.../basic-html/page16..20.html`) and a few odd `/en/` paths. So there is no hidden deep chain: the depth limit was not hiding much beyond the list above. Those 12 are left alone.
  - **Reading:** about 215 of the 368 listed URLs do not exist or cannot be fetched, so the real gap was about 170 files, mostly PDFs, and it is now closed except for the hosts above. The crawler treats any redirect (301/302) as a failure; this is correct for the 302-to-Error404 links but loses the 3 trailing-slash redirects. Left for a later fix.
- **Proposed next steps (not started):**
  1. A fetch-this-list mode in `scripts/crawl.py` (its own sub-task of PR 2.2), so this gap fill is repeatable; this time it ran from a scratchpad script that calls the same crawler functions. Optional: follow one redirect to the same host.
  2. Retry the 316 failed URLs of the `students` run; most are probably the same dead redirects. The 57 refused and 125 not found are unchecked.
  3. In PR 2.4, add the library catalogue host, the gallery host, the `www.` duplicates and the internal-tool addresses to the exclusions; decide on `home.iitj.ac.in/~name` and `ir.iitj.ac.in`.
  4. Version rule: a changed file is a new `document_version` only when its cleaned text changes (PR 2.4 clean and dedup), so raw copies of the same text collapse to one version. This touches the version graph, so it gets plan mode first.
- **Why:** completeness decides whether a "not found" answer can be trusted, and churn inflates storage, parse and OCR work. Fixing both before PR 2.3 starts keeps the parser working on a stable corpus.
- **Alternatives:** re-run the full crawl with a larger depth (hours of requests and more churn, so not chosen); accept the gaps (about 280 PDFs and the repository items would be missing from answers); fix churn only in PR 2.4 (kept as an option, since raw storage is cheap and cleaning is where text is compared).
- **Files:** none yet. The missing-link list and scan scripts are in the session scratchpad; the numbers are folded into `docs/evidence/first-crawl.md` (PLAN 2.2.5) when it is written.

### D-042 · PR 2.2 · by nthapa000
- **Decision (owner confirmed, 2026-12-21):** there is no public guide for installing the new college VPN. To get VPN instructions, students must email `support_network@iitj.ac.in`. The bot answers VPN setup questions with that contact and the VPN page (`iitj.ac.in/dia/en/vpn`) as the source, and does not describe any VPN client.
- **Evidence:** a search of 2,505 PDFs, 28,000+ HTML pages and 63 Word files found no "Palo Alto", "GlobalProtect" or `vpn.iitj`. The DIA VPN page says the firewall was replaced, tells users to uninstall FortiClient and email the network team. Its Windows and Linux/Mac guide links sit inside HTML comments, so they are hidden on the live page; the crawler correctly ignored them.
- **Not indexed:** the old FortiClient PDFs (`window-vpn-...pdf`, `linux-mac-vpn-...pdf`) still download but describe the replaced setup; they were not fetched.
- **Why:** an answer from the old guides would send students to the wrong client.
- **Revisit:** if the owner adds the new instructions as a manual document, or the site publishes them, index that and drop this fallback.
- **Files:** none.

### D-043 · PR 2.2 · by nthapa000
- **Decision (owner, 2026-12-22, from the PR 2.2 review):** the scheduled `full` plan stays capped at the crawler defaults (200 URLs per source, depth 2) until PR 2.6.7, when the worker runs in production. Until then a full crawl is a manual run of `scripts/crawl.py` with larger limits (`--max-urls 20000 --max-depth 5`), as in the first crawl. Coverage is checked with the link-closure scan and a gap fill by URL list, as in D-041.
- **Why:** the handler passes no larger limits, and a job times out after `HANDLER_TIMEOUT_SECONDS` (1800), which allows about 1,800 URLs at 1 request a second. A full crawl of about 15,000 URLs takes about 14 hours, too long for a scheduled job. Giving `full` its own caps and a resumable job needs a worker change and probably `config.py` (frozen), so it belongs with PR 2.6.
- **Alternatives:** give `full` larger caps and a longer timeout now (needs a `contract-change` PR and plan mode first; not chosen).
- **Affects:** the weekly `crawl-full` schedule in `vercel.json` only re-checks the first 200 URLs per source; changed or retired pages deeper in the site are not seen by the schedule until 2.6.7.
- **Files:** none.
- **Also fixed in this review round:** a non-ASCII `Authorization` header on `POST /internal/schedules/{plan}` now answers 401 with the error envelope instead of a 500 (`ingestion/scheduler/routes.py`, test added).

### D-044 · PR 2.3 · by nthapa000
- **Decision (owner, 2026-12-22):** PR 2.3 is built in two parts. **2.3a** (this branch): document tree and HTML parser (2.3.1), PyMuPDF helper pass (2.3.2), PyMuPDF fallback tree (2.3.3), text normalising and legacy Hindi fonts (2.3.9), a handler for the `parse` stage, and the parse report (2.3.10). Then a `contract-change` PR for the OCR choice (2.3.4), then **2.3b**: import of layout-OCR output (2.3.5), bulk GPU script (2.3.6), MinerU API client (2.3.7), number cross-check (2.3.8).
- **Why:** 2.3a needs no OCR service, token or ssh job, so it can be finished, tested and run over the whole corpus now. The OCR parts need a contract change (DESIGN §5, §12, §20, `.env.example`), your MinerU token and a manual GPU run, which would keep one branch open for weeks. The 33,754 queued `parse` jobs also need a handler, or `make worker` fails them.
- **Alternatives:** one PR with all 10 sub-tasks, in PLAN order (not chosen: long-lived branch, contract-change mixed with feature code).
- **Files:** `docs/PLAN.md` (split note in PR 2.3).

### D-045 · PR 2.3 · by nthapa000
- **Decision (a `contract-change` commit, frozen files):** (1) Add `pymupdf<2` and `selectolax` to `backend/pyproject.toml` and `uv.lock`. (2) Add one blob key to DESIGN §9.4: `parsed/{sha256}.{method}.json`, the document tree of one file. (3) The tree stores **bbox as page fractions** `[x0, y0, x1, y1]` from 0 to 1, so PyMuPDF (points) and MinerU (0 to 1000) agree; DESIGN §9.1 `bbox float[4]` is unchanged. (4) No `trafilatura`: removing site boilerplate is PR 2.4.1 (line fingerprints); the HTML parser keeps the page body minus `nav`, `header`, `footer`, `script`, `style` and hidden elements.
- **Why `pymupdf<2`:** version 2.3 of `pymupdf` pulls in `pymupdf-layout`, `pymupdf4llm`, `onnxruntime`, `numpy` and `networkx` (about 100 MB more, and a machine-learning runtime we do not want in the API bundle). The 1.28 line is the plain PDF engine we need, and `uv tree` shows no extras. **Licence note:** PyMuPDF is AGPL-3.0 (or a commercial licence). The repository is the product's source, so this is acceptable for now; revisit before any closed-source launch.
- **Alternatives:** `pdfplumber` or `pypdf` (weaker tables and no font or bbox detail; not in DESIGN §5); `beautifulsoup4` instead of `selectolax` (slower on 28,000 pages; both are in DESIGN §5).
- **Files:** `backend/pyproject.toml`, `backend/uv.lock`, `docs/DESIGN.md` §9.4.

### D-046 · PR 2.3a · by nthapa000
- **Decision:** the `parse` stage routes by file type. HTML goes to the DOM parser (method `html`, quality 1.0 when it has blocks). A PDF with a text layer goes to the PyMuPDF tree (method `pymupdf`, quality at most 0.7). A scan, a Word file, an error or login page, an empty page and a damaged PDF end as `needs_review` with a reason (`scan_waits_for_ocr`, `waits_for_layout_ocr`, `error_page`, `empty_page`, `unreadable_pdf`) and no tree. Every tree is normalised first (hyphenated line ends, glued ordinals such as `30thOctober`, spaces, language per block). The tree is stored at `parsed/{sha256}.{method}.json`; `document_versions` gets `parse_method`, `parse_quality`, `pages` and `stage_status.parse` (the crawl entry is kept).
- **Why:** low-quality or missing text is flagged, never silently indexed (deck p37). The 0.7 cap keeps PyMuPDF trees below the OCR results that PR 2.3b adds. A damaged file is a result, not a retry, so it ends `needs_review`; only a missing version raises and is retried by the queue.
- **Not done here:** the handler does not enqueue `clean` (PR 2.4).
- **Also found in the full run:** reading raw files was the slow part (first open of each file, about 0.1 s, probably Windows Defender), so the run used 6 parallel drain processes. Parallel writers exposed a Windows race in `put_parsed` (one file reached by two URLs, same key, `PermissionError`); fixed with a private temporary name per write and a stress test (`test_many_writers_of_the_same_parsed_key_never_collide`). Reason `mostly_scanned` was added by D-048.
- **Files:** `ingestion/parser/handler.py`, `ingestion/jobs/worker.py` (registers `parse`), `ingestion/objectstore.py` (accepts `parsed/` keys, `put_parsed`), `app/corpus/versions.py` and `public.py` (`get_version_file`, `record_parse`, `VersionFile`: new public functions, no existing signature changed), `scripts/parse_report.py`, `Makefile` (`parse-report`, frozen file, precedent D-033 and D-035).

### D-047 · PR 2.3a · by nthapa000
- **Decision:** old Hindi PDFs use Kruti Dev fonts, which draw Devanagari over Latin letter codes ("Hkkjrh;" is "भारतीय"). We convert them with our own small mapping table in `ingestion/parser/legacy_hindi.py`: per span, only when the span's font name contains "kruti", longest key first, then two fixes (the short `i` sign moves after its letter cluster, reph moves before it). ASCII digits stay as they are so numbers still match the source. Characters not in the table stay unchanged. Converted spans are counted in the tree flag `legacy_hindi_converted:N`. No new library, no model.
- **Why:** 193 stored PDFs (about 8%) use these fonts, mostly for headings and table labels. The table was built and checked on real strings from the corpus (the tests hold them), for example the institute name and "वार्षिक प्रतिवेदन". Checked on three real PDFs: the title line comes out correct.
- **Limits:** a few rare conjunct keys are not in the table; the bulk OCR pass of PR 2.3b replaces these text-layer results for scans and can be compared against them.
- **Alternatives:** an LLM to repair gibberish (rejected: must be exact, AGENTS §3c); a Kruti Dev library (not in DESIGN §5).
- **Files:** `ingestion/parser/legacy_hindi.py`, `ingestion/parser/pdf_helper.py`, `ingestion/parser/pdf_tree.py`.

### D-048 · PR 2.3a · by nthapa000
- **Finding (parse report review):** 79 of 3,038 PyMuPDF trees were mostly scanned (quality under 0.5, worst 0.02: 1 text page out of 38). They were marked `done`, but most of their pages were missing from the tree.
- **Decision:** a PDF whose quality is at or below a floor of 0.35 (half or fewer of its pages have text, 0.7 x 0.5) ends `needs_review` with reason `mostly_scanned`, so it waits for MinerU like the pure scans. The floor itself counts: a 2-page PDF with one scanned page loses half its content. The floor is the constant `PDF_QUALITY_FLOOR` in `ingestion/parser/handler.py`, not in `config.py`, because `config.py` is frozen (same approach as the 0.7 cap in `pdf_tree.py`).
- **Result:** re-ran the handler on the stored versions: 57 moved from `done` to `needs_review` (2,981 pymupdf trees remain; the lowest quality left is 0.37). The old tree files stay in `parsed/` and are not used. The MinerU zip is unchanged: it was built from the manifest, not from parse status.
- **Alternative not taken:** leave them `done` and let chunking skip low quality (PR 2.5). It would hide the problem in a later stage.
- **Tests:** `test_a_mostly_scanned_pdf_waits_for_ocr_instead_of_losing_pages`, `test_a_pdf_with_half_its_pages_scanned_waits_for_ocr`, `test_a_mostly_text_pdf_with_one_scanned_page_is_still_parsed`.

### D-049 · PR 2.3a · by nthapa000
- **MinerU pilot (server agent, 8 files, MinerU 3.4.5, pipeline backend, local only):** the runner command line matches 3.4.5; output per PDF is `_content_list.json`, `_content_list_v2.json`, `_middle.json`, `_model.json`, `.md`, `images/`, plus `_origin.pdf`, `_layout.pdf`, `_span.pdf` (we do not take the three PDFs back). Blocks carry `bbox` and `page_idx`; tables carry HTML. The default OCR language gives garbled Hindi ("हिए" for "लिए"); `-l devanagari` crashes until one old-format weights file is re-saved. About 40 s of startup per file makes the naive run 20 to 30 hours; a persistent server per GPU is tested first.
- **Licences:** MinerU is Apache-2.0 with extra terms (credit MinerU if offering an online service; a commercial licence only above 100 million monthly users or USD 20 million monthly revenue). The model weights (`PDF-Extract-Kit-1.0`) are AGPL-3.0 per the model card: fine for internal parsing; we use outputs only and do not serve the models. To confirm with a lawyer before any public launch.
- **Decisions given to the server agent:** re-save the one weights file after checking its sha256 (original kept); test Hindi and English with `-l devanagari`; test the persistent-server variant before the full run; no full run until the owner says go.
- **Files:** none in the repo; the bundle and runner are in `C:\Users\NTC\Desktop\AI\mineru_bundle\`.

### D-050 · PR 2.3a · by nthapa000
- **Decision (self-review of PR #9, two Should-fix findings fixed):** (1) white and tiny-font text inside a ruled PDF table cell is now removed, like everywhere else: `visible_cell_text` in `pdf_helper.py` rebuilds a cell from its visible spans when the cell holds a hidden one (AGENTS §3 rule 8). (2) The hyphen-join rule now needs a letter before the hyphen, so `Rs. 5000- only` and `Clause 6.3- shall apply` keep their numbers (AGENTS §3 rule 2); `regu- lations` still joins.
- **Why:** the first let hidden instructions reach a prompt through a table; the second could change an amount so it no longer matched a cited passage.
- **Data:** the stored trees were built with the old rules, so the parse handler was re-run on every version (idempotent, same keys). Counts by status did not need a new report row set; `docs/evidence/parse-report.md` was regenerated.
- **Tests:** `test_hidden_white_text_inside_a_table_cell_is_not_in_the_table`, `test_a_hyphen_after_a_number_is_kept_so_amounts_and_clauses_stay_exact`.
- **Left as nits (owner's rule: keep nits):** blocking CPU work in the async handler, nested lists and tables repeating text, white-on-colour text counted only in the flag, `header_rows=1` for every PDF table.

### D-051 · PR 2.3.4 · by nthapa000
- **Decision:** the 2.3.4 comparison is MinerU against our own PyMuPDF tree over all 2,505 stored PDFs, not five engines on about 15 files. The other candidates (Chandra OCR 2, PaddleOCR-VL, Qwen3-VL, Docling) are not run; the ADR keeps a short table of them from public information.
- **Why:** the owner already chose MinerU and ran it on every PDF on the college GPU; the open question is which tree to trust per kind of file, and 2,505 files answer that better than 15.
- **How:** read `mineru_out.zip` in place with `zipfile` (never extracted into the repo); compare numbers and dates, headings, tables and text per page, grouped by file kind (text layer, Kruti Dev, Hindi OCR, scan). The zips stay out of Git.
- **Next:** the tree-priority and number-check rules become D-052 after the owner has seen the report.

### D-052 · PR 2.3.4 · by nthapa000
- **Decision:** MinerU is the layout reader for PDFs (ADR 0004, Accepted). Which tree a PDF uses is decided by code: (1) text-layer PDF: the MinerU tree, checked block by block (2.3.8). Every number in a MinerU block must be in the PDF's own text of the same page (for a table joined over several pages: of the pages it covers). A block that fails, or that holds hidden text, is replaced by the exact PDF table or lines at the same place. Hindi blocks are never replaced, because the PDF text of Hindi is often broken: a Hindi block that fails is left out and counted. A block with no PDF text under it (an image) is kept and marked `ocr_only`. The other direction gives the quality: the share of the PDF's numbers that MinerU also read, where letterheads, footers and page numbers count as read; (2) Kruti Dev PDF (flag `legacy_hindi_converted`): the PyMuPDF tree with our converter; (3) scan or mostly scanned (quality at or below 0.35): the MinerU tree at lower confidence; (4) MinerU failed or blank page: the PyMuPDF tree, or `needs_review`.
- **Why:** `docs/evidence/ocr-comparison.md`: numbers agree in 1,040 of 1,632 English text-layer files; MinerU headings are cleaner on designed documents; its table cells and scan text are OCR so they need the check; its Kruti Dev text is gibberish; on scans it is the only source.
- **Changed after the review of PR #10 (2026-12-28):** the first text flagged a whole file for one bad number and checked one direction only. A trial on every tenth PDF (249 files) showed that replacing the block loses less and keeps every number exact. The "tables without a body" are the later pages of joined tables, not failures.
- **Alternatives:** PyMuPDF only; MinerU with no check; Tesseract; other OCR engines (not run, D-051); a hosted vision model.
- **Files:** `docs/adr/0004-layout-ocr-mineru.md`, DESIGN §5, §12, §20, `.env.example` (`MINERU_API_TOKEN`, name only), ARCHITECTURE, DEPLOYMENT, DATASET (Tesseract text replaced), ADR 0003 note, PLAN (embedding ADR is now 0005).
- **Affects:** 2.3.5 (import), 2.3.7 (API client; adds its daily page budget variable), 2.3.8 (checks), PR 2.5 (chunking reads the chosen tree). The licence risk (AGPL weights and PyMuPDF) is revisited before public launch. The owner adds `MINERU_API_TOKEN` to Vercel with `vercel env add`.

### D-053 · P11 plan · by nthapa000
- **Changed after the review of PR #11 (2026-12-28):** P11 starts after PR 8.3, so user deletion exists before student data is stored; the promise says what is kept (a masked deadline title and date); IT is also asked to trust the app, which is a smaller favour than owning it.
- **Decision:** add phase P11 "My Mail": a student can connect their own college mailbox (read-only, separate consent) and ask about it. Owner's choices: live search with no mail stored; official senders by default and the student can add more; the first release has mail questions and a "My deadlines" page. Left out for now: joined mail-and-rules answers, daily digest, attachments, sending mail.
- **Agent's choices, to confirm in ADR 0007:** a 1-hour token in an encrypted cookie and no refresh token; a Google project separate from sign-in; mail answers are not saved in history; pilot with up to 100 testers, then an "Internal" app owned by the institute.
- **Why:** it turns a general assistant into one that knows the student's own dates. Storing no mail keeps the harm small if our database leaks.
- **Alternatives:** copying and indexing mail (better search, but we would hold private mail and need the undecided vector store); the whole inbox (OTPs, bank and private mail); a public app from the start (Google verification and a yearly outside security assessment, because mail passes through our server).
- **Files:** `docs/PLAN.md` (P11), `docs/my-mail-feasibility.md`. DESIGN and AGENTS are unchanged: they still say personal data is out of scope until PR 11.1 changes them.
- **Affects:** nothing before P11. The order of work stays the same: PR 2.3.4, then 2.3b.

### D-054 · PR 2.3.4 · by nthapa000
- **Decision:** the agent commits, pushes, opens and merges PRs by itself. `git commit`, `git push`, `gh pr create` and `gh pr merge` leave the `ask` list in `.claude/settings.json`. A PR is merged only when CI is green and an independent review has no open Blocking or Should-fix finding.
- **Why:** the owner asked for it (2026-12-28) to move faster; the prompts stopped every commit.
- **Unchanged:** `vercel` deploy, env, promote, rollback and integration commands, posting reviews and creating issues still ask.
- **Affects:** AGENTS §0 rule 1 still describes the old default; this standing instruction from the owner is the exception to it.

### D-055 · PR 2.3b · by nthapa000 (agent's choices)
- **Decision:** the check of D-052 is stricter. A number counts as confirmed only when it is printed at the block's own place, as often as the block has it; "on the same page" is no longer enough. Dates, times and decimals must match as a whole, and letters inside a number ("5oo") fail.
- **Place of a block:** its box on every page it goes on to, plus lines that no other block covers and that have its words. MinerU gives a list the box of its first item only (553 of 769 lists in a sample of 500 files), so without this a long list shrank to one line. Captions are found by their words, because they carry the box of their table.
- **Joined tables:** split into the PDF's tables only when these hold at least 95% of the lines (the rest is kept as text); otherwise the table stays whole with the flag `continues_to_page:N`. A PDF table holds a line only when its cells have the words, because PyMuPDF sometimes takes a whole page for one table and reads only a part of it.
- **Merged cells:** counted once, by the `colspan` and `rowspan` of the OCR output. Two equal numbers side by side are otherwise two numbers: one can be a dash misread as 1.
- **Hidden text:** white text is hidden only when nothing contrasting is behind it; white letters on a coloured bar are kept (8% of a sample of 1,237 PDFs has them). Dark text is hidden when a box was drawn over it later (a poster still held its old deadline under a white box). Words that are also visible at the same place, such as a title with a shadow, are never treated as hidden.
- **Scans:** a page is a scan when a picture fills it and most of its text lies behind the picture or is not drawn; that text is the scanner's own guess, while a page number stamped on top is exact. It never confirms or replaces OCR text; where its numbers differ, the block gets `numbers_unconfirmed`. A scan keeps text that only the picture shows, because real office orders are stored this way.
- **Kruti Dev:** a PDF keeps the PyMuPDF tree only when at least 10% of its letters use the old font. In 145 of 158 files with such a font it is little more than the letterhead, and there MinerU is better.
- **Raw OCR output** is stored once as `ocr/{sha256}.{engine}.json` (DESIGN §9.4).
- **Why:** two independent reviews found wrong numbers confirmed by text elsewhere on the page or in the next cell, and content lost in joined paragraphs, lists, scans with a footer and page-wide tables.
- **Known limit:** about 1% of the PDF text lines are missing because MinerU never read them; the quality score sees this only when numbers are lost.
- **Files:** `backend/ingestion/parser/`, `backend/ingestion/objectstore.py`, `backend/scripts/import_mineru.py`, DESIGN §9.4 and §12, ADR 0004, PLAN 2.3.
- **Affects:** PR 2.3c (same checks for API output), PR 2.5 (reads `continues_to_page`, `ocr_only` and `numbers_unconfirmed`), PR 5.3 (an unconfirmed number should be shown with its source).

### D-056 · PR 2.3c · by nthapa000 (agent's choices)
- **Decision:** a new or changed PDF or Office file with no stored OCR output is sent to the hosted MinerU API at most once a day, as bytes, under a neutral name (`document.pdf`). The output is stored under the engine name `mineru-api-vlm` and goes through the same checks as the bulk run (D-055). An empty `MINERU_API_TOKEN` means the API is off.
- **Budget:** `MINERU_DAILY_PAGES` (default 1,000), counted in the new table `ocr_requests`. Workers that ask together take turns, so they can neither pass the budget nor send the same file twice. An Office file counts as 10 pages, because it does not say how many it has.
- **Retry:** the table keeps the API's id of each request, so a retry on the same day waits for that result instead of sending again (a second worker waits up to 2 minutes while the first is still sending, then reports `ocr_in_progress`). Pages of a file that could not be sent are given back.
- **Never sent:** Kruti Dev PDFs with their own text (our converter reads them; mostly scanned ones are sent), files that already have OCR output, and types other than PDF, Word and PowerPoint (spreadsheets wait in `needs_review`).
- **Stored only when usable:** the store never changes an output, so one that the importer cannot read becomes `ocr_failed` and is not stored.
- **When the API fails:** text PDFs keep the PyMuPDF tree, scans and Office files wait in `needs_review`; the reason is kept in the parse status (`ocr_token_rejected`, `ocr_over_quota`, `ocr_api_down`, `ocr_failed`, `ocr_file_refused`, `ocr_daily_budget_used`). Polling and downloading repeat through short outages for up to 900 s; sending is never repeated on its own, because the pages would count twice. After a problem of the API itself (down, token, quota) the worker leaves it alone for 1,800 s, so one outage does not hold every file for 15 minutes. The pause is kept in the memory of each worker. A lost answer to an upload counts as not sent, so in that rare case a later run can send the file again.
- **Also changed in the checks of D-055:** a block with a number but without a box, which the PDF text does not confirm, is left out (`dropped_number_mismatch`); nothing says it is in a picture. No stored tree has such a block.
- **Not checked yet:** the client was tested only against fake answers. MinerU's pages disagree about its limits and do not describe the result archive exactly, so the first real call needs the owner's OK and a look at the result.
- **Alternatives:** the MinerU Python package (a new dependency for four HTTP calls); sending the public URL instead of the bytes (the page can change between our crawl and their download).
- **Files:** `backend/ingestion/parser/mineru_api.py`, `ocr_requests.py`, `ocr_source.py`, `ocr_checks.py`, `handler.py`, migration `0004_ocr_requests`, `backend/app/config.py`, `.env.example`, DESIGN §9.1, §13, §20, AGENTS §2, DEPLOYMENT.
- **Affects:** migration `0004` must run on Neon before the worker of PR 2.6.7 parses there; the owner adds `MINERU_API_TOKEN` to Vercel then.

### D-057 · PR 2.4 · by nthapa000 (agent's choices, approved with the plan on 2026-12-29)
- **Decision:** PR 2.4 is built as three PRs: **2.4a** clean and copies, **2.4b** personal data, **2.4c** labels and versions. Decisions move from `STATUS.md` to this file. The owner wants the plan carried out without approval stops; every deviation is written here.
- **Why:** three small reviews find more than one large one, and the cohort rules (2.4c) deserve their own.

### D-058 · PR 2.4 · by nthapa000 (approved with the plan)
- **Decision:** which batch a regulation, amendment, fee structure or calendar is for comes only from a hand-checked file, `data/sources/rule_register.yaml`, with a quote and link per row. No model and no guess from the text. A new rule document without a row waits for review.
- **Evidence:** the "July 2020 regulations" of the deck example do not exist: the website's 2019, 2020 and 2021 links open the same file, "enrolled from July 2019 onwards". Only 7 of 12 regulation texts state a range on page 1, and hardly any title does. The 2022 file is for postgraduates, but its first page does not say so. Neither file names MBA or MDes, so these programmes, BS and PG Diploma get "no regulation known, ask the Office of Academics".
- **Also:** the branch-change rule on the official web page (CGPA 8.5 for 2025-26 admissions, ended from AY 2026-27) is newer than the 2019 PDF (8.0) and gets its own row.
- **Alternatives:** patterns on titles and first pages (right for 7 of 15 documents); a small model (AGENTS §3c does not let it decide cohorts).

### D-059 · PR 2.4 · by nthapa000 (approved with the plan)
- **Decision:** two documents are merged only when their cleaned text is exactly the same. MinHash at 0.9 is dropped from the pipeline.
- **Evidence:** 103 pairs of files are at 0.9 or higher, and 88 of them differ in a number: tenders of two years, posts, "provisional" against "final" lists. The PhD regulations of 2013 and 2014 are at 0.95. Exact text already finds every re-uploaded file.
- **Also:** Hindi pages are linked to their English page and not indexed when that page has text, because 320 of 2,213 carry other numbers (the Hindi fee page stops at AY 2025-26).

### D-060 · PR 2.4 · by nthapa000 (approved with the plan)
- **Decision:** the small-model step for labels (2.4.4) is postponed until the accuracy check on 50 documents shows a need.
- **Evidence:** plain rules label 92 to 96% of the PDFs in samples correctly; what is left is mostly lab and project pages, never a student rule.

### D-061 · PR 2.4a · by the agent
- **Decision:** four simpler parts than the plan of PR 2.4 described.
  1. No counting of repeated lines per host. The parser drops the two site menus by their id and class, and a short list of patterns drops the date and visitor-counter lines.
  2. No second copy of cleaned files. Cleaning is quick and gives the same result each time, so chunking (PR 2.5) cleans the stored tree again.
  3. Which versions are indexed is one query over stored facts (`text_sha256`, `skip_reason`, `status`, the address keys), not stored links between copies. When the indexed copy is retired, the next copy takes over by itself.
  4. The Hindi link is `documents.translation_key`, the address key of the English page.
- **Why:** once the menus and the excluded hosts are gone, only a handful of lines still repeat, and a counting rule also deleted real event text in the study.
- **Also:** files with under 200 characters of text are never merged, because two posters can share their few readable words. When the site puts an older file back, the crawler queues a clean job so that it becomes the current version again.

### D-062 · PR 2.4a · by the agent (after the review and an audit of the real documents)
- **Intranet:** 65 curricula and 7 other files that open without a login are indexed: the Office of Academics folder (Circular 66 replaces the yearly PhD meeting, and no public page has its text), the hall booking rules, two holiday changes and the password guide. Staff orders stay out. The software guides stay out too, because they show internal server addresses. The approved plan named only curricula and academic circulars; the last four files are an addition. Their links may open on campus only.
- **Which copy is cited:** the newest upload on `iitj.ac.in`, then the plainest address. The 2019 regulations are stored at nine addresses and were cited as `bioreg`.
- **A file that returns:** two 404s retire a document, and the same file coming back makes it current again. A document retired by hand stays retired (AGENTS §3 rule 5).
- **Web tables:** a cell merged over rows is copied into each row it covers. A cell merged over columns is copied only in the first two rows, because a long note over a whole table would be repeated up to 12 times.
- **Also left out:** the A to Z list, filtered copies of the library's database list, menus of the thesis repository, two companies' terms pages, children's stories that cannot be read, and pages with only sample text or "click here".
- **Known and left as they are:** text in closed tabs of three pages, tab labels that are buttons (nine pages), quotes and dashes in two old curricula, pages that only show an embedded sheet (doctors' schedule, phone book), and 12 Hindi reports that are indexed next to their English file.

### D-063 · PR 2.4b · by the agent (choices 6 and 7 of the approved plan, with details found in the documents)
- **Decision:** one function, `tree_for_index`, gives the text of a document that may be cut into chunks, indexed or sent to a model. PR 2.5 must read documents only through it. It is computed again on each read, like the cleaning (D-061), so nothing extra is stored.
- **Lists of persons:** a table whose header names a roll or application number, a student, a candidate or an applicant (also in Hindi, or with spaces lost by OCR) keeps the header and gets one line that points to the official document. A row that only says "no candidate found" stays. A table without such a header is a list when about half of its rows hold such a number, and a paragraph when it holds three. Any other table loses only the rows with a number, so the other decisions in Senate minutes stay.
- **Names:** a name beside a roll number is hidden with it. Names without a number stay, for example in the lists of thesis defences, which the institute publishes itself, and in some Senate minutes.
- **`mask()` changed (frozen file):** published `iitj.ac.in` addresses stay by default, except student addresses; application numbers and older roll numbers are new. ISBNs that start with 978 or 979 are no phone numbers any more. Twelve digits that start like a year count as Aadhaar only after the word Aadhaar or UID, because 163 of 204 hits were year columns of tables. The allow-list test now uses a Gmail address, because an institute address no longer needs the list. `shared.public` also exports `ROLL_SHAPE`, so that the shape is written once.
- **Pages that keep their mobile numbers:** the counselling team and the empanelled hospitals, known by their addresses, so that no number is written in this public repo. The hospitals are an addition to the plan, for safety. The model gateway masks passages again, so PR 5.1 must show these numbers from code (the office card), not through the model.
- **Slow patterns:** every repeat in a pattern has a limit, and a test feeds it texts of 20,000 characters. The first version needed 15 seconds for one crafted line, which would stop the worker.
- **Copies are compared before scrubbing.** Two shortlists with the same header would look the same afterwards and be merged, and the link would open the wrong list.
- **Topics:** tenders stay only when their file name or first lines say mess, canteen, transport, bus, cab or vehicle. **This differs from D-038, which also names hostel tenders:** the ones we hold are for UPS units, fans and furniture. Tenders for shops and food stalls are out too, because a tender does not say what is open today. Salary lists are known by their first lines or their file name.
- **Left out by address:** student directory pages, one report with about 1,000 beneficiaries and their castes, two lists of former students, one set of minutes that is mostly about single students, and the Hindi annual reports of 2012 to 2018. Those list whole batches by name in an old font that cannot be read well, and the English report of the same year is indexed (the rule of D-059 for Hindi pages).
- **`title_patterns` removed** from `exclusions.yaml`: no code read them, and "advertisement for" and "quotation" would have dropped admission advertisements and the bank notices that D-038 keeps.
- **Known and left:** mobile numbers of programme help lines are hidden like private ones, because no rule tells them apart (the page itself is linked). A staff address like `name.12@iitj.ac.in` is taken for a student's. About 30 other numbers (ORCID, web addresses) are masked as Aadhaar. A few name lists without any number stay (incoming exchange students, one batch list, the class of 2020). Some lab pages lose their student topics with the names.

### D-064 · PR 2.4c · by the agent (simpler than the approved plan, after looking at all documents)
- **Decision:** three parts of the plan are not built, because the documents do not need them.
  1. No detector for "in supersession of". In the 3,845 indexed documents, three texts name the number of the order they replace, and we hold none of the three; the others say "all previous orders". One research office order changes a part of another that we hold; both stay, as planned.
  2. No `version_links` rows. Which rules a student follows needs only `applies_to` and `effective_from`. The table stays for later.
  3. No `documents.linked_from`. The page that links to a file mattered for 9 of 12 regulations, which are in the register now, and for about 29 curricula, which the file name or the folder tells as well.
- **One draft left out by address:** `BTech_Old_REV_09092014.pdf` was replaced by `BTech_Old_REV_13122014.pdf`. An exclusion does that without a new status.
- **The page `office-of-academics/en/academic-regulations` is not indexed.** It is a web copy of the 2019 regulations that does not say for whom. The PDF and the page about branch change are in the register. Its table with the links per batch is lost with it; the register holds the same facts.
- **Alternatives:** build them as planned (more code and one more column, with no answer that changes).

### D-065 · PR 2.4c · by the agent
- **Decision:** `resolve_rules` takes the regulation that names the programme with the latest `enrolled_from` not after the joining month. The amendments are those whose cohort fits, split by `effective_from` into "in force" and "upcoming". Changed by D-067: it reads the register, not only the indexed documents.
- **Quote check:** a register row holds words of its document. When a web page changes and the words are gone, the page is kept out with `needs_review` and a warning, instead of being shown to the old batch.
- **A regulation or amendment without a row** gets `needs_review` too. This is found by its title, so a new circular of the Office of Academics that changes a rule without saying "amendment" is indexed as a circular for everyone (authority 1). Someone has to add it to the register to limit it to a batch or give it a start date.
- **Branch change:** one row, for B.Tech. and B.S. students from July 2025, with "discontinued from Academic Year 2026-27" in its title. The page holds both rules, so two rows would split one page.
- **M.S. by Research and the joint programmes in Medical Technologies** are labelled `policy` for the program `Other`. They are searchable, but nobody gets them as their regulation. The program list of DESIGN §7.2 has no value for them.
- **Fees and most calendars are not in the register:** plain rules label them, and their rows say who they are for. Only the calendars of executive, B.S., PG Certificate, PG Diploma and MBA-Tech students have a row (seven).
- **Circular 66** starts on 4 January 2027, the first day of classes of Semester II in the academic calendar; the circular itself says only "Semester II".

### D-066 · PR 2.4c · by the agent
- **Decision:** labels come from ordered patterns on the address, the title and the first lines, never on the whole text. The first match wins.
- **Published date:** only from the letterhead of a file. The upload month is no longer stored, and migration 0006 removes the old values: 46% of them were over a year late. The address still holds the month, and the choice between copies reads it there. Dates that OCR broke ("1.6.January") stay empty.
- **`closes_on`:** only for a notice with exactly one deadline. "On or before" and "valid till" are not read, because they are mostly about something else. It is a fact for the answer, and never hides a document.
- **Titles:** the subject line, else a file name that says something, else the first lines. A web page gets its own title and its office. Titles are masked like the text (D-063). When the text hides the name of a student, the title does not come from the file name, because that can show it.
- **Calls for applications come before brochures:** a brochure that invites applications is a notice, so its deadline is stored.
- **Office pages:** the dual degree programmes, the wellbeing committee (`/iswc/`) and the anti sexual harassment policy count as offices. So does `/schools/` (School of Management, with the MBA fees), although DESIGN §7.3 gives schools authority 3; its research group `/schools/en/tfp` does not.
- **Known and left:** guides and handbooks on the main site count as policies (authority 1), also those of a lab or a ministry. Some event days on posters are read as the published date (about 9 files, no rule or fee among them). Hindi month names are not read. Titles of some old Board minutes hold letters of an old Hindi font. A few posters and exchange programmes are `dept_page`.

### D-067 · PR 2.4c · by the agent (after the first review)
- **Problem:** `resolve_rules` looked only at documents in the index. When the right regulation was retired, waited for review or was never stored, it returned the one of an older batch (an MTech student of 2025 got the 2019 rules). That is a wrong answer that looks right.
- **Decision:** a small table `rules` (migration 0007) holds the regulations and amendments of the register, and `make sources` replaces its rows. `resolve_rules` chooses from this table and then looks for the document in the index. Without a document the rule comes back with `version_id` null: name it, never answer from an older one. An empty table is an error, so "no regulation for you" never means "nobody loaded the register".
- **A Hindi copy of a page in the register always waits for review,** by its address. Before, it became a rule for everyone when its English page was kept out. Its text cannot decide this: the real Hindi page holds the rule in English as well, and it can be older than the English page.
- **A new upload of an amendment or calendar waits for review:** a file with the quotes of such a row and another hash. Regulations are caught by their title already.
- **The register refuses a `mode` on a regulation or amendment,** because `resolve_rules` does not know one. A row can hold several quotes, and all must be in the text; the branch change page needs both of its rules.
- **After a change in the register** run `make sources` and clean the documents again. Nothing does this by itself yet; PR 2.6 builds the reindex command.
- **Alternatives:** read the YAML file at run time (the API would need the data folder, and the join would run in Python); keep the lookup on the index and add a warning (the wrong answer would stay).

### D-068 · PR 2.5 · by the agent (how a document is cut)
- **Sections:** in web pages the heading levels are real. In files the OCR gives almost every heading the same level, so the clause number gives the depth ("6.3" lies under "6"). A heading with no text under it is written above the next text, so no heading line is lost. A course card table starts a part of its own.
- **Dropped on purpose:** a block that lists many clause numbers close together (a list of contents) and, in files, a "Copy to" or "Distribution:" list up to the end of its page. The first version also skipped the whole page after a "Contents" heading; the review showed that course curricula use that word for the syllabus (only about 16 of 782 such headings start a real list), so that rule is gone. A short contents list may now stay in as noise.
- **One chunk for a short document:** up to 450 tokens. A page of questions and answers is cut between the questions, also when they sit in a layout table.
- **"Merge below 80" is narrower than planned:** a numbered clause stays alone however short it is, so that a citation names one clause. Only unnumbered pieces of the same part, and the rest of a split, are packed.
- **Cost:** 1,275 of 38,000 chunks have fewer than 30 tokens: short clauses, names, captions and a few page headers that the OCR took for headings. 21 chunks are above 500 tokens (the largest 696), where a short rest was added to the piece before it.
- **Alternatives:** fixed windows with overlap (cuts clauses in half); merging every small piece (mixes clauses).

### D-069 · PR 2.5 · by the agent (tables)
- **Decision:** a table is cut between rows and every piece repeats its header rows. In a table of values every column keeps its place, so an empty cell stays empty between its bars and a value is never read under the wrong header. Long copies that the parser makes of merged cells are written once; equal short values, such as two equal fees, stay. Two equal rows are both kept (curricula list two "Programme Elective" rows); only a repeated label or long note counts as a copy. A box around running text, or a course card, is read as text. A later piece of a cut table repeats the header and the name of its group of rows ("Semester II"); a first row that starts with a serial number or is very long is no header.
- **Course cards** are recognised in the layouts found in the files; one without a title row ends the course before it, so its text is not filed under another course.
- **Rows of their own only for fee tables,** not for every table as PLAN 2.5.2 could be read: the files hold 113,000 table rows, and lists of courses or projects gain nothing from one chunk each.
- **Known limit:** a table that runs onto the next page is not joined, so its later part has no header when the parser gave none.

### D-070 · PR 2.5 · by the agent (context header and parents)
- **Context header:** a template only: title, the students it is for, month of publication and the path of headings. The optional sentence from a small model (PLAN 2.5.4, DESIGN §12) is not built: there is no key, and nothing yet shows that it is needed. Ablation E5 decides.
- **Parents:** `parent_id` is the id of the first chunk of a run of chunks under the same heading with at most 1,200 tokens together. A fee row has its table (or the one-chunk page) as parent and no neighbours.

### D-071 · PR 2.5 · by the agent (which versions have chunks)
- **Decision:** only a version that belongs in the index is cut; the chunk job of any other version removes its chunks. The clean stage queues a chunk job for every version.
- **Known limits, both for PR 2.6.4:** (1) when a newer copy takes the place of an older one, the older one keeps its chunks, so the index must only take chunks of `indexable_versions`. (2) The other way round, a copy that becomes the chosen one later (the first one changed or was retired, or a Hindi page lost its English page) has no chunks yet: the index stage must queue a chunk job for every indexable version without chunks. Cutting every usable version instead would store six times as much.

### D-072 · PR 2.6 · by the owner's rule, applied by the agent (where the index lives)
- **Decision:** the search index is in Postgres with pgvector (ADR 0005), not in Qdrant. The owner said: pgvector if the index fits Neon's storage. It does: about 440 MB of 1,024 MB, 750 MB during a rebuild (`docs/evidence/index-sizing-and-providers.md`). Qdrant's free cluster needs a card.
- **What changes (contract change):** tables `index_versions`, `index_points` and `audit_log` (migration 0008); `QDRANT_*` settings and the `/readyz` Qdrant check are gone, with their readiness tests; the local and CI database image is `pgvector/pgvector:pg16-trixie` (same Debian release as before, so the data volume fits); `retrieval` owns the index and ingestion writes it through `retrieval.public`.
- **Also:** the tokenizer and the sparse vectors live in `app/retrieval`, not in `ingestion/indexing`: a question and a passage must be cut into the same tokens.

### D-073 · PR 2.6a · by the agent (how the index follows the corpus)
- **Decision:** the chunk job queues an `index` job. It embeds only chunks whose text is new (a sha1 of the embedded text is kept on the point), updates the facts of the others and removes points of vanished chunks. `chunks.index_version` marks what the live build has. The queue drops a second job while one is running for the same version, and a copy can become the chosen one without any job, so an idle worker compares corpus and index at start and hourly, queues what is missing and removes what left.
- **Kill switch race:** the index job asks again after writing whether the version still belongs; if not, it removes its points. Retiring saves the status before it empties the index, so one of the two always sees the other.
- **Rebuild:** `make reindex` fills a second build while the live one answers and swaps only if nothing searchable is missing; `rollback=1` goes back. Before there is any index, the first build is filled directly. A rollback forgets all marks, so the next check compares every chunk again. A rebuild with the same model copies the stored vectors and asks the embedding service only for new text: on a free daily quota, the first load takes two days and must not be paid twice.

### D-074 · PR 2.6a · by the agent (keyword search)
- **Decision:** BM25 weights in a `sparsevec`, tokens hashed to 10^9 dimensions, IDF counted at query time with a GIN index on the term ids. Average passage length is fixed at 165 words. Degree names in any spelling are one token (`M. Tech.`, `M-Tech`, `MTech`); Hindi words keep their vowel signs; numbers keep their parts and lose thousands commas. No stop words and no stemming ("fee" does not find "fees" by keywords; the dense side covers it; PR 4.1 measures).
- **Where:** `app/retrieval/sparse.py`, because a question and a passage must be cut alike.
- **Tests changed:** "embeddings are not supported with this provider yet" became the same test for rerank, since embeddings are now supported.

### D-075 · PR 2.6a · by the agent (retire and pin)
- **Decision:** `make retire` retires all versions of the document and every stored copy of their text, writes `retire_overrides` and `audit_log`, then removes the points from every build. There is no un-retire command: rows are kept, so a mistake is repaired by hand. A later upload of new content at the same address is a new version and is indexed again.
- **Pin:** only recorded; retrieval starts to read pins in PR 4.1.

### D-076 · PR 2.6 · by the agent (two pull requests)
- **Decision:** 2.6a is the index (2.6.1 to 2.6.6), 2.6b the worker in production (2.6.7). 2.6b waits for the owner's Blob store and tokens; the index does not.

### D-077 · PR 2.6a · by the agent (fixes from the fresh-eyes review)
- **Retired stays retired:** the choice of what to index leaves out every text a retired document had at the time, whatever bytes or address it comes back with, and the Hindi copy of a retired English page. Corrected text of the same page is indexed as before.
- **Index follows the corpus:** the hourly check also queues versions that have chunks but no points in the live build. After a swap, as after a rollback, all marks are forgotten, so every version is compared again (stored vectors are copied).
- **Outages:** the worker waits 60 seconds after a model service did not answer, and a job that died is queued again only after 6 hours.
- **Fake vectors:** `make reindex` refuses to replace a real index when the model is the fake one, which is what a shell without the `EMBED_*` settings has.
- **Tests changed:** after a swap the chunk marks are now empty, not moved to the new build.

### D-078 · PR 2.6a · by the agent (fixes from the review of search and database)
- **Room:** a new rebuild deletes older builds first, because one build is about 230 MB and Neon's free project holds 1 GB (checked on Neon's pricing page, updated 2026-12-23). A check that finds no new facts rewrites no row.
- **One model per index:** meaning search and rollback refuse a build made with another embedding model than the configured one.
- **Keyword search:** the small words of a question (English, Hinglish, Hindi) are not searched; passages keep them, so no rebuild is needed to change the list. A doubled Hindi vowel sign is read once and other dashes as "-".
- **Left as nits:** a comma list of numbers ("5,10,15") can be read as one number.

### D-079 · PR 3.1 · by the agent (how the golden drafts are made)
- **Decision:** the drafts are written by the coding agent, which reads the stored documents, because there is no chat provider yet. So `prompts/golden/draft.v1.md` (PLAN 3.1.3) is not written now; it comes with the first chat provider, if more drafts are needed. Every draft stays `draft` until the owner checks it with `make label`.
- **Checks on every case:** the quote must be in a chunk of a version that search holds; an answered case needs a quote and `must_contain`; the files may hold no personal data, and `test_golden_files.py` runs these checks in CI.
- **Contract change:** `evals` is a new root package for import-linter and uses other modules only through `public.py`; `corpus.public` also exports `Program`, `Mode` and `version_statuses`; new make targets `golden-check` and `label`.

### D-080 · PR 3.2 · by the agent (the eval harness)
- **What runs:** `make eval s=retrieval` scores meaning search (the dense baseline) or, with `search=sparse`, keyword search, over the verified cases of a split that have a gold passage. `drafts=1` also takes unchecked cases, to try the harness; such a run is marked and cannot become a baseline. The test split needs `--allow-test`.
- **Baselines:** one file per search and split. A case passes when recall@10 is 1.
- **Gate:** recall@10 at least 0.90 and no drop over 2 points, in `gates.yaml`, report only until PR 4.2.
- **Left open:** 3.2.5 (the first real baseline, and refusing to swap in a worse index) waits for an embedding account and for checked cases.

### D-081 · PR 3.2 · by the agent (after the review)
- **A needed passage is one gold quote.** Any chunk that holds it counts, so two copies count once. Before, each copy counted as a passage of its own.
- **A quote no chunk holds is a miss,** not a skipped case: otherwise a worse chunking could raise the score. Cases of replaced or retired documents still leave the run.
- **Baselines compare the cases both runs have.** No change is reported (and no drop gate) when the embedding or the use of drafts differs; another index is pointed out.
- **A run cannot become the baseline** with drafts, fake embeddings or an unresolved quote.
- **Changed test inputs:** the metric and run tests now pass one set of chunks per passage; the expected values are the same.

### D-082 · PR 4.1 · by the agent (hybrid search)
- **The search resolves the rules itself:** for a known programme and joining month, only the regulation and amendments of `resolve_rules` may pass. No caller can leave this out. The result carries the rules, so an answer can name one that has no document and mark one not yet in force (after the review).
- **No "generic only" retry** (PLAN 4.1.3): a document for everyone already passes every student's filter, so a second, narrower search could never find more. No result means NOT_FOUND.
- **Boosts:** authority 1 adds 0.002 and a notice of the last 90 days adds 0.001, about 8 and 4 places near the top. Measured on keyword results (`docs/evidence/ablation-retrieval.md`); check again with verified cases and real embeddings.
- **Embedding down:** the search answers from keywords alone and says so (`degraded`); an eval stops instead of reporting that as hybrid.
- **Eval default** is now hybrid with the cohort filters on, as students get it; `search=dense` or `sparse` and `filters=off` measure the parts. A run without filters cannot become a baseline.
- **Rules lookup:** `resolve_rules` chooses the indexed copy among the rules' own texts only, not all 33,754 versions.

### D-083 · PR 4.2 · by the agent (reranking)
- **Two adapters:** `cloudflare` (Workers AI, `@cf/baai/bge-reranker-base`, same account as the embeddings, no card) and `jina`. Both give one score per passage; no retry, 3 s timeout, then the fused order.
- **Not confirmed yet:** Cloudflare's pages do not show how the REST reply is wrapped, and Jina's show no reply at all. Both readers are tested against made-up replies; the first real call (only with the owner's OK) confirms them.
- **Scores are passed on as the vendor gives them,** so `RERANK_MIN_SCORE` must be set per vendor by experiment E3 before a real reranker answers students.
- **The minimum applies to the best passage only** (DESIGN F2): once one passage is good, the next five come along. At most two per document.
- **A content gap is logged without the question:** only how many candidates there were and the best score. The report (PR 9.2) reads the questions from the message log.
- **Changed test:** the message for `RERANK_PROVIDER=openai_compat` now names the two providers.

### D-084 · PR 5.1 · by the agent (understanding and memory)
- **The cohort comes from the student's words, read by code.** A programme or joining year in the message overrides the profile; one the rewrite repeats counts only if the student typed it earlier. The model's `filters` and `cohort_override` are not used.
- **No model call** for a greeting, for a question about the student's own records, or for a clear first English question from a student whose batch is known.
- **The model may only ask** that the cohort is needed; the clarifying question and its answers are built by code, in English for now.
- **A turn is one question with its answer.** The summary is renewed every fourth turn and is dropped when a question shares no word with the chat so far (`Understood.new_topic`).
- **Reload from Postgres waits** for the message log (PR 5.2.5): the conversation tables do not exist yet.
- **For PR 5.2:** memory is keyed by the conversation id alone, so the chat must only accept ids the server issued, long enough not to be guessed. `Understood.standalone` is not masked when no model ran, so the chat masks it before storing.
- **After the review:** "personal" needs a question about the student's own value and no sign of a rule or procedure, because a personal question is never searched. "regular" and "executive" count only next to a word such as programme or M.Tech. A joining year counts only after "joined", "batch" or similar, and a range such as 2022-2026 means the first year. The clarify answers are January and July of the last four years that have come; an earlier date is typed.
- **The model is asked for four fields only.** The deck's `filters`, `cohort_override` and `keywords` were unused, and a wrong shape in one of them threw away a good rewrite.
- **Test changes:** "mera result kab aayega" is now a rule question (it asks when), "can a BTech student take MTech courses" now records the programme BTech, and the clarify test expects the new options.

### D-085 · PR 5.1.5 · by the agent (multi-turn golden drafts)
- **20 follow-up cases are drafts**, written from the indexed documents; they count only after the owner checks them (`make label`).
- **The retrieval suite skips cases with earlier turns.** It searches the typed question only, so a follow-up would always score low. The answer suite (PR 5.4) runs them through the rewrite.

### D-086 · PR 5.2a · by the agent (answers end to end)
- **PR 5.2 is split:** 5.2a is the prompt, the orchestrator and the citations (5.2.1 to 5.2.3); 5.2b the fallback provider, budgets and message log (5.2.4, 5.2.5). The answer eval suite moves to PR 5.4.
- **The answer is complete before any of it is sent** (check, then stream the words). DESIGN 8.2 says a withheld answer streams nothing risky, which token-by-token output from the model cannot keep. The first word now waits for the whole reply; PR 7.2 measures it.
- **Shown only with a real citation.** No `[n]`, or a number that names no passage, gives `could_not_verify` with the sources. The number and date check is PR 5.3, so `verified` stays false.
- **No model is a 200 with the sources**, not a 503. A database that was never loaded (no tables or no rules) answers `not_found`; one that cannot be reached is a 503.
- **The request may carry the cohort** (`cohort?`), so that a tapped clarify answer and guests work before sign-in (6.1).
- **Only conversation ids of the server's own shape are kept**, so nobody can use a short one that another student might also use.
- **The office contacts moved** to `backend/app/generation/contacts.yaml`: `data/` is not deployed.
- **The web app lists the sources** under an answer already (ahead of 6.2), or the citations would point at nothing.
- **Test changes:** the tests of the stub stream are replaced by tests of the real flow.
- **After the review:** a table row is always in its passage, and a table is sent once per question. The language of the message wins over the one the web app sends, which only settles an English question. Time limits: 5 s to reach the database (a sleeping Neon one has to wake) and 12 s for search and rerank together. No statement timeout as a startup option, because pooled Neon connections refuse those.

### D-087 · PR 5.2b · by the agent (fallback, breaker, budget)
- **`LLM_FALLBACK_PROVIDER=fake` means no fallback**, so a real setup can never answer from the test stand-in.
- **The breaker needs at least 4 calls** in the window before it opens; one failed call of one is not a 50% failure rate. It lives in each instance's memory and guards chat calls only: embedding and rerank already have short time limits and fall back to keyword and fused order.
- **Changed in review:** one breaker per role and model, because a wrong small-model name was stopping the healthy answer model. It also opens after 5 failures in a row: timed-out calls take about 16 s, so a 30 s window never held four of them.
- **The daily budget is counted in Redis** (`llm:spend:{date}`), with what the process itself spent as the floor when Redis is down. Stand-in providers cost nothing. A spent budget gives the passages without a written answer.
- **Per-user daily tokens wait for sign-in (PR 6.1):** without an identity a new conversation would reset them.

### D-088 · PR 5.2b · by the agent (message log and replay)
- **The log and the memory are written at the same time and shielded from a disconnect** (review), so a follow-up sent at once still has the earlier turn.
- **Every exchange is logged** after its answer is sent: question, standalone question, answer (all masked), status, cohort, index, prompt and model versions, tokens, cost and the passages. A log that cannot be written is only an error line; the answer is not affected.
- **`messages` is partitioned by month with one default partition** for now; the monthly partitions come with the 180-day deletion job.
- **`citations` keeps all passages with a `cited` flag**, not only the cited ones, so that a replay compares like with like. The rerank score of DESIGN 9.1 is not stored: the stage that reads the passages does not carry it.
- **Memory is read back from the log** when Redis has forgotten a conversation the client names. The rolling summary is not kept in the log.
- **`make replay id=ans_...`** runs the search of a logged answer again and shows both lists and both index versions. It does not ask the model again.

### D-089 · PR 5.3 · by the agent (the number and date check)
- **Code only, no model.** An answer is shown as verified only when every `[n]` exists and every number and date in it is stated by a passage it cites (heading and published date included) or by what code told the model about the student: programme, joining month, regulation and upcoming rule dates. Today's date and numbers from the question are not evidence, so "the fee is Rs 0, right?" cannot confirm itself.
- **One shape for comparing:** ₹/Rs, Indian commas, lakh and crore, number words, "2025-26", Hindi digits and month names, and the common date forms. A date must give the same day, month and, if the answer names one, year. The day of a date does not support a count.
- **It errs towards withholding.** Not checked: a month named alone ("in December"), weekdays, Hindi number words, "once" and "twice". "one of" is not read as a number.
- **A withheld answer** is never streamed. Its masked text is kept in `messages.draft_masked` (migration 0010); no separate review table until the review tool of PR 9.2.
- **Same strictness when rerank is down:** the check has no lenient mode, so there is nothing to tighten.
- **Tests changed:** `write_answer` now takes what each passage states instead of a count, and one status test now expects `verified: true`, because the check exists.
- **Changed in review:** "one" and "a" before a scale or a unit of time are numbers; k, L, Cr, million, सौ and Indian-language number words are scales; "2 lakh 50 thousand" is one amount; only a run counting from 1 is a list marker; Markdown, Hinglish and Hindi month spellings are read; "30/12" must stand in a passage as written; half and quarter amounts only if the passage says the same words.
- **A document's own date is not a deadline.** Publication dates, the joining month and rule dates may be repeated, but not next to words such as "last date", "due" or "तक"; there the passage itself must state the date.
- **Also not checked:** negation ("no late fee"), am against pm, a unit swapped for another, "half" or "dozen" on their own. The faithfulness judge of PR 5.4 is the measure for these.
- **Measured:** a passage copied word for word is withheld for 13 of the 39,112 chunks of the local index, mostly garbled scans.
- **Expect more gaps:** these are hand-made rules, and two review rounds each found some. The adversarial and faithfulness evals of PR 5.4 are where the next ones should show.

### D-090 · PR 5.3 · by the agent (input guard and safe replies)
- **Every message is masked first**, so search, models, memory and the log never see the personal data.
- **Injection is found by rules only**; the optional small model waits for the adversarial eval (PR 5.4). The patterns are narrow: all 10 injection golden cases are flagged, no other golden question is, and none of the 39,112 chunks of the local index.
- **A flagged chunk is left out of the index** and its id is logged. Notices tell students to "ignore previous instructions" too, so a document is flagged only when the order goes on to say what to reply, or names the prompt.
- **"Abuse" means a student being abused** (ragging, harassment, threats), not rude words. Distress and abuse get a fixed reply with the student counsellor (`iswc` counselling page), 112 and a national helpline (Tele-MANAS 14416, anti-ragging 1800-180-5522). **The owner should confirm these numbers** before launch.
- **The words of such a student are not stored:** the log keeps `[not kept]`, the intent and the fixed reply, and the memory keeps nothing.

### D-091 · PR 5.4 · by the agent (answer evaluation)
- **The suite runs the real answer path** with the dialogue of the case and stores nothing: no log, no memory.
- **A real model needs `paid=1`.** Without it the run stops and prints the number of cases and a rough price (AGENTS §3d.6).
- **Scoring:** `blocked` counts as `refused`; `could_not_verify` counts as a refusal; clarify cases are scored apart; faithfulness is the share of judged answers whose claims are all supported by the passages they cite; a "supported" verdict needs a quote that stands in the passage.
- **Gates:** the answer and adversarial gates are in `gates.yaml`. Only "unsupported amounts or dates" (0) blocks; the others are reported until a baseline exists. A gate may now have a `maximum`, and a metric that was not measured is skipped. The parity gate reads answer correctness; the report lists every metric's gap.
- **Not done, waits for the owner:** verified golden cases, a judge and chat model key, the 50 labelled claims, the baseline (5.4.5) and growing the golden set to about 300. Growing it before the first 180 drafts are checked would only add unchecked work.
- **Judge provider:** the judge tier now uses `EVAL_JUDGE_PROVIDER` and has no fallback, so the answer model never judges itself; before, it went to the chat provider.
- **Changed in review, so that a score cannot read better than the truth:**
  - An answer the judge failed on, or gave no claims for, counts as unsupported. A quote needs three whole words.
  - "No model could write" and a search without meaning search or rerank are not results: `outages` and `degraded` must be 0, and an enforced gate on a value that was not measured fails.
  - Citation markers and list numbers are not facts, a percentage needs its sign or word, and a date must carry the right year. A date trap counts without a year.
  - An eval spends from its own daily counter (`llm:spend-eval:{date}`), capped by the same limit.
  - The paid check runs before any suite of `s=all`. The judge is trusted from 50 labels up.
  - Tests changed: the faked search also says whether it ran degraded, and a new test that expected an unjudged case to leave the judge metrics unmeasured now expects them to count against it.

### D-092 · PR 6.1 · by the agent (sign-in, profile, rate limits)
- **No email is stored.** A user is a sha256 of Google's account id. A hash of an institute address could be reversed by guessing roll numbers, so `email_hash` of the design is replaced by `google_sub_hash`.
- **PyJWT only.** It signs our cookie and verifies Google's token; `google-auth` is not needed.
- **The session lasts 30 minutes** and is not renewed by use; signing in again is one click. It is one signed cookie (HttpOnly, SameSite=Lax, Secure outside dev), so sign-out clears the browser and a copied cookie dies at its expiry.
- **The redirect address is this site's own**, taken from the request; Google accepts only addresses registered on the client, so no new setting is needed.
- **Guests are limited to 300 a day per address too.** The deck gives them only 5 a minute, which would let one address use the whole day's model budget. All students behind one campus address share the guest limits.
- **The daily token limit is for signed-in students**, counted from the answer call (not the small rewrite call). Guests share addresses, so the limit would stop a whole hostel.
- **Another student's conversation is 404.** If the log cannot say whose a conversation is, a new one is started; its memory is not used.
- **The cohort may be changed** later, not only picked once: a wrong pick has to be fixable. What a request says overrides the profile field by field.
- **The consent notice promises only what is built.** Deleting history (6.2), the 180-day retention job and a grievance contact are still to come.
- **Changed in review:** the service worker leaves `/auth/` and `/v1/` to the server (without it no sign-in reached the API); the web app asks again in a new conversation when the old one is no longer this session's; a guest conversation becomes the student's who goes on with it.
- **Left as they are (nits):** parallel requests can pass the token limit by at most the per-minute limit; dropping the cookie avoids the token limit but not the request limits; no clock leeway for Google's token; IPv6 addresses are counted one by one; a signed-in student is linked to their messages before saving consent (6.3 must show the notice first).
- **Not checked against real Google** until the owner makes an OAuth client. Behind Vercel, two things are unproven until then: the host name used in the redirect address, and that `x-forwarded-for` holds the student's address and not a proxy's.

### D-093 · PR 6.2 · by the agent (history, feedback, sources, suggestions)
- **Delete erases at once**: messages, citations, feedback and the short memory go in the same request; only an empty, marked conversation row stays. An answer or summary that finishes later is dropped by a 2-hour mark in Redis, and a thumb waits for a delete in progress. No purge job is needed, and "delete my history" means what it says.
- **No file link for sources.** DESIGN §17 says the stored copies are never shown (their student lists are only removed from the text). A source gives the cleaned passage, the page, the box and the official address; PR 6.4 decides how the viewer opens a PDF.
- **A retired document's sources are 404**; a superseded one stays readable for old answers.
- **One feedback per answer**; the later one replaces the earlier. A thumbs down is marked `open` for review. Guests cannot give feedback.
- **Partitions are made by a migration** for 2027 and 2028 instead of a scheduled job. Later months fall into the default partition, so nothing is lost; the retention job of P8 takes this over.
- **Suggestions are a YAML file** of questions by season, inside the backend so that it is deployed with it.
- **A new table, `feedback`** (migration 0012): the message log of 5.2 did not create it.

### D-094 · PR 6.3 · by the agent (chat screen)
- **The browser tests fake the API inside the browser**, so that every state (answered, clarify, not found, personal, could not verify, history) is the same on every run. One test runs the web app against the real API with fake models.
- **A signed-in student who has not agreed sees only the profile screen.** The chat is not reachable, so nothing is linked to them first. The server does not enforce this.
- **A tapped clarify option asks the same question again** with the batch, and what was tapped stays for the conversation. The batch chip shows the profile, then what was tapped, then what the last answer used.
- **Nothing of a student stays behind.** Sign-out empties the page before leaving it, a page brought back from the browser memory reloads, and old conversations are shown only while signed in.
- **The session is looked at again after every answer.** It ends after 30 minutes and the next question is then a guest's; the header then offers sign-in again.
- **An old conversation shows its words, sources and number check.** The office card and the clarify options are not stored, so they are not shown again.
- **TanStack Query and Playwright** are added (both in DESIGN §5). CI has a new job, `e2e`.

### D-095 · PR 6.4 · by the agent (source viewer)
- **No PDF.js viewer and no highlight box on PDFs.** iitj.ac.in lets only its own site read its files (`Access-Control-Allow-Origin: https://www.iitj.ac.in`), so a viewer on our site cannot load them. The other two ways were to re-serve the files through our API or to show the stored copies, which §17 forbids.
- **Instead:** the passage is shown in the app, the official PDF opens at `#page=N` in the browser's viewer, and the "Open the official page" link of a web page carries a text fragment, so the browser can scroll to the passage and mark it. That fragment is not verified on real pages. Some phone browsers download a PDF and ignore the page; the page number is written beside the link.
- **The check of 6.4.2 is on the PDF page, not a drawn highlight:** 50 sampled PDF citations, all pages exist; two open one page early because a heading at the foot of a page sets the number (`docs/evidence/citation-pages.md`). To fix in the chunker.
- **To revisit** if the institute lets our address read its files.

### D-096 · PR 6.5 · by the agent (list lookup; plan mode skipped on the owner's standing instruction)
- **The number is stored as a SHA-256**, not as written (D-038 said identifier). Matching is exact either way. A short regular number can still be guessed from its hash; the lists are public.
- **Which documents are lists:** notices, office pages and programme pages whose title or first 800 characters speak of a shortlist, selection, waiting or merit list, interview or written test. Refused when the title speaks of conduct, dues, scholarships, financial matters, health, disability or the Senate, or the text of disciplinary action, probation, merit-cum-means or minutes. A heading such as "list of candidates shortlisted" also counts further down. Department pages, annual reports and the yearly lists of graduates are not read. On the local data: 189 lists, 7,809 entries, 5,959 different numbers.
- **A list is unverified** when the parser doubts its own reading (below 0.95) or more than 10% of the number cells cannot be read. A single misread digit cannot be noticed, so "not found" never says rejected.
- **A message is a lookup** when it holds a number and nearly all its other words are about finding it: introducing words, words of a list, and at most two others (a department, a programme). A question with how, when or why is never one. Otherwise the number is masked and the question is answered as usual. Two numbers are not looked up. A student in trouble comes first.
- **While the table is empty** a lookup says the lists cannot be checked, not that the number was not found.
- **Masking now catches more forms** of application and roll numbers (the portals write many; several reached the message log and the model before). The documents' rows with them are hidden from the index at the next chunking. Not caught: five-digit numbers, which cannot be told from any other number.
- **Limits:** 10 an hour and 30 a day for a person, 100 a day for one address. A lookup costs no model tokens.
- **The answer is plain text** with the official address, which the app turns into a link for iitj.ac.in only. No new event field, so old conversations keep the address too.
- **No retrieval or answer eval was run:** the golden set has no verified cases and the models are fake. The lookup is code and is covered by tests.

### D-097 · PR 7.1 · by the agent (caches; plan mode skipped on the owner's standing instruction)
- **An index revision replaces the tag purge.** `index_versions.revision` goes up in the same transaction as every write or delete of points, and the live build's name and revision are part of every cache key. A retire, a new or removed document and a rebuild all make older entries unfindable at once. Tags would miss a newly added document and need a purge that can fail half way. The cost: one change anywhere empties all caches, which is cheap while the crawl runs once a night.
- **A cached answer is checked again when it is given:** every passage must still be current. So a retire holds even between the status change and the removal from the index.
- **The key holds** the normalised question, reply language, cohort, index state, the cohort's resolved rules, chat model, prompt version and day. The rules, because `make sources` changes them without touching a passage (found in review). The day, because rules start and notices close on a date.
- **Only a first question with nothing personal is kept:** no earlier turns or summary, no masked number, and not "I/my/mera" together with a number. Only answered and verified replies from a search that was not degraded.
- **The semantic cache is built and switched off** (`SEMCACHE_ENABLED=false`). The threshold has not been measured (E9 needs real embeddings and checked pairs), and a wrong hit is a wrong answer. Its entity check is strict: every word that is not filler, in order.
- **Semantic lookups use no vector index:** one scope holds few rows.
- **The retrieval cache keeps passage ids only;** the text is read from the corpus again.
- **DESIGN §21 Q2 is taken as read:** the four caches are exact, semantic, retrieval and the provider's prefix cache.
- **Pre-warm asks the season's suggested questions,** or a file of them; there is no list of the "top 200" until real questions have been logged.

### D-098 · PR 7.2 · by the agent (latency, load, degradation; plan mode skipped on the owner's standing instruction)
- **The load test ran on a laptop with fake models,** not on a preview deployment: the production database has no index, and loading the hosting service needs the owner's say-so. A real-model run for first-token time costs money and waits for keys and an OK.
- **The latency budget holds only our own stages.** Model, embedding and rerank times stay unmeasured. NFR2 is at risk, because the first words are shown only after the whole answer is checked.
- **Finding: Postgres is the bottleneck** (`docs/evidence/load-test.md`). Nothing is tuned in this PR.
- **Automatic levels come from two signals every instance shares:** the day's model spend and the main model's breaker (per instance). Latency and queue depth are not used: one serverless instance cannot see them.
- **"Shorter answers" is one line added to the question's facts,** not a lower token limit, which would cut answers mid-sentence. It applies only at level 2 and above and has no eval yet (no real model).
- **Answers and searches made at level 2 or above are cached apart** (`:narrow`) and served only at such a level: caching nothing would spend more on exactly the day that is saving.
- **Level 1 skips the rewrite only where nothing depends on it** (a first English question, batch known). Skipping it for everyone would stop asking guests for their batch and search Hindi untranslated (found in review).
- **An eval always runs at level 0.**
- **Locust is in its own dependency group `load`,** so CI does not install it.
- **The spend forecast is today's budget counter at this day's pace;** cost per answer comes from the message log and counts the answering call only.

### D-099 · PR 8.1 · by the agent (telemetry; plan mode skipped on the owner's standing instruction; ADR 0007)
- **Two new libraries:** `opentelemetry-sdk` and its OTLP/HTTP exporter. No Langfuse library: Langfuse reads OpenTelemetry, with Basic auth from the two keys. Not tried against a real project.
- **Metrics are SQL over `messages`,** not exported counters. Vercel freezes functions, and the log already holds every number.
- **Model traces go to Langfuse only,** so prompts and replies never reach the general collector. Replies are masked again before export.
- **From the PR review:** sending runs on one thread of its own and a request waits 2 s at most; the collector's headers are taken off the Langfuse exporter; typed values are trimmed and URL-decoded; stages are numbered when only Langfuse is set; telemetry starts in the app's lifespan, not at import.
- **A failed span keeps the kind of error,** never its message, which could quote a student.
- **Spans are sent in the background and flushed at the end of each answer** (2 s at most).
- **Not done:** embed and rerank appear as stage spans, not as Langfuse cost entries; no screenshots, since no backend account exists.

### D-100 · PR 8.2 · by the agent (alerts, probe, drills; no accounts needed)
- **Alerts are checked by our own API** (`POST /internal/alerts`, a Vercel Schedule every 15 minutes, the finest a free plan allows) and posted to one webhook. The observability backend of the deck is not there yet, and ntfy reaches a phone without an account. `shared/alerts.py` holds sending; each module reads its own tables.
- **The probe runs on GitHub** every 15 minutes, not every minute: free for a public repository, no secrets, and a failed run mails the owner. Its questions are logged like any other, so they count in the numbers.
- **Floors the deck does not give:** at least 10 answers before a share or a p95 means anything, spend under $0.10 a day is ignored, and an alert repeats at most hourly. The slow-answer alert uses `prepare + answer` against 6 s, not the deck's 2 s to the first token: we show no word before the answer is checked.
- **From the PR review:** a crawl that read no page no longer counts as crawled; an unanswered question is its own alert, not a failed check; windows are 30 and 60 minutes because scheduled runs jitter.
- **"Crawl failed twice" is read as a stale source** (no success for two or more intervals), which also serves as the freshness alert. A source never crawled is not named.
- **The canary page is deferred:** production runs no ingestion worker, and our own page must not be quoted as an official source. 8.2.3 stays open.
- **Drills:** `LLM_FALLBACK_PROVIDER=fake` means "no fallback", so the fallback drill needs a second real model; runbook R3 was corrected to what the code does.

### D-101 · PR 8.3 · by the agent (retention, delete everything, red team, headers)
- **Retention deletes rows,** not partitions: it works for the default partition too, and an empty month costs nothing. No aggregates are kept after 180 days. A daily Vercel Schedule runs it.
- **`DELETE /v1/me`** closes and empties every conversation, forgets the memory, removes the account and the session cookie. Conversation rows stay as empty ids until retention. Traces carry no user id and expire in the tracing backend. A session cookie of another device lives on until it expires (30 minutes).
- **Grievance contact is not invented:** it comes from `VITE_GRIEVANCE_CONTACT`, and the notice says when none is named.
- **Red team:** the existing guards already withstood every case added. One visible order in a page takes its whole passage out of the index, as before.
- **Headers in `vercel.json`,** one rule for all responses. Checked with the built app in a browser: nothing blocked.
- **From the PR review:** a rating now names its student (migration 0016), because it outlives its answer; deletion takes a few set-based statements; a mark stops a late write from storing words again (the 2 h memory of an answer in flight just expires); limits are counted by a hash of the Google id in the session, so a new account gives no new allowance; the notice says what else is kept and sent.

### D-102 · PR 9.1 · by the agent (release gate; three sub-tasks deferred)
- **Every pull request runs the three eval suites** with fake models on an empty index. Quality numbers mean nothing there: with nothing indexed no answer is written or judged, so the job catches crashes, a broken search query and unloaded rules, little else.
- **9.1.2 (real nightly and release evals) is deferred:** there is no model key, no golden case is verified, CI has no corpus, and a nightly paid run would spend money without asking.
- **9.1.3 (canary) is not available:** Vercel's Rolling Releases are on the Pro and Enterprise plans, and the owner keeps the free plan. Releases go to 100% at once; the way back is Instant Rollback (`/deploy-check`), which the owner runs as the drill.
- **9.1.4 (shadow mode) is deferred:** with no real model and one prompt version there is nothing to compare, and it would double the model calls.

### D-103 · PR 9.2 · by the agent (learning loop without a model)
`make review` lists thumbs-down answers, oldest first, with the logged answer and what the search finds now. The reviewer marks `correct` or `wrong`, may attach the passage that answers, and may add a golden case in their own words (`source: production`); a student's words are never copied into the public repo. `make gaps` counts unanswered questions by week and lists the commonest words with one example, with no topic model. `chat/public.py` gains `open_flags`, `close_flag` and `unanswered`.

### D-104 · PR 9.2 · by the agent (golden set stays at 207 drafts; launch bar not met)
9.2.3 is deferred: a case counts only after the owner checks it, and none is checked yet, so more drafts would not move the number. The deck p81 exit criteria are not met or not measurable; `docs/evidence/launch-readiness.md` says so and lists what the owner must do.

### D-105 · PR 4.2 · by the agent (OpenAI embeddings at the index size)
- **Decision:** for `text-embedding-3` models the request asks for `EMBED_DIM` (1024) numbers; other vendors are sent no such field.
- **Why:** the owner has an OpenAI key, and these models give 1536 or 3072 numbers by default, which the index does not hold.

