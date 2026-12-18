# Full project: architecture in pictures

> AskIITJ answers IIT Jodhpur students' questions from official documents, with sources, for their own program and batch.
> Made with `/architecture-diagram` on 2026-12-19 from `docs/ARCHITECTURE.md`, `docs/DESIGN.md`, `docs/STATUS.md`, `docs/PLAN.md` and the code under `backend/` and `frontend/`. Status: partly built (backend skeleton, LLM gateway with a stub chat stream, and the start of the web app; everything else is design).

## In one minute
- A **fresh-documents loop** crawls official pages and PDFs and turns them into a searchable, versioned index.
- An **answer loop** takes a question, finds the passages that apply to the student's cohort, lets an AI write a short cited answer, and checks it with plain code.
- A **quality loop** keeps a set of verified questions and blocks any change that makes answers worse.
- If the answer cannot be checked, the student sees the sources and "could not verify", never a guess.
- Postgres is the source of truth; the search index, caches and the web app can all be rebuilt.

## How to read the pictures
- Read left to right, top to bottom. Arrows show what moves where; the words on an arrow say what moves.
- Colour shows the kind of part; each picture has a key at the bottom.
- A dashed border means planned, not built yet. A dashed arrow means it happens in the background or later.
- Only pictures 1 and 11 mix built and planned parts. The others are drawn as design and say so in the subtitle.

## 1. The big picture
![The three loops of AskIITJ: fresh documents, answering questions, measuring quality](01-big-picture.jpg)

