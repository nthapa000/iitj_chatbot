# Launch readiness (PR 9.2)

State on 2026-12-30. **The answer is: not ready for a public launch.** The system is built and live,
but it has no documents, no real model and no ingestion worker in production, and the quality bar has not been measured.

## Phase exit criteria (deck p81)
| Criterion | Target | Now | What it needs |
|---|---|---|---|
| Faithfulness | 95% or more | not measured | a real model and judge, verified golden cases |
| recall@10 | 90% or more | 73% with keyword search on 107 unchecked dev drafts, filters on ([experiments](ablation-retrieval.md)) | real embeddings and rerank, verified cases |
| Thumbs up | 85% or more | no users | a launch to a few students |
| No critical wrong amount or date for 2 weeks | 0 | no users; the number check is unit-tested | real use, `make review` each week |

The golden set has 207 drafts and **0 verified** cases; the target is about 600 dev and 100 test.

## Built and checked
| Area | Evidence |
|---|---|
| Crawl, parse, clean | [first crawl](first-crawl.md), [parse](parse-report.md), [clean](clean-report.md), [OCR choice](ocr-comparison.md) |
| Cohort and version labels | [metadata accuracy](metadata-accuracy.md) |
| Chunks, index, search | [chunks](chunk-report.md), [experiments](ablation-retrieval.md), [citation pages](citation-pages.md) |
| Privacy | [privacy report](privacy-report.md), red-team tests in `backend/tests/guardrails/` |
| Caches and load | [cache](cache.md), [load test](load-test.md) (fake model, local machine) |
| Monitoring | [observability](observability.md), [incident drills](incidents/2026-12-30-drills.md) |
| Release gate | CI job `eval-smoke`: it catches a broken eval, not poor quality (D-102) |
| Weekly learning loop | `make review` (answers students turned down), `make gaps` (questions without an answer) |

## Before a public launch, in order
Only the owner can do these.

1. **Data:** run migrations up to 0016 on the production database, `make sources`, load the index,
   `python scripts/load_lists.py`.
2. **Worker (PLAN 2.6.7, not built):** nothing in production runs the queued crawl and ingestion
   jobs, so new notices and changed fees or dates would not reach students. It needs a runtime
   (ADR 0003, still proposed), the Blob store and the MinerU token. Until then the index is only
   as new as the last load by hand.
3. **Models:** a chat, embedding and rerank key (free tier first), then a paid-run approval for the
   real evals.
4. **Golden set:** check the drafts with `make label`; then `make eval` and `make eval-baseline`.
5. **Sign-in:** the Google OAuth client, and a `JWT_SECRET` of 32 characters or more.
6. **Operations:** `ALERT_WEBHOOK_URL`, `SCHEDULE_SECRET` equal to `CRON_SECRET`, the firewall rule
   (DEPLOYMENT), a grievance contact (`VITE_GRIEVANCE_CONTACT`), one rollback drill.
7. **Permission and address:** DESIGN section 21, Q1 (crawl permission) and Q3 (domain).

## Deferred, with the reason
| Item | Why | Decision |
|---|---|---|
| Ingestion worker in production (2.6.7) | Blob store, MinerU token and the runtime choice | D-028, ADR 0003 |
| Golden set to full size (9.2.3) | every case needs the owner's check | D-104 |
| Real evals in CI, canary release, shadow mode (9.1.2 to 9.1.4) | a model key, money or a paid plan | D-102 |
| Canary page for monitoring (8.2.3) | open | PLAN |
| Real-model latency | no key; NFR2 (first words in 1.5 s) is at risk | D-098 |
