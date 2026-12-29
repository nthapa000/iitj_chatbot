# Operating AskIITJ

> Monitoring, alerts, SLOs and runbooks. From deck C16 (p64), failure modes (p75), degradation (p76), deadline playbook (p74). Built in PRs 8.1 to 8.3; runbooks are drilled in PR 8.2. You are the only on-call person, so alerts must be few and each must have a runbook.

## 0. What we watch, in one line
Is it up, is it fast, is it right, is it fresh, and what does it cost.

## 1. Signals
### 1.1 Traces (OpenTelemetry)
- One trace per question, one span per stage, with the request id (p64):
  `question` (the whole), `guard.input`, `understand`, `cache`, `retrieve` with `search`, `embed` and `rerank` under it, `prompt`, `llm`, `verify`, `save`.
- To see them locally: run any OpenTelemetry collector and set `OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4318`.
- Worker: one trace per job: `job.crawl`, `job.parse`, `job.clean`, `job.chunk`, `job.index`.
- Attributes: request id, intent, status, cache result, degradation level on `question`; the model on model stages; the kind of error on a failed one. Never the question's words. Prompt, reply, tokens and cost are in the Langfuse trace, masked.

### 1.2 Metrics
| Metric | Meaning |
|---|---|
| `chat_requests_total{status}` | answered, not_found, clarify, personal, could_not_verify, blocked |
| `stage_latency_ms{stage}` (p50, p95) | per-stage latency |
| `ttft_ms`, `answer_ms` | NFR2 |
| `cache_hits_total{cache}` | exact, semantic, retrieval |
| `llm_tokens_total{direction,model}`, `llm_cost_usd_total{model}` | cost (NFR9) |
| `verify_failures_total` | numbers or citations that failed the check |
| `provider_errors_total{provider}`, `breaker_state{provider}` | vendor health |
| `jobs_total{stage,status}`, `job_queue_depth{stage}` | ingestion health |
| `freshness_lag_minutes` | canary document lag (FR5, NFR5) |
| `degrade_level` | current ladder level |

### 1.3 Logs
- JSON, one line per event, with `request_id`; no secrets; masked text only. Read with `vercel logs` or the backend's log view.

### 1.4 LLM traces (Langfuse)
- Per answer: prompt name and version, model, masked prompt, passages with rerank scores, answer, verifier result, tokens, cost. Click from a trace id to see why an answer said what it said (NFR11).

## 2. Dashboards (PR 8.1)
`make metrics days=7` prints the numbers as tables from the message log (ADR 0007): traffic and the busiest minute, the status mix, p50 and p95 of each stage, cache hits, tokens and cost by model, and answers by degradation level. `make spend` adds the forecast. The panels below are what a charting backend would show.
| Dashboard | Panels |
|---|---|
| Serving | QPS, TTFT p95, answer p95, error rate, stage latency stack, degradation level |
| Answer quality | status mix (answered, not_found, clarify, could_not_verify), verify failures, thumbs up rate, NOT_FOUND rate per topic |
| Ingestion | jobs by stage and status, dead jobs, parse quality, freshness lag, last successful crawl per source |
| Cost | tokens and cost per day by model, cost per answer, forecast vs budget, cache hit rate |

## 3. SLOs and error budget
| SLO | Target | Budget per 30 days |
|---|---|---|
| Availability (synthetic probe succeeds) | 99.9% (99.95% in deadline weeks) | ~43 minutes |
| TTFT p95 | < 1.5 s | measured per day |
| Full answer p95 | < 6 s | measured per day |
| Freshness (canary lag) | < 60 minutes | per check |
| Verified correctness | 0 unsupported amounts or dates shown as verified | none |
- **Budget policy (solo):** if a budget is spent, pause feature work and fix reliability first; log it in `docs/STATUS.md`.

## 4. Alerts (PR 8.2)
| Alert | Condition | Runbook |
|---|---|---|
| Slow first token | TTFT p95 > 2 s for 10 min | R1 |
| Verification failures | > 3% of answers in 15 min | R7 |
| NOT_FOUND spike | NOT_FOUND rate doubles vs the same hour last week (index broken?) | R4 |
| Crawl failure on authority-1 source | 2 failed runs in a row | R5 |
| Spend | daily LLM spend > 150% of forecast | R8 |
| Down | synthetic probe fails 3 times in a row | R1, R3 |
| Freshness | canary lag > 60 min | R5 |
| Dead jobs | any job reaches `dead` | R5 |
The first five come from the deck (p64). Deliver alerts to email or your phone from the observability backend.