- The orange loop fills the **Four stores**; the blue loop reads them to answer.
- Built so far: **Web app** (shell and stream reader), **Chat API** (stub stream) and the **LLM gateway**.
- Every model call goes through the gateway, never around it.
- **Evaluation** tests the answer pipeline before changes reach students.
- More: [Architecture, three loops](../../ARCHITECTURE.md#2-three-loops-three-speeds-p15)

## 2. What runs where
![Vercel project with web, API, schedules and worker, plus managed stores and outside services](02-deployment.jpg)

- One **Vercel project** holds the web service, API, schedules and the ingestion worker.
- Data lives in managed services: Neon, Upstash, Qdrant Cloud and Vercel Blob.
- The worker is the only part that crawls **iitj.ac.in**, politely and from an allow-list.
- More: [Architecture, deployment](../../ARCHITECTURE.md#4-deployment-shape-adr-0001-docsdeploymentmd)

## 3. From website to search index
![Seven stages from scheduler to Qdrant index](03-ingestion-pipeline.jpg)

- Seven stages, C0 to C6, each one a job that can be run twice safely.
- The crawler stops early when the file hash is unchanged.
- Raw files go to **Blob**, versions and chunk text to **Postgres**, vectors to **Qdrant**.
- A changed PDF should be searchable about 2 minutes after the crawler sees it.
- More: [Flows](../../DESIGN.md#10-flows)

## 4. How a new file becomes a version
![Flow from fetched file to version status](04-documents-and-versions.jpg)

- A new hash always makes a new version; old ones are never overwritten or deleted.
- The AI only guesses; below 0.85 confidence the document is treated as generic and flagged.
- **Retire** is the kill switch: gone from answers in under 1 minute.
- More: [Documents](../../DESIGN.md#73-documents), [Cohort](../../DESIGN.md#72-cohort)

## 5. Chunks, vectors and the safe index swap
![Chunking, embedding, new collection, test, alias swap](05-chunking-and-indexing.jpg)

- Chunks follow the document's own seams, about 300 tokens.
- A new index is built beside the live one and goes live only if the search test is not worse.
- The old index stays 7 days so a rollback is one switch.
- More: [Parameters](../../DESIGN.md#13-parameters)

## 6. How one question becomes an answer
![Student question through gateway, cache, understanding, search, rerank, writing and verification](06-answer-flow.jpg)

- Personal data is masked before anything else happens.
- A cache hit answers in about 50 ms; a miss goes through C8 to C11.
- Only the best 6 passages reach the AI.
- If numbers or dates do not match the sources, the student gets **Could not verify** plus sources.
- More: [Flow F2](../../DESIGN.md#10-flows)

## 7. Finding the right passages
![Rewrite, cohort filter, two searches, merge, rerank, score check](07-retrieval.jpg)

- The **Cohort filter** keeps only rules that apply to the student's program, mode and enrolment date.
- Two searches (meaning and keywords) each return 50; **RRF** merges them to 30.
- The reranker narrows 30 to 6; a low score means "not found" plus the right office.
- More: [Parameters](../../DESIGN.md#13-parameters)

## 8. Checks before and after the model
![Masking, attack check, fenced passages, citation check, number and date check](08-guardrails.jpg)

- Before the model: mask personal data, check for attacks, fence passages as data.
- After the model: citations must be real, and every number and date must appear in a cited passage.
- The verifier is plain code and is never skipped.
- More: [Guarantees](../../DESIGN.md#11-guarantees), [Security](../../DESIGN.md#16-security-p78)

## 9. Caches and conversation memory
![Exact, semantic and retrieval caches, memory, tag purge](09-cache-and-memory.jpg)

- Cache keys include the cohort and the index version, so one cohort never sees another's answer.
- **Tag lists** let a changed or retired document purge exactly the answers that cite it.
- Memory keeps the last 4 turns and a short summary for 2 hours.
- More: [Caching](../../DESIGN.md#14-caching-c13-p59-p60)

## 10. How we protect answer quality
![Feedback to golden set to eval runner to gates](10-evaluation-loop.jpg)

- A golden case counts only after the owner checks it against the source PDF.
- The test split is used for releases only, never for tuning.
- A failing gate blocks the merge; baselines change only through a dedicated command.
- More: [Evaluation gates](../../DESIGN.md#19-evaluation-gates-c15-p62)

## 11. Backend modules and who may talk to whom
![Backend modules, what is built, and public.py boundaries](11-modules-and-boundaries.jpg)

- Each module owns its own tables and keys; others reach it only through `public.py`.
- Built: `chat` (stub), `llm_gateway` and `shared`.
- `generation` and `ingestion` call models only through `llm_gateway`.
- More: [Repo layout](../../DESIGN.md#6-repo-layout-and-module-map), [Module map](../../../AGENTS.md)

## Built vs planned
| Part | Status | PR |
|---|---|---|
| Backend skeleton (`shared`, health checks, errors, masking, clock) | built | 1.1 |
| LLM gateway and stub chat stream | built | 1.2 |
| Web app shell and stream reader | in progress | 1.3 |
| CI and first deploy | planned | 1.4 |
| Corpus, crawler, parser, versions, chunking, indexing | planned | 2.1 to 2.6 |
| Golden set and eval harness | planned | 3.1, 3.2 |
| Retrieval and rerank | planned | 4.1, 4.2 |
| Understanding, memory, generation, guardrails | planned | 5.1 to 5.3 |
| Sign-in, chat API, chat UI, source viewer | planned | 6.1 to 6.4 |
| Caches, load and degradation | planned | 7.1, 7.2 |
| Telemetry, alerts, privacy | planned | 8.1 to 8.3 |

## Words used
| Word | Meaning |
|---|---|
| Cohort | a student's program, mode (regular or executive) and enrolment month |
| Chunk | a small passage (about 300 tokens) of a document |
| Embedding | numbers that capture a passage's meaning, used for search |
| RRF | reciprocal rank fusion: merges two ranked lists by rank |
| Reranker | a model that reads question and passage together and scores them |
| Qdrant | the vector database that holds the search index |
| Alias `live` | the name that points to the index students search |
| Golden set | verified questions with known right answers |
| Gate | a quality threshold a change must pass |
| SSE | server-sent events: how the answer streams to the browser |
| Daemon | a long-running background process on Vercel |

## Edit these diagrams
- Source: `diagrams.json` in this folder. Change it, then re-render from the repo root:
  `node .claude/skills/architecture-diagram/scripts/render.mjs docs/diagrams/full-project/diagrams.json`
- Or run `/architecture-diagram <scope>` again to update the set and this README.
- To tweak a picture by hand, open the `.excalidraw` file at https://excalidraw.com (menu, Open). Hand edits are lost on the next re-render, so copy lasting changes back into `diagrams.json`.
