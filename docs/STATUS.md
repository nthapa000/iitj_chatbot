# Status

> Update at the end of every working session and every PR. Agents read this first (AGENTS.md §1). Decisions are in `docs/DECISIONS.md`.

**Last updated:** 2026-12-29

## Done
- PR 0.1.1: repo setup written (rules, commands, templates, docs, ADRs, empty layout). Awaiting the first commit.
- PR 0.1.1: `/architecture-diagram` skill added (D-009); `docs/diagrams/` index created, no diagram sets yet.
- PR 0.1.1: `/explain-task` command added (D-010).
- PR 0.1.2: first commit `Setup` is on `origin/main`.
- PR 1.1 (merged, #1) and the review-pr update (merged, #2).
- PR 1.1: backend skeleton: FastAPI app factory and settings, error envelope, request id, JSON logs, local stack (Postgres 16, Qdrant, Redis) and Makefile, async DB session, Alembic baseline, `/healthz` and `/readyz`, ruff, import-linter (11 contracts), pre-commit (ruff, prettier, gitleaks), `shared.clock`, `shared.masking`. 39 tests pass (5 runs in a row); `make up && make test && make lint` is green.

## In progress
- PR 2.6 (embed, index, worker; branch `p2/2.6-index-worker`): started with sizing the index.
- PR 2.5 (chunking and context headers) is merged (#17, `5146533`, deployed), reviewed three times (D-068 to D-071); numbers in `docs/evidence/chunk-report.md`. 39,112 chunks, 74 MB in Postgres. For the vector store decision: vectors and their index come on top, so measure them against the Neon plan before PR 2.6.
- PR 2.4c (labels and versions) is merged (#16, `4946e3c`, deployed): D-064 to D-067. For the owner, when there is time: tick the 54 draft labels in `docs/evidence/metadata-accuracy.md` and compare the rule register with the website before launch.
- PR 2.4b (personal data) is merged (#15, `ab931e0`, deployed): reviewed twice and audited on the real documents (D-063); numbers in `docs/evidence/privacy-report.md`.
- PR 2.4a (clean and copies) is merged (#14, `cec77b4`, deployed): reviewed twice (D-057 to D-062); numbers in `docs/evidence/clean-report.md`. Known: `test_many_writers_of_the_same_parsed_key_never_collide` sometimes fails on Windows (a file lock in `objectstore.py`, from PR 2.3a; Linux is fine).
- PR 2.3c is merged (#13, `b63db44`, deployed): the hosted MinerU API for new files, off until it has a token, tested against fake answers only (D-056).
- PR 2.3b is merged (#12, `41b4d2a`, deployed): the bulk OCR output is imported and every number is checked (D-055); report in `docs/evidence/parse-report.md`.
- PR 2.3.4 is merged (#10, `406402f`, deployed): MinerU against PyMuPDF over 2,505 PDFs, ADR 0004, rules in D-052.
- PR 2.3a is merged (#9, `4216ec2`, deployed). Built: 2.3.1, 2.3.2, 2.3.3, 2.3.9 and 2.3.10, ticked in PLAN. Local run (kept for reference): 2.3.1, 2.3.2, 2.3.3, 2.3.9 and 2.3.10 are built and ticked in PLAN. Local run: all 33,754 parse jobs done (30,050 html, 2,981 pymupdf, 723 `needs_review`: 571 scans, 57 mostly scanned (D-048), 89 Word files, 6 empty pages); report and review of the worst 10 in `docs/evidence/parse-report.md`. The bulk MinerU run is with the server agent (pilot reported, see D-049).
- PR 2.2 (crawler and scheduler, branch `p2/2.2-crawler`): all five sub-tasks built and ticked in PLAN; first crawl done (31,051 raw files, 2,505 PDFs), gap fill and completeness check done, evidence in `docs/evidence/first-crawl.md`. Decisions D-036 to D-042. Left: the PR cycle (rebase, `/pre-push`, push and open the PR, `/review-pr` and `/security-review` in a fresh session, merge). Before production: add `CRON_SECRET` in Vercel (same value as `SCHEDULE_SECRET`) so Vercel Schedules can call the protected route; the leftover queued `notices:academics-notices` job in the local database can be deleted.
- PR 2.1 is merged (#7).
- PR 1.4 (CI and first Vercel deploy): 1.4.1 (CI green), 1.4.2 (`vercel.json`, routing verified on the preview) and 1.4.4 (Neon migrated to `0001`, preview `/readyz` 200 with Postgres and Redis ok) done; 1.4.3 done (Neon and Upstash connected; `APP_ENV`, `JWT_SECRET`, `SCHEDULE_SECRET`, `DATABASE_URL`, `REDIS_URL`, `QDRANT_REQUIRED` set for Preview and Production; Qdrant deferred, D-021, vector store to be decided before PR 4.2); 1.4.5 done (first production deploy and rollback drill, see Deploys). PR 1.4 is merged (#5); PR 1.3 is merged (#4). **Housekeeping still open:** revoke the "Protection Bypass for Automation" secret that `vercel curl` created; add the CI jobs as required status checks on the `main` ruleset; production is public with the fake provider, so do not share the URL until rate limits and the LLM budget are on (AGENTS §9.7).
- PR 1.2 is merged (#3). One check is still open: the manual real-model call (1.2.3) needs an API key (PR 0.1.3).
- Deferred from the PR 1.2 review (nits): httpx timeouts are per phase, not a total deadline; the HTTP client is never closed and tokens of failed retried attempts are not costed; outcomes `error` and `aborted` are not in the AGENTS §3c list; a zero-cost `kind="parse"` log line is extra; an empty model stream still sends `final: answered`; the gateway reads its own `get_settings()` apart from the app `Settings`; the D-017 router rule lives only in this file.
- PR 0.1: accounts (0.1.3) is still open (0.1.4, the crawl permission, is closed by D-027); 0.1.3 now also gates the real-key call. 0.1.2 is done: the `main` ruleset (pull request required, 0 approvals, force pushes and deletions blocked) is active; add required status checks after PR 1.4.

## Next
- Migrations `0004` to `0007` and `make sources` (it fills the new table `rules`) must run on Neon before the worker of PR 2.6.7. `Circular_65.pdf` (exam code of conduct) needs a better OCR run.
- PR 2.6 (index) after 2.5. Decide the vector store (pgvector in Neon if the index fits, owner choice 2026-12-28) before PR 2.6. Housekeeping from PR 1.4 still open.

## Blockers and open questions
- My Mail (P11, D-053): not known yet whether IITJ's Google settings let an app ask for Gmail access, or whether IT would own an "Internal" app. The owner runs step A (`docs/my-mail-feasibility.md`); P11 does not start before that.
- DESIGN §21 Q1 crawl permission: decided by the owner, no permission needed (D-027); DESIGN and AGENTS §9 rule 8 still say open until a `contract-change` PR updates them. Polite crawling rules stay.
- DESIGN §21 Q2 annotated cache rows: confirm the reading before PR 7.1.

## Deploys
| Date | Env | URL | Git sha | Smoke test |
|---|---|---|---|---|
| 2026-12-19 | production | https://iitj-chatbot.vercel.app (deployment `iitj-chatbot-73cyxrkgh`) | 873bab0 | PASS: `/` 200, `/healthz` 200, `/readyz` 200 (Postgres, Redis ok; Qdrant skipped, D-021), `POST /v1/chat` streams `meta`, `token`, `final` (stub, fake provider, `verified: false`), bad body returns the error envelope, no warnings or errors in the last 15 min of logs. Citation, `not_found` and rate-limit checks are not applicable yet (PR 5.2, PR 6.1). Rollback drill done the same day: `vercel rollback` to `iitj-chatbot-gxff2cejw` (the previous production deployment), then forward to `iitj-chatbot-73cyxrkgh`; `/healthz` and `/readyz` were 200 again afterwards. |
| 2026-12-21 | production | https://iitj-chatbot.vercel.app (deployment `iitj-chatbot-knox98q91`, PR #8 merge) | 72efdeb | PASS: `/` 200, `/healthz` 200, `/readyz` 200 (Postgres, Redis ok; Qdrant skipped, D-021), `POST /v1/chat` streams `meta`, `token`, `final` (stub, fake provider), `POST /internal/schedules/notices` without secret is 401; `vercel schedules list` shows `crawl-notices`, `crawl-pages`, `crawl-full` active; no error logs in 15 minutes. Production had been in a rollback state since the PR 1.4.5 drill; the owner promoted `72efdeb` to end it. Still to do: run `crawl-notices` once and see 202 (checks `CRON_SECRET`). |
| 2026-12-23 | production | https://iitj-chatbot.vercel.app (deployment `iitj-chatbot-3ifi34d9k`, PR #9 merge) | 4216ec2 | PASS for everything that exists today: `/healthz` 200, `/readyz` 200 (Postgres, Redis ok; Qdrant skipped, D-021), `/` 200, `POST /internal/schedules/notices` without the secret is 401, `POST /v1/chat` streams `meta`, `token`, `final` (stub, fake provider, `verified: false`, no citations yet), no error logs in the last 10 minutes. No rollback needed. Previous good deployment: `iitj-chatbot-knox98q91` (`72efdeb`). |
| 2026-12-28 | production | https://iitj-chatbot.vercel.app (deployment `iitj-chatbot-2fylff6gp`, PR #10 merge) | 406402f | PASS for everything that exists today: `/` 200, `/healthz` 200, `/readyz` 200 (Postgres, Redis ok; Qdrant skipped, D-021), `POST /internal/schedules/notices` without the secret is 401, `POST /v1/chat` streams (stub, fake provider). Logs not checked. Previous good deployment: `iitj-chatbot-3ifi34d9k` (`4216ec2`). |
| 2026-12-28 | production | https://iitj-chatbot.vercel.app (PR #12 merge) | 41b4d2a | PASS for everything that exists today: `/` 200, `/healthz` 200, `/readyz` 200 (Postgres, Redis ok), `POST /internal/schedules/notices` without the secret is 401, `POST /v1/chat` streams (stub, fake provider). Logs not checked. The parser does not run in production yet. Previous good deployment: `fe7f0dc` |
| 2026-12-28 | production | https://iitj-chatbot.vercel.app (PR #13 merge) | b63db44 | PASS for everything that exists today: `/`, `/healthz`, `/readyz` 200 (Postgres, Redis ok), `POST /internal/schedules/notices` without the secret is 401, `POST /v1/chat` streams (stub, fake provider), CI on `main` green. Logs not checked. Previous good deployment: `41b4d2a` |
| 2026-12-29 | production | https://iitj-chatbot.vercel.app (PR #14 merge) | cec77b4 | PASS for everything that exists today: `/`, `/healthz`, `/readyz` 200 (Postgres, Redis ok), `POST /internal/schedules/notices` without the secret is 401, `POST /v1/chat` streams (stub, fake provider). Logs not checked. The clean stage does not run in production yet. Previous good deployment: `b63db44` |
| 2026-12-29 | production | https://iitj-chatbot.vercel.app (PR #15 merge) | ab931e0 | PASS for everything that exists today: `/`, `/healthz`, `/readyz` 200 (Postgres, Redis ok), `POST /internal/schedules/notices` without the secret is 401, `POST /v1/chat` streams (stub, fake provider). Logs not checked. The clean stage does not run in production yet. Previous good deployment: `cec77b4` |
| 2026-12-29 | production | https://iitj-chatbot.vercel.app (PR #16 merge) | 4946e3c | PASS for everything that exists today: `/`, `/healthz`, `/readyz` 200 (Postgres, Redis ok), `POST /internal/schedules/notices` without the secret is 401, `POST /v1/chat` streams (stub, fake provider). Logs not checked. Migrations `0006` and `0007` are not on Neon yet; the web app does not need them. Previous good deployment: `ab931e0` |
| 2026-12-29 | production | https://iitj-chatbot.vercel.app (PR #17 merge) | 5146533 | PASS for everything that exists today: `/`, `/healthz`, `/readyz` 200 (Postgres, Redis ok), `POST /internal/schedules/notices` without the secret is 401, `POST /v1/chat` streams (stub, fake provider), CI on `main` green. Logs not checked. |

## Decisions
See `docs/DECISIONS.md`.
