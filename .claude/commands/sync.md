---
description: Session sync. Git state, STATUS.md, next PR, whether main moved, rebase preview
---
Run a session sync for this solo project.

1. Run:
   ```bash
   git fetch origin --quiet
   git status -sb
   git log --oneline --decorate -10
   git log --oneline HEAD..origin/main
   gh pr list --state open --json number,title,headRefName,statusCheckRollup 2>/dev/null
   ```
2. Read `docs/STATUS.md` (In progress, Next, Blockers), the last 5 entries of `docs/DECISIONS.md` and find the current PR in `docs/PLAN.md`.
3. Report in a short table:
   - current branch, and whether its PR is already merged (if so, say: switch to main and start the next PR)
   - open PRs and their CI state
   - the next unchecked sub-task of the current PR, or the next PR if this one is done
   - blockers and any **NEEDS DECISION** item in `docs/DESIGN.md` §21 that the next PR depends on
4. If `docs/DESIGN.md`, `docs/ARCHITECTURE.md`, `AGENTS.md`, a prompt file, `backend/evals/gates.yaml` or a migration changed on main since this branch started, list the code on this branch that may use old names, fields, prompts or gates.
5. Evals: show the date and index version of the newest file in `backend/evals/baselines/` (if any). If a retrieval, chunking, rerank, prompt or model change merged after it, say the baseline is stale and suggest `/eval`.
6. Preview whether `git rebase origin/main` would conflict (`git merge-tree $(git merge-base HEAD origin/main) HEAD origin/main | head -50`). If safe, propose the rebase command. Never run destructive commands without asking.
7. Remind me to update `docs/STATUS.md` if it is older than one working session.
Keep the whole answer under 30 lines.
