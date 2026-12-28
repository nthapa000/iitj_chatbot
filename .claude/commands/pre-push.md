---
description: Checklist before pushing or opening a PR (scope, tests, AI, eval gate, contracts, safety, commits)
---
Run the pre-push checklist on my current branch and report PASS / FAIL / N/A per item:

1. **Scope:** `git diff --name-only origin/main...HEAD`. Every changed path belongs to the modules this PR names in `docs/PLAN.md` (module map in AGENTS.md §2). Frozen files changed only if this is a `contract-change` PR. Flag unrelated edits or reformatting.
2. **Lint:** the linters for each changed language (AGENTS.md §3b): `make lint`, plus `make web-build` if the frontend changed.
3. **Tests:** the tests of each changed module (`make test m=<module>`). Tests were written first and none were weakened, skipped or deleted. Tests for the job queue, retries, idempotent ingestion or duplicates passed 5 runs in a row.
4. **AI check** (if an AI step changed): prompt lives in a new versioned file; output validated against its schema with one retry; fallback exists and is tested with `LLM_PROVIDER=down`; tests use fake providers only; passages fenced as data; per-call logging of prompt version, model, tokens, cost, outcome (AGENTS.md §3c).
5. **Eval gate** (if parsing, chunking, headers, embedding, retrieval, rerank, prompts, model or guardrails changed): `make eval s=<suite> split=dev` was run on this branch, the comparison with the baseline is in the PR body, every gate in `backend/evals/gates.yaml` passes or a logged decision explains the miss. The test split was not used (AGENTS.md §3d).
6. **Contract check:** for every endpoint, SSE event, table, Qdrant payload field, Redis key or AI output schema touched, compare names and fields with DESIGN §8, §9 and §12. List mismatches.
7. **RAG rule check:** every rule in AGENTS.md §3 holds in the diff (citations by code, number and date check never skipped, cohort in every cache key, versions never overwritten, PII masked before storage and model calls, timeouts on external calls). List violations with `file:line`.
8. **Safety check:** no secrets, tokens, `.env` content, model weights, raw crawled dumps, real student data or personal data in code, fixtures, golden set, logs or the PR text. No hard-coded answers for golden questions in product code.
9. **Idempotency check** (if the diff writes data that can be retried): re-running the stage or request gives the same rows and the same chunk ids.
10. **Simplicity, conventions, readability, comments:** simplest correct solution; conventions (AGENTS.md §3b); meaningful names; functions about 30 lines at most; at most 2 levels of nesting; no magic numbers (thresholds come from config or DESIGN §13); one short comment above every new function, class and small block.
11. **Deploy impact:** new env vars are in `.env.example` and listed in the PR for `vercel env add`; migrations are expand-only (AGENTS.md §9); Vercel config changes explained.
12. **Commit check (AGENTS.md §7):** `git log --format='%h %an%n%B' origin/main..HEAD`. Each commit has a Conventional Commit subject and a short why. **No `Signed-off-by`, no `Co-Authored-By`, no AI attribution.** Suggest the exact reword if not.
13. **Status check:** `docs/STATUS.md` lists this PR, and every decision from this branch is in `docs/DECISIONS.md`; sub-tasks are ticked in `docs/PLAN.md`.
14. **Fresh with main:** `git log --oneline HEAD..origin/main` is empty, or tell me to rebase first.
15. Draft the PR title and a filled `.github/pull_request_template.md` body (`Closes #n` if there is an issue).
Then show me the exact commands, `git push -u origin <branch>` and `gh pr create --title "..." --body-file <tmpfile>`, followed by the rest of the PR cycle (AGENTS.md §4a: self-review with `/review-pr` in a fresh session). **Do not run them.** I run them, or I tell you to (AGENTS.md hard rule 1).
