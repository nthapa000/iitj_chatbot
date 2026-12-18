# 0001. Deploy on Vercel with managed services

- **Status:** Accepted
- **Date:** 2026-12-19
- **Links:** DESIGN §4 row 1, §5 · PLAN PR 1.4 · deck p14, p66, p69, p80 · `docs/DEPLOYMENT.md`

## Context
- The deck designs for an institute-run deployment: Kubernetes with 3+ replicas across 2 zones, Nginx, Argo CD, self-hosted Postgres, Redis, Qdrant and MinIO (p14, p80).
- This build has one developer, no cluster and no campus servers. The owner has deployed on Vercel before and wants Vercel as the primary platform, open to AWS later.
- The workload: a streaming Python API, a React PWA, a background ingestion worker, scheduled crawls, Postgres, Redis, a vector database and file storage.

## Decision
We deploy the web app and the FastAPI API together as Vercel Services on Fluid compute, use Marketplace Neon for Postgres and Upstash for Redis, Vercel Blob for raw files, Qdrant Cloud for vectors, Vercel Schedules for the crawl timetable, and a Vercel Daemon for the worker (runtime confirmed in ADR 0003). Previews run for every PR; production deploys from `main` with Instant Rollback and, from PR 9.1, Rolling Releases.

## Alternatives considered
| Option | Why not |
|---|---|
| Kubernetes as in the deck | too much to run alone; no cluster available |
| AWS for everything (ECS, RDS, ElastiCache, S3) | more to learn at once; kept as an optional track for the worker (PR 10.4) |
| Two separate Vercel projects (web, api) | fine fallback if Services (beta) blocks us; one project keeps one URL and one rollback |
| Self-hosted Qdrant on a VM | another server to patch; Qdrant Cloud has a free tier for this index size |

## Consequences
- **Good:** preview URL per PR, managed availability, one place for env vars and logs, fast rollback.
- **Bad:** Services, Daemons and Schedules are beta; Daemons run in production only; serverless Postgres and Redis add network latency; free-tier limits must be watched.
- **We must now:** keep fallbacks for each beta feature (DEPLOYMENT §12), keep the ObjectStore and queue behind interfaces so AWS remains possible, measure latency in PR 7.2.
