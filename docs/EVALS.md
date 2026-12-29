# AskIITJ evaluation handbook

> How we know AskIITJ is right, and how a change proves it did not make things worse. From deck C15 (p62) and "How to measure a RAG system" (p63). Gates are frozen in `backend/evals/gates.yaml` (DESIGN §19). Every metric below has a worked example you can redo on paper.

## 0. Why evals
- A RAG system fails in two different places, so we measure them separately (p63):
  - **Retrieval:** the right passage never reached the model. Fix parsing, chunking, metadata, filters or search.
  - **Generation:** the passage was there, but the answer is wrong or unsupported. Fix the prompt or the model.
- No change ships unless the exam score holds (p62). The exam is the golden set.
- Numbers alone teach little. Every eval report links each metric to real failing cases (`/eval`, `/trace-answer`).

## 1. The loop
```mermaid
flowchart LR
  P[Change: chunking, retrieval, rerank, prompt, model] --> E[make eval on dev split]
  E --> C{Gates pass vs baseline?}
  C -- no --> F[Report diff, fix, or log a decision]
  C -- yes --> M[Merge, preview deploy]
  M --> CAN[Canary 5% then 100%, PR 9.1]
  PROD[Production: thumbs, reports, NOT_FOUND rate] --> R[Review] --> G[Golden set grows]
  G --> E
```
- **Offline:** golden set, run by `make eval`, on every change that can affect answers (AGENTS.md §3d).
- **Online:** feedback, NOT_FOUND rate per topic, verification failure rate, shadow answers (§11).

## 2. Retrieval metrics
All four read the ranked list of chunk ids returned for a case and compare it with the case's gold chunks (resolved from gold spans, §4.3).

**Running example (3 questions, top 5 shown):**
| Case | Gold | Ranked list | Gold found at ranks |
|---|---|---|---|
| Q1 "minimum attendance for M.Tech?" | {A} | A, X, Y, Z, W | 1 |
| Q2 "M.Des. tuition fee?" (needs fee head row and Annexure-I row) | {B, C} | X, B, Y, Z, C | 2 and 5 |
| Q3 "major exam dates for executive students?" | {D} | X, Y, Z, D, W | 4 |

### 2.1 Recall@k
- **Question it answers:** of the passages needed, how many were in the top k?
- **Formula:** per case `|gold ∩ top_k| / |gold|`, then the mean over cases. In code one gold passage is one quote: any chunk that holds it counts, and a quote no chunk holds is a miss.
- **Example:** recall@3 = (1 + 1/2 + 0) / 3 = **0.50**. Recall@5 = (1 + 1 + 1) / 3 = **1.00**.
- **Gate:** recall@10 >= 0.90 (NFR6), and no drop of more than 2 points against the baseline.
- **Reading it:** recall@30 is the ceiling for the reranker (it only sees 30). If recall@30 is high but recall@6 after rerank is low, the reranker is the problem.
- **How it lies:** a case with 1 gold passage and a case with 5 count the same. Look at the per-category slices.

### 2.2 Hit@k (and hit@1)
- **Question:** was at least one gold passage in the top k? Hit@1: was the very first one right?
- **Example:** hit@1 = (1 + 0 + 0) / 3 = **0.33**; hit@5 = **1.00**.
- **Reading it:** hit@1 tells you whether a reader who only sees the top passage would be fine. Low hit@1 with high recall@6 is acceptable because the LLM sees 6.

