# 0005. The search index lives in Postgres with pgvector

- **Status:** Accepted
- **Date:** 2026-12-29
- **Links:** DESIGN §9.2 · PLAN PR 2.6 · evidence `docs/evidence/index-sizing-and-providers.md` · supersedes the Qdrant choice of ADR 0001 (the rest of ADR 0001 stands)

## Context
The design named Qdrant Cloud. Its free cluster now asks for a card, and the owner adds no card. We already run Postgres on Neon, whose free plan holds 1 GB and needs no card. The owner's rule was: use pgvector if the index fits that storage. Measured with 39,112 chunks: about 310 MB per build of the index and 127 MB for the other tables, so two builds side by side are about 750 MB.

## Decision
We keep the search index in two tables of the same Postgres database (`index_versions`, `index_points`), with pgvector: half-precision dense vectors with an HNSW index, and sparse vectors for keywords. A blue-green rebuild fills a new index version and swaps the statuses in one transaction. `retrieval` owns the tables; ingestion writes them through `retrieval.public`.

## Alternatives considered
| Option | Why not |
|---|---|
| Qdrant Cloud free | needs a card; suspended after a week without use |
| Qdrant on a college server | one more machine to run and secure, not reachable from Vercel without opening a port |
| Postgres full-text search for keywords | ranks without IDF; BM25 weights in a sparse vector are as simple |

## Consequences
- **Good:** one store to run and back up; the kill switch and the index swap are single transactions; no card.
- **Bad:** search load is on the same database as the app; Neon's free compute sleeps after 5 minutes, so a first search is slow; a second embedding dimension needs a new column.
- **We must now:** run migration 0008 on Neon before the worker writes there; watch the storage (old builds are dropped after 7 days); measure search latency in PR 4.1.
