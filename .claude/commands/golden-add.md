---
description: Add one verified golden case (question, cohort, gold spans, must-contain facts), validated and split (available from PR 3.1)
argument-hint: "<question>" [cohort=program,mode,joined] [type=rule|fee|date|contact|clarify|no_answer|personal|injection|off_topic|trick_date|multi_turn]
---
Add a golden case for **$ARGUMENTS**. The schema and rules are in `docs/EVALS.md` §4.

0. If `data/golden/` has no schema or validator yet, say that PR 3.1 builds it and stop.
1. Ask me for anything missing: question text (exactly as a student would type it, any language), cohort, type, expected status (answered, not_found, clarify, personal, refused).
2. For `answered` cases, find the gold source:
   - run the dev search CLI (`make trace q="..." cohort=...` or the labelling CLI) and show me the top 10 chunks with title, version, page, section and a 2-line excerpt
   - I pick the chunk or chunks; you store **gold spans** (`version_id`, `page`, `quote` of 5 to 20 words copied exactly from the passage), not only chunk ids, so the case survives re-chunking
   - propose `must_contain` facts copied from the passage (amounts, dates, percentages, office names) and `must_not_contain` traps (for example the old version's amount)
3. For `not_found`, `personal` and adversarial cases, store the expected status and the office or ERP link that must appear.
4. Fill `expires_with` with the gold version ids, `reviewer` and `verified_at` (today from `shared.clock`), `source: manual|mined|synthetic|production`, and `status: verified` only after I confirm I checked the fact in the PDF myself. Otherwise `status: draft`.
5. Compute the split with the hash rule (EVALS.md §5) and tell me if it landed in **test**. Never change a case's split by hand.
6. Validate with `make golden-check`, append to `data/golden/<category>.jsonl` (keep the file sorted by `case_id`), and show me the diff.
7. Never add a case copied from a failing test-split result to "fix" a score (that leaks the test split into tuning).
Do not commit.
