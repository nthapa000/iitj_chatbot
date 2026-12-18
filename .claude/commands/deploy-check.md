---
description: Simple deploy checklist. Pre-deploy checks, post-deploy smoke test, rollback command (available from PR 1.4)
argument-hint: [pre | post] [preview | prod] [deployment url]
---
Run the **$ARGUMENTS** deploy check (default: `pre prod`). The full guide is `docs/DEPLOYMENT.md`; keep this simple and explain each failed item in one plain sentence.

0. If the project is not linked to Vercel yet (`.vercel/` missing), say that PR 1.4 sets it up and stop.

**pre** (before merging to main, on the PR's preview deployment): report PASS / FAIL per item.
1. Branch is fresh with main, working tree clean, CI green (`gh pr checks`).
2. Eval: for eval-affecting PRs, the eval comparison is in the PR body and gates pass (AGENTS.md §3d).
3. Env vars: every variable this code reads exists in the target environment. Compare names from `.env.example` with `vercel env ls <environment>`; **show names only, never values**.
4. Migrations: new migrations are expand-only (add tables or nullable columns; no drops or renames in the same deploy). Show the migration file names.
5. Config: `vercel.json` (or `vercel.ts`) changes explained; beta features used (Services, Daemons, Schedules) still match `docs/DEPLOYMENT.md` §12.
6. Cost guard: `LLM_DAILY_BUDGET_USD`, user and guest rate limits are set in the target environment.
7. Rollback path written: which deployment to roll back to (`vercel ls`), and the previous Qdrant index name if this PR re-indexes.
8. Smoke test on the preview URL (steps below). Then show the merge command and stop.

**post** (right after a production deploy): run the smoke test against the production URL.
1. `GET /healthz` is 200; `GET /readyz` is 200 and lists Postgres, Qdrant, Redis as ok.
2. `POST /v1/chat` with a known golden question streams tokens and ends with a `final` event: `status: answered`, at least one citation, `verified: true`.
3. A known no-answer question ends with `status: not_found` and an office contact.
4. A guest request returns rate-limit headers; going past `GUEST_RATE_PER_MIN` (5 by default) within one minute gets 429 with `Retry-After` (from PR 6.1).
5. `vercel logs <url>` shows no new errors in the last 10 minutes; the trace for the smoke request appears in the tracing backend (from PR 8.1).
6. Record the result, deployment URL and git sha in `docs/STATUS.md` (Deploys section).

**If post fails:** show the rollback command first (`vercel rollback` or Instant Rollback in the dashboard), then the index rollback if needed (point the `live` alias back to the previous collection), then what to investigate. **Do not run deploy, promote, rollback or env commands yourself**; I run them, or I tell you to (AGENTS.md hard rule 1).
