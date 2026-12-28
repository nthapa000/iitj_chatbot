# 0003. Where the ingestion worker runs

- **Status:** Proposed (decide in PR 2.6)
- **Date:** 2026-12-19
- **Links:** DESIGN §4 row 5, §9.1 (jobs) · PLAN PR 2.1, 2.2, 2.6 · deck p34, p35 · `docs/DEPLOYMENT.md` §7, §12

## Context
- Ingestion is a pipeline of small, restartable jobs in a Postgres table, claimed with `FOR UPDATE SKIP LOCKED` (p34, p35). Hundreds of jobs a day; a few are slow (OCR of scanned PDFs can take minutes).
- Parsing needs system packages: Tesseract with Hindi and English data, and possibly a layout parser.
- Update (ADR 0004): OCR is MinerU on the college GPU and its hosted API, so the image needs no Tesseract; the Tesseract mentions below are superseded.
- Crawls run every 15 minutes (notices), daily (pages) and weekly (full).

## Proposed decision
Run the worker as a Vercel Daemon built from a Dockerfile (Python + Tesseract hin+eng), polling the Postgres queue. Vercel Schedules call a protected API route that only enqueues crawl jobs. Confirm in PR 2.6 after checking current Daemon limits and pricing.

## Alternatives considered
| Option | Why not (yet) |
|---|---|
| Schedule every few minutes triggers a Function (container image with Tesseract) that drains jobs until near its time limit | simpler, also runs in previews; but long OCR jobs must fit the function duration; strong fallback |
| Vercel Queues with Function consumers | a second queue next to Postgres; we would lose per-document job status in one table |
| AWS ECS Fargate or Lambda container | another platform to learn now; planned as the optional learning track (PR 10.4) |
| GitHub Actions on a schedule | free and simple for weekly crawls, but too coarse and unreliable for 15-minute notices |

## Consequences
- **Good:** keeps the deck's queue design; one platform; long jobs are fine.
- **Bad:** Daemons are beta and production only; previews need the worker run locally.
- **We must now:** make the worker stop cleanly on SIGTERM, keep stages idempotent, and keep the job runner independent of the runtime so switching to the fallback is a config change.
