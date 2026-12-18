# 0002. Hosted model APIs instead of GPUs

- **Status:** Accepted
- **Date:** 2026-12-19
- **Links:** DESIGN §4 rows 2 to 4, §12, §20 · PLAN PR 1.2, 2.6, 4.2, 5.2 · deck p11, p44, p51, p53, p55

## Context
- The deck runs bge-m3 (dense + learned sparse) and bge-reranker-v2-m3 on its own GPUs, uses a hosted LLM as primary and an open 8B model on vLLM as fallback (p44, p53, p55).
- This build has no GPUs. The deck itself concludes that a hosted LLM API is cheaper than idle GPUs at this scale (p11).
- The deck rejected paid embedding APIs because each re-index costs money and data leaves campus (p44). At ~100K chunks a full re-embed is a small, one-off cost; the corpus is public documents, so the privacy concern applies to questions, which we mask (DESIGN §17).

## Decision
All model calls (chat, embeddings, rerank) go through one module, `llm_gateway`, to hosted APIs chosen by config. The chat API is OpenAI-compatible (OpenAI, Groq, or Vercel AI Gateway with its own fallbacks); a second provider is the fallback, then search-only mode. Sparse vectors are BM25-style term weights computed in process with Qdrant's IDF modifier, unless the chosen embedding API returns sparse vectors. Embedding and rerank vendors are picked by a bake-off on the golden set in PR 4.2 (ADR 0004), checking Hindi quality (NFR10), latency and cost. Every provider has a `fake` implementation for tests.

## Alternatives considered
| Option | Why not |
|---|---|
| Self-host bge-m3 and the reranker on CPU in a Function | slow cold starts and large images; latency budget at risk |
| Rent a GPU (cloud VM) | idle cost; another server to run |
| One vendor for everything | single point of failure and lock-in; the gateway keeps us vendor-neutral |

## Consequences
- **Good:** no GPU operations; scale handled by vendors; vendor choice is data-driven and reversible.
- **Bad:** per-call cost; network latency for embed and rerank (budget re-set in PR 7.2); rerank score scales differ by vendor, so the 0.3 threshold must be re-calibrated (DESIGN §13); vendor data settings must be checked (no training, retention).
- **We must now:** mask PII before every call, log cost per call, keep daily budgets, calibrate thresholds per vendor, re-run the bake-off if a vendor changes models.
