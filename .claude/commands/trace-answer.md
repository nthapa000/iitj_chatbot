---
description: Walk one answer through every stage (rewrite, filters, search, rerank, prompt, verify) and name the stage that failed (retrieval part from PR 4.1, full from PR 5.2)
argument-hint: <message id, or "question" with cohort=program,mode,joined>
---
Trace **$ARGUMENTS** stage by stage and tell me where it went wrong. This is the replay promised by NFR11.

0. If the pipeline does not exist yet, say which PR in `docs/PLAN.md` builds the missing stage and stop.
1. **Load or run:**
   - message id: load the message log (masked text, rewritten query, intent, cohort used, index version, prompt version, model, cited chunks, latency, tokens, cache status) and replay it with `make replay id=<message id>` against the same index version if it still exists (blue-green keeps the old index 7 days)
   - question: run `make trace q="..." cohort=...` (debug mode, nothing saved, cache bypassed)
2. Show one compact table per stage:
   - **C8 understand:** standalone question, lang, intent, filters, needs_clarification, and whether the rewrite was skipped
   - **C9 filters:** the exact Qdrant filter built from JWT cohort plus C8 filters
   - **C9 search:** dense top 10 and sparse top 10 (id, title, version, status, score), then RRF top 10 with ranks
   - **C10 rerank:** top 6 with scores, the threshold, max-per-doc drops, and whether the NOT_FOUND path fired
   - **C11 prompt:** prompt version, token count per block (system, student, summary, passages, question), passages in order
   - **C11 answer:** the answer text with [n] markers
   - **C12 verify:** each [n] (valid or not), each number and date (found in which passage, or missing), final verified flag
   - **Timing:** latency per stage against the DESIGN §13 budget
3. **Diagnosis:** name the first stage that failed and why, using this order: wrong cohort or filter, gold passage not retrieved (recall), retrieved but dropped by rerank, kept but the model ignored or misread it (faithfulness), verifier false alarm or miss. If the gold source is unknown, ask me where the right answer lives.
4. Propose the smallest fix and which eval slice should prove it, and offer the exact `/golden-add` call that would catch this case in future.
Mask any personal data in what you print. Do not change files.
