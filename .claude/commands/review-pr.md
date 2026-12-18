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
   Read the **Decisions** in `docs/STATUS.md`. Do not re-raise anything already logged there as a decision or a deferral, and do not report work that a later PR in `docs/PLAN.md` already covers (name that PR if you mention it at all).
   If this PR was reviewed before (earlier review comments exist), check first that those findings were fixed, then review only the commits added since.
2. Check, in this order, and cite `file:line` for every finding:
   - **Scope** (only the modules and sub-tasks this PR names; frozen files only in a `contract-change` PR that also updates DESIGN.md)
   - **Contracts** (DESIGN §8 endpoints, SSE events, error codes; §9 tables, Qdrant payload, Redis keys; §12 AI output schemas; §13 parameters)
   - **RAG rules and guarantees** (AGENTS.md §3, DESIGN §11): citations built by code, number and date check never skipped, cohort filters and cohort in cache keys, version immutability, idempotent stages, PII masking before storage, model calls and telemetry
   - **AI steps** (AGENTS.md §3c): versioned prompt file, schema validation with one retry, tested fallback, fake providers in tests, passages fenced as data, cost and version logging
   - **Eval evidence** (AGENTS.md §3d): suite run on dev split, comparison pasted, gates pass or a decision explains the miss, no test-split tuning, baseline not changed silently
   - **Failure handling** (timeouts, retries only on idempotent calls, circuit breaker, degradation level respected, plain-language errors)
   - **Tests** (written first, cover the flow and edge cases such as cohort traps, Hindi input, empty retrieval, provider down; none weakened) and **CI status**
   - **Deploy impact** (env vars in `.env.example`, expand-only migrations, Vercel config, rollback path)
   - **Readability** (could I explain it in an interview in 30 seconds?) and **comments**: report only as **Nit**, never as Blocking or Should fix
   - **Commits** (AGENTS.md §7: Conventional subject and why): report only as **Nit**, except `Signed-off-by`, `Co-Authored-By` or any AI attribution, which is Should fix
   - **Decisions** (new choices logged in `docs/STATUS.md`; architectural ones have an ADR)
3. Before reporting a finding, verify it: read the code, or run the test or command that shows it, and cite `file:line`. Do not report a suspicion; check that a suggested fix would actually work.
4. Classify findings, and keep the groups apart in the review text:
   - **Blocking** or **Should fix**: only if at least one is true: it breaks a real deploy or real behaviour; it leaks a secret or personal data; it contradicts a DESIGN contract or an AGENTS.md §3 rule; a test fails or depends on the developer's machine; fixing it later would need a `contract-change` PR. Report at most 5 of these per round, most serious first.
   - **Nit**: anything else worth saying (style, naming, small robustness, future cleanup). Keep nits, one line each, listed last under their own heading. They never block a merge and need no re-review.
   Be concise and concrete; suggest the fix.
5. Show me the review text first. After I confirm, post it with `gh pr review $ARGUMENTS --comment --body-file <tmpfile>` (GitHub does not let an author approve their own PR, so always `--comment`).
6. Finally, give me a 5-line **"what this PR does and why"** summary I can use to explain the work in an interview.
