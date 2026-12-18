---
description: Strict self-review of a PR in a fresh session, against PLAN, DESIGN and the RAG rules
argument-hint: <PR number>
---
Review pull request **#$ARGUMENTS** as a strict, independent reviewer who did not write it. Assume nothing from earlier sessions; read everything fresh.

1. Gather context:
   ```bash
   gh pr view $ARGUMENTS --json number,title,body,files,commits,headRefName
   gh pr diff $ARGUMENTS
   gh pr checks $ARGUMENTS
   ```
   Read the PR's entry in `docs/PLAN.md`, the DESIGN sections it names, `docs/ARCHITECTURE.md`, and for eval-affecting PRs `docs/EVALS.md` §6 and the eval comparison in the PR body.
2. Check, in this order, and cite `file:line` for every finding:
   - **Scope** (only the modules and sub-tasks this PR names; frozen files only in a `contract-change` PR that also updates DESIGN.md)
   - **Contracts** (DESIGN §8 endpoints, SSE events, error codes; §9 tables, Qdrant payload, Redis keys; §12 AI output schemas; §13 parameters)
   - **RAG rules and guarantees** (AGENTS.md §3, DESIGN §11): citations built by code, number and date check never skipped, cohort filters and cohort in cache keys, version immutability, idempotent stages, PII masking before storage, model calls and telemetry
   - **AI steps** (AGENTS.md §3c): versioned prompt file, schema validation with one retry, tested fallback, fake providers in tests, passages fenced as data, cost and version logging
   - **Eval evidence** (AGENTS.md §3d): suite run on dev split, comparison pasted, gates pass or a decision explains the miss, no test-split tuning, baseline not changed silently
   - **Failure handling** (timeouts, retries only on idempotent calls, circuit breaker, degradation level respected, plain-language errors)
   - **Tests** (written first, cover the flow and edge cases such as cohort traps, Hindi input, empty retrieval, provider down; none weakened) and **CI status**
   - **Deploy impact** (env vars in `.env.example`, expand-only migrations, Vercel config, rollback path)
   - **Readability** (could I explain it in an interview in 30 seconds?) and **comments**
   - **Commits** (AGENTS.md §7: Conventional subject and why; no `Signed-off-by`, no `Co-Authored-By`, no AI attribution)
   - **Decisions** (new choices logged in `docs/STATUS.md`; architectural ones have an ADR)
3. Classify findings as **Blocking**, **Should fix** or **Nit**. Be concise and concrete; suggest the fix.
4. Show me the review text first. After I confirm, post it with `gh pr review $ARGUMENTS --comment --body-file <tmpfile>` (GitHub does not let an author approve their own PR, so always `--comment`).
5. Finally, give me a 5-line **"what this PR does and why"** summary I can use to explain the work in an interview.
