# Deploying AskIITJ

> Written for someone who has deployed simple sites on Vercel and is new to backends, workers and databases. Vercel is the primary platform (ADR 0001); AWS is an optional learning track (§13). Each step says which PR in `docs/PLAN.md` introduces it. Use `/deploy-check` for the checklists in §8 and §9.

## 0. What is different from a simple Vercel site
| Simple site | AskIITJ |
|---|---|
| one frontend | a frontend **and** a Python API, deployed together (Vercel Services) |
| no secrets | API keys and database URLs, kept in Vercel environment variables |
| no database | Postgres with pgvector (Neon), Redis (Upstash), Vercel Blob |
| nothing runs in the background | an ingestion worker (Vercel Daemon) and schedules (Vercel Schedules) |
| deploy = done | deploy, then a smoke test, with a rollback ready |
The good news: the workflow you know (push, preview URL, merge, production) stays the same.

## 1. Words you will meet
- **Preview deployment:** a private URL Vercel builds for every PR. Safe to break.
- **Production deployment:** what users see; built from `main`.
- **Environment variables:** settings and secrets per environment (Development, Preview, Production). Code reads them; they are never in Git.
- **Marketplace integration:** a database added from the Vercel dashboard (Neon, Upstash); Vercel injects its URL as env vars.
- **Function / Fluid compute:** how the API runs: instances start on demand and are reused across requests. Default max duration is 300 s, enough for streaming answers.
- **Service (beta):** one part of a project (here `web` and `api`) deployed together under one URL.
- **Daemon (beta):** a long-running background process built from a Dockerfile. Production only. It cannot receive web traffic; it pulls work (our job queue).
- **Schedule (beta):** runs a route on a cron timetable (replaces the older Cron Jobs).
- **Instant Rollback:** point production back at an earlier deployment in seconds.
- **Rolling Release:** send a small share of traffic to a new deployment first (canary).
- **Migration:** a versioned change to the database schema (Alembic).

## 2. Environments
| | Local | Preview | Production |
|---|---|---|---|
| Runs | `make up` (docker compose) + `make api` + `make web`, or `vercel dev` | every PR | `main` |
| Postgres | local container | Neon (a branch per preview if enabled) | Neon main branch |
| Redis | local container | Upstash | Upstash |
| Files | `data/blob/` folder | Vercel Blob | Vercel Blob |
| Models | `fake` by default | real keys, small budget | real keys, daily budget |
| Worker | `make worker` | not run (Daemons are production only) | Vercel Daemon |
| Schedules | `make crawl plan=...` by hand | off | on |

## 3. Target layout (ADR 0001)
- One Vercel project with two Services: `web` (Vite static build) and `api` (FastAPI). The web calls the api on the same domain.
- A Daemon `worker` (Docker image with Python; PDF layout OCR is MinerU, ADR 0004) polling the Postgres job queue (ADR 0003, decided in PR 2.6).
- Schedules call the api's protected `/internal/schedules/{plan}` route, which only enqueues jobs.
- External: model APIs (chat, embeddings, rerank), Langfuse Cloud, an OpenTelemetry backend.
- Config lives in `vercel.json` or `vercel.ts` (PR 1.4), checked into Git.

## 4. One-time setup (PR 1.4)
1. Update the CLI: `npm i -g vercel@latest`, then `vercel login`.
2. Push the repo to GitHub (PR 0.1). In the Vercel dashboard: Add New, Project, import the repo.
3. Link locally: `vercel link` (creates `.vercel/`, which is git-ignored).
4. Add databases from the Marketplace (dashboard, Storage tab, or `vercel integration`): **Neon** (Postgres) and **Upstash** (Redis). They add `DATABASE_URL`-style variables; map them to our names in §14 if they differ.
5. Add **Vercel Blob** (Storage tab). It adds `BLOB_READ_WRITE_TOKEN`.
6. Nothing to create for search: the index lives in the Neon database (ADR 0005).
7. Create keys for one chat provider (Groq or OpenAI, or use Vercel AI Gateway), and later the embedding and rerank vendors chosen in PR 4.2.
8. Add each secret per environment, typing the value when asked (it never appears in shell history or files):
   ```bash
   vercel env add EMBED_API_KEY production
   vercel env add EMBED_API_KEY preview
   vercel env ls                      # names only; check nothing is missing
   ```
