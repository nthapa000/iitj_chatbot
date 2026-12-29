# AskIITJ build plan

> Built from the deck (`docs/input/`) and `docs/DESIGN.md`. The method comes from secureShield; the content is this project's. One person builds it, so there are no tracks: **phases** (milestones you can demo), **PRs** (one branch each) and **sub-tasks** (one commit each).

## 0. How this plan works
- **Phase:** a milestone you can show someone. Each ends with a demo and an exit check.
- **PR:** one branch `p<phase>/<pr>-<topic>`, one coherent vertical piece with its tests, eval (when relevant) and docs. Start one with `/start-task <PR id>`.
- **Sub-task:** one commit of about 30 to 90 minutes, with a suggested Conventional Commit subject (AGENTS.md §7) and a **Verify** line that proves it works. Tick the Done box when it is committed.
- **Each PR block lists:** branch, size, goal, covers (FR, NFR, component ids), depends on, learn first (deck pages to read before coding), sub-tasks, tests, eval, docs to update, done when.
- **Size:** S = 1 to 2 focused days, M = 3 to 4, L = 5 or more. Rough guides for planning, not deadlines.
- **Order rules:**
  1. Deploy early (P1) so deployment is learned in small steps, not in one big push at the end.
  2. Build the golden set and eval harness (P3) **before** tuning retrieval or prompts, so every later change is measured.
  3. Fake providers first, real providers behind config: tests never need keys or money.
  4. The riskiest modules (AGENTS.md §3 rule 13) get plan mode and an extra self-review.
- **After each PR:** `/pre-push`, push, PR, `/review-pr` in a fresh session, CI green, merge, `/deploy-check` once production exists, then update `docs/STATUS.md`.

## 1. Phases
| Phase | Goal | PRs | Demo at the end | You learn |
|---|---|---|---|---|
| P0 Setup | rules, docs, plan | 0.1 | this repo | how the repo is organised |
| P1 Walking skeleton | a stub chat streaming end to end, deployed on Vercel | 1.1 to 1.4 | a public URL streaming a fake answer | FastAPI, SSE, Vercel previews, env vars, Marketplace DBs, CI |
| P2 Corpus and ingestion | official documents crawled, parsed, versioned, chunked and indexed | 2.1 to 2.6 | search the real index from a CLI | crawling etiquette, PDF and OCR parsing, versions, Postgres queues, pgvector |
| P3 Evaluation foundation | golden set v0 and retrieval metrics with a baseline | 3.1, 3.2 | a report you can explain case by case | golden sets, recall, MRR, nDCG, splits |
| P4 Retrieval | hybrid search, cohort filters, rerank, vendors chosen by data | 4.1, 4.2 | recall@10 >= 90% on dev | BM25, RRF, filters, cross-encoders, ablations |
| P5 Answering | cited, verified answers with honest fallbacks | 5.1 to 5.4 | real answers with citations and a "verified" tick | prompting, structured output, fallbacks, faithfulness, LLM judges |
| P6 Product | sign-in, chat UI, history, feedback, source viewer, list lookup | 6.1 to 6.5 | the app a student would use | OIDC, JWT, rate limits, streaming UI |
| P7 Cache and performance | four caches, latency budget, load test, degradation | 7.1, 7.2 | load test report | caching and invalidation, p95, Little's law |
| P8 Observability and operations | traces, metrics, alerts, SLOs, runbooks, privacy | 8.1 to 8.3 | dashboards and a runbook drill | OpenTelemetry, SLOs, incident handling, DPDP basics |
| P9 Release | CI eval gate, canary, learning loop, launch readiness | 9.1, 9.2 | a gated release with rollback | release engineering for AI systems |
| P10 Optional | admin console, LoRA, ERP, AWS, library catalogue | 10.1 to 10.5 | per item | fine-tuning, AWS |
| P11 My Mail | a student connects their own college mailbox and asks about it; a deadlines page | step A, 11.1 to 11.5 | "when is my fee due?" answered from the student's own mail | OAuth scopes, consent, privacy by design |

## 2. Dependencies
```mermaid
flowchart LR
  P01[0.1] --> P11[1.1] --> P12[1.2] --> P13[1.3] --> P14[1.4]
  P11 --> P21[2.1] --> P22[2.2] --> P23[2.3] --> P24[2.4] --> P25[2.5] --> P26[2.6]
  P12 --> P26
  P26 --> P31[3.1] --> P32[3.2] --> P41[4.1] --> P42[4.2]
  P42 --> P51[5.1] --> P52[5.2] --> P53[5.3] --> P54[5.4]
  P14 --> P61[6.1]
  P52 --> P62[6.2]
  P61 --> P63[6.3]
  P62 --> P63
  P62 --> P64[6.4]
  P24 --> P65[6.5]
  P61 --> P65
  P53 --> P71[7.1] --> P72[7.2]
  P52 --> P81[8.1] --> P82[8.2]
  P62 --> P83[8.3]
  P54 --> P91[9.1]
  P82 --> P91
  P91 --> P92[9.2]
  P63 --> P92
  SA[Step A] --> P111[11.1] --> P112[11.2] --> P113[11.3] --> P114[11.4] --> P115[11.5]
  P61 --> P111
  P63 --> P111
  P42 --> P113
  P54 --> P113
  P83 --> P111
```
- PR 1.4 can run in parallel with P2 if you want production early; P6 can start once PR 5.2 is merged.

## 3. Coverage
Every requirement and component, and the PRs that build it.
| ID | PRs | ID | PRs |
|---|---|---|---|
| FR1 | 1.2, 1.3, 5.2, 6.3 | NFR1 | 5.2, 5.3, 5.4, 9.1 |
| FR2 | 2.4, 4.1, 5.1, 6.1, 6.3 | NFR2 | 5.2, 7.1, 7.2, 8.1 |
| FR3 | 5.1, 6.3 | NFR3 | 1.4, 7.2, 8.2, 9.1 |
| FR4 | 4.2, 5.1, 5.2, 6.3 | NFR4 | 7.1, 7.2 |
| FR5 | 2.2, 2.6, 7.1, 8.2 | NFR5 | 2.2, 2.6, 8.2 |
| FR6 | 2.3, 2.5, 6.2, 6.4 | NFR6 | 3.1, 3.2, 4.1, 4.2 |
| FR7 | 6.2, 6.3, 9.2 | NFR7 | 2.4, 5.3, 6.2, 8.3 |
| FR8 | 1.3, 6.1, 6.3 | NFR8 | 1.1, 1.4, 5.3, 6.1, 8.3 |
| FR9 | 6.2, 6.3, 8.3 | NFR9 | 1.2, 4.2, 5.2, 7.1, 7.2 |
| FR10 | 6.2 | NFR10 | 2.3, 3.1, 4.2, 5.4 |
| FR11 | 2.2 (crawl status data), 10.1 | NFR11 | 1.1, 1.2, 5.2, 8.1 |
| FR12 | 2.1, 2.4, 2.6 (CLI), 10.1 | | |
| FR13 | 9.2 (scripts), 10.1 | | |
| FR14 Ask my mail (enters DESIGN in 11.1) | 11.2, 11.3, 11.5 | FR15 My deadlines (enters DESIGN in 11.1) | 11.4, 11.5 |

| Component | PRs | Component | PRs |
|---|---|---|---|
| C0 Scheduler | 2.1, 2.2 | C9 Hybrid retrieval | 4.1 |
| C1 Crawler | 2.2 | C10 Rerank | 4.2 |
| C2 Parser | 2.3 | C11 Generation, LLM gateway | 1.2, 5.2 |
| C3 Clean, metadata, versions | 2.1, 2.4 | C12 Guardrails | 5.3 |
| C4 Chunking | 2.5 | C13 Caching | 7.1 |
| C5 Contextual enrichment | 2.5 | C14 Memory | 5.1 |
| C6 Embed and index | 2.6 | C15 Evaluation loop | 3.1, 3.2, 5.4, 9.1, 9.2 |
| C7 Gateway, identity | 6.1 | C16 Observability | 1.1, 8.1, 8.2 |
| C8 Query understanding | 5.1 | C17 Mailbox (enters DESIGN in 11.1) | 11.2 to 11.5 |

---

## P0 Setup

