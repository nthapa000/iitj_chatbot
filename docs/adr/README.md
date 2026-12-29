# Architecture Decision Records

An ADR records one architectural choice: the context, what we decided, what we rejected, and the consequences. Small choices go to the decision log in `docs/DECISIONS.md`; choices that shape the architecture, cost or vendors also get an ADR. Write one with `/adr <title>`.

- Numbering: four digits, never reused. `0000-template.md` is the template.
- Status: `Proposed`, `Accepted`, `Superseded by NNNN`. An accepted ADR is never edited, except to mark it superseded.
- Each ADR links its DESIGN section, PLAN PR and evidence.

| # | Title | Status | Date |
|---|---|---|---|
| 0001 | [Deploy on Vercel with managed services](0001-vercel-and-managed-services.md) | Accepted | 2026-12-19 |
| 0002 | [Hosted model APIs instead of GPUs](0002-hosted-model-apis.md) | Accepted | 2026-12-19 |
| 0003 | [Where the ingestion worker runs](0003-ingestion-worker-runtime.md) | Proposed | 2026-12-19 |
| 0004 | [Layout OCR for PDFs: MinerU, and which tree wins](0004-layout-ocr-mineru.md) | Accepted | 2026-12-24 |
| 0005 | [The search index lives in Postgres with pgvector](0005-pgvector-search-index.md) | Accepted | 2026-12-29 |
| 0006 | [Exact-match lookup of numbers on published lists](0006-exact-match-list-lookup.md) | Accepted | 2026-12-30 |
| 0007 | [Traces by OpenTelemetry, model traces to Langfuse, numbers from the message log](0007-observability-backend.md) | Accepted | 2026-12-30 |
Planned: embedding and rerank vendors (PR 4.2), live mail search (PR 11.1). Each takes the next free number when it is written.