9. For local runs with real providers, put keys in your own `.env` (never committed, never read by agents).
10. Google sign-in (PR 6.1): in Google Cloud create an OAuth client of type "Web application", with the consent screen limited to the `openid` and `email` scopes, and add the redirect URI `https://<your domain>/auth/google/callback` (locally `http://localhost:5173/auth/google/callback`). Store `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` with `vercel env add`, and migrate Neon to the newest revision first (the `users` table). Without a client id the sign-in link answers 503 and guests still work. `JWT_SECRET` should be at least 32 random characters.

## 4b. First deploy: exactly which variables (PR 1.4.3)
The first deploy serves the fake stub chat, so it needs only the stores and two real secrets. Every other variable in §14 keeps its safe default (`fake` providers). Add these to **Preview** and **Production** (names only here; you type the values):

| Name | Value | Why |
|---|---|---|
| `APP_ENV` | `preview` / `production` | label in logs; the dev-secret guard also reads Vercel's own `VERCEL_ENV` |
| `JWT_SECRET` | a new random string | the API **refuses to start** on Vercel while it is `dev-only-change-me` (D-015) |
| `SCHEDULE_SECRET` | a different random string | same guard |
| `DATABASE_URL` | Neon URL, **starting `postgresql+psycopg://`** | the app uses the URL as given and needs the psycopg 3 driver name |
| `REDIS_URL` | Upstash URL (`rediss://...`) | `/readyz` pings it |
| `MINERU_API_TOKEN` | the token from the MinerU API page; valid 90 days, so note the date | only the worker (PR 2.6.7) uses it. Empty means the API is off: new text PDFs get the simpler PyMuPDF tree, scans and Office files wait in `needs_review`. `MINERU_DAILY_PAGES` keeps its default |

Do **not** set `VITE_API_URL` (empty means "same origin", which is what `vercel.json` gives), `LLM_PROVIDER` or any `LLM_*` key yet (rate limits and the daily budget come in PR 5.2.4; AGENTS §9.7).

Steps (you run them; I never see values):
1. Generate two secrets in Git Bash: `openssl rand -hex 32` (run it twice; copy each into the prompt below).
2. Marketplace integrations. **Neon** injects `DATABASE_URL` as `postgresql://...`, which is the wrong scheme for us. When you connect it, choose a custom environment variable prefix (for example `NEON`) so its variables do not collide, then add our own `DATABASE_URL` yourself: the Neon connection string with `postgresql://` changed to `postgresql+psycopg://` (keep `?sslmode=require`). **Upstash** should inject `REDIS_URL`; if the name differs, add `REDIS_URL` yourself with the `rediss://` value.
3. Add the variables, once per environment:
   ```bash
   vercel env add JWT_SECRET production
   vercel env add JWT_SECRET preview
   # repeat for each name in the table; when asked for a Git branch on preview, press Enter (all branches)
   vercel env ls        # names only: check every row of the table is there for both environments
   ```
4. Never paste a value into chat, Git, a PR or a log. If one leaks, rotate it in the provider and `vercel env rm` / `vercel env add` it again.

## 5. Everyday flow
```
branch -> commits -> /pre-push -> push -> PR
   -> Vercel builds a preview, CI runs
   -> /deploy-check pre preview <preview-url>
   -> /review-pr in a fresh session -> merge to main
   -> Vercel deploys production
   -> /deploy-check post prod <prod-url>
```
- Production deploys happen when `main` changes. If you prefer to promote by hand, turn off automatic production deploys and use `vercel promote <deployment-url>`.