### PR 0.1 · Repo setup · S
- **Branch:** none; the first commit on `main` is the only direct commit ever.
- **Goal:** agent rules, slash commands, templates, docs and the empty layout. No product code.
- **Covers:** all (planning). **Depends on:** nothing.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 0.1.1 | Write AGENTS.md, CLAUDE.md, `.claude/`, `.github/` templates, docs, ADRs, empty layout | `chore: add project plan, agent rules and templates` | `python -m json.tool .claude/settings.json`; `head -1 CLAUDE.md` is `@AGENTS.md` | [x] |
| 0.1.2 | Create the GitHub repo, push `main`, protect `main` (PR required; CI required after PR 1.4) | no commit | `gh repo view` | [x] |
| 0.1.3 | Accounts ready: Vercel, an embedding provider, one LLM provider (Groq or OpenAI). Keys stay in a password manager, never in files | no commit | you can sign in to each | [ ] |
| 0.1.4 | Ask the institute's web team about crawling (DESIGN §21 Q1); meanwhile crawl politely for development only | no commit | reply logged in STATUS.md (owner decided no permission is needed, D-027) | [x] |
- **Done when:** the first commit is on GitHub and `/sync` works.

---

## P1 Walking skeleton

### PR 1.1 · Backend skeleton · M
- **Branch:** `p1/1.1-backend-skeleton`
- **Goal:** a FastAPI app with the shared plumbing every later PR uses, running locally against Postgres, Qdrant and Redis.
- **Covers:** NFR11 (request id), NFR8 (secret hygiene), C16 (log base). **Depends on:** 0.1.
- **Learn first:** deck p13 (API), p65 and p66 (stores).

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 1.1.1 | uv project, FastAPI app factory, settings from env, `GET /healthz` | `feat(api): add fastapi app with settings and health check` | `make test m=shared`; `curl localhost:8000/healthz` | [x] |
| 1.1.2 | Error envelope (DESIGN §8.4), request id middleware, JSON logs | `feat(shared): add error envelope, request id and json logs` | tests for 404, 422, 500 envelopes and request id echo | [x] |
| 1.1.3 | docker compose (Postgres 16, Qdrant, Redis 7) and Makefile (up, down, logs, api, test, lint, fmt, migrate) | `build: add local stack and makefile` | `make up && make test` | [x] |
| 1.1.4 | Async SQLAlchemy session, Alembic baseline, `GET /readyz` with timeouts per dependency | `feat(api): add database session, migrations and readiness check` | stop Redis: `/readyz` is 503 and names Redis | [x] |
| 1.1.5 | ruff, import-linter (modules only through `public.py`), pre-commit (ruff, prettier, gitleaks), `shared.clock`, `shared.masking` with tests | `chore: add lint, import rules and pre-commit hooks` | `make lint`; `pre-commit run --all-files` | [x] |
- **Tests:** `backend/tests/shared/`. **Eval:** none. **Docs:** README "Run locally", STATUS.
- **Done when:** a fresh clone with `cp .env.example .env` passes `make up && make test && make lint`.

### PR 1.2 · LLM gateway skeleton and stub chat stream · M
- **Branch:** `p1/1.2-llm-gateway`
- **Goal:** one module owns every model call; `/v1/chat` streams contract-shaped SSE events.
- **Covers:** C11 (gateway), FR1 (stream shape), NFR9 (cost log), NFR11. **Depends on:** 1.1.
- **Learn first:** deck p55, p56 (prefill, decode, KV cache), p77 (circuit breaker).

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 1.2.1 | Gateway interface `complete`, `stream`, `parse`, `embed`, `rerank` with `fake` and `down` providers | `feat(llm_gateway): add provider interface with fake and down clients` | fake is deterministic; down raises `UPSTREAM_UNAVAILABLE` | [x] |
| 1.2.2 | Prompt loader: `prompts/<feature>/<name>.v<n>.md` with YAML header, input check | `feat(llm_gateway): load versioned prompt files` | sample prompt loads; bad header fails | [x] |
| 1.2.3 | OpenAI-compatible provider (OpenAI, Groq, Vercel AI Gateway by base URL): 8 s timeout, one retry, token and cost accounting | `feat(llm_gateway): add openai-compatible provider with timeout and cost log` | respx tests for timeout, retry, cost; one manual real call | [x] |
| 1.2.4 | `parse()`: JSON validated with Pydantic, one retry with the error, then a fallback signal | `feat(llm_gateway): validate structured output with one retry` | fake returns invalid then valid | [x] |
| 1.2.5 | Stub `POST /v1/chat` emitting `meta`, `token`, `final` events (DESIGN §8.2) | `feat(chat): stream stub answers over sse` | `curl -N`; contract test on the final event | [x] |
- **Done when:** fake provider streams contract-shaped events; with a real key the same endpoint streams real tokens (no retrieval yet).
- **Open in 1.2.3:** the one manual call with a real key. It needs an account and key (PR 0.1.3); everything else in 1.2 is built and tested with respx and fake providers.

### PR 1.3 · Frontend shell · M
- **Branch:** `p1/1.3-web-shell`
- **Goal:** a PWA that streams the stub answer.
- **Covers:** FR1 (UI), FR8 (placeholder). **Depends on:** 1.2.
- **Learn first:** deck p16, p17 (wireframes).

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 1.3.1 | Vite + React + TypeScript, router, layout, ESLint, Prettier, PWA manifest | `feat(web): add vite react app shell` | `make web-build` | [x] |
| 1.3.2 | SSE client over `fetch` (POST, stream reader, event parser, abort) | `feat(web): add sse client for chat stream` | vitest on a recorded stream | [x] |
| 1.3.3 | Chat page: messages, streaming text, final event, error state | `feat(web): add chat page streaming the stub answer` | type a question, watch it stream | [x] |
| 1.3.4 | i18n (en, hi), cohort chip placeholder, "unofficial student project" footer | `feat(web): add i18n and cohort chip placeholder` | switch language in the UI | [x] |

### PR 1.4 · CI and first Vercel deploy · M
- **Branch:** `p1/1.4-ci-deploy`
- **Goal:** every PR gets CI and a preview URL; production serves the stub chat.
- **Covers:** NFR3 (deploy hygiene), NFR8 (secret scanning). **Depends on:** 1.3.
- **Learn first:** `docs/DEPLOYMENT.md` §0 to §5.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 1.4.1 | GitHub Actions: lint, backend tests (fake providers), gitleaks, frontend build | `ci: add lint, test, secret scan and build workflow` | green check on the PR | [x] |
| 1.4.2 | Vercel project with Services (web + api); `vercel dev` locally | `build(deploy): add vercel services config` | `vercel dev` serves both (could not run on Windows, D-020; verified on the preview deploy instead) | [x] |
| 1.4.3 | Marketplace Neon and Upstash, env vars with `vercel env add` (you run it); Qdrant Cloud deferred (D-021) | `docs(deploy): record environments and variables` | `vercel env ls` shows the names in DEPLOYMENT §4b | [x] |
| 1.4.4 | `make migrate` against a remote database (no new target, D-022); preview deploy; `/deploy-check pre preview` | `docs(deploy): document remote migrations` | preview `/readyz` is 200 | [x] |
| 1.4.5 | First production deploy (you run it); `/deploy-check post prod`; one rollback drill | `docs(deploy): record first production deploy` | smoke test passes; rolled back and forward once | [x] |
- **Done when:** P1 demo: a production URL streams a fake answer; you can explain preview vs production and roll back.

---

## P2 Corpus and ingestion

### PR 2.1 · Corpus data model, job queue, object store · M
- **Branch:** `p2/2.1-corpus-queue`
- **Goal:** the tables, queue and storage every ingestion stage writes to.
- **Covers:** C3 (data), C0 (queue), FR12 (status model), NFR11. **Depends on:** 1.1.
- **Learn first:** deck p35 (SKIP LOCKED), p66, p67.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 2.1.1 | Migrations: sources, documents, document_versions, version_links, chunks, retire_overrides (DESIGN §9.1) | `feat(corpus): add corpus tables` | migration up and down; columns match DESIGN | [x] |
| 2.1.2 | Jobs table and queue: enqueue (dedup key), claim with `FOR UPDATE SKIP LOCKED`, complete, fail with backoff, dead after 3 | `feat(ingestion): add postgres job queue with skip locked` | 3 workers, 50 jobs, each done exactly once, 5 runs in a row | [x] |
| 2.1.3 | ObjectStore: local folder (Vercel Blob in PR 2.6, D-028), key `raw/{sha256}.{ext}` | `feat(ingestion): add object store for raw files` | same bytes give the same key | [x] |
| 2.1.4 | Worker loop: poll, dispatch by stage, graceful SIGTERM, heartbeat | `feat(ingestion): add worker loop with graceful shutdown` | SIGTERM finishes the current job, then exits | [x] |
| 2.1.5 | `data/sources/sources.yaml`, `contacts.yaml`, exclusion patterns; `make sources` | `feat(corpus): add source allow-list and contacts` | running it twice changes nothing | [x] |