## 5. Synthetic probe and canary freshness
- **Probe** (every minute): `GET /readyz` plus one cached golden question; checks status and the final event shape.
- **Canary document** (FR5): a page we control, added to the allow-list as a special source, changes every hour with a timestamp. A probe asks for that timestamp; `freshness_lag_minutes` is now minus the timestamp it got back.

## 6. Runbooks (failure modes from p75, adapted to this build)
Each runbook: symptom, check, fix, verify. Drill R1, R2, R3 and R6 in PR 8.2.
| ID | Failure | Detect | Automatic response | You do | Students see |
|---|---|---|---|---|---|
| R1 | LLM API slow or down | timeouts, 5xx, breaker open | breaker opens, fallback provider; then ladder level 3 to 4 | check vendor status; raise level if the fallback also fails | slightly slower answers, or sources only |
| R2 | Rerank API down | errors, breaker | skip rerank, use RRF top 6, stricter verification | check vendor; switch rerank provider in config | answers, rarely "could not verify" |
| R3 | Search index broken or empty | search errors, many `not_found` | cached answers only; others get "temporarily unavailable" with office contacts | check `index_versions`; swap back (`make reindex rollback=1`) or rebuild from the chunks (`make reindex`) | cached answers or an apology |
| R4 | Index broken or empty (bad re-index) | NOT_FOUND spike, chunk count drop | none | `make reindex rollback=1` (DEPLOYMENT §10) | wrong "not found" until swapped |
| R5 | Bad crawl or parse (empty PDF, site change) | chunk count drop, quality score, dead jobs | version not activated; old version stays live | read the parse report; fix the parser or retire the doc | nothing |
| R6 | Redis down | Upstash errors | run without caches; in-process rate limits; memory reloaded from Postgres | check Upstash status | slower answers |
| R7 | Bad prompt or model release | verify failures, thumbs-down spike, canary metrics | canary rollback (PR 9.1) | roll back; compare with `/eval` | nothing (canary 5%) |
| R8 | Cost runaway (bot or loop) | spend alert, per-user budget | rate limits, budget stops LLM calls | block the key or IP with Vercel Firewall; check logs | 429 for the abuser only |
| R9 | Wrong document indexed | thumbs-down spike, a report | none | `make retire doc=... reason=...`; gone in < 1 min with cache purge | corrected answers |
| R10 | Postgres (Neon) unavailable | `/readyz`, errors | answers from cache only; writes retried | check Neon status; point-in-time restore if data was lost | a few failed sends |

## 7. Degradation ladder (p76)
| Level | What changes |
|---|---|
| 0 | normal: full pipeline |
| 1 | no rewrite for a first English question from a known batch |
| 2 | rerank 15 instead of 30; shorter answers |
| 3 | fallback LLM asked first |
| 4 | search-only: top sources, no generated text, no chat model call |
- Forced: set the Redis key `ops:degrade_level` (delete it to go back). Else the higher of the `DEGRADE_LEVEL` env var and the automatic choice: 2 at 80% of the day's model budget, 3 while the main model's breaker is open, 4 when the budget is spent. p95 and queue depth are not signals: one serverless instance cannot see them (D-098). Cached answers are served at every level.
- **Invariant:** every level still cites official sources. **Never** answer without retrieval or skip the number and date check.

## 8. Deadline-day playbook (p74)
- **T-24 h:** pin the deadline circular (`make pin`), pre-warm caches with the top seasonal questions per cohort (`make prewarm`), check provider quotas and the fallback, raise the daily budget if needed.
- **T-3 h:** suggested questions and a banner answer the top 3 questions.
- **During:** watch TTFT p95, verification failures and spend. If overloaded, step down the ladder; guests are limited first, students last; never drop verification.
- **T+2 h:** unpin, review NOT_FOUND topics, add golden cases.

## 9. Routine
- **Weekly (while active):** feedback queue, content-gap report, 20 judge verdicts re-checked (EVALS §7), dead jobs.
- **Monthly:** retention job ran, cost vs forecast, dependency updates, expired golden cases re-labelled.
- **Each semester:** load test, golden set refresh with the new calendar and fee structure, deadline dates in the suggestions file.

## 10. Incident notes
After any incident or drill, write `docs/evidence/incidents/<yyyy-mm-dd>-<topic>.md`: what happened, how it was noticed, time to recover, what changed. Five lines are enough.
