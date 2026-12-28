## What
<!-- One or two lines. PLAN PR id (e.g. PR 2.3). Closes #<issue> if there is one. -->

## Why
<!-- Requirement and component ids from docs/PLAN.md, e.g. FR2, NFR6, C9. -->

## How tested
<!-- Test names, commands, curl or UI steps. Paste short output if useful. -->

## Eval (only if parsing, chunking, headers, embedding, retrieval, rerank, prompts, model or guardrails changed)
<!-- Suite, split (dev), index version, prompt versions, models. Paste the baseline vs now table from /eval. -->

| Metric | Baseline | Now | Delta | Gate |
|---|---|---|---|---|

## Deploy notes
<!-- New env vars (names only), migrations (expand-only), Vercel config, re-index needed, rollback path. "None" is fine. -->

## Checklist
- [ ] Only the modules this PR names changed (or this is a `contract-change` PR that also updates DESIGN.md)
- [ ] Rebased on latest `main`; tests written first and passing; `/pre-push` passed
- [ ] AI step? Prompt file versioned, output validated, fallback tested, fake providers in tests
- [ ] Eval run on the dev split, gates pass or a decision explains the miss; test split not used
- [ ] No secrets, `.env` content, real student data or personal data in code, fixtures, golden set or logs
- [ ] Code is simple; short comment above each new function and block
- [ ] Commits follow AGENTS.md §7; no sign-off line, no AI co-author
- [ ] `docs/STATUS.md` updated, decisions logged in `docs/DECISIONS.md`; ADR added if architectural
- [ ] Self-review done with `/review-pr` in a fresh session