## 6. Database migrations
- Run them **before** the code that needs them goes live: `make migrate` with the target `DATABASE_URL`. `make migrate` already reads `DATABASE_URL` from the environment (it wins over `.env`), so no separate remote target exists (D-022). Run it from **Git Bash** so the password never goes into the shell history or a file:
  ```bash
  read -rs -p "Neon unpooled URL: " DATABASE_URL && echo   # paste, press Enter; nothing is shown
  export DATABASE_URL                                      # must start postgresql+psycopg://
  make migrate                                             # alembic upgrade head against Neon
  unset DATABASE_URL                                       # so later commands use your local .env again
  ```
  Use the **unpooled** (direct) Neon URL for migrations, the pooled one for the app. `make migrate` prints nothing (Alembic logging is not configured), so no error means success. To confirm, run `cd backend && uv run alembic current` with the same `DATABASE_URL` set: it prints `0001 (head)`. Running `make migrate` twice does nothing the second time.
- **Expand, then contract:** first add tables or nullable columns and deploy; remove or rename old ones in a later PR. Then any deployment you roll back to still works with the database.
- Never edit an applied migration; write a new one.
- Neon can create a database branch per preview deployment; enable it in the integration so previews never touch production data.

## 7. The worker and schedules (PR 2.2, PR 2.6)
- **Schedules:** notices every 15 minutes, pages daily, full crawl weekly. Each call only enqueues jobs, so it finishes in milliseconds.
- **Worker:** a Daemon runs `python -m ingestion.worker`, which claims jobs with `FOR UPDATE SKIP LOCKED` and stops cleanly on SIGTERM (deploys restart it).
- Daemons run only for production deployments. In previews, run the worker on your machine if you need ingestion.
- If Daemons do not fit (beta limits, cost), ADR 0003 lists the fallbacks: a Schedule that triggers a Function draining jobs for a few minutes, or the worker on AWS (§13).

## 8. Readiness checklist (before production)
Keep it short; `/deploy-check pre` walks through it.
- [ ] CI green, branch fresh with `main`, PR reviewed with `/review-pr`.
- [ ] Eval comparison in the PR for eval-affecting changes; gates pass.
- [ ] New env vars added to `.env.example` and to Vercel (Preview and Production).
- [ ] Migrations are expand-only and already applied.
- [ ] Rate limits and `LLM_DAILY_BUDGET_USD` set in Production.
- [ ] Rollback target known (`vercel ls` shows the current production deployment).
- [ ] If the index changes: the previous collection still exists for 7 days.
- [ ] Smoke test passed on the preview URL.

## 9. Smoke test (after every production deploy)
```bash
curl -s https://<prod-url>/healthz
curl -s https://<prod-url>/readyz                   # postgres, redis: ok
curl -N -X POST https://<prod-url>/v1/chat -H 'content-type: application/json' \
     -d '{"message": "<a golden question with a known answer>"}'
                                                    # tokens, then final: answered, citations, verified true
curl -N -X POST https://<prod-url>/v1/chat -H 'content-type: application/json' \
     -d '{"message": "Can I keep a pet dog in the hostel?"}'
                                                    # final: not_found with an office contact
vercel logs <prod-url>                              # no new errors in the last 10 minutes
```
Record the result in `docs/STATUS.md` (Deploys).

## 10. Rollback
| What broke | Do this |
|---|---|
| The app (bad code or config) | Instant Rollback in the dashboard, or `vercel rollback`; then fix forward on a branch |
| An env var | `vercel env rm` / `vercel env add` the right value, then redeploy |
| The index (bad re-index) | make the previous build of the index the live one again (`make reindex rollback=1`, PR 2.6) |
| A prompt or model | revert the config or prompt version in a PR; the canary (PR 9.1) should catch it first |
| A migration | no automatic down-migrations in production: ship a forward fix; expand-only migrations keep old code working |

A new embedding model: give its `EMBED_*` settings to `make reindex` alone, and to the app and the worker only after the swap. Search refuses a question embedded with another model than the live build's, and so does a rollback.

