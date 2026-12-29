# Load test (PR 7.2)

**Result: the database is the bottleneck.** On the test laptop, p95 to the first words is 0.5 s at
1.5 questions a second and 4.3 s at 9 questions a second. During a burst of 50 students Postgres
used about 8 of the 12 cores, the API under 1 and Redis almost nothing.

## What was run
- `make load` (Locust): each student asks, reads the stream, waits 1 to 5 s. Four common questions,
  one in five changed so that nobody asked it before.
- One API process on Windows with **fake models**, the local Postgres and Redis, an index of about
  78,000 points. Laptop: 12 cores, 8 GB given to Docker.
- The API was started with `GUEST_RATE_PER_MIN=1000000 USER_RATE_PER_DAY=1000000`, or one address
  is refused after 5 questions a minute:
  `uvicorn app.main:app --port 8000 --loop asyncio:SelectorEventLoop`.

## Numbers
| | 5 students | 50 students |
|---|---|---|
| Questions a second | 1.5 | 9.3 |
| Questions, failures | 69, 0 | 562, 0 |
| First words p50 / p95 | 0.16 s / 0.49 s | 1.5 s / 4.3 s |
| Whole answer p95 | | 4.9 s |

Stages, from `messages.latency_ms`, p50 / p95 in milliseconds:

| Stage | 5 students | 50 students |
|---|---|---|
| cache (index state, rules, lookup) | 31 / 77 | 358 / 1000 |
| retrieve (search, rerank, passages) | 78 / 391 | 733 / 3422 |
| answer (fake model and the check) | 15 / 16 | 47 / 77 |

One question alone: meaning search 170 to 220 ms, word search 140 to 190 ms, the student's rules
30 to 50 ms, reading the passages 50 ms.

## What this says
- A new question costs about 0.35 s of database time in the two searches. That sets the ceiling.
- The rules are resolved up to three times for a new question (cache key, retrieval cache key,
  search). Resolving them once would cut waiting for a database connection.
- The production database is far smaller than this laptop, so expect less there.
- **NFR2 is at risk with a real model:** the first words are shown only after the whole answer is
  written and checked, so the 1.5 s target includes all of the model's writing time.

## Not measured
- **Real model, embedding and rerank times.** There are no keys; a paid run needs the owner's OK.
- **A deployment.** The production database has no index yet, and a load test against the hosting
  service needs the owner's say-so.
- **Answer-cache hits.** A fake model's answer fails the number check, so it is never kept; only
  the retrieval cache was in use.
