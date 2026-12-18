---
description: Start a PR or sub-task from docs/PLAN.md. Branch, assumptions, small-step plan, then step 1 (test first)
argument-hint: <PR id like 2.3, sub-task id like 2.3.4, or GitHub issue number>
---
Start **$ARGUMENTS**.

1. Find it in `docs/PLAN.md` (goal, covers, depends on, learn first, sub-task table, tests, eval gate, done when), or read the issue with `gh issue view $ARGUMENTS`.
2. Re-read the DESIGN sections the PR names (usually contracts §8, data §9, flows §10, guarantees §11, AI features §12, parameters §13) and `docs/ARCHITECTURE.md`. Read the deck pages listed under "Learn first" in `docs/input/` and give me a 5-line summary of the concept before we build it.
3. Check dependencies: every PR in "Depends on" is marked done in `docs/STATUS.md`. If not, stop and say which one, unless a fake or stub named in the PR covers it.
4. Propose a branch `p<phase>/<pr>-<topic>` (for example `p2/2.3-parser`) from the latest `origin/main`. Creating the branch locally is fine; commits are not.
5. Before any code, show me:
   - **Assumptions:** scope, files (module paths from DESIGN §6), contract fields, parameters, and for AI steps the prompt, output schema and fallback. If the task can be read more than one way, list the readings and ask which one I mean.
   - **Simpler option:** if a simpler way meets the requirement (including "no LLM needed here"), say so.
   - **Plan:** 2 to 5 pieces, normally the PLAN sub-tasks. Each piece = one commit (code + its tests) with its commit message (AGENTS.md §7) and a **"Verify:"** line (test, eval, command or manual check).
   - **Eval impact:** whether this PR must run `/eval` (AGENTS.md §3d) and which suite.
   Wait for my approval.
6. Build piece by piece, test first (AGENTS.md §3a): failing test, then code, then the module's tests. After each piece show the changed files and the suggested commit message, then continue unless I say stop. **Do not commit.**
7. Log every decision in `docs/STATUS.md` under Decisions (`D-NNN`). If it is architectural, propose `/adr`.
8. When the whole PR scope is done and its tests and eval gates pass, tick the sub-tasks in `docs/PLAN.md`, update `docs/STATUS.md`, and remind me of the PR cycle (AGENTS.md §4a).
Rules: the module map and frozen files (AGENTS.md §2), the RAG rules (§3), the AI rules (§3c), the eval loop (§3d), simple readable code, one short comment above every function and small block, exact contract names, no commits, pushes or deploys unless I say so.