## 11. Costs and limits
- Start on free or hobby tiers: Vercel, Neon, Upstash, Langfuse. Read each pricing page when you set it up; limits change.
- Model APIs cost real money from the first call: set `LLM_DAILY_BUDGET_USD` low, keep `fake` providers in tests, and estimate eval costs first (EVALS §8).
- Daemons run continuously; check their pricing before PR 2.6.
- Turn on spend alerts where the provider offers them.

## 12. Beta features and their fallbacks
| Feature | Used for | If it blocks you |
|---|---|---|
| Services (beta) | web + api in one project | two Vercel projects (web, api) with CORS set to the web domain |
| Daemons (beta, production only) | ingestion worker | Schedule-triggered Function draining jobs; or AWS (§13) |
| Schedules (beta) | crawl timetable | legacy Cron Jobs in `vercel.json`, or a GitHub Actions schedule calling the protected route |
Check the current Vercel docs when you reach PR 1.4 and PR 2.6; record what you used in `docs/STATUS.md`.

## 13. AWS path (optional, PR 10.4)
- Keep `web` and `api` on Vercel. Move only the worker: ECS Fargate (a container that keeps running) or Lambda with a container image (runs per job, 15-minute limit).
- Files to S3 instead of Blob; the ObjectStore interface (PR 2.1) makes this a config change.
- Compare monthly cost, setup effort and what you had to learn; write it up as an ADR.

## 14. Environment variables per environment (names only)
| Group | Names | Local | Preview | Production |
|---|---|---|---|---|
| App | `APP_ENV`, `CORS_ORIGINS`, `VITE_API_URL`, `DEGRADE_LEVEL` | yes | yes | yes |
| Stores | `DATABASE_URL`, `REDIS_URL`, `BLOB_READ_WRITE_TOKEN` | local values | yes | yes |
| Chat model | `LLM_PROVIDER`, `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_MODEL_SMALL`, `LLM_FALLBACK_*`, `LLM_PRICE_*`, `LLM_TIMEOUT_SECONDS`, `LLM_MAX_OUTPUT_TOKENS`, `LLM_DAILY_BUDGET_USD`, `LLM_USER_DAILY_TOKENS` | fake | yes | yes |
| Embed and rerank | `EMBED_*` (hosted: `openai_compat` with Cloudflare `bge-m3`, `EMBED_DIM=1024`), `RERANK_*`, `RETRIEVAL_TOP_K`, `SEMCACHE_THRESHOLD` | fake | yes | yes |
| Identity | `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_ALLOWED_DOMAIN`, `JWT_SECRET`, `JWT_TTL_MINUTES`, `USER_RATE_PER_MIN`, `USER_RATE_PER_DAY`, `GUEST_RATE_PER_MIN` | dev values | yes | yes |
| Crawler | `CRAWLER_USER_AGENT`, `CRAWLER_CONTACT`, `CRAWLER_RATE_PER_SEC`, `CRAWLER_MAX_FILE_MB`, `SCHEDULE_SECRET` | yes | no | yes |
| Telemetry | `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_HEADERS`, `OTEL_SERVICE_NAME`, `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY` | optional | yes | yes |
| Alerts | `ALERT_WEBHOOK_URL` (OPERATIONS §4; a secret) | empty | no | yes |
| Web | `VITE_GRIEVANCE_CONTACT` (shown on `/privacy`; public) | empty | yes | yes |
| Evals | `EVAL_JUDGE_PROVIDER`, `EVAL_JUDGE_MODEL` | yes | no | no (CI secrets in PR 9.1) |

## Firewall rules (PR 8.3; the owner adds them)
In the Vercel dashboard under Firewall. The app already limits users and guests; these stop a flood before it reaches a function.
- **One rate-limit rule** (the free plan allows one): path starts with `/v1/chat` or `/auth/`, 300 requests a minute per IP, then 429. Start in "log" mode for a day: many students share the campus address.
- **Attack Challenge Mode:** switch on only during an attack. The probe and the schedules would be challenged too.
- Do not block `/internal/*`: Vercel Schedules calls it, and it refuses anyone without the secret.
