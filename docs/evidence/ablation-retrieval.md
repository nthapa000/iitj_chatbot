# Retrieval experiments E1 and E2

Run on 2026-12-29 with `make eval s=retrieval split=dev drafts=1`, index `idx_2026_12_29_2` (39,112 points).

**Read these numbers with care:**
- The 107 dev cases are unchecked drafts. They show direction, not quality.
- Embeddings are fake (random vectors), so meaning search finds nothing and only adds noise to hybrid.

## E1: meaning, keyword or both?

| search | recall@5 | recall@10 | recall@30 | hit@1 | MRR | nDCG@10 |
|---|---|---|---|---|---|---|
| meaning (fake vectors) | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| keyword | 0.642 | 0.729 | 0.832 | 0.318 | 0.446 | 0.510 |
| hybrid | 0.575 | 0.707 | 0.813 | 0.262 | 0.397 | 0.468 |

**Not answered yet.** Hybrid is below keyword only because half of what it joins is random. Run E1 again once a real embedding account is set up (PR 3.2.5).

## E2: do the cohort filters help?

Cohort-trap questions (10 cases, a very small slice):

| search | filters | recall@5 | recall@10 | recall@30 | MRR |
|---|---|---|---|---|---|
| keyword | off | 0.300 | 0.400 | 0.600 | 0.329 |
| keyword | on | 0.500 | 0.600 | 0.600 | 0.438 |
| hybrid | off | 0.300 | 0.400 | 0.600 | 0.226 |
| hybrid | on | 0.600 | 0.600 | 0.600 | 0.237 |

All 107 cases:

| search | filters | recall@10 | MRR |
|---|---|---|---|
| keyword | off | 0.682 | 0.403 |
| keyword | on | 0.729 | 0.446 |
| hybrid | off | 0.642 | 0.346 |
| hybrid | on | 0.707 | 0.397 |

**Yes, so far.** The filters remove the other batch's regulation, and recall goes up both on the trap questions and overall.

## How large should the boosts be?

Keyword results only, so no fake vectors are involved. The recency boost is half the authority boost.

| authority boost | about how many places | recall@10 | hit@1 | MRR |
|---|---|---|---|---|
| none | 0 | 0.729 | 0.318 | 0.446 |
| 0.0005 | 2 | 0.757 | 0.336 | 0.461 |
| 0.002 | 8 | 0.776 | 0.346 | 0.474 |

0.002 is kept (D-082). Most drafts were written from official documents, so they may favour this; check again on verified cases.

## Speed (local, warm, 40 questions, one M.Tech student)

| step | median | 95th percentile |
|---|---|---|
| keyword search | 105 ms | 355 ms |
| whole search | 214 ms | 331 ms |

- The whole search was 396 ms before the rules lookup was narrowed (196 ms to 15 ms for that query, same 14 rows).
- Keyword search is still over its 30 ms budget: it counts every term and ranks every passage that holds one. Left for the load test (PR 7.2).

## Hindi

The 3 Hindi drafts find nothing by keywords, because the documents are in English. Meaning search has to cover them.