### PR 2.2 · Crawler and scheduler · L
- **Branch:** `p2/2.2-crawler`
- **Goal:** fetch only what changed, politely, on a schedule.
- **Covers:** C0, C1, FR5, FR11 (crawl status data), NFR5. **Depends on:** 2.1.
- **Learn first:** deck p36, p22, p28; `docs/DATASET.md` §11.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 2.2.1 | Polite fetcher: allow-list, robots.txt cache, 1 req/s per host, backoff on 429 and 5xx, user agent with contact, size and type limits | `feat(crawler): add polite fetcher` | respx: robots disallow, 429 backoff, oversize refused | [x] |
| 2.2.2 | Conditional GET and sha256 check; new version and parse job; URL decoder (upload month, slug, id) | `feat(crawler): detect changes with etag and content hash` | 304, same-hash and new-hash paths | [x] |
| 2.2.3 | Frontier and link extraction: seeds, sitemaps, allow-list links, login-marker skip, retire after 404 twice | `feat(crawler): add frontier, link extraction and retire on 404` | recorded HTML fixtures | [x] |
| 2.2.4 | Crawl plans (notices 15 min, pages daily, full weekly), protected `POST /internal/schedules/{plan}`, Vercel Schedules config | `feat(scheduler): enqueue crawl plans on a schedule` | `make crawl plan=notices` locally | [x] |
| 2.2.5 | First real crawl from your machine: all public information, politely, however long it takes (owner decision D-036, replaces the old limit of about 50 URLs) | `docs(crawler): record first crawl report` | `docs/evidence/first-crawl.md`: counts, types, failures | [x] |
- **Tests:** never hit the live site in tests; use recorded fixtures.
- **Done when:** a changed file creates a new version and a parse job; an unchanged one costs one 304.

