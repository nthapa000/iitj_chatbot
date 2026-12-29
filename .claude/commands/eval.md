---
description: Run an eval suite, compare with the baseline, and explain in plain words why each metric moved (available from PR 3.2)
argument-hint: [retrieval | answer | adversarial | all] [split=dev] [mode=fake|real]
---
Run the eval for **$ARGUMENTS** (default: `retrieval`, `split=dev`, `mode=real` if keys are configured, else `fake`) and teach me what the numbers mean.

0. If `backend/evals/` has no runner yet, say which PR in `docs/PLAN.md` builds it (3.2 for retrieval, 5.4 for answers) and stop.
1. **Guard rails before running:**
   - Never use the test split unless I wrote "test split" in this message (AGENTS.md §3d). If I did, log the run as a decision in `docs/DECISIONS.md`.
   - For `mode=real`, estimate the cost first: cases x (input tokens x input price + output tokens x output price), plus judge calls and rerank calls (EVALS.md §8). Show it and ask before running.
   - Print the versions that will be evaluated: git sha, index version (the live build in `index_versions`), prompt versions, model names, embed and rerank providers.
2. Run `make eval s=<suite> split=<split>` and read `backend/evals/out/<run>/report.json` and `results.jsonl`.
3. Compare with the newest baseline in `backend/evals/baselines/<suite>.json`. Show one table: metric, baseline, now, delta, gate (from `backend/evals/gates.yaml`), PASS/FAIL. Add the per-slice rows (category, language, cohort trap, adversarial) where the delta is larger than 2 points.
4. **Explain the movement with real cases**, for the 2 or 3 biggest changes:
   - pick cases that flipped (pass to fail and fail to pass)
   - for each: question, cohort, gold span, what was retrieved before and now (top 5 ids and titles), rerank scores, the answer, and which check failed
   - one sentence on the cause, using the deck p63 rule: low recall means fix parsing, chunking, metadata or search; high recall but low faithfulness means fix the prompt or the model
5. Say whether the change is real or noise: number of flipped cases versus the slice size, and suggest re-running or adding cases if the slice has fewer than 30 cases.
6. Suggest the next experiment from EVALS.md §9, or a golden case to add with `/golden-add`.
7. Do not update the baseline. If I ask for it, show `make eval-baseline s=<suite>` and remind me it needs its own commit with a why.
Keep it under 50 lines plus the tables. Do not change product code in this command.
