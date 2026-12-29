# AskIITJ architecture (short map)

> A stable one-page map. Details live in `docs/DESIGN.md`; the origin is the deck in `docs/input/` (p14 and p15 for the original architecture). Frozen file: change through a `contract-change` PR.

## 1. What it is
A RAG assistant that answers IIT Jodhpur students' questions from official documents. It crawls and parses official pages and PDFs into a versioned, cohort-tagged index. For each question it rewrites, searches (dense + sparse, filtered by the student's cohort), reranks to 6 passages, and lets an LLM write a short cited answer, verified by code, or says "not found" and names the right office.

## 2. Three loops, three speeds (p15)
```mermaid
flowchart LR
  subgraph INGEST["Ingest loop (minutes to hours)"]
    C0[C0 Scheduler] --> C1[C1 Crawl] --> C2[C2 Parse] --> C3[C3 Clean + metadata] --> C4[C4 Chunk] --> C5[C5 Context header] --> C6[C6 Embed + index]
  end
  subgraph SERVE["Serve loop (seconds)"]
    C7[C7 Gateway + identity] --> C13a[C13 Cache] --> C8[C8 Understand] --> C9[C9 Hybrid search] --> C10[C10 Rerank] --> C11[C11 Generate] --> C12[C12 Verify]
    C14[C14 Memory] --> C8
  end
  subgraph LEARN["Learn loop (days)"]
    FB[Feedback] --> RV[Review] --> GS[Golden set] --> C15[C15 Eval gate]
  end
  C6 -- index --> C9
  C12 -- logs --> FB
  C15 -- fix docs, chunking, prompts, models --> INGEST
  C16[C16 Observability] -.-> SERVE
  C16 -.-> INGEST
```

## 3. Components and where they live
| ID | Component | Module | Build choice (deck choice if different) | Built in |
|---|---|---|---|---|
| C0 | Scheduler | `backend/ingestion/scheduler/` | Vercel Schedules enqueue crawl plans (deck: scheduler service) | PR 2.2 |
| C1 | Crawler and change detection | `backend/ingestion/crawler/` | allow-list, robots, 1 req/s, ETag, sha256 | PR 2.2 |
| C2 | Parsing | `backend/ingestion/parser/` | PyMuPDF, HTML main text, tables, MinerU layout OCR (ADR 0004), Kruti Dev fix | PR 2.3 |
| C3 | Clean, dedup, metadata, versions | `backend/ingestion/clean/`, `backend/app/corpus/` | each text once (exact hash), pages without content skipped, labels by rules, rule register for cohorts | PR 2.4 |
| C4 | Chunking | `backend/ingestion/chunking/` | clause, table row, notice chunks; small to big | PR 2.5 |
| C5 | Contextual enrichment | `backend/ingestion/chunking/` | template header plus optional LLM sentence | PR 2.5 |
| C6 | Embed and index | `backend/ingestion/indexing/` | hosted embeddings + in-process sparse, pgvector in Neon, blue-green by index version (deck: bge-m3 on GPU) | PR 2.6 |
| C7 | API gateway, identity, rate limits | `backend/app/identity/` | Google OIDC (iitj.ac.in), JWT cookie, Upstash limits, Vercel Firewall | PR 6.1 |
| C8 | Query understanding | `backend/app/understanding/` | small LLM, JSON out, skip when clear | PR 5.1 |
| C9 | Hybrid retrieval with cohort filters | `backend/app/retrieval/` | pgvector dense + sparse, RRF, filters, boosts | PR 4.1 |
| C10 | Reranking | `backend/app/retrieval/` | hosted reranker 30 to 6 (deck: cross-encoder on GPU) | PR 4.2 |
| C11 | Generation and LLM gateway | `backend/app/generation/`, `backend/app/llm_gateway/` | hosted LLM, provider fallback, breaker, budgets (deck: vLLM fallback) | PR 1.2, 5.2 |
| C12 | Guardrails | `backend/app/guardrails/` | PII mask, injection check, citation and number/date verifier | PR 5.3 |
| C13 | Caching | `backend/app/cache/` | exact and retrieval in Redis, semantic in Postgres with pgvector (deck: Redis vector) | PR 7.1 |
| C14 | Conversation memory | `backend/app/memory/` | last 4 turns in Redis, summary, history in Postgres | PR 5.1 |
| C15 | Evaluation and feedback loop | `backend/evals/`, `data/golden/` | golden set in Git, our own metrics, CI gate | PR 3.1, 3.2, 5.4, 9.1 |
| C16 | Observability | `backend/app/shared/telemetry.py`, `deploy/observability/` | OpenTelemetry to a managed backend, Langfuse Cloud (deck: self-hosted) | PR 8.1 |

## 4. Deployment shape (ADR 0001, `docs/DEPLOYMENT.md`)
```mermaid
flowchart LR
  U[Student browser PWA] --> V[Vercel project]
  subgraph V[Vercel project]
    WEB[Service: web, Vite static]
    API[Service: api, FastAPI on Fluid compute]
    D[Daemon: ingestion worker, Docker, no OCR engine]
    S[Schedules: 15 min, daily, weekly]
  end
  S --> API
  API --> PG[(Neon Postgres)]
  API --> RD[(Upstash Redis)]
  API --> IX[(Search index in Postgres)]
  API --> LLM[Hosted LLM, embed, rerank APIs]
  D --> PG
  D --> IX
  D --> BL[(Vercel Blob)]
  D --> IITJ[iitj.ac.in allow-list]
  API --> OBS[OTel backend + Langfuse]
```

## 5. Stores (p65, p66)
- **Postgres** is the source of truth: corpus, versions, chunks text, jobs, users, conversations, messages, feedback, audit log.
- **The search index** (pgvector tables in Postgres) holds vectors and filter fields; it can be rebuilt from the chunks.
- **Redis** holds caches, recent turns and rate limits; losing it makes answers slower, never wrong.
- **Blob** holds raw files by sha256.
- **Git** holds the golden set, prompts, eval gates and baselines.

## 6. Where to read next
- Why each choice was made and what differs from the deck: `docs/DESIGN.md` §4 and `docs/adr/`.
- How to build it, step by step: `docs/PLAN.md`.
- How we measure it: `docs/EVALS.md`. How we run it: `docs/OPERATIONS.md`. How we ship it: `docs/DEPLOYMENT.md`.