### PR 2.3 · Parser · L
- **Branch:** `p2/2.3-parser`
- **Goal:** every file becomes one common document tree with structure, page and bbox.
- **Covers:** C2, FR6 (page and bbox), NFR10 (Hindi). **Depends on:** 2.2.
- **Learn first:** deck p27 (legacy Hindi fonts), p37, p24; STATUS D-037 (OCR and tables, first-crawl evidence, MinerU test).
- **PDF route (owner direction, D-037):** the first **bulk** run reads every stored PDF, text layer or scanned, once on the college GPU server with an open-source layout model. After launch, **every new or changed** PDF and Office file from the scheduled crawls goes to the hosted **MinerU API**. PyMuPDF runs on every PDF as a free helper (2.3.2: page count, text layer, hidden text, numbers for the cross-check) and gives a temporary fallback tree for text-layer PDFs when the API fails (2.3.3); scans wait for the next GPU batch. HTML keeps its own parser (2.3.1: selectolax or beautifulsoup4 with trafilatura), owner decision 2026-12-19. The bulk GPU run (2.3.6) is a separate manual job: after all crawling ends, the owner copies the stored PDFs to the college server over ssh, runs the script there, and copies the output back; it is not part of the laptop workflow. The ADR in 2.3.4 confirms the model before any of this is built; it replaces the old Tesseract sub-task if accepted.
- **Split (owner decision, D-044):** PR 2.3 is built in two parts. **2.3a** (branch `p2/2.3-parser`): 2.3.1, 2.3.2, 2.3.3, 2.3.9, a parse stage handler for the queued `parse` jobs, and 2.3.10; local tools only, no OCR service. Then a `contract-change` PR for 2.3.4 (OCR comparison, ADR, DESIGN §5/§12/§20, `MINERU_API_TOKEN`). Then **2.3b**: 2.3.5, 2.3.6, 2.3.8, and **2.3c** (`contract-change`, adds settings and a table): 2.3.7. Sub-tasks are ticked as each part lands.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 2.3.1 | Document tree (heading, para, table, list; level, text, page, bbox, lang) and HTML parser | `feat(parser): add document tree and html parser` | fixture pages give the expected trees | [x] |
| 2.3.2 | PyMuPDF helper pass on every PDF (not the main reader): page count (split files over the MinerU page limit with `page_ranges`), text layer yes or no, hidden text (white or tiny fonts) flagged and stripped, the stored numbers and dates with their position on the page | `feat(parser): add pymupdf helper pass for every pdf` | page count and text-layer flag on fixtures; hidden-text fixture flagged and removed | [x] |
| 2.3.3 | PyMuPDF fallback tree for text-layer PDFs (headings, clause numbers, page, bbox; `find_tables()` with headers carried across pages), used only when the layout OCR result is missing, marked lower quality and replaced when MinerU or the GPU batch returns | `feat(parser): add pymupdf fallback tree with tables` | fee table fixture gives rows with header names; a two-page table keeps its header on page 2 | [x] |
| 2.3.4 | OCR comparison (D-051): MinerU output for all 2,505 PDFs against our PyMuPDF trees (numbers, dates, headings, tables, text per page, by file kind) plus a hand check of about 10 files; the other engines (Chandra OCR 2, PaddleOCR-VL, Qwen3-VL-8B, Docling) only as a licence and cost table in the ADR; check licences; then the ADR and a `contract-change` PR (DESIGN §5, §12, §20; `.env.example` gets `MINERU_API_TOKEN`) | `docs(adr): choose the layout ocr model for pdfs` | `docs/evidence/ocr-comparison.md`; ADR Accepted | [x] |
| 2.3.5 | Import layout-OCR output (MinerU `content_list.json`: blocks, HTML tables, page, bbox) into the document tree; raw output stored once in the object store by sha256, model and version, so re-chunking never re-runs OCR | `feat(parser): import layout ocr output into the document tree` | recorded bank-notice output gives the 6-row table with page and bbox; importing twice gives the same tree; a table over two pages is never cited with only its first page | [x] |
| 2.3.6 | Bulk OCR on the college GPU server (cn01, two A30 24 GB): an offline script runs the chosen model over every stored PDF, then the import of 2.3.5. **Run by the owner by hand, separately from the VS Code work on the laptop:** start only after all crawling is done; ssh to the server, copy the stored PDFs there (`backend/data/blob/raw/*.pdf`, named by sha256), run the script there, then copy the OCR output back and import it on the laptop. The script must therefore take plain folder paths (input, output), need no database, and be resumable by sha256  Done: the server agent wrote and ran the script on the server (D-049); the repo holds only the import, `backend/scripts/import_mineru.py` | `feat(parser): import the bulk ocr output` | every stored PDF has a tree; run report (pages, time, failures) in evidence | [x] |
| 2.3.7 | MinerU API client for every new and changed PDF and Office file: upload the stored bytes (not the URL), poll, download; token from `MINERU_API_TOKEN`, timeout, daily page budget, one place in code; API down, over quota or token expired (tokens last 90 days) puts the file in `needs_review` for the next GPU batch | `feat(parser): parse new pdfs with the mineru api` | respx tests with invented answers (the first real call waits for the owner's OK, D-056); `down` and expired-token paths go to `needs_review` | [x] |
| 2.3.8 | Checks (D-052, D-055), on the numbers (commas ignored, layout ignored). Per block: every number of an OCR block must be printed at the block's own place, as often as the block has it, with dates and decimals as a whole; a block that fails or holds hidden text is replaced by the exact PDF table or lines, and a failing Hindi block is left out and counted. Per file: quality is the share of the PDF's numbers that were also read, where letterheads, page numbers and footers count as read. Scans have no text layer, so only their quality score counts (under 0.8 goes to `needs_review`). Plus the D-037 table sanity signals (ragged columns, empty cells, numeric columns), because the number check cannot see a number in the wrong row | `feat(parser): cross-check ocr numbers and score quality` | flattened-but-same-numbers fixture passes; a block with a changed digit is replaced by the PDF text; a dropped letterhead costs no quality | [x] |
| 2.3.9 | Normalise: Kruti Dev detection and conversion, hyphenation, broken lines, superscripts ("30thOctober"), language per block | `feat(parser): fix legacy hindi fonts and normalise text` | gibberish sample becomes Unicode Hindi | [x] |
| 2.3.10 | Parse report: method, model and version, quality, blocks, tables and flags per document | `feat(parser): add parse quality report` | `make parse-report`; worst 10 reviewed and logged | [x] |
- **Tests:** never call MinerU or any OCR service in tests; recorded responses in `backend/tests/fixtures/`.
- **Done when:** every crawled file has a tree, a method and a quality score; low-quality files are flagged, not indexed; new PDFs are parsed through the MinerU API with a working fallback.

### PR 2.4 · Clean, metadata and versions · L (riskiest)
- **Split (D-057):** three PRs, one after the other: **2.4a** `p2/2.4a-clean`, **2.4b** `p2/2.4b-privacy`, **2.4c** `p2/2.4c-versions`. All are `contract-change`.
- **Goal:** clean text, then label it: what it is, who it applies to, since when, and what it replaces.
- **Covers:** C3, FR2, FR12, NFR7. **Depends on:** 2.3.
- **Learn first:** deck p38, p39 (MinHash), p40 (versions and cohorts).

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 2.4.1 | (2.4a) HTML parser keeps text in nested lists and FAQ buttons and drops the site menus; pages without content are skipped (error, default and empty pages, excluded addresses); a short list of patterns for lines that change on every visit (D-061); merged cells of web tables (D-062) | `feat(clean): remove menus and pages without content` | footer and login marker gone, body kept, event text kept | [x] |
| 2.4.2 | (2.4a) Same cleaned text means one indexed document (D-059); Hindi pages linked to their English page; a page is a new version only when its cleaned text changed | `feat(clean): index each text once` | re-uploaded circular is linked, not duplicated; two years of one notice stay two documents | [x] |
| 2.4.3 | (2.4c) Rules for doc_type, authority, title, office and published date (letterhead only); `closes_on` for one clear deadline, so an expired deadline is never shown as open (D-038) | `feat(clean): label documents with rules` | table-driven tests over real titles; the bank notice closes on 10 Nov 2026 | [x] |
| 2.4.4 | Small-LLM fallback for gaps: postponed until the accuracy check shows a need (D-060) | `feat(clean): fill metadata gaps with a small llm` | fake and `down` provider paths | [ ] |
| 2.4.5 | (2.4c) Rule register (`data/sources/rule_register.yaml`, D-058), `resolve_rules`; no detector for "in supersession of" (D-064) | `feat(corpus): resolve the rules of a cohort` | MTech July 2021 gets the 2019 regulations, the 26.10.2020 notification and Circulars 51 and 52; MTech July 2025 gets the 2022 PG regulations and the circulars; BTech July 2025 gets branch change at 8.5; MBA gets none | [x] |
| 2.4.6 | (2.4b) Personal data masked, office contacts kept; student lists lose their rows; exclusions by topic (D-038): equipment, works and vendor tenders, recruitment, salary lists and RTI replies out, mess, canteen and transport tenders and bank notices kept as low-authority `notice` | `feat(clean): mask personal data` | personal phone masked, office email kept, equipment tender excluded, mess tender kept, list notice kept without names | [x] |
- **Eval:** metadata accuracy on 50 hand-labelled documents, recorded in `docs/evidence/metadata-accuracy.md`.
- **Done when:** each version has doc_type, authority, `applies_to` (or generic, or waiting for review) and clean text.

### PR 2.5 · Chunking and context headers · M
- **Branch:** `p2/2.5-chunking`
- **Goal:** cut along the document's own seams and give every chunk its missing context.
- **Covers:** C4, C5, FR6. **Depends on:** 2.4.
- **Learn first:** deck p41, p42, p43 (contextual retrieval).

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 2.5.1 | Clause chunks: split above 450 tokens with 1 to 2 sentence overlap, merge below 80; section_path, prev, next | `feat(chunking): chunk by clause with size limits` | 6.2, 6.3 and 6.4 become separate chunks | [x] (numbered clauses are never merged, D-068) |
| 2.5.2 | Table-row chunks with repeated header, whole-table chunk, notice chunks (title, date, first paragraph) | `feat(chunking): add table-row and notice chunks` | fee row reads "Admission Fee (One Time) 3,800" with headers | [x] (rows only for fee tables, D-069) |
| 2.5.3 | Small-to-big parents (max 1,200 tokens) and stable chunk ids (UUID v5) | `feat(chunking): add parent links and stable chunk ids` | re-run gives identical ids | [x] |
| 2.5.4 | Context header template; optional LLM sentence (`context.v1.md`, max 50 tokens) only for chunks that point outside themselves | `feat(chunking): add contextual headers` | "Such students shall pay..." gets a sentence; others template only | [x] template; sentence postponed (D-070) |
| 2.5.5 | Chunk stats report: token distribution, kinds, chunks per document | `feat(chunking): add chunk stats report` | outliers reviewed and logged | [x] |

### PR 2.6 · Embed, index and run the worker in production · L
Two pull requests (D-076): 2.6a is 2.6.1 to 2.6.6 (the index); 2.6b is 2.6.7 (the worker in production), which needs the owner's accounts and tokens.
- **Branch:** `p2/2.6-index-worker`
- **Goal:** a searchable index that updates itself on schedule, with a kill switch.
- **Covers:** C6, FR5, FR12, NFR5. **Depends on:** 2.5, 1.2.
- **Learn first:** deck p44, p45 (embeddings), p46 (HNSW), p51 (BM25); ADR 0003.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 2.6.1 | Embeddings in the gateway: fake (deterministic), hosted provider by config, batches of 64 | `feat(llm_gateway): add embeddings with batching` | fake is deterministic; respx tests | [x] |
| 2.6.2 | Sparse vectors: tokenizer for en, hi, Hinglish; term frequencies; IDF at query time | `feat(indexing): add bm25-style sparse vectors` | "M.Des." stays one token; Hindi tokens kept | [x] |
| 2.6.3 | Index tables: `index_versions`, `index_points` (halfvec with HNSW, sparsevec, filter fields) and `audit_log` (D-072, ADR 0005) | `feat(retrieval): keep the search index in postgres with pgvector` | migration up and down; columns match DESIGN §9.2 | [x] |
| 2.6.4 | Delta upserts and deletes; `index_version` on chunks; only chunks of `indexable_versions`, and a chunk job for every indexable version without chunks (D-071) | `feat(indexing): upsert changed chunks and remove retired ones` | running twice keeps the same point count | [x] |
| 2.6.5 | Blue-green rebuild: build, check, swap alias `live`, keep the old one 7 days; `make reindex` | `feat(indexing): add blue-green rebuild with alias swap` | swap and swap back locally | [x] |
| 2.6.6 | Kill switch: `make retire doc=`, `make pin doc=`, audit row, gone from `live` in under 1 minute | `feat(corpus): add retire and pin commands` | retire, then search finds nothing from it | [x] |
| 2.6.7 | Worker image on the runtime ADR 0003 picks (Python; OCR runs on the college GPU or the MinerU API, so no OCR engine in the image unless the 2.3.4 ADR keeps one); `MINERU_API_TOKEN` added to Vercel by the owner; first full crawl; measured inventory | `build(ingestion): add worker image and production runtime` | DATASET §3 "Measured" column filled; ADR 0003 Accepted | [ ] |
- **Done when:** P2 demo: production ingests on schedule, a changed notice is searchable within the hour, and `make trace` style search works from a CLI.

---

## P3 Evaluation foundation

### PR 3.1 · Golden set v0 · M
- **Branch:** `p3/3.1-golden-v0`
- **Goal:** the exam the system must pass, verified by you against the PDFs.
- **Covers:** C15, NFR6, NFR10, FR2, FR4. **Depends on:** 2.6.
- **Learn first:** deck p30, p62; `docs/EVALS.md` §4 and §5.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 3.1.1 | Case schema (Pydantic) and `make golden-check` (schema, duplicates, split counts, expiry) | `feat(evals): add golden case schema and checker` | an invalid case is rejected | [x] |
| 3.1.2 | Labelling CLI: search, show top 10, pick gold spans, propose must_contain | `feat(evals): add labelling cli` | label 5 cases end to end | [x] |
| 3.1.3 | Synthetic drafts per key document (`golden/draft.v1.md`), saved as `draft` | `feat(evals): draft golden cases from documents` | drafts appear, none counted | [x] |
| 3.1.4 | Hash split, expiry on supersede, gold span resolver | `feat(evals): add hash split, expiry and span resolution` | split stable across runs; unresolved spans reported | [x] |
| 3.1.5 | v0 content: about 150 verified cases + 30 adversarial in the p30 proportions | `test(golden): add golden set v0` | `make golden-check` green; counts per category | [ ] |

### PR 3.2 · Eval harness and retrieval metrics · M
- **Branch:** `p3/3.2-eval-harness`
- **Goal:** `make eval s=retrieval` gives a report you can explain case by case, and a baseline to beat.
- **Covers:** C15, NFR6, NFR10. **Depends on:** 3.1.
- **Learn first:** deck p63; `docs/EVALS.md` §2, §8.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 3.2.1 | Runner: load split, run retrieval, collect ranked ids and scores per case | `feat(evals): add eval runner for retrieval` | runs in fake mode in CI | [x] |
| 3.2.2 | Metrics recall@k, hit@k, MRR, nDCG, with EVALS §2 examples as unit tests | `feat(evals): add retrieval metrics` | tests reproduce EVALS §2: recall@3 0.50, recall@5 1.00, MRR 0.583, nDCG@5 0.685 | [x] |
| 3.2.3 | Slices (category, language, cohort trap), `report.md`, `report.json`, flipped cases | `feat(evals): add sliced reports` | sample report reviewed | [x] |
| 3.2.4 | Baselines, compare, `gates.yaml` (recall report-only for now) | `feat(evals): compare runs with a baseline` | a 3-point drop is flagged | [x] |
| 3.2.5 | First baseline: dense only, real embeddings, dev split; blue-green refuses to swap to a worse index | `test(evals): record dense-only retrieval baseline` | `docs/evidence/eval-retrieval-baseline.md` | [ ] |
- **Done when:** P3 demo: you walk through the report and explain three failing cases with `/eval`.

---

## P4 Retrieval

### PR 4.1 · Hybrid search with cohort filters · M (riskiest)
- **Branch:** `p4/4.1-hybrid-search`
- **Goal:** search by meaning and exact words, inside the student's rules.
- **Covers:** C9, FR2, NFR6, NFR10. **Depends on:** 3.2.
- **Learn first:** deck p50, p51 (BM25), p52 (RRF), p46 (filters and HNSW).

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 4.1.1 | Filter builder (pure): status, programs, mode, enrolment range or generic | `feat(retrieval): build cohort filters` | table tests for July 2021 vs July 2025 M.Tech | [x] |
| 4.1.2 | Hybrid query: dense top 50 + sparse top 50, RRF, top 30 | `feat(retrieval): add hybrid search with rrf` | RRF unit test with the p52 table (order A, C, B, D) | [x] |
| 4.1.3 | Boosts (authority 1; recency for notices only); zero results means NOT_FOUND (no retry, D-082) | `feat(retrieval): add authority and recency boost` | a newer notice never outranks a rule | [x] |
| 4.1.4 | `make trace q=... cohort=...` (the retrieval part of `/trace-answer`) | `feat(scripts): add retrieval trace cli` | prints dense, sparse and fused lists | [x] |
| 4.1.5 | Experiments E1 (dense vs sparse vs hybrid) and E2 (filters on vs off) | `test(evals): record retrieval ablation` | `docs/evidence/ablation-retrieval.md` | [ ] |
- **Eval:** retrieval suite; expect recall@10 above the dense baseline and the cohort-trap slice up.

### PR 4.2 · Rerank and vendor bake-off · M
- **Branch:** `p4/4.2-rerank`
- **Goal:** read the 30 candidates carefully, keep the best 6, and choose vendors with data.
- **Covers:** C10, FR4, NFR6, NFR9, NFR10. **Depends on:** 4.1.
- **Learn first:** deck p53, p54 (bi-encoder vs cross-encoder).

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 4.2.1 | Rerank in the gateway: fake and 2 hosted adapters by config, timeout, fallback to RRF top 6 | `feat(llm_gateway): add rerank providers with fallback` | `down` provider returns RRF order | [x] |
| 4.2.2 | Rerank stage: top 6, max 2 per document, min score, NOT_FOUND signal, content-gap log | `feat(retrieval): rerank to six passages` | diversity cap and threshold tests | [x] |
| 4.2.3 | E3 threshold sweep: recall@6 vs refusal recall vs false refusals; pick per vendor | `test(evals): sweep rerank threshold` | curve table in evidence; decision logged | [ ] |
| 4.2.4 | E4 bake-off: 2 to 3 embedders x 2 rerankers on dev, Hindi slice, latency, cost | `docs(adr): choose embedding and rerank providers` | the ADR Accepted | [ ] |
| 4.2.5 | E5 header ablation; switch the recall@10 gate on | `test(evals): record header ablation and enable recall gate` | `gates.yaml` recall gate active | [ ] |
- **Done when:** P4 demo: recall@10 >= 0.90 on dev, or a logged decision with the gap and the plan to close it.

---

## P5 Answering

### PR 5.1 · Query understanding and memory · M
- **Branch:** `p5/5.1-understanding-memory`
- **Goal:** turn messy chat into a clean search request; remember the chat cheaply.
- **Covers:** C8, C14, FR2, FR3, FR4. **Depends on:** 4.2.
- **Learn first:** deck p49, p61, p17.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 5.1.1 | Rewrite prompt, RewriteOutput, one retry, fallback to the raw message | `feat(understanding): rewrite follow-ups into standalone questions` | "aur PhD walon ke liye?" becomes the PhD hostel fee question (recorded fake) | [x] |
| 5.1.2 | Skip rule for clear first questions | `perf(understanding): skip rewrite for clear first questions` | no model call counted | [x] |
| 5.1.3 | Intent routing (personal to ERP card, off-topic, chit-chat) and clarify when the cohort decides the answer | `feat(understanding): route intents and ask clarifying questions` | each p17 state | [x] |
| 5.1.4 | Memory: last 4 turns in Redis (2 h), summary every 4 turns, topic switch drops it, reload from Postgres | `feat(memory): keep recent turns and a rolling summary` | Redis down still works (reload from Postgres moves to 5.2.5) | [x] |
| 5.1.5 | About 20 multi-turn golden dialogues | `test(golden): add multi-turn dialogues` | eval slice exists | [x] 20 drafts, owner to verify |

### PR 5.2 · Generation · L (riskiest)
- **Branch:** `p5/5.2-generation`
- **Goal:** a short, cited answer, streamed, never dependent on one vendor.
- **Covers:** C11, FR1, FR4, NFR1, NFR2, NFR9, NFR11. **Depends on:** 5.1.
- **Learn first:** deck p55, p56, p19.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 5.2.1 | Answer prompt v1 and builder: stable prefix, fenced passages, cohort line, small-to-big expansion | `feat(generation): build the answer prompt` | snapshot test of the layout | [x] |
| 5.2.2 | Orchestrator: understand, search, rerank, prompt, stream, final event; early `sources` event | `feat(chat): answer questions end to end over sse` | contract tests for every status with fakes | [x] |
| 5.2.3 | NOT_FOUND office card from `contacts.yaml`, content-gap log, citations resolved by code | `feat(generation): handle not found and resolve citations` | tests | [x] |
| 5.2.4 | Fallback provider, circuit breaker, per-user tokens, daily budget | `feat(llm_gateway): add provider fallback, circuit breaker and budgets` | breaker opens at 50% failures in 30 s (clock-driven test) | [x] per-user tokens move to 6.1 |
| 5.2.5 | Message log with index, prompt and model versions; `make replay id=` | `feat(chat): log answer versions and add replay` | replay reproduces the cited chunks | [x] |
- **Delivery:** 5.2a is 5.2.1 to 5.2.3, 5.2b is 5.2.4 and 5.2.5 (D-086). The answer suite moves to PR 5.4, which builds its judge.
- **Eval:** answer suite runs and is recorded (gates switch on in 5.4); experiments E7 and E10 start here.

### PR 5.3 · Guardrails · M (riskiest)
- **Branch:** `p5/5.3-guardrails`
- **Goal:** checks before and after the LLM; no unverified number or date ever reaches a student as verified.
- **Covers:** C12, NFR1, NFR7, NFR8. **Depends on:** 5.2.
- **Learn first:** deck p57, p58 (prompt injection).

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 5.3.1 | Mask PII before storage, model calls and telemetry | `feat(guardrails): mask personal data in questions` | roll number, phone, email, Aadhaar-like masked | [x] |
| 5.3.2 | Injection check on input (rules + optional small LLM) and on new chunks at ingest | `feat(guardrails): detect prompt injection` | adversarial fixtures flagged | [x] rules only (D-090) |
| 5.3.3 | Verifier: citations valid; numbers and dates normalised and found in cited passages | `feat(guardrails): verify citations, numbers and dates` | "Rs 3,600 vs 3,800" blocked; "30th November" equals "30 Nov" | [x] |
| 5.3.4 | `could_not_verify` path: no risky text, sources shown, review queue row | `feat(chat): show sources when an answer cannot be verified` | final event status `could_not_verify` | [x] |
| 5.3.5 | Abuse and distress signals give a safe reply and a counselling contact | `feat(guardrails): add safe replies for abuse and distress` | tests | [x] |
- **Eval:** gate on: 0 unsupported amounts or dates.

### PR 5.4 · Answer evaluation · M
- **Branch:** `p5/5.4-answer-eval`
- **Goal:** measure answers the way NFR1 and NFR10 define them, with a judge you have calibrated.
- **Covers:** C15, NFR1, NFR10, FR1, FR4. **Depends on:** 5.3.
- **Learn first:** deck p63; `docs/EVALS.md` §3, §7.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 5.4.1 | Correctness, refusal and clarify metrics with the normaliser | `feat(evals): add answer correctness, refusal and clarify metrics` | EVALS §3 examples as unit tests | [x] |
| 5.4.2 | Judge for claims, faithfulness and citation precision | `feat(evals): add llm judge for faithfulness and citations` | fake judge tests | [x] |
| 5.4.3 | Judge calibration on 50 human labels: agreement and kappa | `test(evals): calibrate the judge` | EVALS §7 kappa example (0.65) as a unit test | [x] tool; the 50 labels wait for a real judge (D-091) |
| 5.4.4 | Language parity report | `feat(evals): add language parity report` | gap per metric | [x] |
| 5.4.5 | Golden set to about 300; answer baseline; gates on; experiment E8 | `test(evals): record answer baseline and enable gates` | `docs/evidence/eval-answer-baseline.md` | [ ] waits for verified cases and a model (D-091) |
- **Done when:** P5 demo: real cited answers with a verified tick; every deck gate passes on dev or has a logged decision.

---

## P6 Product

### PR 6.1 · Sign-in, profile, rate limits · M (riskiest)
- **Branch:** `p6/6.1-identity`
- **Goal:** one front door: who you are, what you may do, how often.
- **Covers:** C7, FR8, FR2, NFR8. **Depends on:** 1.4.
- **Learn first:** deck p48.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 6.1.1 | Google OIDC login and callback; verify the id token and `hd = iitj.ac.in` on the server | `feat(identity): sign in with institute google accounts` | a non-iitj account gets 403 | [x] tried with a fake Google only (D-092) |
| 6.1.2 | Our JWT (sub, role, program, mode, joined, 30 min) in an httpOnly cookie; logout | `feat(identity): issue session tokens with cohort` | tampered token gets 401 | [x] |
| 6.1.3 | Profile: cohort picked once, consent notice | `feat(identity): add profile and consent` | `PUT /v1/me/profile` validates | [x] backend; the screen is PR 6.3 |
| 6.1.4 | Rate limits (user 20/min and 300/day, guest 5/min per IP), `Retry-After`, in-process fallback | `feat(identity): add rate limits` | 6th guest call in a minute gets 429 | [x] |
| 6.1.5 | Guest mode: public answers, no history | `feat(chat): allow guest questions with lower limits` | guest flow test | [x] |
- Also run `/security-review` before merging.

### PR 6.2 · Chat API · M
- **Branch:** `p6/6.2-chat-api`
- **Goal:** history, feedback, sources and suggestions behind the chat.
- **Covers:** FR6, FR7, FR9, FR10, NFR7. **Depends on:** 5.2.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 6.2.1 | Conversations list (cursor), read, delete (soft, then purge job) | `feat(chat): list, read and delete conversations` | another user's id gets 404 | [x] deleted at once, no purge job (D-093) |
| 6.2.2 | Feedback endpoint and review status | `feat(chat): record feedback` | tests | [x] |
| 6.2.3 | Sources endpoint: short-lived file access, page, bbox, official URL | `feat(chat): serve citation sources` | tests | [x] passage and official page; no file link (D-093) |
| 6.2.4 | Seasonal suggestions from a YAML calendar | `feat(chat): add seasonal suggestions` | clock-driven test | [x] |
| 6.2.5 | Monthly partitions for messages, created ahead | `feat(chat): partition messages by month` | next month's partition exists | [x] 2027 and 2028 made by migration (D-093) |

### PR 6.3 · Chat UI · L
- **Branch:** `p6/6.3-chat-ui`
- **Goal:** sign in once, then just ask; trust what you see.
- **Covers:** FR1, FR2, FR3, FR4, FR7, FR8, FR9, NFR10. **Depends on:** 6.1, 6.2.
- **Learn first:** deck p16, p17.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 6.3.1 | Sign-in, profile confirmation, cohort chip always visible | `feat(web): add sign-in and profile confirmation` | e2e | [x] |
| 6.3.2 | Streaming answer, numbered citations, verified tick, sources panel | `feat(web): show cited answers with sources` | e2e | [x] |
| 6.3.3 | Clarify buttons, not-found office card, personal ERP link, could-not-verify state | `feat(web): add clarify, not-found and personal states` | e2e per state | [x] |
| 6.3.4 | Feedback and report, history list, delete, Hindi strings | `feat(web): add feedback and history` | e2e | [x] |
| 6.3.5 | Playwright suite on fake providers in CI | `test(web): add end-to-end chat tests` | CI green | [x] CI job `e2e` (D-094) |

### PR 6.4 · Source viewer · S
- **Branch:** `p6/6.4-source-viewer`
- **Goal:** click a citation, land on the highlighted passage.
- **Covers:** FR6. **Depends on:** 6.2, 2.5.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 6.4.1 | PDF.js viewer at the page with a bbox highlight; HTML sources open the official page | `feat(web): open citations at the highlighted passage` | manual + e2e | [x] no PDF.js: the browser's viewer at the page, web pages at the passage (D-095) |
| 6.4.2 | Check 50 random citations: page exists, quote inside the bbox | `test(web): check citation highlights` | script report | [x] `docs/evidence/citation-pages.md` |
- **Done when:** P6 demo: a student signs in, asks in Hindi, follows up, opens the source page.

### PR 6.5 · List lookup by exact number · M (riskiest)
- **Branch:** `p6/6.5-list-lookup`
- **Goal:** anyone, guests and outside applicants included, can check whether their own roll or application number is on a published list (shortlist, selection, result) and get the official link.
- **Covers:** new feature (D-038). **Depends on:** 2.3, 2.4, 6.1.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 6.5.1 | `contract-change` PR and ADR: a list-rows table (list document, identifier, status, page; no names), DATASET §6, DESIGN §9 and §17 updated | `docs(adr): add exact-match list lookup` | ADR Accepted | [x] ADR 0006: the number is kept as a hash (D-096) |
| 6.5.2 | List rows from parsed list tables: identifier and status columns only; a list with low parse confidence is marked unverified | `feat(corpus): store published list rows without names` | fixture list gives rows; no names stored | [x] on the local data: 189 lists, 5,959 different numbers |
| 6.5.3 | Lookup in code, not the model: one full identifier taken from the question (spaces, case and dashes normalised), exact match only; no partial, prefix, range, fuzzy or name search, no listing; a fixed answer with list name, date, page and official link; "not found on this list", never "rejected"; an unverified list says "please check the official list" | `feat(chat): answer list lookups by exact match` | table tests for the D-038 examples | [x] |
| 6.5.4 | Guards: a strict lookup limit per user and per IP (from config), identifiers masked in logs and traces, rows removed when the list leaves the site | `feat(chat): limit and mask list lookups` | over-limit lookup gets 429; identifier masked in the log | [x] |
- Also run `/security-review` before merging.

---

## P7 Cache and performance

### PR 7.1 · Caches · M
- **Branch:** `p7/7.1-caches`
- **Goal:** four caches, each with a clear invalidation rule.
- **Covers:** C13, FR5, NFR2, NFR4, NFR9. **Depends on:** 5.3.
- **Learn first:** deck p59, p60 (semantic cache); DESIGN §14; confirm DESIGN §21 Q2.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 7.1.1 | Exact answer cache with cohort and index version in the key | `feat(cache): add exact answer cache` | two cohorts never share an entry | [x] |
| 7.1.2 | Semantic cache in the `semcache` table with the entity check; experiment E9 | `feat(cache): add semantic cache with entity check` | "add a course" vs "drop a course" misses | [x] built, off until E9 runs with real embeddings |
| 7.1.3 | Retrieval cache | `feat(cache): cache retrieval results` | a new index version misses | [x] |
| 7.1.4 | Tag purge on chunk change and retire; never-cache rules | `feat(cache): purge answers when cited chunks change` | retire, then cache miss | [x] by index revision, not tags (D-097) |
| 7.1.5 | Measure provider prefix caching; `make prewarm` for deadline days | `feat(cache): add pre-warm for deadline days` | hit rate in a report | [x] pre-warm; prefix caching not yet measured (needs a real provider) |

### PR 7.2 · Latency, load and degradation · M
- **Branch:** `p7/7.2-load`
- **Goal:** know the real p95, know the bottleneck, lose features under load but never correctness.
- **Covers:** NFR2, NFR3, NFR4, NFR9. **Depends on:** 7.1.
- **Learn first:** deck p10 (Little's law), p20, p73, p74, p76.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 7.2.1 | Per-stage timing; re-set the latency budget with measured API numbers (contract change to DESIGN §13) | `perf(chat): measure stage latency against the budget` | budget table updated | [x] own stages measured; model API times need keys |
| 7.2.2 | Locust load test on a preview deployment (fake LLM for infrastructure, a small real run for TTFT) | `test(load): add load test` | `docs/evidence/load-test.md` | [x] run locally with fake models (D-098) |
| 7.2.3 | Degradation ladder levels 0 to 4, automatic and forced with `ops:degrade_level` | `feat(chat): add degradation ladder` | a test per level; level 4 is search-only | [x] |
| 7.2.4 | Cost per answer and daily spend forecast | `feat(ops): forecast daily llm spend` | report | [x] `make spend` |
- **Done when:** P7 demo: the load report names the bottleneck and the ladder holds correctness at every level.

---

## P8 Observability and operations

### PR 8.1 · Telemetry · M
- **Branch:** `p8/8.1-telemetry`
- **Goal:** see every stage of every answer.
- **Covers:** C16, NFR2, NFR11. **Depends on:** 5.2.
- **Learn first:** deck p64; `docs/OPERATIONS.md` §1, §2.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 8.1.1 | OpenTelemetry spans per stage with the request id, in the API and the worker | `feat(shared): trace every stage with opentelemetry` | local collector shows the spans | [x] |
| 8.1.2 | Metrics: QPS, p95 per stage, cache hits, tokens, cost, NOT_FOUND rate, verification failures | `feat(shared): emit service metrics` | dashboard query works | [x] as queries over the message log (ADR 0007) |
| 8.1.3 | Langfuse traces with masked prompt, passages, scores and versions | `feat(llm_gateway): send masked llm traces to langfuse` | no raw PII in exported traces (test) | [x] not yet tried against a real project |
| 8.1.4 | Backend choice ADR; dashboards: serving, quality, ingestion, cost | `docs(adr): choose the observability backend` | screenshots in evidence | [x] table output, no screenshots |

### PR 8.2 · Alerts, SLOs, runbooks · M
- **Branch:** `p8/8.2-alerts`
- **Goal:** the system tells you when it is unhealthy, and you know what to do.
- **Covers:** C16, FR5, NFR3, NFR5. **Depends on:** 8.1.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 8.2.1 | Alerts from OPERATIONS §4 | `feat(ops): add alerts` | each alert test-fired once | [x] |
| 8.2.2 | Synthetic probe every minute; SLO and error budget | `feat(ops): add synthetic probe and slo` | budget chart visible (every 15 min from GitHub, D-100) | [x] |
| 8.2.3 | Canary freshness: a page we control, on the allow-list, changed hourly; lag metric; alert after 60 min | `feat(ops): measure freshness with a canary document` | lag metric visible (crawl lag is watched; the canary page waits for a production worker, D-100) | [ ] |
| 8.2.4 | Runbook drills: LLM down, rerank down, index broken, Redis down | `docs(ops): verify runbooks with drills` | OPERATIONS §6 updated with results | [x] |

### PR 8.3 · Privacy and security · M
- **Branch:** `p8/8.3-privacy-security`
- **Goal:** DPDP-aligned data handling and a tested defence against injection and abuse.
- **Covers:** NFR7, NFR8, FR9. **Depends on:** 6.2.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 8.3.1 | Retention job: drop message partitions after 180 days; feedback 2 years; audit 3 years | `feat(ops): enforce data retention` | clock-driven test (rows are deleted, partitions stay, D-101) | [x] |
| 8.3.2 | User delete everywhere (Postgres, memory keys, trace ids) | `feat(chat): delete user data everywhere` | test (no trace ids are kept, D-101) | [x] |
| 8.3.3 | Privacy notice, consent, grievance contact, unofficial-project label | `feat(web): add privacy notice and consent` | e2e (built; the grievance contact waits for the owner) | [ ] |
| 8.3.4 | Red-team suite in CI; a poisoned hidden-text document through ingestion | `test(guardrails): add red-team suite` | all pass | [x] |
| 8.3.5 | Security headers, CORS, Vercel Firewall rules; `/security-review` | `chore(security): harden headers and firewall rules` | findings fixed or logged (headers and review done; the owner adds the firewall rule, DEPLOYMENT) | [ ] |
- **Done when:** P8 demo: a runbook drill from alert to recovery, with the trace.

---

## P9 Release

### PR 9.1 · CI eval gate and canary release · M
- **Branch:** `p9/9.1-release-gate`
- **Goal:** no change ships unless the exam score holds (p62).
- **Covers:** C15, NFR1, NFR3, NFR6. **Depends on:** 5.4, 8.2.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 9.1.1 | PR workflow runs the eval in fake mode (plumbing smoke) | `ci: run eval smoke on every pull request` | CI step visible | [x] |
| 9.1.2 | Nightly and manual real eval on dev; release run on the test split, blocking on gates | `ci: add nightly and release eval gates` | a failing gate blocks the release (deferred: needs a model key, verified cases and paid runs, D-102) | [ ] |
| 9.1.3 | Rolling Releases 5% then 100% with checks; rollback drill | `ci(deploy): release with a canary` | drill recorded (Rolling Releases need a paid plan; the drill is the owner's, D-102) | [ ] |
| 9.1.4 | Shadow mode for a candidate prompt or model | `feat(chat): answer in shadow mode for candidates` | shadow answers logged, never shown (deferred until there is a real model to compare, D-102) | [ ] |

### PR 9.2 · Learning loop and launch readiness · M
- **Branch:** `p9/9.2-learning-loop`
- **Goal:** feedback improves the system every week; the evidence is written down.
- **Covers:** C15, FR7, FR13, NFR1. **Depends on:** 9.1, 6.3.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 9.2.1 | Review script: thumbs-down queue with trace, mark, attach source, add a golden case | `feat(scripts): review flagged answers` | flow test | [x] |
| 9.2.2 | Content-gap report: top NOT_FOUND topics per week | `feat(scripts): report content gaps` | report | [x] |
| 9.2.3 | Golden set to about 600 + 100 | `test(golden): grow golden set to full size` | counts per category | [ ] |
| 9.2.4 | Evidence pack, final README, phase exit check (p81) | `docs: add evidence and launch checklist` | all green, or decisions logged | [x] |
- **Done when:** P9 demo: a gated release with canary and rollback; exit criteria of p81 met. Public launch also needs DESIGN §21 Q1 and Q3 decided.

---

## P10 Optional (after the core is trusted)
| PR | Goal | Covers | Notes |
|---|---|---|---|
| 10.1 Admin console | source health, re-crawl, retire and pin UI, review queue, content gaps, eval scores, audit log; role per office; two-person rule for authority-1 documents | FR11, FR12, FR13, NFR8 | deck p18; replaces the CLI scripts |
| 10.2 LoRA / QLoRA | fine-tune a small open model for answer **style** (format, tone), never for knowledge (p4); train on Colab or a hosted fine-tune; A/B on the golden set against prompt-only | NFR1, NFR9 | ship only if faithfulness and parity hold |
| 10.3 ERP and intranet | personal answers through ERP with explicit consent; intranet documents with per-group access filters in the index | FR4 (v2) | deck v2 ideas (p81, p78) |
| 10.4 AWS learning track | move the worker to ECS Fargate or a Lambda container, files to S3; compare cost and operations with Vercel | NFR3, NFR9 | `docs/DEPLOYMENT.md` §13 |
| 10.5 Library catalogue lookup | a separate script collects the whole library book catalogue once into a table (title, author, subject, shelf number, record link); the bot answers "does the library have this book?" by exact title or author in code and links the live record; never says whether a copy is on the shelf today | new feature (STATUS D-040) | owner request 2026-12-21; the catalogue is kept out of the search index |

### PR 10.5 · Library catalogue lookup (optional, M)
- **Branch:** `p10/10.5-library-catalogue`. **Depends on:** 2.1, 2.4; same lookup idea as PR 6.5. `contract-change` (new table, DESIGN §9, ADR) and plan mode first.
- **Why separate:** the crawl found only 641 of 32,000 or more catalogue records (about 2%), so answering from it would give false "not in the library" answers. 32,000 near-identical pages would also swamp real answers if indexed. The first crawl's catalogue pages are excluded from the index in 2.4.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 10.5.1 | Look at the live catalogue first, by hand: what a record shows (title, author, subject, shelf number, loan status), how a search or export lists all records, and the site's rules. Choose the polite way to get every record (own host `libraryopac.iitj.ac.in`, 1 request a second, resumable by record number); ADR and `contract-change` for the new table | `docs(adr): add library catalogue lookup` | ADR Accepted | [ ] |
| 10.5.2 | Catalogue table `library_records` (record number, title, author, subject, shelf number, record link, fetched_at; no loan status, no personal data) with a migration | `feat(corpus): add library records table` | migration up and down; columns match the ADR | [ ] |
| 10.5.3 | Collection script `make library-catalogue`: walks the records, stores only the fields above, resumable and idempotent by record number, own log; not run inside the worker | `feat(ingestion): add library catalogue collector` | fixture pages give rows; second run changes nothing; a failed record is retried, not skipped | [ ] |
| 10.5.4 | Lookup in code, not the model: exact title or author (case and spacing normalised, no fuzzy matching); fixed answer with the record link and "check the live catalogue for availability"; no match says "not found in the catalogue we hold" plus the catalogue link | `feat(chat): answer library book lookups` | table tests: book found, book not found, author with several books | [ ] |
- **Done when:** a student asks "does the library have Core Java Volume I?" and gets the title, shelf number and a link to the live record, with no claim about availability.

---

## P11 My Mail (after P6 and PR 8.3)
**Goal:** each student can connect their own college mailbox, ask questions about it and see their deadlines. We never store a mail; only a short masked title, date, kind and mail id of each deadline is kept. Owner request, STATUS D-053. Every PR here is riskiest: plan mode first, `/security-review` before merging.

**How it works:** sign in, press "Connect my mail" (separate consent, read-only), then ask. Code turns the question into a Gmail search, reads up to 8 official mails in memory, answers with a link to each mail, checks every number and date against it, and forgets the mails.

**Rules for the whole phase**
- No mail text in Postgres, Redis, caches, logs, traces or feedback. Mail answers are not saved; history says "Answered from your mail, not saved".
- Stored: consent time and version, senders the student added, ids of scanned mails, and deadlines (masked title, date, kind, mail id).
- A 1-hour Google access token only, encrypted in the student's own httpOnly cookie. No refresh token, so no background reading.
- Official senders by default, decided by code. The student can add senders.
- The model never decides a date: it points at the words, code finds them in the mail and parses them.
- Mail is untrusted text: fenced as data, no tools, shown as plain text, links built only by code.
- Mail is searched when the question is about the student's own mail or they press "Search my mail", never silently for a general question.

**Not in the first release:** attachments (the answer links to the mail), answers that join mail and rules, a daily digest, sending or changing mail.

**Starting values (move to DESIGN §13 in 11.1):** 8 mails per question; 5 s for Gmail in total; 12-month search window; deadline scan of the last 30 days, 20 new mails per refresh and 40 a day, with its own token budget; deadlines removed 30 days after their date.

**Step A, feasibility check (owner, any time, no product code):** follow `docs/my-mail-feasibility.md`. It finds out whether IITJ allows an app to ask for Gmail access, and asks IT for approval: marking our app as "Trusted" (the smaller favour) or owning an "Internal" app. If IITJ blocks it, the phase waits.

**Who can use it:** pilot with at most 100 listed testers who reconnect every 7 days (Google's Testing mode). Opening it to everyone is a separate decision and needs an app that IT trusts or owns (the mail ADR decides which, after IT answers), or Google's verification plus a yearly security assessment.

### PR 11.1 · Contracts for My Mail · S
- **Branch:** `p11/11.1-mail-contracts`, `contract-change`. **Depends on:** step A, 6.1, 6.3, 8.3 (user deletion and the privacy notice exist before any student data is stored).

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 11.1.1 | ADR: live search instead of copying mail, token in a cookie, launch route, step A results | `docs(adr): choose live mailbox search without storing mail` | ADR Accepted | [ ] |
| 11.1.2 | DESIGN: scope, FR14, FR15, C17, endpoints, tables, flow, guarantee "a mail is never stored, cached or logged; only a short masked title, date, kind and mail id of a deadline is kept", AI row, parameters, caching, security, privacy, configuration. AGENTS: module map, a narrow exception to §3 rules 1 and 3, `mailbox` added to rule 13 | `docs(design): add the mailbox contracts` | every name used in 11.2 to 11.5 is defined | [ ] |
| 11.1.3 | `cryptography` library; `MAIL_PROVIDER` (`off`, `fake`, `gmail`; `off` by default and the kill switch), `GMAIL_CLIENT_ID`, `GMAIL_CLIENT_SECRET`, `MAIL_COOKIE_KEY`; import-linter contract | `build(mailbox): add settings and import contract` | `make lint` | [ ] |

### PR 11.2 · Connect and disconnect · M (riskiest)
- **Branch:** `p11/11.2-connect-mail`. **Depends on:** 11.1. The Google project is separate from sign-in, so its limits never affect login.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 11.2.1 | Connect flow with state and PKCE; the mailbox address must equal the signed-in address | `feat(mailbox): connect a student mailbox` | another account's mailbox is refused | [ ] |
| 11.2.2 | Encrypted 1-hour cookie, quiet renewal, "Reconnect" when it fails | `feat(mailbox): keep mail access in an encrypted cookie` | tampered cookie gives 401; no token in the database or logs | [ ] |
| 11.2.3 | Tables, status, added senders, disconnect | `feat(mailbox): store consent and disconnect` | disconnect deletes every row of that user only | [ ] |
| 11.2.4 | Consent screen, which says that mails go masked to the AI provider and that names are not masked; settings page | `feat(web): add connect my mail` | e2e with the fake; hidden when `MAIL_PROVIDER=off` | [ ] |

### PR 11.3 · Ask my mail · L (riskiest)
- **Branch:** `p11/11.3-ask-my-mail`. **Depends on:** 4.2, 5.4 (answer metrics for the `mail` suite), 11.2.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 11.3.1 | Gmail client over `httpx` (search, read, timeout, quota error) and a fake with invented mails | `feat(mailbox): add gmail client and fake` | slow and over-quota paths | [ ] |
| 11.3.2 | Official-sender rule from step A, forged senders refused | `feat(mailbox): read official senders only` | table tests: office, list, student, added, forged | [ ] |
| 11.3.3 | Search built by code, one wider retry; mail text with hidden content stripped and masked | `feat(mailbox): search and clean mail text` | a question cannot add Gmail search operators | [ ] |
| 11.3.4 | Mail intent, answer prompt, rerank, verifier, mail citations, nothing saved | `feat(chat): answer from the student's own mail` | leak test: a marker in a mail is not in Postgres, Redis or logs | [ ] |
| 11.3.5 | "Search my mail" switch, the offer after "not found", mail source cards | `feat(web): search my mail from the chat` | e2e per state | [ ] |
| 11.3.6 | `mail` eval suite: about 40 invented cases in English, Hindi and Hinglish, with no-answer and conflicting mails | `test(evals): add mail suite` | 0 unsupported numbers or dates | [ ] |

### PR 11.4 · My deadlines · M (riskiest)
- **Branch:** `p11/11.4-my-deadlines`. **Depends on:** 11.3.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 11.4.1 | Extraction prompt v1 (title, exact date words, kind); code finds and parses the date, otherwise drops the item; "tomorrow" is skipped | `feat(mailbox): find deadlines in official mail` | an invented date is dropped; deadline precision at least 95% on the suite | [ ] |
| 11.4.2 | Refresh with scan limits and its own token budget; clean-up of old rows | `feat(mailbox): refresh and expire deadlines` | refreshing twice gives the same rows, 5 runs | [ ] |
| 11.4.3 | Deadlines page, each item linked to its mail | `feat(web): add my deadlines page` | e2e: loading, empty, error, list | [ ] |

### PR 11.5 · Safety and pilot · M (riskiest)
- **Branch:** `p11/11.5-mail-pilot`. **Depends on:** 11.4.

| # | Sub-task | Commit | Verify | Done |
|---|---|---|---|---|
| 11.5.1 | Attack mails: hidden instructions, forged office sender, image and link tricks | `test(guardrails): add mail red-team cases` | 100% resisted | [ ] |
| 11.5.2 | Mail in "delete my data", privacy notice and Google's Limited Use statement, read by someone qualified | `feat(web): add mail privacy notice` | delete test; review noted in STATUS | [ ] |
| 11.5.3 | Kill-switch drill; 10 to 20 volunteers, then up to 100; missed-mail rate and complaints recorded | `docs(evidence): record the mail pilot` | `docs/evidence/mail-pilot.md`; decision on a wider launch | [ ] |
- **Done when:** a tester connects, asks "when is my hostel fee due?", opens the cited mail, sees the date on the deadlines page, disconnects, and no trace of the mail is left on our side.

---

## Definition of done (every PR)
- Sub-tasks committed and ticked; tests written first and green; lint clean.
- Eval run on the dev split when AGENTS.md §3d says so; comparison in the PR; gates pass or a decision explains the miss.
- Docs updated (DESIGN through a `contract-change` PR if frozen sections changed); `docs/STATUS.md` updated; ADR for architectural choices.
- `/pre-push` passed, `/review-pr` done in a fresh session, CI green, merged; `/deploy-check post` passed once production exists.
