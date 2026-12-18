---
description: Explain a file, module or RAG concept for interview prep, with a tiny worked example
argument-hint: <path to file or folder, or a concept like RRF, HNSW, MRR, SKIP LOCKED>
---
Explain **$ARGUMENTS** so that I can defend it to an interviewer who will question me about any part of the system.

If it is a **path**, give me:
1. **One-sentence purpose**, the deck component (C0 to C16) and the requirement ids (FR, NFR) it serves.
2. **How it works**: the main steps in plain words; point to the key lines (`file:line`).
3. **Why this design**: the alternatives we did not pick and why (DESIGN §4 and the deck page that discusses it). For AI parts: the prompt file, model tier, output schema, fallback and how it is evaluated (EVALS.md).
4. **Edge cases** it handles, and what happens when a dependency is down (degradation level, fallback).
5. **Numbers**: every constant or threshold in it and where it comes from (deck page, DESIGN §13, calibrated in which PR).
6. **3 likely interview questions with crisp 2-sentence answers.**
7. **One live change** an interviewer might ask for here, and exactly which lines to edit.

If it is a **concept**, give me:
1. The idea in 3 plain sentences, and the deck side-note page if there is one (for example RRF p52, HNSW p46, MRR p63, SKIP LOCKED p35).
2. A **tiny worked example with real numbers** I can redo on paper (like the deck side-notes).
3. Where it lives in this repo (`file:line`), or which PR in `docs/PLAN.md` builds it if it does not exist yet.
4. When it fails or misleads, and how we would notice (metric, alert, eval slice).
5. 3 likely interview questions with crisp answers.

Keep it under 50 lines. Do not modify any files.