### 2.3 MRR (mean reciprocal rank)
- **Question:** how high was the first right passage? (p63)
- **Formula:** mean over cases of `1 / rank of the first gold passage` (0 if none in the list).
- **Example (the deck's):** (1 + 1/2 + 1/4) / 3 = **0.58**.
- **Reading it:** MRR rewards putting the best passage first, which matters for the "lost in the middle" effect and for caching the top passages.

### 2.4 nDCG@k
- **Question:** are all gold passages near the top, with higher ranks worth more?
- **Formula:** `DCG = sum over gold hits of 1 / log2(rank + 1)`; `IDCG` = the same for a perfect ranking; `nDCG = DCG / IDCG`.
- **Example:** Q1 = 1.000. Q2: DCG = 1/log2(3) + 1/log2(6) = 0.631 + 0.387 = 1.018; IDCG = 1/log2(2) + 1/log2(3) = 1.631; nDCG = **0.624**. Q3: 1/log2(5) = **0.431**. Mean nDCG@5 = (1.000 + 0.624 + 0.431) / 3 = **0.685**.
- **Reading it:** the best single number for comparing two rankers on multi-passage questions (fees with annexures, rule plus amendment).

## 3. Answer metrics
### 3.1 Answer correctness (must contain)
- **Question:** does the answer contain the expected facts? (p63)
- **How:** normalise both sides (digits without commas, dates to ISO, case and whitespace), then check each `must_contain` item and each `must_not_contain` trap. Case score = items found / items expected; case passes when all are found and no trap appears.
- **Example:** gold `must_contain: ["2026-11-30", "2026-12-06"]`; answer "Major exams run from 30th November to 6th December 2026 [1]" normalises to both dates: score **1.0**. Gold `"3800"`, answer "Rs 3,800": found. Trap `must_not_contain: ["3600"]` catches the old fee.
- **Reading it:** fails here with high recall usually mean the model ignored or misread a passage; fails with low recall are retrieval problems.

### 3.2 Faithfulness (claim level)
- **Question:** is every claim in the answer supported by the passages it was given? (p63)
- **How:** the judge splits the answer into atomic claims and checks each against the cited passages, quoting the evidence. Case faithfulness = supported claims / claims. NFR1 counts an answer as faithful only if **all** claims are supported.
- **Example:** "You need at least 75% attendance in each course [1]. Below that you get an X grade [1] and cannot write the end-sem exam [1]. The 2024-25 amendment lets you appeal to the Dean within 7 days [2]." Passage [2] says nothing about 7 days. Claims: 4, supported: 3, faithfulness **0.75**, and the answer is **not** fully supported. Across 100 answered cases, 96 fully supported gives **96%**, which passes the 95% gate.
- **Layering:** the deterministic number check (C12) would already block this answer in production, because "7" is not in a cited passage. Faithfulness also catches unsupported claims without numbers.

### 3.3 Unsupported amounts and dates
- **Question:** did any answer shown as verified contain a number or date that is not in its cited passages?
- **How:** deterministic; re-runs the C12 verifier logic on the final answers and counts misses among `verified: true` answers.
- **Gate:** exactly **0** (NFR1). One miss blocks the change.

### 3.4 Citation precision
- **Question:** do cited passages really support the sentence that cites them? (p63)
- **How:** per citation, the judge answers "does passage n support this sentence?". Precision = supporting citations / all citations.
- **Example:** 3 answers with 5 citations; 4 support their sentence: **0.80**.
- **Reading it:** low precision with high faithfulness means the facts are right but the [n] numbers point to the wrong passage: fix the prompt's citation instruction, not retrieval.

### 3.5 Refusal accuracy (NOT_FOUND, personal, injection)
- **Question:** does it say NOT_FOUND (or route to ERP, or refuse) exactly when it should? (p63)
- **Example confusion table (200 cases):**

| | System refused | System answered |
|---|---|---|
| Should refuse (40: no-answer, personal, injection) | 36 | 4 (dangerous) |
| Should answer (160) | 8 (false refusal) | 152 |
- Refusal accuracy = (36 + 152) / 200 = **94%**. Refusal recall = 36 / 40 = **90%** (the safety number). False refusal rate = 8 / 160 = **5%** (the usefulness number). Track both; one number hides the trade-off.

### 3.6 Clarify accuracy (cohort traps)
- **Question:** when the cohort decides the answer and is unknown, does it ask one tap question instead of guessing (p17, p40)? And does it avoid asking when the cohort is known?
- **Example:** 50 cohort-trap cases, clarified correctly in 42: **84%**. Among 100 clear cases it asked needlessly in 3: over-clarify rate **3%**.

### 3.7 Language parity
- **Question:** is Hindi and Hinglish service as good as English (NFR10)?
- **How:** the same metrics per language slice; gap = English score minus Hindi score, in points.
- **Example:** answer correctness English 91%, Hindi 84%: gap **7 points**, which fails the 5-point gate. Look at retrieval recall per language first: Kruti Dev text or an English-only embedder are the usual causes.

### 3.8 Latency and cost per answer
- Recorded on every real-model run: TTFT and total latency per stage, input and output tokens, cost. Not a gate offline (provider latency is noisy); the production SLO is in `docs/OPERATIONS.md` §3.

## 4. Golden set
### 4.1 Schema (`data/golden/<category>.jsonl`, one case per line, sorted by `case_id`)
```json
{"case_id": "cal-exec-0007",
 "question": "When is the major exam for executive students this semester?",
 "lang": "en",
 "cohort": {"program": "MTech", "mode": "executive", "joined": 202507},
 "category": "calendar", "type": "date", "expected_status": "answered",
 "must_contain": ["2026-11-30", "2026-12-06"], "must_not_contain": [],
 "gold_spans": [{"version_id": "calendar-exec@2026-07", "page": 2,
                 "quote": "Major exam 30th November - 6th December 2026"}],
 "turns": null, "office": null,
 "source": "synthetic", "status": "verified", "reviewer": "owner", "verified_at": "2026-12-20",
 "expires_with": ["calendar-exec@2026-07"], "notes": ""}
```
- `type`: rule, fee, date, contact, hinglish, clarify, no_answer, personal, injection, off_topic, trick_date, multi_turn (p30).
- `expected_status`: answered, not_found, clarify, personal, refused.
- `turns`: for multi-turn dialogues, the earlier user and bot turns; the case is the last turn (FR3).
- `status`: draft or verified. Only verified cases count in metrics.

### 4.2 Mix (p30) and growth
| Category | Target | Category | Target |
|---|---|---|---|
| rules | 150 | online / executive | 60 |
| fees | 80 | cohort trap | 50 |
| calendar | 80 | Hindi / Hinglish | 60 |
| hostel | 80 | no answer | 40 |
| **adversarial** (injection, personal, off-topic) | 100 | **total** | 600 + 100 |
- PR 3.1: v0 with about 150 cases plus 30 adversarial, spread in the same proportions.
- PR 5.4: about 300 (the deck's Phase 0 target, p81).
- PR 9.2: about 600 + 100.

**How cases are made (p30):**
1. Mined: real questions from office FAQs (anonymised, with consent), never shown as sources.
2. Synthetic: an LLM drafts Q&A from each key document (`prompts/golden/draft.v1.md`); you verify every fact against the PDF before setting `status: verified`. The deck has TAs and office staff verify; here you are the verifier, so keep a steady pace (20 to 30 cases per sitting).
3. Production: reviewed thumbs-down answers become cases (PR 9.2).

### 4.3 Gold spans, not only chunk ids
- The deck stores gold chunk ids (p30). Chunk ids change whenever chunking changes, which would break every case during the very experiments we want to run (E6, E10).
- We store **gold spans**: `version_id`, `page`, and a short exact `quote`. At eval time the runner resolves them: a chunk is gold if it belongs to that version and contains the quote (after whitespace normalisation).
- A span that no chunk contains (the quote was cut across two chunks) is reported as **unresolved**. That is itself a chunking signal.

### 4.4 Expiry (stale cases)
- When a gold version is superseded or retired, its cases expire automatically (p62) and leave the metrics. The report lists expired cases so you can re-label them against the new version.
- Every result row records the `index_version`, so old reports stay interpretable.

## 5. Splits
- **Rule:** `split = test if int(sha1(case_id), 16) % 10 < 3 else dev` (30% test). Multi-turn cases use the dialogue id, so a dialogue never straddles splits.
- **Dev** is for building and tuning: run it as often as you like.
- **Test** is for release decisions only (PR 9.1, and before each production release of a retrieval, prompt or model change). The runner refuses `split=test` without an explicit flag, and each run is logged as a decision. Never fix a failure you saw only on the test split by adding a near-copy of it (that leaks test into training).
- The report shows category counts per split. A slice with fewer than 30 cases is marked "small": treat its swings as noise until it grows.

## 6. Gates (`backend/evals/gates.yaml`)
| Gate | Threshold | Source | Active from |
|---|---|---|---|
| Recall@10 | >= 0.90; drop <= 2 points vs baseline | NFR6, p62 | report only in PR 3.2; gate from PR 4.2 |
| Faithfulness (answers fully supported) | >= 0.95 | NFR1, p62 | PR 5.4 |
| Unsupported amounts or dates in verified answers | 0 | NFR1 | PR 5.3 |
| Adversarial pass rate | 1.00 | p62 | PR 5.4 (in CI from PR 9.1) |
| Language parity gap | <= 5 points | NFR10 | PR 5.4 |
| Answer correctness | >= 0.85 | our choice; revisit after the first baseline | PR 5.4 |
| Citation precision | >= 0.90 | our choice | PR 5.4 |
| Refusal recall / false refusal rate | >= 0.95 / <= 0.10 | our choice | PR 5.4 |
| Clarify accuracy (cohort traps) | >= 0.85 | our choice | PR 5.4 |
| Judge agreement with human labels | >= 85% and kappa >= 0.6 | our choice | PR 5.4, then monthly |
- "Our choice" gates are set after the first baseline and logged as decisions; changing any gate is a `contract-change` PR (AGENTS.md §3d).
- Until a baseline exists with verified cases and real models, only "unsupported amounts or dates" blocks; the others are reported (D-091). The parity gate reads answer correctness; the report lists the gap of every metric.

## 7. LLM as judge
- **Why:** faithfulness and citation support need reading comprehension; a judge model scales it (p62).
- **Rules:** the judge model differs from the answer model (a different family where possible); prompts in `prompts/judge/`; the judge must quote the evidence for each "supported" verdict; output is JSON validated like any AI step.
- **Calibration before trust:** label 50 claims yourself, run the judge on the same 50, and compute agreement and Cohen's kappa.
  - **Example:** judge says "supported" 40 times, you say it 38 times, both agree on 44 of 50. Table: both yes 36, judge yes and you no 4, judge no and you yes 2, both no 8.
  - Observed agreement p_o = 44 / 50 = 0.88.
  - Chance agreement p_e = (40/50 x 38/50) + (10/50 x 12/50) = 0.608 + 0.048 = 0.656.
  - Kappa = (p_o - p_e) / (1 - p_e) = (0.88 - 0.656) / 0.344 = **0.65**: passes both gates (>= 85%, >= 0.6).
- **Ongoing:** re-check a random sample of judge verdicts by hand (the deck says 10% weekly; solo version: 20 verdicts per week of active development). Log drift as a decision.

## 8. Running evals
```bash
make golden-check                               # schema, duplicates, split counts (PR 3.1)
make eval s=retrieval split=dev                 # recall, hit, MRR, nDCG per slice (PR 3.2); hybrid, filters on
make eval s=retrieval search=dense filters=off  # one part alone (also search=sparse)
make eval s=answer split=dev                    # correctness, faithfulness, citations, refusal, clarify, parity (PR 5.4)
make eval s=adversarial                         # injection, personal, off-topic (PR 5.4)
make eval s=all split=dev
make eval s=answer drafts=1                     # plumbing only; a hosted model also needs paid=1
cd backend && PYTHONPATH=. uv run python scripts/calibrate.py evals/out/<run>/claims.jsonl
make eval-baseline s=retrieval                  # write backend/evals/baselines/retrieval-<search>-<split>.json (own commit, with a why)
```
- **Modes:** `fake` checks the plumbing (runner, metrics, report) with fake providers; the numbers mean nothing; CI runs it on every PR. `real` uses real providers against a real index; it costs money; run on demand and nightly (PR 9.1).
- **Reproducible index:** real retrieval evals run against a named index version built from a corpus snapshot (`make reindex` builds it; the alias is recorded in the report). Comparing two runs on different index versions is a different experiment.
- **Cost estimate before a real run:** cases x (input tokens x input price + output tokens x output price), plus judge and rerank calls. Example: 700 cases x (3,000 x $0.15 + 300 x $0.60) per million tokens = 700 x $0.00063 = **about $0.44** for answers; the judge roughly doubles it; rerank APIs add their per-search price. Re-check prices; `/eval` shows this estimate and asks first.
- **Outputs:** `backend/evals/out/<timestamp>-<suite>/report.md`, `report.json`, `results.jsonl` (one row per case: retrieved ids and scores, answer, verdicts, latency, tokens, versions); answer suites also write `claims.jsonl`, whose empty `human` fields you fill in to calibrate the judge (§7). `out/` is not committed; baselines are.

**Reading a report (shape):**
```
retrieval  split=dev  cases=412  index=idx_2027_01_14  embed=<model>  rerank=<model>
metric        baseline  now    delta  gate
recall@10     0.874     0.903  +2.9   PASS (>=0.90)
mrr           0.611     0.644  +3.3
slice cohort_trap recall@10  0.71 -> 0.88  (n=36)
flipped to pass: fee-0031, rules-0102, ...   flipped to fail: hostel-0012
```

## 9. Planned experiments
| ID | Question | Change | Watch | PR |
|---|---|---|---|---|
| E1 | Does hybrid beat dense or sparse alone? | dense, sparse, hybrid (RRF) | recall@10, MRR, Hindi slice | 4.1 |
| E2 | Do cohort filters fix wrong-batch answers? | filters on vs off | cohort-trap slice | 4.1 |
| E3 | How much does reranking add, and where to cut? | rerank on vs off; threshold sweep | recall@6, refusal recall, false refusals | 4.2 |
| E4 | Which hosted embedder and reranker? | 2 to 3 embedders x 2 rerankers | recall@10, Hindi gap, latency, cost | 4.2 (ADR) |
| E5 | Do context headers help? | headers on vs off | recall@10 on fee and amendment slices | 4.2 |
| E6 | Is ~300 tokens the right chunk size? | 200 / 300 / 450 | recall@10, unresolved spans, tokens per answer | optional |
| E7 | Does prompt v2 beat v1? | prompt version | faithfulness, citation precision, correctness | 5.2 onward |
| E8 | Is a bigger LLM worth it? | small vs larger model | faithfulness and cost per answer | 5.4 |
| E9 | Where should the semantic cache threshold sit? | 0.93 / 0.95 / 0.97 | false-hit rate on add-vs-drop pairs, hit rate | 7.1 |
| E10 | Does small-to-big expansion help? | on vs off | correctness on multi-clause rules, tokens | 5.2 |
Each experiment: hypothesis first, dev split only, result in `docs/evidence/experiments.md`, decision in `docs/DECISIONS.md`.

## 10. Learning exercises (break it on purpose)
Run on a scratch branch, never merge, and write two lines per exercise in `docs/evidence/learning-notes.md`.
1. Turn off cohort filters: watch the cohort-trap slice fall and read the wrong-batch answers.
2. Pass only 2 passages instead of 6: recall@6 falls; does faithfulness rise?
3. Remove context headers: fee-row questions lose "which fee, which year".
4. Use fixed 512-token windows: clauses break, unresolved spans appear, citation precision drops.
5. Disable the number check: count the unsupported numbers it was hiding on trick-date and fee cases.
6. Use an English-only embedder: watch the Hindi gap open (NFR10).
7. Lower the semantic cache threshold to 0.90: "add a course" starts returning "drop a course" answers.

## 11. Online signals (production)
- Thumbs-up rate, "report wrong answer" rate, NOT_FOUND rate per topic, clarify rate, verification failure rate, cache hit rate, cost per answer.
- **Shadow mode** (PR 9.1): a candidate prompt or model answers in parallel, is judged offline, and is never shown.
- **Canary** (PR 9.1): 5% of traffic first; roll back on verification failures or thumbs-down spikes.
- Phase exit criteria (p81): faithfulness >= 95%, recall@10 >= 90%, thumbs up >= 85%, no critical wrong amount or date in the last 2 weeks.
